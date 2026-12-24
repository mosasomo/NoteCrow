<p align="center">
  <img src="docs/logo.png" alt="NoteCrow logo" width="140">
</p>

<h1 align="center">NoteCrow</h1>

<p align="center">
  Hands-free voice notes for Windows. Say it, and it is written down.<br>
  No opening apps or switching tabs
</p>

<p align="center">
  <a href="../../releases/latest"><b>⬇ Download the latest release</b></a>
</p>

![How it works: say NoteCrow, talk, say end note, and the note is saved to Notes.md](docs/how-it-works.svg)

## Download

Get `NoteCrow.exe` from the **[Releases page](../../releases/latest)**. Windows 10 / 11, no installer: just run it.

The app isn't code-signed, so Windows may say *"Windows protected your PC"* the first time.
Click **More info → Run anyway**.

## Quick start

<img src="docs/settings.png" alt="NoteCrow settings window" width="380">

1. Run NoteCrow. It sits by the clock and starts with Windows.
2. Say **"NoteCrow"**, talk, then say **"end note"**.
3. Find your note in `Documents\Voice Notes\Notes.md`.

Right-click the tray icon for **Settings** or **Exit**.

On first run it downloads a speech model: about 1.3 GB with an NVIDIA card, about 200 MB without (more mistakes).
If [OpenWhispr](https://openwhispr.com) is installed, it uses that one instead.

## Features

- Works while you do something else: nothing takes focus
- Your own start word and end phrase
- Tidies up "um", repeats and self-corrections (needs OpenWhispr's cleanup model or [Ollama](https://ollama.com))
- Optional AI check that moves accidental notes to `Rejected.md` (needs Ollama)
- Saves to any folder, including an Obsidian vault

## Privacy

The microphone is open while listening is on. Speech is processed on your PC and audio is never saved.
Words outside a note are thrown away.

## Building from source

Needs [Python](https://python.org) 3.10 or newer.

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
# -> dist/NoteCrow.exe
```

## Acknowledgements

Speech recognition by [whisper.cpp](https://github.com/ggml-org/whisper.cpp). Inspired by using
[OpenWhispr](https://openwhispr.com); NoteCrow is an independent project and isn't affiliated with it.
