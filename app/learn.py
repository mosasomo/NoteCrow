"""Learn from fixes made to the notes file: a corrected word goes into OpenWhispr's
dictionary through its local bridge, so both apps know it from then on."""
import difflib, json, re, threading, time
import urllib.request
from pathlib import Path

import settings

BRIDGE = Path.home() / ".openwhispr" / "cli-bridge.json"
SETTLE = 60  # seconds without a change, so a half-typed word is not learned
MOST = 5  # more changed words than this at once is a rewrite, not a fix
lock = threading.Lock()


def seen_file():
    return settings.CONFIG.parent / "seen notes.json"


def remember(path, text):
    seen_file().parent.mkdir(parents=True, exist_ok=True)
    seen_file().write_text(json.dumps({"path": str(path), "text": text}), encoding="utf-8")


def seen(path):
    """The notes file as NoteCrow last saw it, or None."""
    try:
        data = json.loads(seen_file().read_text(encoding="utf-8"))
        return data["text"] if data["path"] == str(path) else None
    except (OSError, ValueError, KeyError):
        return None


def added(path, text):
    """NoteCrow wrote this itself. Kept apart from the person's own unchecked edits."""
    with lock:
        before = seen(path)
        remember(path, path.read_text(encoding="utf-8") if before is None else before + text)


def fixes(old, new):
    """The words that were corrected between two versions of the notes."""
    strip = lambda words: [w for w in (w.strip(".,;:!?\"'()[]{}*_#<>-") for w in words) if w]
    a, b = strip(old.split()), strip(new.split())
    found = []
    inner = lambda word: re.search(r"(?<=\w)[A-Z]", word)  # a name such as OpenWhispr
    lower = lambda words: [w.lower() for w in words]  # so capitals do not merge separate fixes
    for tag, i, j, k, m in difflib.SequenceMatcher(None, lower(a), lower(b), autojunk=False).get_opcodes():
        if tag == "equal":
            found += [now for was, now in zip(a[i:j], b[k:m]) if was != now and inner(now)]
            continue
        if tag != "replace" or j - i > 3 or m - k > 2:
            continue
        was, now = " ".join(a[i:j]), " ".join(b[k:m])
        if len(now) < 3 or not re.search(r"[^\W\d]", now):
            continue
        if difflib.SequenceMatcher(None, was.lower(), now.lower()).ratio() >= 0.4:  # sounds alike
            found.append(now)
    return found if len(found) <= MOST else []


def teach(words):
    bridge = json.loads(BRIDGE.read_text())
    request = urllib.request.Request(
        f"http://127.0.0.1:{int(bridge['port'])}/v1/dictionary/update",
        json.dumps({"add": words}).encode(),
        {"Authorization": f"Bearer {bridge['token']}", "Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=5).close()


def check(path, known):
    """Look for fixes once the file has been left alone. True words are returned."""
    if not settings.USE_OPENWHISPR or not BRIDGE.is_file():
        return []
    with lock:
        try:
            if time.time() - path.stat().st_mtime < SETTLE:
                return []
            new = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return []
        old = seen(path)
        if old == new:
            return []
        known = {word.lower() for word in known}
        words = [] if old is None else [w for w in dict.fromkeys(fixes(old, new)) if w.lower() not in known]
        if words:
            try:
                teach(words)
            except (OSError, ValueError, KeyError):
                return []  # OpenWhispr is closed: try again later
        remember(path, new)
        return words
