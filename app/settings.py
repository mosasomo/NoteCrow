"""Settings, and where to find the speech engine and model (OpenWhispr's, or our own)."""
import json
import os
from pathlib import Path

HOME = Path.home()
CONFIG = Path(os.environ["APPDATA"]) / "NoteCrow" / "config.json"
LISTENER_PORT = 8189
SYSTEM32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
# Where NoteCrow keeps its own downloads. The variables below are for testing.
OWN = Path(os.environ.get("NOTECROW_DATA") or Path(os.environ["LOCALAPPDATA"]) / "NoteCrow")
USE_OPENWHISPR = not os.environ.get("NOTECROW_STANDALONE")
DEFAULTS = {
    "listening": True,
    "start_word": "NoteCrow",
    "end_phrase": "end note",
    "folder": str(HOME / "Documents" / "Voice Notes"),
    "language": "en",
    "popups": True,
    "overlay": True,  # red dot in the corner while a note is open
    "beeps": True,  # when a note starts
    "end_beep": True,  # when it is saved or set aside
    "beep_volume": 50,  # 0 to 100
    "min_loudness": 0.005,
    "pause_seconds": 0.8,
    "forgotten_minutes": 10,
    "ai_check": False,  # ask a local AI (Ollama) whether a note is real
    "ai_model": "",  # empty: the smallest general model installed
    "tidy": True,  # remove "um", repeats and self-corrections before saving
    "model": "",  # speech model file; empty: pick the best one
    "tidy_model": "",  # "file:<path>" or "ollama:<name>"; empty: automatic
    "mic": "",  # microphone name; empty: the Windows default
}


def clean(data):
    """Defaults, overridden by whatever in data has the right type."""
    result = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        value = data.get(key)
        kind = (int, float) if type(default) in (int, float) else type(default)
        if isinstance(value, kind) and isinstance(value, bool) == isinstance(default, bool):
            result[key] = value
    for key in ("start_word", "end_phrase", "folder", "language"):
        if not any(c.isalnum() for c in result[key]):
            result[key] = DEFAULTS[key]
    return result


def load():
    try:
        return clean(json.loads(CONFIG.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, AttributeError):
        return dict(DEFAULTS)


def save(data):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    temp = CONFIG.with_suffix(".tmp")
    temp.write_text(json.dumps(clean(data), indent=2), encoding="utf-8")
    temp.replace(CONFIG)


def engine():
    roots = [
        Path(os.environ["APPDATA"]) / "open-whispr" / "bin",
        Path(os.environ["LOCALAPPDATA"]) / "Programs" / "OpenWhispr" / "resources" / "bin",
    ] if USE_OPENWHISPR else []
    found = [p for root in roots for p in root.rglob("whisper-server*.exe")]
    # Graphics card builds first.
    found.sort(key=lambda p: 0 if "cuda" in p.name else 1 if "vulkan" in p.name else 2)
    own = OWN / "engine" / "whisper-server.exe"
    return found[0] if found else own if own.is_file() else None


def speech_models():
    """Every speech model on this PC, best first within each place."""
    folders = [HOME / ".cache" / "openwhispr" / "whisper-models"] if USE_OPENWHISPR else []
    found = []
    for folder in folders + [OWN / "models"]:
        found += sorted(folder.glob("ggml-*.bin"),
                        key=lambda p: ("turbo" in p.name, p.stat().st_size), reverse=True)
    return found


def model(cfg):
    if cfg["model"] and Path(cfg["model"]).is_file():
        return Path(cfg["model"])
    return next(iter(speech_models()), None)
