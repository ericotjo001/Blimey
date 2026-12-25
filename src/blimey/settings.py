"""User settings (settings.json) and session state (session.json)."""
import json
import os

from .log import log
from .paths import IS_MAC, SESSION_FILE, SETTINGS_FILE, STATES_DIR, ensure_dir

DEFAULTS = {
    "font_family": "",          # empty = pick a monospace font automatically
    "font_size": 11 if IS_MAC else 9,
    "tab_size": 4,
    "use_spaces": True,
    "pygments_style": "monokai",
    "word_wrap": False,
    "check_delay_ms": 500,
    "max_recent": 15,
    "hot_exit": True,           # keep unsaved edits/untitled tabs across restarts
}


def read_json(path):
    try:
        with open(str(path), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log.warning("Could not read %s: %s", path, e)
        return {}


def write_json(path, data):
    ensure_dir(STATES_DIR)
    tmp = str(path) + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, str(path))
        return True
    except OSError as e:
        log.warning("Could not write %s: %s", path, e)
        return False


def load_settings():
    merged = dict(DEFAULTS)
    for key, value in read_json(SETTINGS_FILE).items():
        if key in DEFAULTS and type(value) is type(DEFAULTS[key]):
            merged[key] = value
        else:
            log.warning("Ignoring unknown/invalid setting %r", key)
    merged["tab_size"] = max(1, min(16, merged["tab_size"]))
    merged["font_size"] = max(6, min(72, merged["font_size"]))
    merged["check_delay_ms"] = max(100, merged["check_delay_ms"])
    return merged


def ensure_settings_file():
    if not SETTINGS_FILE.exists():
        write_json(SETTINGS_FILE, DEFAULTS)
    return SETTINGS_FILE


def load_session():
    return read_json(SESSION_FILE)


def save_session(data):
    return write_json(SESSION_FILE, data)
