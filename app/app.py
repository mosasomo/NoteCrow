"""NoteCrow: a tray app that listens for spoken notes."""
import ctypes
import os
import sys
import threading
import webbrowser

import settings


def pick_folder(current, result_file):
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    chosen = filedialog.askdirectory(initialdir=current)
    with open(result_file, "w", encoding="utf-8") as f:
        f.write(chosen)


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--pick":
        return pick_folder(*sys.argv[2:])

    # A packaged exe adds its own folder to the DLL search path; the speech engine must not inherit it.
    ctypes.windll.kernel32.SetDllDirectoryW(None)

    import socket
    lock = socket.socket()
    address_file = settings.CONFIG.parent / "window.txt"
    try:
        lock.bind(("127.0.0.1", settings.LISTENER_PORT))
    except OSError:  # already running: just show its settings
        import ui
        if address_file.exists():
            ui.open_window(address_file.read_text())
        return

    import pystray
    import download
    import icon
    import listener
    import overlay
    import ui

    first_run = not settings.CONFIG.exists()
    if first_run:
        settings.save(settings.DEFAULTS)
        ui.set_autostart(True)
    elif ui.autostart():
        ui.set_autostart(True)  # keeps the path right if the exe was moved

    url = ui.serve()
    address_file.write_text(url)
    threading.Thread(target=listener.run, daemon=True).start()
    threading.Thread(target=overlay.run, args=(lambda: listener.taking and listener.cfg["overlay"],), daemon=True).start()

    def quit_app(tray):
        tray.stop()

    tray = pystray.Icon("NoteCrow", icon.image(), "NoteCrow", pystray.Menu(
        pystray.MenuItem("Settings", lambda: ui.open_window(url), default=True),
        pystray.MenuItem("Exit", quit_app),
    ))

    def ready(tray):
        tray.visible = True
        if first_run or download.missing(settings.load()):
            ui.open_window(url)  # shows the download progress
        shown = True
        import time
        while tray.visible:  # grey icon while listening is off
            on = settings.load()["listening"]
            if on != shown:
                tray.icon, shown = icon.image(on), on
            time.sleep(1)

    tray.run(setup=ready)
    address_file.unlink(missing_ok=True)
    if listener.server:
        listener.server.terminate()
    os._exit(0)


if __name__ == "__main__":
    main()
