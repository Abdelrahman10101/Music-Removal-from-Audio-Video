import json
import os
from pathlib import Path

SETTINGS_FILE = "settings.json"

def get_default_output_dir():
    return str(Path.home() / "Desktop")

def load_settings():
    default_settings = {
        "output_dir": get_default_output_dir()
    }
    if not os.path.exists(SETTINGS_FILE):
        return default_settings

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            settings = json.load(f)
            # Ensure required keys exist
            for k, v in default_settings.items():
                if k not in settings:
                    settings[k] = v
            return settings
    except Exception:
        return default_settings

def save_settings(settings):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4)
    except Exception as e:
        print(f"Failed to save settings: {e}")
