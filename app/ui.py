"""The settings window: a tiny local web page shown in an Edge app window."""
import json, os, secrets, socket, subprocess, sys, threading, time, webbrowser, winreg
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import settings

APP = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(24)
STARTUP = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/Say Note.lnk"
pythonw = Path(sys.executable).with_name("pythonw.exe")
last_seen = time.monotonic()


def running():
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", settings.LISTENER_PORT)) == 0


def start_listener():
    if not running():
        subprocess.Popen([str(pythonw), str(APP / "saynote.py")], cwd=APP,
                         creationflags=subprocess.DETACHED_PROCESS)


def set_autostart(on):
    if not on:
        STARTUP.unlink(missing_ok=True)
        return
    q = lambda p: str(p).replace("'", "''")
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(STARTUP)}');"
              f"$s.TargetPath='{q(pythonw)}';$s.Arguments='\"{q(APP / 'saynote.py')}\"';"
              f"$s.WorkingDirectory='{q(APP)}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script],
                   creationflags=subprocess.CREATE_NO_WINDOW)


def pick_folder(current):
    code = ("import sys,tkinter as t,tkinter.filedialog as f;r=t.Tk();r.withdraw();"
            "r.attributes('-topmost',1);"
            "sys.stdout.buffer.write(f.askdirectory(initialdir=sys.argv[1]).encode())")
    out = subprocess.run([str(pythonw), "-c", code, current], capture_output=True).stdout.decode()
    return str(Path(out)) if out else current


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
    return {**cfg, "autostart": STARTUP.exists(), "running": running(),
            "ready": bool(settings.engine() and settings.model(cfg))}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, kind="application/json"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global last_seen
        if self.path == f"/?t={TOKEN}":
            return self.reply(200, (APP / "ui.html").read_text(encoding="utf-8"), "text/html")
        if self.path == "/state" and self.headers.get("X-Token") == TOKEN:
            last_seen = time.monotonic()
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
        elif self.path == "/save":
            if "autostart" in data:
                set_autostart(bool(data.pop("autostart")))
            cfg.update(data)
            if data.get("listening"):
                start_listener()
        settings.save(cfg)
        self.reply(200, json.dumps(state()))


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if settings.load()["listening"]:
        start_listener()
    url = f"http://127.0.0.1:{server.server_port}/?t={TOKEN}"
    browser = app_browser()
    if browser:
        subprocess.Popen([browser, f"--app={url}", "--window-size=380,660"])
    else:
        webbrowser.open(url)
    # Quit once the window has been closed (a minimised window still checks in once a minute).
    while time.monotonic() - last_seen < 90:
        time.sleep(5)


if __name__ == "__main__":
    main()
