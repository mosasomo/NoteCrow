"""NoteCrow: whatever is said between the start word and the end phrase becomes a note.

Speech is transcribed on this PC with OpenWhispr's engine and model. Audio is never
written to disk, and words outside a note are thrown away.
"""
import collections, contextlib, io, json, os, queue, re, socket, sqlite3, subprocess, threading, time
import urllib.request, uuid, wave, winsound
from pathlib import Path

import numpy as np

import aicheck
import download
import learn
import settings
import tidy

cfg = settings.load()  # refreshed whenever the settings file changes
RATE, BLOCK = 16000, 480  # 30 ms blocks
HOME = Path.home()
OPENWHISPR_PORT, OWN_PORT = 8178, 8190
# What Whisper tends to invent from noise.
NOISE = {"", "you", "thank you", "thanks for watching", "bye", "blank audio"}

server = None
server_model = None
mic_open = False
taking = False  # a note is open


def draft():
    return Path(cfg["folder"]) / "Unfinished note.md"


def phrase(words):
    """A pattern for a spoken phrase, forgiving punctuation and plurals."""
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", words)  # "NoteCrow" is heard as "note crow"
    parts = [re.escape(w) for w in re.findall(r"[\w']+", spaced)]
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
    global server, server_model
    engine, model = settings.engine(), settings.model(cfg)
    if server and server_model != model:  # another model was picked
        server.terminate()
        server.wait(10)
        server = None
    # OpenWhispr's running engine has its own model, so only share it when the choice is automatic.
    for port in ((OPENWHISPR_PORT, OWN_PORT) if model == next(iter(settings.speech_models()), None) else (OWN_PORT,)):
        if listening(port):
            return port
    if not engine or not model:
        raise RuntimeError("The speech engine or model is missing")
    server = subprocess.Popen(
        [str(engine), "--model", str(model), "--host", "127.0.0.1", "--port", str(OWN_PORT)],
        cwd=engine.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    server_model = model
    for _ in range(120):
        if server.poll() is not None:
            break
        if listening(OWN_PORT):
            return OWN_PORT
        time.sleep(0.5)
    raise RuntimeError("The speech engine did not start")


def known_words():
    """Names and words OpenWhispr has been taught or has learned, if it is installed."""
    path = Path(os.environ["APPDATA"]) / "open-whispr" / "transcriptions.db"
    if not settings.USE_OPENWHISPR or not path.is_file():
        return []
    try:
        with contextlib.closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=1)) as db:
            rows = db.execute("select word from custom_dictionary where deleted_at is null "
                              "order by id desc limit 50").fetchall()
        return [word for (word,) in rows]
    except sqlite3.Error:
        return []


def transcribe(samples, whole=False):
    """whole: a finished note in one go, without the example sentence steering the words."""
    start, end, words = cfg["start_word"], cfg["end_phrase"], known_words()
    if whole:
        hint = ", ".join([start, end] + words) + "."
    else:
        hint = (", ".join(words) + ". " if words else "") + f"{start}, buy milk. {end}."
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    mark = uuid.uuid4().hex
    body = b""
    for name, value in (("response_format", "json"), ("language", cfg["language"]),
                        ("prompt", hint)):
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


def log(line):
    """Timings only, never words, for finding out why something is slow."""
    path = settings.CONFIG.parent / "timing.log"
    try:
        old = path.read_text().splitlines()[-200:] if path.exists() else []
        path.write_text("\n".join(old + [f"{time.strftime('%H:%M:%S')} {line}"]) + "\n")
    except OSError:
        pass


def recognise(samples, waiting):
    start = time.monotonic()
    text = transcribe(samples)
    log(f"speech {len(samples) / RATE:.1f}s, recognised in {time.monotonic() - start:.2f}s, {waiting} waiting")
    return text


def beep(*tones, on="beeps", volume=None):
    """on names the setting that switches this sound off."""
    if not cfg[on]:
        return
    loudness = min(max(cfg["beep_volume"] if volume is None else volume, 0), 100) / 100
    rate = 44100
    # A short silence first: some speakers swallow the start of a sound while waking up.
    parts = [np.zeros(int(rate * 0.12))]
    for tone in tones:
        t = np.arange(int(rate * 0.22)) / rate
        fade = np.minimum(1, np.minimum(t, t[::-1]) / 0.01)
        parts.append(loudness * fade * np.sin(2 * np.pi * tone * t))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.concatenate(parts) * 32767).astype(np.int16).tobytes())
    winsound.PlaySound(buf.getvalue(), winsound.SND_MEMORY)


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
        return True
    text = text[0].upper() + text[1:]
    """Write the note. Returns False if the AI check set it aside instead."""
    keep = not cfg["ai_check"] or aicheck.is_note(text, cfg["ai_model"]) is not False  # no AI: keep
    if keep and cfg["tidy"]:
        text = tidy.tidy(text, cfg["tidy_model"])
    folder = Path(cfg["folder"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("Notes.md" if keep else "Rejected.md")
    gap = "\n" if path.exists() and path.stat().st_size else ""
    with path.open("a", encoding="utf-8") as f:
        f.write(f"{gap}{text}\n")
    if keep:
        learn.added(path, f"{gap}{text}\n")
    return keep


def learn_fixes():
    words = learn.check(Path(cfg["folder"]) / "Notes.md", known_words())
    if words:
        log(f"learned {len(words)} word(s) from a fix")  # never the words themselves
        popup("Learned: " + ", ".join(words))


class Notes:
    def __init__(self):
        self.text = None  # None while not taking a note
        self.heard = 0.0
        self.announced = False
        self.reminded = 0.0
        self.audio = None  # the note's speech, held in memory only; None if not usable

    def keep_audio(self, samples):
        if self.audio is None or samples is None:
            return
        self.audio.append(samples)
        if sum(map(len, self.audio)) > 600 * RATE:  # too long to do again in one go
            self.audio = None

    def whole(self, pieced, ended):
        """Transcribe the finished note in one go: more context, better words.
        Falls back to the pieces if the result does not line up with them."""
        if not self.audio:
            return pieced
        try:
            start = time.monotonic()
            full = transcribe(np.concatenate(self.audio), whole=True)
            log(f"whole note again in {time.monotonic() - start:.2f}s")
        except Exception as error:
            print("Transcription:", error)
            return pieced
        masked = re.sub(end_pattern(), lambda m: " " * len(m[0]), full, flags=re.I)
        said = re.search(phrase(cfg["start_word"]), masked, re.I)
        if not said:
            return pieced
        body = full[said.end():].lstrip(" ,.:;!?-")
        end = re.search(end_pattern(), body, re.I)
        if end:
            body = body[: end.start()]
        elif ended:
            return pieced
        return body if 0.7 * len(pieced) <= len(body) <= 1.5 * len(pieced) + 20 else pieced

    def remind(self, said):
        """The start word during a note: a short beep says one is already open."""
        if re.search(phrase(cfg["start_word"]), said, re.I) and time.monotonic() - self.reminded > 6:
            self.reminded = time.monotonic()
            beep(900)

    def announce(self):
        global taking
        taking = True
        if not self.announced:
            self.announced = True
            self.reminded = time.monotonic()  # the same word is still in the next look
            log("start word heard, beeping")
            beep(900)
            popup(f"Taking a note. Say {cfg['end_phrase']} to save.")

    def peek(self, said):
        """Words heard so far in speech that is still going on: beep early."""
        if self.text is None:
            masked = re.sub(end_pattern(), " ", said, flags=re.I)
            if re.search(phrase(cfg["start_word"]), masked, re.I):
                self.announce()
        else:
            self.remind(said)

    def hear(self, said, samples=None):
        global taking
        self.heard = time.monotonic()
        if self.text is not None and not re.search(end_pattern(), said, re.I):
            self.remind(said)
        if not said and self.text is not None:
            self.keep_audio(samples)
        first = True  # a second note in the same stretch of speech cannot reuse its audio
        while said:
            if self.text is None:
                # Blank out end phrases, so the start word inside one does not count.
                masked = re.sub(end_pattern(), lambda m: " " * len(m[0]), said, flags=re.I)
                start = re.search(phrase(cfg["start_word"]), masked, re.I)
                if not start:
                    taking = False  # an early look was wrong
                    self.announced = False
                    return
                self.text, said = "", said[start.end():].lstrip(" ,.:;!?-")
                self.audio = [] if first else None
                self.announce()
                self.announced = False
            if first:
                self.keep_audio(samples)
                first = False
            joined = f"{self.text} {said}".strip()
            end = re.search(end_pattern(), joined, re.I)
            if not end:
                self.text = joined
                taking = True
                draft().parent.mkdir(parents=True, exist_ok=True)
                draft().write_text(joined + "\n", encoding="utf-8")  # survives a crash
                return
            self.finish(joined[: end.start()])
            said = joined[end.end():].strip()

    def finish(self, text=None):
        global taking
        taking = False
        kept = save(self.whole(self.text if text is None else text, ended=text is not None))
        self.text = self.audio = None
        draft().unlink(missing_ok=True)
        if kept:
            beep(700, 1100, on="end_beep")
            popup("Note saved")
        else:
            beep(400, 300, on="end_beep")
            popup("Looked like a mistake. Put in Rejected.md")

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
        if len(speech) % 33 == 0 and voiced >= 7:  # every second, look at the last few
            yield "so far", np.concatenate(speech[-134:])
        if quiet * BLOCK >= cfg["pause_seconds"] * RATE or len(speech) * BLOCK >= 20 * RATE:
            if voiced >= 7:  # ignore clicks
                yield np.concatenate(speech)
            speech = []
            before.clear()


def microphones():
    """Input devices as (number, name). WASAPI gives each one once, with its full name."""
    import sounddevice as sd
    apis = sd.query_hostapis()
    wanted = next((i for i, a in enumerate(apis) if "WASAPI" in a["name"]), sd.default.hostapi)
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
            if d["hostapi"] == wanted and d["max_input_channels"] > 0]


def microphone():
    global mic_open
    import sounddevice as sd
    audio = queue.Queue()  # recording carries on while earlier speech is transcribed
    device = next((i for i, name in microphones() if name == cfg["mic"]), None)  # None: the default
    extra = None if device is None else sd.WasapiSettings(auto_convert=True)
    with sd.InputStream(samplerate=RATE, channels=1, blocksize=BLOCK, dtype="float32",
                        device=device, extra_settings=extra,
                        callback=lambda data, *_: audio.put(data[:, 0].copy())) as stream:
        mic_open = True
        while stream.active:
            try:
                yield audio.get(timeout=2)
            except queue.Empty:
                raise RuntimeError("Microphone stopped")


def run():
    """Listen until the program ends."""
    global cfg
    notes = Notes()
    if draft().exists():  # left over from last time
        notes.text = draft().read_text(encoding="utf-8")
        notes.finish()
    sound = queue.Queue()

    def record():
        while True:
            if not cfg["listening"] or download.status["active"] or download.missing(cfg):
                time.sleep(0.5)
                continue
            try:
                chosen = cfg["mic"]
                stream = microphone()
                for chunk in chunks(stream):
                    if not cfg["listening"] or cfg["mic"] != chosen:
                        stream.close()  # lets go of the microphone
                        break
                    if chunk is not None:
                        sound.put(chunk)
            except Exception as error:  # unplugged or changed microphone
                global mic_open
                mic_open = False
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
            try:
                learn_fixes()
            except Exception as error:  # must not stop the settings being watched
                print("Learning:", error)

    threading.Thread(target=watch_settings, daemon=True).start()
    threading.Thread(target=download.ensure, args=(lambda: cfg,), daemon=True).start()
    threading.Thread(target=record, daemon=True).start()
    beep(600, 900)
    while True:
        try:
            chunk = sound.get(timeout=5)
            if isinstance(chunk, tuple):  # an early look, skipped if we are behind
                if sound.empty():
                    notes.peek(recognise(chunk[1], sound.qsize()))
            else:
                notes.hear(recognise(chunk, sound.qsize()), chunk)
        except queue.Empty:
            notes.check_forgotten()
        except Exception as error:
            print("Transcription:", error)
