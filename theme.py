"""Vercel-inspired design tokens, plus the hero artwork drawn with Pillow."""
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from core import resource_dir

CANVAS = "#ffffff"
SOFT = "#fafafa"
SOFT_2 = "#f5f5f5"
HAIRLINE = "#ebebeb"
INK = "#171717"
INK_HOVER = "#383838"
BODY = "#4d4d4d"
MUTE = "#888888"
LINK = "#0070f3"
ERROR = "#c50000"
RADIUS = 6        # in-app controls
CARD_RADIUS = 8   # cards

FONT_DIR = resource_dir() / "assets" / "fonts"


def mesh(width, height):
    """The multi-stop mesh gradient, fading into the page background."""
    sw, sh = 240, max(1, int(240 * height / width))
    base = Image.new("RGB", (sw, sh), SOFT)
    # develop (blue/teal), preview (violet/pink), ship (coral/amber)
    blobs = [("#007cf0", .10, .12), ("#00dfd8", .27, .02), ("#7928ca", .46, .10),
             ("#ff0080", .62, .00), ("#ff4d4d", .77, .10), ("#f9cb28", .92, .05)]
    for color, x, y in blobs:
        mask = Image.new("L", (sw, sh), 0)
        rx, ry = sw * .15, sh * .55
        ImageDraw.Draw(mask).ellipse(
            (x * sw - rx, y * sh - ry, x * sw + rx, y * sh + ry), fill=150)
        mask = mask.filter(ImageFilter.GaussianBlur(sw * .065))
        base.paste(Image.new("RGB", (sw, sh), color), (0, 0), mask)
    base = base.resize((width, height), Image.LANCZOS)
    fade = Image.linear_gradient("L").resize((width, height))
    fade = fade.point(lambda v: 0 if v < 120 else int((v - 120) * 255 / 135))
    base.paste(Image.new("RGB", (width, height), SOFT), (0, 0), fade)
    return base


def _tracked(draw, center_x, y, text, font, fill, tracking):
    """Centred text with letter-spacing (Tk cannot do this itself)."""
    widths = [draw.textlength(c, font=font) for c in text]
    x = center_x - (sum(widths) + tracking * (len(text) - 1)) / 2
    for c, w in zip(text, widths):
        draw.text((x, y), c, font=font, fill=fill)
        x += w + tracking


def hero(width, height, scale=2):
    w, h = width * scale, height * scale
    img = mesh(w, h)
    d = ImageDraw.Draw(img)
    mono = ImageFont.truetype(str(FONT_DIR / "GeistMono-Regular.ttf"), 12 * scale)
    big = ImageFont.truetype(str(FONT_DIR / "Geist-SemiBold.ttf"), 46 * scale)
    sub = ImageFont.truetype(str(FONT_DIR / "Geist-Regular.ttf"), 15 * scale)
    _tracked(d, w / 2, 26 * scale, "YOUTUBE  /  FACEBOOK  /  X  /  INSTAGRAM",
             mono, INK, 0)
    _tracked(d, w / 2, 50 * scale, "Paste. Pick. Download.", big, INK, -2.3 * scale)
    _tracked(d, w / 2, 112 * scale, "Save video as MP4, or audio as MP3 and M4A.",
             sub, BODY, 0)
    return img


def app_icon(size=256):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 256
    d.rounded_rectangle((8 * s, 8 * s, 248 * s, 248 * s), 52 * s, fill=INK)
    d.line((128 * s, 62 * s, 128 * s, 156 * s), fill="white", width=int(22 * s))
    d.line([(84 * s, 118 * s), (128 * s, 162 * s), (172 * s, 118 * s)],
           fill="white", width=int(22 * s), joint="curve")
    d.line((76 * s, 196 * s, 180 * s, 196 * s), fill="white", width=int(22 * s))
    return img
