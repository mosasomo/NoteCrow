"""A glowing red dot in the top right corner while a note is being taken.

A click-through window that never takes focus. Exclusive-fullscreen games draw over it.
"""
import ctypes
import math
import time
from ctypes import wintypes

from PIL import Image

SIZE = 48  # pixels at 100% display scale


class BLEND(ctypes.Structure):
    _fields_ = [("op", ctypes.c_byte), ("flags", ctypes.c_byte), ("alpha", ctypes.c_ubyte), ("format", ctypes.c_byte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
                ("image", wintypes.DWORD), ("xppm", wintypes.LONG), ("yppm", wintypes.LONG),
                ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


def dot(size):
    """A solid dot with a soft halo, as premultiplied BGRA bytes."""
    pixels = bytearray()
    middle, core = (size - 1) / 2, size * 0.17
    for y in range(size):
        for x in range(size):
            far = math.hypot(x - middle, y - middle)
            edge = min(max(core + 0.5 - far, 0), 1)  # smooth rim of the dot
            halo = 0.75 * max(1 - (far - core) / (middle - core), 0) ** 2
            alpha = max(edge, halo if far > core else 0.75)
            r, g, b = 255, 45 + 50 * edge, 45 + 50 * edge
            pixels += bytes((round(b * alpha), round(g * alpha), round(r * alpha), round(255 * alpha)))
    return bytes(pixels)


def run(visible):
    """Show the dot whenever visible() is true. Runs for good, on its own thread."""
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    H = wintypes.HANDLE

    def declare(function, result, *args):
        function.restype, function.argtypes = result, list(args)

    declare(user.CreateWindowExW, H, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, H, H, H, ctypes.c_void_p)
    declare(user.GetDC, H, H)
    declare(user.SetWindowPos, wintypes.BOOL, H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
    declare(user.ShowWindow, wintypes.BOOL, H, ctypes.c_int)
    declare(user.UpdateLayeredWindow, wintypes.BOOL, H, H, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
            H, ctypes.POINTER(wintypes.POINT), wintypes.DWORD, ctypes.POINTER(BLEND), wintypes.DWORD)
    declare(user.PeekMessageW, wintypes.BOOL, ctypes.POINTER(wintypes.MSG), H, wintypes.UINT, wintypes.UINT, wintypes.UINT)
    declare(user.DispatchMessageW, ctypes.c_ssize_t, ctypes.POINTER(wintypes.MSG))
    declare(gdi.CreateCompatibleDC, H, H)
    declare(gdi.CreateDIBSection, H, H, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), H, wintypes.DWORD)
    declare(gdi.SelectObject, H, H, H)

    try:  # real pixels, so the dot is sharp and in the corner on scaled displays
        user.SetThreadDpiAwarenessContext.argtypes = [H]
        user.SetThreadDpiAwarenessContext(H(-4))
        size = SIZE * user.GetDpiForSystem() // 96
    except AttributeError:
        size = SIZE

    # layered, click-through, topmost, no taskbar button, never activated
    style = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000
    window = user.CreateWindowExW(style, "Static", "NoteCrow dot", 0x80000000, 0, 0, size, size, None, None, None, None)
    screen = user.GetDC(None)
    memory = gdi.CreateCompatibleDC(screen)
    header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), size, -size, 1, 32)
    bits = ctypes.c_void_p()
    bitmap = gdi.CreateDIBSection(memory, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
    data = dot(size)
    ctypes.memmove(bits, data, len(data))
    gdi.SelectObject(memory, bitmap)

    shown, message = False, wintypes.MSG()
    while True:
        while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            user.DispatchMessageW(ctypes.byref(message))
        if visible():
            margin = size // 8
            place = wintypes.POINT(user.GetSystemMetrics(0) - size - margin, margin)
            pulse = 215 + int(40 * math.sin(time.monotonic() * 3))  # a slow breathing glow
            user.UpdateLayeredWindow(window, screen, ctypes.byref(place), ctypes.byref(wintypes.SIZE(size, size)),
                                     memory, ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(BLEND(0, 0, pulse, 1)), 2)
            user.ShowWindow(window, 8)  # show without activating
            user.SetWindowPos(window, H(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # stay above other topmost windows
            shown = True
        elif shown:
            user.ShowWindow(window, 0)
            shown = False
        time.sleep(0.05 if shown else 0.15)
