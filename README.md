# NoteCrow

Hands-free voice notes for Windows. Say **NoteCrow**, talk for as long as you like, then say **end note**.
Notes are added to `Notes.md`, with a blank line between them. Nothing takes focus from what you are doing.

Speech is transcribed on your PC. If [OpenWhispr](https://openwhispr.com) is installed, NoteCrow uses its engine and model.
Otherwise it downloads its own on first run, from [whisper.cpp](https://github.com/ggml-org/whisper.cpp), and checks them.

| Your PC | One-time download |
|---|---|
| NVIDIA graphics card | about 1.3 GB |
| Anything else | about 200 MB (smaller model, more mistakes) |

<p align="center"><img src="docs/settings.png" width="380" alt="NoteCrow settings window"></p>

## Install
Download `NoteCrow.exe`, put it where you want to keep it, and run it.

It sits in the tray by the clock and starts with Windows. Right-click the icon for **Settings** or **Exit**.
Windows may warn about an unknown publisher: choose **More info, Run anyway**.

## Settings
Start word, end phrase, language, notes folder (an Obsidian vault works), auto-save time, popups, beeps,
microphone sensitivity, start with Windows, and on/off. Changes apply at once.
The file is `%APPDATA%\NoteCrow\config.json`.

## Tidy up
Removes "um", repeats and self-corrections before saving, using OpenWhispr's cleanup model, or Ollama without it.
With neither, notes are saved as heard.

## AI check (optional)
Turn on **AI check** to have a local model judge each note before it is saved. It needs [Ollama](https://ollama.com)
and a model, for example `ollama pull gemma4:e2b`. Notes it rejects go to `Rejected.md`, so nothing is lost.
If the AI cannot be reached, the note is saved as usual.

## Privacy
The microphone is open while listening is on. Audio is processed on your PC and never written to disk.
Words outside a note are discarded. An unfinished note is kept in the notes folder so a crash does not lose it.

## Limits
- If you change the start word to a common one, it will also trigger in normal talk.
- A forgotten note saves itself after 10 minutes of silence (adjustable).

## Uninstall
Turn off **Start with Windows** in Settings, choose **Exit**, and delete the exe and `%LOCALAPPDATA%\NoteCrow`. Notes are kept.

## Build
With Python 3.10 or newer: `powershell -ExecutionPolicy Bypass -File build.ps1`
