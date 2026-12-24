"""The settings window: a tiny local web page shown in a browser app window."""
import ctypes, io, json, os, secrets, subprocess, sys, tempfile, threading, time, webbrowser, winreg
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import download
import icon
import listener
import models
import settings

APP = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(24)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def command(*args):
    """How to start this program again, packaged or from source."""
    own = [sys.executable] if getattr(sys, "frozen", False) else \
        [str(Path(sys.executable).with_name("pythonw.exe")), str(APP / "app.py")]
    return own + list(args)


def autostart():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, "NoteCrow")[0])
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, "NoteCrow", 0, winreg.REG_SZ, subprocess.list2cmdline(command()))
        else:
            try:
                winreg.DeleteValue(key, "NoteCrow")
            except OSError:
                pass


def pick_folder(current):
    with tempfile.TemporaryDirectory() as temp:
        result = Path(temp) / "folder.txt"
        subprocess.run(command("--pick", current, str(result)),
                       env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        chosen = result.read_text(encoding="utf-8") if result.exists() else ""
    return str(Path(chosen)) if chosen else current


def app_browser():
    """A Chromium browser, which can show a page as its own window. Your default one first."""
    found = []
    try:
        choice = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, choice) as key:
            prog = winreg.QueryValueEx(key, "ProgId")[0]
        command = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, prog + r"\shell\open\command")
        if not prog.lower().startswith("firefox"):
            found.append(command.split('"')[1])
    except (OSError, IndexError):
        pass
    for root in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe",
                     "BraveSoftware/Brave-Browser/Application/brave.exe"):
            found.append(str(Path(os.environ.get(root, "")) / tail))
    return next((path for path in found if Path(path).is_file()), None)


def state():
    cfg = settings.load()
    try:
        mics = [name for _, name in listener.microphones()]
    except Exception:  # the audio system is restarting
        mics = []
    return {**cfg, "mics": mics, "models": models.lists(), "times": models.estimates(cfg), "autostart": autostart(), "running": listener.mic_open, "taking": listener.taking,
            "ready": not download.missing(cfg), "download": download.status}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, kind="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", kind if kind.startswith("image") else kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/icon.png":
            buf = io.BytesIO()
            icon.image().save(buf, "PNG")
            return self.reply(200, buf.getvalue(), "image/png")
        if self.path == f"/?t={TOKEN}":
            return self.reply(200, (APP / "ui.html").read_text(encoding="utf-8"), "text/html")
        if self.path == "/state" and self.headers.get("X-Token") == TOKEN:
            return self.reply(200, json.dumps(state()))
        self.reply(404, "{}")

    def do_POST(self):
        # Only our own page knows the token, so other websites cannot change settings.
        if self.headers.get("X-Token") != TOKEN:
            return self.reply(403, "{}")
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        cfg = settings.load()
        if self.path == "/folder":
            cfg["folder"] = pick_folder(cfg["folder"])
        elif self.path == "/open":
            Path(cfg["folder"]).mkdir(parents=True, exist_ok=True)
            os.startfile(cfg["folder"])
        elif self.path == "/measure":
            models.estimates(cfg, again=data.get("job", ""))
        elif self.path == "/save":
            if "beep_volume" in data:  # let the new loudness be heard
                threading.Thread(target=listener.beep, args=(900,), kwargs={"volume": data["beep_volume"]}, daemon=True).start()
            if "autostart" in data:
                set_autostart(bool(data.pop("autostart")))
            cfg.update(data)
        settings.save(cfg)
        self.reply(200, json.dumps(state()))


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/?t={TOKEN}"


def settings_window():
    """The handle of an open settings window, if there is one."""
    user = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(handle, _):
        title, kind = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user.GetWindowTextW(handle, title, 64)
        user.GetClassNameW(handle, kind, 64)
        if title.value == "NoteCrow" and kind.value.startswith("Chrome_WidgetWin") and user.IsWindowVisible(handle):
            found.append(handle)
        return True

    user.EnumWindows(look, 0)
    return found[0] if found else None


opening = threading.Lock()
opened = 0.0


def open_window(url):
    """Show the settings. Only ever one window of them."""
    global opened
    with opening:
        handle = settings_window()
        if handle:
            user = ctypes.windll.user32
            if user.IsIconic(handle):
                user.ShowWindow(handle, 9)  # restore
            user.SetForegroundWindow(handle)
            return
        if time.monotonic() - opened < 5:  # one is still on its way
            return
        opened = time.monotonic()
        browser = app_browser()
        if browser:
            subprocess.Popen([browser, f"--app={url}", "--window-size=420,940"])
        else:
            webbrowser.open(url)
