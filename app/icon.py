"""The tray icon, drawn in code: a white microphone on red, dark when off."""
from PIL import Image, ImageDraw


def image(on=True):
    img = Image.new("RGBA", (256, 256))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, 247, 247), 56, fill="#c9222f" if on else "#2a1a1c")
    ink = "#ffffff" if on else "#7a6668"
    d.rounded_rectangle((98, 46, 158, 150), 30, fill=ink)
    d.arc((68, 66, 188, 182), 0, 180, fill=ink, width=16)
    d.line((128, 182, 128, 216), fill=ink, width=16)
    return img


if __name__ == "__main__":
    import sys
    image().save(sys.argv[1])
