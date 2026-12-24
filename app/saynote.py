"""Say Note: whatever is said between the start word and the end phrase becomes a note.

Speech is transcribed on this PC with OpenWhispr's engine and model. Audio is never
written to disk, and words outside a note are thrown away.
"""
import collections, io, json, os, queue, re, socket, subprocess, sys, threading, time
import urllib.request, uuid, wave, winsound
from datetime import datetime
from pathlib import Path

import numpy as np

import settings

cfg = settings.load()  # refreshed whenever the settings file changes
RATE, BLOCK = 16000, 480  # 30 ms blocks
HOME = Path.home()
OPENWHISPR_PORT, OWN_PORT = 8178, 8190
# What Whisper tends to invent from noise.
NOISE = {"", "you", "thank you", "thanks for watching", "bye", "blank audio"}

server = None


def draft():
    return Path(cfg["folder"]) / "Unfinished note.md"


def phrase(words):
    """A pattern for a spoken phrase, forgiving punctuation and plurals."""
    parts = [re.escape(w) for w in re.findall(r"[\w']+", words)]
    return r"\b" + r"[\s,.!?-]*".join(parts) + r"s?\b"


def end_pattern():
    pattern = phrase(cfg["end_phrase"])
    words = cfg["end_phrase"].lower().split()
    if words[0] == "end" and len(words) > 1:  # often heard as "and ..."
        pattern = pattern.replace(r"\bend", r"\b(?:end|and)", 1)
        if words[1:] == ["note"]:
            pattern += r"|\b(?:end|and)[\s,-]*not\b(?=[\s.!?]*$)"
    return pattern


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def engine_port():
    """Share OpenWhispr's running engine; otherwise start a copy of our own."""
    global server
    for port in (OPENWHISPR_PORT, OWN_PORT):
        if listening(port):
            return port
    engine, model = settings.engine(), settings.model(cfg)
    if not engine or not model:
        raise RuntimeError("OpenWhispr's local speech model was not found")
    server = subprocess.Popen(
        [str(engine), "--model", str(model), "--host", "127.0.0.1", "--port", str(OWN_PORT)],
        cwd=engine.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    for _ in range(120):
        if server.poll() is not None:
            break
        if listening(OWN_PORT):
            return OWN_PORT
        time.sleep(0.5)
    raise RuntimeError("The speech engine did not start")


def transcribe(samples):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    mark = uuid.uuid4().hex
    body = b""
    for name, value in (("response_format", "json"), ("language", cfg["language"]),
                        ("prompt", f"{cfg['start_word']}, buy milk. {cfg['end_phrase']}.")):
        body += f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    body += (f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
             "Content-Type: audio/wav\r\n\r\n").encode() + buf.getvalue() + f"\r\n--{mark}--\r\n".encode()
    request = urllib.request.Request(
        f"http://127.0.0.1:{engine_port()}/inference", body,
        {"Content-Type": f"multipart/form-data; boundary={mark}"})
    with urllib.request.urlopen(request, timeout=120) as response:
        text = " ".join(json.load(response)["text"].split())
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", text).strip()
    return "" if re.sub(r"[^a-z ]", "", text.lower()).strip() in NOISE else text


def beep(*tones):
    if cfg["beeps"]:
        for tone in tones:
            winsound.Beep(tone, 110)


def popup(message):
    """A Windows notification. It does not take focus."""
    if not cfg["popups"]:
        return
    safe = message.replace("&", "and").replace("<", " ").replace(">", " ").replace("'", "''")
    script = (
        "$null=[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
        "$null=[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime];"
        "$x=New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml('<toast><visual><binding template=\"ToastText01\"><text id=\"1\">{safe}</text></binding></visual><audio silent=\"true\"/></toast>');"
        "$id='{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show("
        "[Windows.UI.Notifications.ToastNotification]::new($x))"
    )
    subprocess.Popen(["powershell", "-NoProfile", "-Command", script],
                     creationflags=subprocess.CREATE_NO_WINDOW)


def save(text):
    text = text.strip(" ,.:;-")
    if not text:
        return
    text = text[0].upper() + text[1:]
    words = " ".join(re.sub(r'[\\/:*?"<>|#^\[\]]', " ", text).split()[:6])[:60].rstrip(". ")
    folder = Path(cfg["folder"])
    folder.mkdir(parents=True, exist_ok=True)
    if cfg["one_file"]:
        path = folder / "Notes.md"
        gap = "\n" if path.exists() and path.stat().st_size else ""
        with path.open("a", encoding="utf-8") as f:
            f.write(f"{gap}{text}\n")
    else:
        path = folder / f"{datetime.now():%Y-%m-%d %H-%M-%S} {words}.md"
        path.write_text(text + "\n", encoding="utf-8")
    if not cfg["openwhispr_copy"]:
        return
    try:  # also into OpenWhispr's Notes, when it is running
        bridge = json.loads((HOME / ".openwhispr/cli-bridge.json").read_text())
        urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{bridge['port']}/v1/notes/create",
            json.dumps({"title": words or "Voice note", "content": text}).encode(),
            {"Authorization": f"Bearer {bridge['token']}", "Content-Type": "application/json"}), timeout=10)
    except (OSError, ValueError, KeyError):
        pass


class Notes:
    def __init__(self):
        self.text = None  # None while not taking a note
        self.heard = 0.0

    def hear(self, said):
        self.heard = time.monotonic()
        while said:
            if self.text is None:
                # Blank out end phrases, so the start word inside one does not count.
                masked = re.sub(end_pattern(), lambda m: " " * len(m[0]), said, flags=re.I)
                start = re.search(phrase(cfg["start_word"]), masked, re.I)
                if not start:
                    return
                self.text, said = "", said[start.end():].lstrip(" ,.:;!?-")
                beep(900)
                popup(f"Taking a note. Say {cfg['end_phrase']} to save.")
            joined = f"{self.text} {said}".strip()
            end = re.search(end_pattern(), joined, re.I)
            if not end:
                self.text = joined
                draft().parent.mkdir(parents=True, exist_ok=True)
                draft().write_text(joined + "\n", encoding="utf-8")  # survives a crash
                return
            self.finish(joined[: end.start()])
            said = joined[end.end():].strip()

    def finish(self, text=None):
        save(self.text if text is None else text)
        self.text = None
        draft().unlink(missing_ok=True)
        beep(700, 1100)
        popup("Note saved")

    def check_forgotten(self):
        if self.text is not None and time.monotonic() - self.heard > cfg["forgotten_minutes"] * 60:
            self.finish()


def chunks(blocks):
    """Cut a stream of audio blocks into stretches of speech."""
    before = collections.deque(maxlen=20)  # 0.6 s kept from before speech starts
    speech, quiet, voiced, floor = [], 0, 0, 0.003
    for block in blocks:
        yield None
        level = float(np.sqrt(np.mean(block ** 2)))
        loud = level > max(cfg["min_loudness"], floor * 3)
        if not speech:
            before.append(block)
            if loud:
                speech, quiet, voiced = list(before), 0, 1
            else:
                floor = 0.98 * floor + 0.02 * level
            continue
        speech.append(block)
        quiet = 0 if loud else quiet + 1
        voiced += loud
        if quiet * BLOCK >= cfg["pause_seconds"] * RATE or len(speech) * BLOCK >= 20 * RATE:
            if voiced >= 7:  # ignore clicks
                yield np.concatenate(speech)
            speech = []
            before.clear()


def microphone():
    import sounddevice as sd
    audio = queue.Queue()  # recording carries on while earlier speech is transcribed
    with sd.InputStream(samplerate=RATE, channels=1, blocksize=BLOCK, dtype="float32",
                        callback=lambda data, *_: audio.put(data[:, 0].copy())) as stream:
        while stream.active:
            try:
                yield audio.get(timeout=2)
            except queue.Empty:
                raise RuntimeError("Microphone stopped")


def main():
    global cfg
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", settings.LISTENER_PORT))  # one listener at a time
    except OSError:
        sys.exit("Already listening.")
    lock.listen()  # lets the settings window see that we are running
    notes = Notes()
    if draft().exists():  # left over from last time
        notes.text = draft().read_text(encoding="utf-8")
        notes.finish()
    sound = queue.Queue()

    def record():
        while True:
            if not cfg["listening"]:
                time.sleep(0.5)
                continue
            try:
                stream = microphone()
                for chunk in chunks(stream):
                    if not cfg["listening"]:
                        stream.close()  # lets go of the microphone
                        break
                    if chunk is not None:
                        sound.put(chunk)
            except Exception as error:  # unplugged or changed microphone
                print("Microphone:", error)
                time.sleep(5)
                import sounddevice as sd
                sd._terminate()
                sd._initialize()

    def watch_settings():
        global cfg
        while True:
            time.sleep(1)
            cfg = settings.load()

    threading.Thread(target=watch_settings, daemon=True).start()
    threading.Thread(target=record, daemon=True).start()
    beep(600, 900)
    try:
        while True:
            try:
                chunk = sound.get(timeout=5)
                notes.hear(transcribe(chunk))
            except queue.Empty:
                notes.check_forgotten()
            except Exception as error:
                print("Transcription:", error)
    finally:
        if server:
            server.terminate()


if __name__ == "__main__":
    main()
