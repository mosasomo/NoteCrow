"""The app icon: the crow (crow.png) on a blue tile, greyed out while not listening."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw


@lru_cache
def image(on=True):
    crow = Image.open(Path(__file__).with_name("crow.png")).convert("RGBA")
    for corner in ((0, 0), (0, crow.height - 1), (crow.width - 1, 0)):  # drop the white background
        if crow.getpixel(corner)[3]:
            ImageDraw.floodfill(crow, corner, (0, 0, 0, 0), thresh=60)
    crow = crow.resize((256, 256), Image.LANCZOS)

    top, bottom = (112, 150, 255), (38, 62, 150)
    shade = Image.new("RGBA", (1, 256))
    for y in range(256):
        shade.putpixel((0, y), tuple(round(a + (b - a) * y / 255) for a, b in zip(top, bottom)) + (255,))
    tile = shade.resize((256, 256))
    tile.alpha_composite(crow)
    if not on:
        tile = tile.convert("LA").point(lambda v: v * 2 // 3).convert("RGBA")
    mask = Image.new("L", (256, 256))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 255, 255), 56, fill=255)
    tile.putalpha(mask)
    return tile


if __name__ == "__main__":
    import sys
    image().save(sys.argv[1])
