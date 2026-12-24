"""Fetches NoteCrow's own speech engine and model, for PCs without OpenWhispr.

Official whisper.cpp files, checked against pinned SHA-256 sums.
"""
import hashlib
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

import settings

ENGINE_URL = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/"
MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/"
ENGINES = {  # kind: (file, size, sha256)
    "cuda": ("whisper-bin-win-cuda-12.4.0-x64.zip", 735571214,
             "34f872ce724ca1ff0a4afca481853e5ee74250f8cb22153e499f953562846039"),
    "cpu": ("whisper-bin-x64.zip", 9168428,
            "ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b"),
}
MODELS = {  # the large model is too slow without a graphics card
    "cuda": ("ggml-large-v3-turbo-q5_0.bin", 574041195,
             "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2"),
    "cpu": ("ggml-small-q5_1.bin", 190085487,
            "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb"),
}

status = {"active": False, "percent": 0, "error": ""}


def kind():
    """NVIDIA's driver ships nvcuda.dll."""
    return "cuda" if (settings.SYSTEM32 / "nvcuda.dll").exists() else "cpu"


def fetch(url, target, sha256, done, total):
    part = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as response, part.open("wb") as f:
        while block := response.read(1 << 20):
            f.write(block)
            digest.update(block)
            done += len(block)
            status["percent"] = min(99, done * 100 // total)
    if digest.hexdigest() != sha256:
        part.unlink()
        raise OSError("The download was damaged")
    part.replace(target)


def missing(cfg):
    return not (settings.engine() and settings.model(cfg))


def run(cfg):
    """Download whatever is missing."""
    jobs = []
    which = kind()
    if not settings.engine():
        jobs.append(("engine", ENGINE_URL, ENGINES[which]))
    if not settings.model(cfg):
        jobs.append(("model", MODEL_URL, MODELS[which]))
    total, done = sum(job[2][1] for job in jobs), 0
    settings.OWN.mkdir(parents=True, exist_ok=True)
    for what, base, (name, size, sha256) in jobs:
        if shutil.disk_usage(settings.OWN).free < size * 3:
            raise OSError("Not enough disk space")
        if what == "model":
            (settings.OWN / "models").mkdir(exist_ok=True)
            fetch(base + name, settings.OWN / "models" / name, sha256, done, total)
        else:
            archive = settings.OWN / name
            fetch(base + name, archive, sha256, done, total)
            unpacked = settings.OWN / "engine.part"
            shutil.rmtree(unpacked, ignore_errors=True)
            unpacked.mkdir()
            with zipfile.ZipFile(archive) as z:
                for entry in z.namelist():
                    leaf = Path(entry).name  # flattened, so nothing can land elsewhere
                    if leaf.endswith(".dll") or leaf == "whisper-server.exe":
                        with z.open(entry) as source, (unpacked / leaf).open("wb") as out:
                            shutil.copyfileobj(source, out)
            shutil.rmtree(settings.OWN / "engine", ignore_errors=True)
            unpacked.replace(settings.OWN / "engine")
            archive.unlink()
        done += size


def ensure(cfg_loader):
    """Keep trying until the engine and model are there."""
    while missing(cfg_loader()):
        status.update(active=True, percent=0, error="")
        try:
            run(cfg_loader())
        except (OSError, zipfile.BadZipFile) as error:
            status.update(active=False, error=str(error))
            time.sleep(60)
    status.update(active=False, percent=100, error="")
