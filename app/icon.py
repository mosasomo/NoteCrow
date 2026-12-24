"""The tray icon, drawn in code: a white microphone on dark, with a red dot."""
from PIL import Image, ImageDraw


def image(on=True):
    img = Image.new("RGBA", (256, 256))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, 247, 247), 56, fill="#202020")
    ink = "#f2f2f2" if on else "#6a6a6a"
    d.rounded_rectangle((98, 46, 158, 150), 30, fill=ink)
    d.arc((68, 66, 188, 182), 0, 180, fill=ink, width=16)
    d.line((128, 182, 128, 216), fill=ink, width=16)
    if on:
        d.ellipse((180, 34, 226, 80), fill="#e5322d")
    return img


if __name__ == "__main__":
    import sys
    image().save(sys.argv[1])
