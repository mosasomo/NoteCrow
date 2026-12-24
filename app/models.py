"""The models you can pick from, and how long tidying and checking take with them."""
import json
import threading
import time

import aicheck
import settings
import tidy

TIMES = settings.CONFIG.parent / "timings.json"
SAMPLE = ("um so remind me to uh call the the dentist on on friday no wait saturday, and also "
          "pick up the parcel before the shop closes")
measuring = set()
ollama_cache = [0.0, []]
started = False


def ollama_models():
    global started
    if time.monotonic() - ollama_cache[0] > 10:
        try:
            tags = aicheck.request("/api/tags", timeout=2)["models"]
            ollama_cache[1] = [m["name"] for m in tags if "embed" not in m["name"]]
        except (OSError, ValueError, KeyError):
            if not started:  # try starting Ollama once, without holding up the window
                started = True
                threading.Thread(target=lambda: safely(aicheck.installed), daemon=True).start()
        ollama_cache[0] = time.monotonic()
    return ollama_cache[1]


def safely(work):
    try:
        return work()
    except (OSError, ValueError, KeyError):
        return None


def lists():
    """What each drop-down offers, as [value, label] pairs. An empty value means automatic."""
    speech = [[str(p), p.stem.removeprefix("ggml-")] for p in settings.speech_models()]
    ollama = ollama_models()
    writers = [["file:" + str(p), p.stem] for p in tidy.model_files()] if tidy.engine() else []
    return {"speech": speech, "tidy": writers + [["ollama:" + n, n] for n in ollama],
            "check": [[n, n] for n in ollama]}


def key(job, cfg):
    """Names the job and the model that would really be used, or None if there is none."""
    ollama = ollama_models()
    if job == "check":
        name = cfg["ai_model"] or (aicheck.pick([{"name": n} for n in ollama]) if ollama else "")
    else:
        files = tidy.model_files() if tidy.engine() else []
        name = cfg["tidy_model"] or ("file:" + str(files[0]) if files else
                                     "ollama:" + aicheck.pick([{"name": n} for n in ollama]) if ollama else "")
    return f"{job}:{name}" if name else None


def times():
    try:
        return json.loads(TIMES.read_text())
    except (OSError, ValueError):
        return {}


def timed(work):
    start = time.monotonic()
    return round(time.monotonic() - start, 1) if work() else None


def measure(job, name):
    """Time the job from a cold start, as after a quiet spell, and again straight after."""
    kind, _, model = name.partition(":") if job == "tidy" else ("ollama", "", name)
    if kind == "ollama":
        safely(lambda: aicheck.request("/api/generate", {"model": model, "keep_alive": 0}, timeout=60))
        time.sleep(1)

    def work():
        if job == "check":
            return aicheck.is_note(SAMPLE, model) is not None
        return tidy.tidy(SAMPLE, name) != SAMPLE

    cold = timed(work)
    return {"cold": cold, "warm": timed(work) if cold is not None else None}


def run(wanted):
    for job, label in wanted:
        result = measure(job, label.partition(":")[2])
        saved = times()
        saved[label] = result
        TIMES.write_text(json.dumps(saved))
        measuring.discard(label)


def estimates(cfg, again=""):
    """For each job: seconds, or that it is being measured. Unknown ones are measured once."""
    saved, shown, wanted = times(), {}, []
    for job in ("tidy", "check"):
        label = key(job, cfg)
        if label and label not in measuring and (label not in saved or again == job):
            measuring.add(label)
            wanted.append((job, label))
        shown[job] = None if not label else {"busy": True} if label in measuring else saved[label]
    if wanted:
        threading.Thread(target=run, args=(wanted,), daemon=True).start()
    return shown
