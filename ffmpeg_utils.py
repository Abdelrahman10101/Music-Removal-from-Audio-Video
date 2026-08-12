"""
Manages ffmpeg/ffprobe binaries.
Downloads them automatically on first run from GitHub (gyan.dev builds).
"""
import os
import sys
import logging
import shutil
import zipfile
import urllib.request
import platform

log = logging.getLogger("ffmpeg_utils")

# The directory where ffmpeg binaries will be stored
_BIN_DIR_NAME = "ffmpeg_bin"

# Download URL for a recent static build of ffmpeg (essentials, includes ffprobe)
_FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def _get_bin_dir():
    """Get the directory where ffmpeg binaries should be stored."""
    if getattr(sys, 'frozen', False):
        # Running as PyInstaller bundle
        base = os.path.dirname(sys.executable)
    else:
        # Running as script
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, _BIN_DIR_NAME)


def _find_ffmpeg():
    """Check if ffmpeg and ffprobe are already available."""
    bin_dir = _get_bin_dir()
    ffmpeg_exe = os.path.join(bin_dir, "ffmpeg.exe")
    ffprobe_exe = os.path.join(bin_dir, "ffprobe.exe")
    
    if os.path.isfile(ffmpeg_exe) and os.path.isfile(ffprobe_exe):
        log.info("Found ffmpeg in local bin: %s", bin_dir)
        return ffmpeg_exe, ffprobe_exe
    
    # Check if they're on the system PATH
    ffmpeg_sys = shutil.which("ffmpeg")
    ffprobe_sys = shutil.which("ffprobe")
    if ffmpeg_sys and ffprobe_sys:
        log.info("Found ffmpeg on system PATH: %s", ffmpeg_sys)
        return ffmpeg_sys, ffprobe_sys
    
    log.warning("ffmpeg not found locally or on PATH")
    return None, None


def download_ffmpeg(progress_callback=None):
    """
    Download ffmpeg essentials zip and extract ffmpeg.exe + ffprobe.exe.
    
    Args:
        progress_callback: Optional callable(status_text) for progress updates.
    """
    bin_dir = _get_bin_dir()
    os.makedirs(bin_dir, exist_ok=True)
    
    zip_path = os.path.join(bin_dir, "ffmpeg.zip")
    
    def report(msg):
        if progress_callback:
            progress_callback(msg)
    
    report("Downloading ffmpeg (~90MB)... This only happens once.")
    
    try:
        urllib.request.urlretrieve(_FFMPEG_URL, zip_path)
    except Exception as e:
        raise RuntimeError(
            f"Failed to download ffmpeg: {e}\n\n"
            "You can manually download ffmpeg from https://ffmpeg.org/download.html\n"
            f"and place ffmpeg.exe + ffprobe.exe in: {bin_dir}"
        )
    
    report("Extracting ffmpeg...")
    
    try:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            # Find ffmpeg.exe and ffprobe.exe inside the zip
            # The zip structure is usually: ffmpeg-X.X-essentials_build/bin/ffmpeg.exe
            for member in zf.namelist():
                basename = os.path.basename(member)
                if basename in ("ffmpeg.exe", "ffprobe.exe"):
                    # Extract to bin_dir with just the basename
                    target_path = os.path.join(bin_dir, basename)
                    with zf.open(member) as src, open(target_path, 'wb') as dst:
                        shutil.copyfileobj(src, dst)
    except Exception as e:
        raise RuntimeError(f"Failed to extract ffmpeg: {e}")
    finally:
        # Clean up the zip file
        if os.path.exists(zip_path):
            os.remove(zip_path)
    
    # Verify extraction
    ffmpeg_exe = os.path.join(bin_dir, "ffmpeg.exe")
    ffprobe_exe = os.path.join(bin_dir, "ffprobe.exe")
    
    if not os.path.isfile(ffmpeg_exe) or not os.path.isfile(ffprobe_exe):
        raise RuntimeError(
            f"ffmpeg extraction failed. Please manually place ffmpeg.exe and "
            f"ffprobe.exe in: {bin_dir}"
        )
    
    report("ffmpeg ready!")
    return ffmpeg_exe, ffprobe_exe


def ensure_ffmpeg(progress_callback=None):
    """
    Ensure ffmpeg is available. Downloads it if not found.
    Returns (ffmpeg_path, ffprobe_path).
    Also sets the environment so ffmpeg-python can find them.
    """
    ffmpeg_path, ffprobe_path = _find_ffmpeg()
    
    if ffmpeg_path is None:
        log.info("ffmpeg not available — starting download...")
        ffmpeg_path, ffprobe_path = download_ffmpeg(progress_callback)
    
    # Add the directory containing ffmpeg to PATH so ffmpeg-python can find it
    bin_dir = os.path.dirname(ffmpeg_path)
    if bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
        log.info("Added to PATH: %s", bin_dir)
    
    log.info("Using ffmpeg: %s", ffmpeg_path)
    return ffmpeg_path, ffprobe_path
