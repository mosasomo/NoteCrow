# Say Note

Hands-free voice notes for Windows. Say **note**, talk for as long as you like, then say **end note**.
Notes are added to `Notes.md`, with a blank line between them (or one file each, if you prefer). Nothing takes focus from what you are doing.

It runs on your PC, using the speech engine and model [OpenWhispr](https://openwhispr.com) already downloaded.

## Install
1. Install OpenWhispr and download a local Whisper model in it.
2. Download this project (**Code → Download ZIP**) and unzip it.
3. Double-click `install.bat`.

Python is installed for you if it is missing. Open **Say Note** from the Start menu to change settings.

## Settings
Start word, end phrase, language, notes folder (an Obsidian vault works), one file or many, popups, beeps,
microphone sensitivity, start with Windows, and on/off. Changes apply at once.
The file is `%APPDATA%\SayNote\config.json`.

## Privacy
The microphone is open while listening is on. Audio is processed on your PC and never written to disk.
Words outside a note are discarded. An unfinished note is kept in the notes folder so a crash does not lose it.

## Limits
- The start word also triggers in normal talk. Pick a rarer word if that bothers you.
- A forgotten note saves itself after 10 minutes of silence.

## Uninstall
Double-click `uninstall.bat`. Notes and settings are kept.
