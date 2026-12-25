"""Logging to states/blimey.log (and stderr when there is one)."""
import logging
import sys
from logging.handlers import RotatingFileHandler

from .paths import LOG_FILE, STATES_DIR, ensure_dir

log = logging.getLogger("blimey")


def setup():
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    ensure_dir(STATES_DIR)
    try:
        fh = RotatingFileHandler(str(LOG_FILE), maxBytes=512 * 1024,
                                 backupCount=1, encoding="utf-8")
        fh.setFormatter(fmt)
        log.addHandler(fh)
    except OSError:
        pass  # read-only folder: keep going without a log file
    if sys.stderr is not None:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        log.addHandler(sh)
