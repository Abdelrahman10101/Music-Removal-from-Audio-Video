import os
import time
import logging
import ffmpeg
import torch
import soundfile as sf
import tempfile
import shutil
from unittest.mock import patch
from ffmpeg_utils import ensure_ffmpeg

from demucs.pretrained import get_model
from demucs.apply import apply_model
from demucs.audio import convert_audio
import demucs.apply

log = logging.getLogger("processor")


MODES = {
    "Remove Music": ["vocals", "other"],
    "Remove Sound Effects": ["vocals", "drums", "bass", "guitar", "piano"],
    "Remove Music & SFX": ["vocals"]
}

def detect_file_type(path):
    log.info("Probing file: %s", path)
    try:
        probe = ffmpeg.probe(path)
        for stream in probe.get('streams', []):
            if stream.get('codec_type') == 'video':
                has_audio = any(s.get('codec_type') == 'audio' for s in probe.get('streams', []))
                ftype = 'video' if has_audio else 'video_no_audio'
                log.info("Detected file type: %s", ftype)
                return ftype
        log.info("Detected file type: audio")
        return 'audio'
    except ffmpeg.Error as e:
        log.warning("ffprobe failed, guessing from extension: %s", e)
        ext = os.path.splitext(path)[1].lower()
        if ext in ['.mp4', '.mkv', '.avi', '.mov', '.webm']:
            return 'video'
        return 'audio'

def extract_audio(input_path, output_wav_path):
    log.info("Extracting audio -> %s", output_wav_path)
    t0 = time.time()
    stream = ffmpeg.input(input_path)
    stream = ffmpeg.output(stream.audio, output_wav_path, format='wav', acodec='pcm_s16le', ac=2, ar='44100')
    ffmpeg.run(stream, overwrite_output=True, quiet=True)
    log.info("Audio extraction done in %.1fs", time.time() - t0)

def separate_stems(wav_path, progress_callback, cancel_event=None):
    log.info("Loading model htdemucs_6s...")
    t0 = time.time()
    model = get_model('htdemucs_6s')
    model.cpu()
    model.eval()
    log.info("Model loaded in %.1fs | stems: %s", time.time() - t0, model.sources)
    
    log.info("Loading audio: %s", wav_path)
    audio_data, sr = sf.read(wav_path, dtype='float32')
    # soundfile returns (samples, channels), torch wants (channels, samples)
    wav = torch.from_numpy(audio_data.T)
    if wav.dim() == 1:
        wav = wav.unsqueeze(0)
    log.info("Audio loaded: %d channels, %d samples, sr=%d (%.1fs duration)",
             wav.shape[0], wav.shape[1], sr, wav.shape[1] / sr)
    wav = convert_audio(wav, sr, model.samplerate, model.audio_channels)
    wav = wav.unsqueeze(0) 
    
    class TqdmHook:
        """Mock tqdm that handles both progress-bar and iterable-wrapper patterns."""
        tqdm = None  # set below — allows tqdm.tqdm(...) access

        def __init__(self, iterable=None, total=None, *args, **kwargs):
            self._iterable = iterable
            self.total = total or (len(iterable) if iterable is not None and hasattr(iterable, '__len__') else None)
            self.n = 0
            self.start_t = time.time()
            if self.total:
                log.info("Stem separation: %s chunks", self.total)
            
        def update(self, n=1):
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("Processing cancelled by user.")
                
            self.n += n
            elapsed = time.time() - self.start_t
            if self.n > 0 and self.total:
                avg_time = elapsed / self.n
                remaining = self.total - self.n
                eta = avg_time * remaining
                log.info("  chunk %d/%d  elapsed=%.1fs  eta=%.1fs", self.n, self.total, elapsed, eta)
                if progress_callback:
                    progress_callback(self.n, self.total, elapsed, eta)

        def __iter__(self):
            """Yield items from the wrapped iterable, updating progress."""
            if self._iterable is None:
                return iter([])
            for item in self._iterable:
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("Processing cancelled by user.")
                self.n += 1
                elapsed = time.time() - self.start_t
                if self.total and self.n > 0:
                    eta = (elapsed / self.n) * (self.total - self.n)
                    log.info("  chunk %d/%d  elapsed=%.1fs  eta=%.1fs", self.n, self.total, elapsed, eta)
                    if progress_callback:
                        progress_callback(self.n, self.total, elapsed, eta)
                yield item
                    
        def close(self): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
    
    TqdmHook.tqdm = TqdmHook  # so tqdm.tqdm(...) resolves correctly
        
    # Get the correct segment size from the model
    # htdemucs_6s loads as BagOfModels — dig into the inner model for segment
    if hasattr(model, 'models'):
        inner = model.models[0]
        seg = inner.segment
        log.info("Using segment from inner model: %.2f", seg)
    elif hasattr(model, 'segment'):
        seg = model.segment
    else:
        # Fallback: let apply_model handle it without explicit segment
        seg = None
        log.info("No segment attribute found — letting demucs decide")
    
    log.info("Starting stem separation (segment=%s, device=cpu)...", seg)
    t1 = time.time()
    with patch('demucs.apply.tqdm', TqdmHook):
        ref = wav.mean(0)
        wav = (wav - ref.mean()) / ref.std()
        
        kwargs = dict(split=True, progress=True, device='cpu')
        if seg is not None:
            kwargs['segment'] = seg
        
        sources = apply_model(model, wav, **kwargs)
        
        sources = sources * ref.std() + ref.mean()
    
    log.info("Stem separation finished in %.1fs", time.time() - t1)
    return sources, model.samplerate, model.sources

def recombine_stems(sources_tensor, stem_names, stems_to_keep):
    log.info("Recombining stems — keeping: %s", stems_to_keep)
    sources = sources_tensor[0]
    output_mix = None
    for i, name in enumerate(stem_names):
        if name in stems_to_keep:
            log.info("  + adding stem '%s'", name)
            if output_mix is None:
                output_mix = sources[i].clone()
            else:
                output_mix += sources[i]
        else:
            log.info("  - dropping stem '%s'", name)
    return output_mix

def remux_video(original_video, new_audio_wav, output_path):
    log.info("Remuxing video: %s", output_path)
    t0 = time.time()
    video = ffmpeg.input(original_video)
    audio = ffmpeg.input(new_audio_wav)
    
    stream = ffmpeg.output(
        video.video, audio.audio, output_path,
        vcodec='copy', acodec='aac', audio_bitrate='320k', strict='experimental'
    )
    ffmpeg.run(stream, overwrite_output=True, quiet=True)
    log.info("Remux done in %.1fs", time.time() - t0)

def process_file(input_path, output_path, mode, status_callback, progress_callback, cancel_event=None):
    log.info("="*60)
    log.info("PROCESS START")
    log.info("  input : %s", input_path)
    log.info("  output: %s", output_path)
    log.info("  mode  : %s", mode)
    log.info("="*60)
    overall_t0 = time.time()
    temp_dir = tempfile.mkdtemp()
    try:
        # Ensure ffmpeg is available (auto-downloads if needed)
        ensure_ffmpeg(progress_callback=status_callback)
        
        file_type = detect_file_type(input_path)
        
        if file_type == 'video_no_audio':
            raise Exception("Video file has no audio stream to process.")
            
        stems_to_keep = MODES.get(mode, MODES["Remove Music"])
        
        temp_wav = os.path.join(temp_dir, "extracted.wav")
        
        if file_type == 'video':
            status_callback("Extracting audio from video...")
            extract_audio(input_path, temp_wav)
        else:
            status_callback("Preparing audio...")
            extract_audio(input_path, temp_wav)
            
        status_callback("Separating stems...")
        sources_tensor, sr, stem_names = separate_stems(temp_wav, progress_callback, cancel_event)
        
        status_callback("Recombining stems...")
        output_mix = recombine_stems(sources_tensor, stem_names, stems_to_keep)
        
        final_temp_wav = os.path.join(temp_dir, "final_mix.wav")
        log.info("Saving intermediate WAV: %s", final_temp_wav)
        # Use soundfile instead of torchaudio.save to avoid torchcodec dependency
        sf.write(final_temp_wav, output_mix.numpy().T, sr)
        
        if file_type == 'video':
            status_callback("Remuxing video with new audio...")
            remux_video(input_path, final_temp_wav, output_path)
        else:
            status_callback("Saving final audio...")
            log.info("Converting to final format: %s", output_path)
            stream = ffmpeg.input(final_temp_wav)
            stream = ffmpeg.output(stream, output_path)
            ffmpeg.run(stream, overwrite_output=True, quiet=True)
            
        elapsed = time.time() - overall_t0
        log.info("PROCESS COMPLETE in %.1fs — output: %s", elapsed, output_path)
        status_callback("Done!")
        
    except Exception:
        log.exception("PROCESS FAILED")
        raise
    finally:
        log.info("Cleaning up temp dir: %s", temp_dir)
        shutil.rmtree(temp_dir, ignore_errors=True)
