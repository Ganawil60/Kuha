"""Keeps the real error behind each failure, so it can be copied and shared."""
import logging
import os
import platform
import re
import threading
import time
import traceback
from importlib import metadata
from pathlib import Path

LOG = Path(os.getenv("APPDATA") or Path.home() / ".config") / "Kuha" / "error.log"
MAX_BYTES = 200_000
_lock = threading.Lock()
last_report = ""


def scrub(text):
    """Remove things that should not be shared: link tokens, secrets, user name."""
    text = re.sub(r"(https?://[^\s'\"?#]+)[?#][^\s'\"]*", r"\1?[removed]", str(text))
    text = re.sub(r"(?i)\b(sessionid|csrftoken|auth_token|ct0|authorization|cookie)\b"
                  r"(\s*[=:]\s*)[^\r\n]+", r"\1\2[removed]", text)
    home = str(Path.home())
    for form in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")):
        if len(form) > 3:
            text = text.replace(form, "~")
    return text


class Collector(logging.Handler):
    """Gathers warnings from yt-dlp (as its logger) and gallery-dl (via logging)."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = []
        self.thread = threading.get_ident()

    def add(self, text):
        self.lines = (self.lines + [str(text)])[-30:]

    def emit(self, record):
        if record.thread == self.thread:
            self.add(f"{record.name}: {record.getMessage()}")

    # the methods yt-dlp expects from a logger
    def debug(self, _message):
        pass

    info = debug

    def warning(self, message):
        self.add("warning: " + str(message))

    def error(self, message):
        self.add(str(message))


def _version(name):
    try:
        return metadata.version(name)
    except Exception:
        pass
    try:
        if name == "yt-dlp":
            from yt_dlp.version import __version__
        else:
            from gallery_dl.version import __version__
        return __version__
    except Exception:
        return "unknown"


def record(action, url, signin, error, warnings=()):
    global last_report
    trace = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    report = scrub("\n".join([
        "--- Kuha error report ---",
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"Windows/OS: {platform.platform()}",
        f"yt-dlp {_version('yt-dlp')} | gallery-dl {_version('gallery-dl')}",
        f"Action: {action}",
        f"Link: {url}",
        f"Sign-in: {signin}",
        f"Error: {type(error).__name__}: {error}",
        "Warnings:", *(warnings or ["(none)"]),
        "Details:", trace[-5000:],
    ]))
    with _lock:
        last_report = report
        try:
            LOG.parent.mkdir(parents=True, exist_ok=True)
            old = LOG.read_text(encoding="utf-8")[-MAX_BYTES:] if LOG.exists() else ""
            LOG.write_text(old + report + "\n\n", encoding="utf-8")
        except (OSError, UnicodeError):
            pass  # logging must never break the app
    return report
