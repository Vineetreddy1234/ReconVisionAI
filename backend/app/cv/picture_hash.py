"""A small "same picture" fingerprint that survives resizing and re-encoding (PNG <-> JPEG, other sizes).

hash = 64-bit difference hash of the greyscale picture (its structure) + its average colour, so two GitHub
default patterns with the same shape but different colours do not count as the same picture.
"""

from io import BytesIO

from PIL import Image, ImageOps, ImageStat

MAX_BIT_DIFFERENCE = 6  # of 64 structure bits
MAX_COLOUR_DIFFERENCE = 24.0  # Euclidean distance between average RGB colours (0-441)
MIN_CONTRAST = 4.0  # greyscale standard deviation below which a picture is too plain to fingerprint


def picture_hash(data: bytes) -> str | None:
    """'<16 hex structure>:<rrggbb colour>', or None for an unreadable or nearly uniform picture."""
    try:
        with Image.open(BytesIO(data)) as image:
            rgba = ImageOps.exif_transpose(image).convert("RGBA")
    except Exception:
        return None
    canvas = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    canvas.alpha_composite(rgba)  # transparent areas read as white, as on GitHub
    rgb = canvas.convert("RGB")
    grey = rgb.convert("L")
    if ImageStat.Stat(grey).stddev[0] < MIN_CONTRAST:
        return None
    pixels = grey.resize((9, 8), Image.Resampling.LANCZOS).tobytes()  # 72 greyscale bytes, row by row
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | int(pixels[row * 9 + col] < pixels[row * 9 + col + 1])
    r, g, b = (round(channel) for channel in ImageStat.Stat(rgb).mean)
    return f"{bits:016x}:{r:02x}{g:02x}{b:02x}"


def same_picture(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    (structure_a, colour_a), (structure_b, colour_b) = a.split(":"), b.split(":")
    if (int(structure_a, 16) ^ int(structure_b, 16)).bit_count() > MAX_BIT_DIFFERENCE:
        return False
    rgb_a = [int(colour_a[i : i + 2], 16) for i in (0, 2, 4)]
    rgb_b = [int(colour_b[i : i + 2], 16) for i in (0, 2, 4)]
    return sum((x - y) ** 2 for x, y in zip(rgb_a, rgb_b)) ** 0.5 <= MAX_COLOUR_DIFFERENCE
