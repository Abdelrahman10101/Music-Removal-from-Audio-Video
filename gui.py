import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog
import os
import threading
import datetime
from config import load_settings, save_settings
from processor import process_file

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class MusicRemovalApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("🎵 Audio/Video Cleaner")
        self.geometry("600x550")
        self.resizable(False, False)

        self.settings = load_settings()
        self.input_file_path = None
        self.output_folder_path = self.settings.get("output_dir", os.path.expanduser("~\\Desktop"))
        self.cancel_event = threading.Event()
        self.processing_thread = None

        self.create_widgets()

    def create_widgets(self):
        # Input File Section
        self.input_label = ctk.CTkLabel(self, text="📂 Input File", font=ctk.CTkFont(weight="bold"))
        self.input_label.pack(anchor="w", padx=20, pady=(20, 5))

        self.input_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.input_frame.pack(fill="x", padx=20)

        self.input_entry = ctk.CTkEntry(self.input_frame, state="disabled")
        self.input_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.browse_btn = ctk.CTkButton(self.input_frame, text="Browse...", command=self.browse_input)
        self.browse_btn.pack(side="right")

        # Output Folder Section
        self.output_label = ctk.CTkLabel(self, text="📁 Output Folder", font=ctk.CTkFont(weight="bold"))
        self.output_label.pack(anchor="w", padx=20, pady=(15, 5))

        self.output_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.output_frame.pack(fill="x", padx=20)

        self.output_entry = ctk.CTkEntry(self.output_frame)
        self.output_entry.insert(0, self.output_folder_path)
        self.output_entry.configure(state="disabled")
        self.output_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.change_out_btn = ctk.CTkButton(self.output_frame, text="Change...", command=self.change_output)
        self.change_out_btn.pack(side="right")

        # Optional Filename Section
        self.filename_label = ctk.CTkLabel(self, text="✏️ Output Filename (optional)", font=ctk.CTkFont(weight="bold"))
        self.filename_label.pack(anchor="w", padx=20, pady=(15, 5))

        self.filename_entry = ctk.CTkEntry(self, placeholder_text="e.g. my_cleaned_video (extension is automatic)")
        self.filename_entry.pack(fill="x", padx=20)

        # Processing Mode Section
        self.mode_label = ctk.CTkLabel(self, text="🎛️ Processing Mode", font=ctk.CTkFont(weight="bold"))
        self.mode_label.pack(anchor="w", padx=20, pady=(15, 5))

        self.mode_var = ctk.StringVar(value="Remove Music & SFX")

        self.mode_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.mode_frame.pack(fill="x", padx=20)

        self.rb1 = ctk.CTkRadioButton(self.mode_frame, text="Remove Music", variable=self.mode_var, value="Remove Music")
        self.rb1.pack(anchor="w", pady=2)
        self.rb2 = ctk.CTkRadioButton(self.mode_frame, text="Remove Sound Effects", variable=self.mode_var, value="Remove Sound Effects")
        self.rb2.pack(anchor="w", pady=2)
        self.rb3 = ctk.CTkRadioButton(self.mode_frame, text="Remove Music & Sound Effects", variable=self.mode_var, value="Remove Music & SFX")
        self.rb3.pack(anchor="w", pady=2)

        # Progress Section
        self.progress_bar = ctk.CTkProgressBar(self)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=20, pady=(20, 5))

        self.status_label = ctk.CTkLabel(self, text="Ready.")
        self.status_label.pack(anchor="w", padx=20)

        # Actions
        self.action_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.action_frame.pack(fill="x", padx=20, pady=20)

        self.start_btn = ctk.CTkButton(self.action_frame, text="▶ Start Processing", command=self.start_processing)
        self.start_btn.pack(side="left", expand=True, padx=(0, 5))

        self.cancel_btn = ctk.CTkButton(self.action_frame, text="✕ Cancel", fg_color="red", hover_color="#8b0000", state="disabled", command=self.cancel_processing)
        self.cancel_btn.pack(side="right", expand=True, padx=(5, 0))

    def browse_input(self):
        file_path = filedialog.askopenfilename(
            title="Select Audio/Video File",
            filetypes=[("Media Files", "*.mp4 *.mkv *.avi *.mov *.webm *.mp3 *.wav *.flac *.ogg *.aac *.m4a"),
                       ("All Files", "*.*")]
        )
        if file_path:
            self.input_file_path = file_path
            self.input_entry.configure(state="normal")
            self.input_entry.delete(0, tk.END)
            self.input_entry.insert(0, file_path)
            self.input_entry.configure(state="disabled")

    def change_output(self):
        folder_path = filedialog.askdirectory(title="Select Output Folder")
        if folder_path:
            self.output_folder_path = folder_path
            self.output_entry.configure(state="normal")
            self.output_entry.delete(0, tk.END)
            self.output_entry.insert(0, folder_path)
            self.output_entry.configure(state="disabled")
            
            self.settings["output_dir"] = folder_path
            save_settings(self.settings)

    def start_processing(self):
        if not self.input_file_path:
            self.status_label.configure(text="Please select an input file first.")
            return

        self.start_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.browse_btn.configure(state="disabled")
        self.change_out_btn.configure(state="disabled")
        self.filename_entry.configure(state="disabled")
        self.rb1.configure(state="disabled")
        self.rb2.configure(state="disabled")
        self.rb3.configure(state="disabled")

        self.progress_bar.set(0)
        self.cancel_event.clear()

        # Build output path
        ext = os.path.splitext(self.input_file_path)[1]
        custom_name = self.filename_entry.get().strip()
        
        if custom_name:
            if not custom_name.endswith(ext):
                custom_name += ext
            out_filename = custom_name
        else:
            base_name = os.path.splitext(os.path.basename(self.input_file_path))[0]
            out_filename = f"{base_name}_cleaned{ext}"
            
        output_path = os.path.join(self.output_folder_path, out_filename)
        mode = self.mode_var.get()

        self.processing_thread = threading.Thread(
            target=self._process_thread_target, 
            args=(self.input_file_path, output_path, mode),
            daemon=True
        )
        self.processing_thread.start()

    def _process_thread_target(self, input_path, output_path, mode):
        try:
            process_file(
                input_path=input_path,
                output_path=output_path,
                mode=mode,
                status_callback=self._update_status,
                progress_callback=self._update_progress,
                cancel_event=self.cancel_event
            )
            if not self.cancel_event.is_set():
                self.after(0, lambda: self.status_label.configure(text="Processing complete!"))
                self.after(0, lambda: self.progress_bar.set(1))
        except InterruptedError as e:
            self.after(0, lambda: self.status_label.configure(text="Processing cancelled."))
        except Exception as e:
            error_msg = str(e)
            self.after(0, lambda m=error_msg: self.status_label.configure(text=f"Error: {m}"))
        finally:
            self.after(0, self._reset_ui)

    def _update_status(self, message):
        self.after(0, lambda m=message: self.status_label.configure(text=m))

    def _update_progress(self, current, total, elapsed, eta):
        fraction = current / total if total > 0 else 0
        pct = int(fraction * 100)
        
        # format eta
        eta_td = datetime.timedelta(seconds=int(eta))
        
        msg = f"⏳ Processing chunk {current}/{total} — ~{eta_td} remaining ({pct}%)"
        self.after(0, lambda f=fraction: self.progress_bar.set(f))
        self.after(0, lambda m=msg: self.status_label.configure(text=m))

    def cancel_processing(self):
        self.cancel_event.set()
        self.cancel_btn.configure(state="disabled")
        self.status_label.configure(text="Cancelling...")

    def _reset_ui(self):
        self.start_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        self.browse_btn.configure(state="normal")
        self.change_out_btn.configure(state="normal")
        self.filename_entry.configure(state="normal")
        self.rb1.configure(state="normal")
        self.rb2.configure(state="normal")
        self.rb3.configure(state="normal")
