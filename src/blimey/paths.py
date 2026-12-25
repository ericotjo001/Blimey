"""Every path the app uses, resolved relative to the main folder (never the CWD).

<main>/src     code, checkers, vendored libraries, assets   (never written)
<main>/states  config, session, settings, log, temp files   (written by the app)
"""
import json
import sys
from pathlib import Path

APP_NAME = "Blimey"
SRC_DIR = Path(__file__).resolve().parent.parent
ROOT = SRC_DIR.parent
CHECKERS_DIR = SRC_DIR / "checkers"
VENDOR_DIR = SRC_DIR / "vendor"
ASSETS_DIR = SRC_DIR / "assets"
STATES_DIR = ROOT / "states"
EMB_DIR = ROOT / "pythonemb"
EMBX_DIR = ROOT / "pyembx"   # portable Python with Tkinter (python-build-standalone)
SESSION_FILE = STATES_DIR / "session.json"
SETTINGS_FILE = STATES_DIR / "settings.json"
CONFIG_FILE = STATES_DIR / "config.json"
LOG_FILE = STATES_DIR / "blimey.log"
TMP_DIR = STATES_DIR / "tmp"
ICONS_DIR = STATES_DIR / "icons"   # icons made by setup for this copy's label

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
IS_LINUX = not (IS_WIN or IS_MAC)


def _config():
    try:
        with open(str(CONFIG_FILE), encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}


def label():
    """This copy's label (chosen in setup; several labelled copies can coexist)."""
    lab = _config().get("label")
    return lab if isinstance(lab, str) and lab else "00"


def app_title():
    return wm_class()   # "Blimey-<label>"


def wm_class():
    """Per-copy window class, so docks/taskbars keep copies apart."""
    return "%s-%s" % (APP_NAME, "".join(c for c in label() if c.isalnum() or c in "-_") or "00")


def icon_dir():
    return ICONS_DIR if (ICONS_DIR / "icon-64.png").is_file() else ASSETS_DIR


def ensure_dir(path):
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return path
