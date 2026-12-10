"""Turn a short video clip into sign animation frames (96x16, 7 colours).

ffmpeg does the decoding, trimming, frame sampling and scaling; we do the
colour reduction, because the sign's LEDs are simply on/off per channel.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from ledsign import HEIGHT, WIDTH

MAX_FRAMES = 120          # sign frame count is a single byte; keep uploads sane
FITS = ("fit", "fill", "stretch")
STILL_FITS = (*FITS, "scroll", "vscroll")  # scroll: full height; vscroll: full width
MAX_STILL_HEIGHT = 1024           # rows, for full-width vertical scrolling
VSCROLL_MAX_SLIDES = 60           # cap on frames (keeps send time to ~1.5 min)
MAX_STILL_WIDTH = 1024            # columns; ~6 KB, ~15 s to send
ID_RE = re.compile(r"[0-9a-f]{32}")

# 4x4 Bayer matrix for ordered dithering (values 0..15)
BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def new_id() -> str:
    return uuid.uuid4().hex


def check_id(s: str) -> str:
    if not ID_RE.fullmatch(s or ""):
        raise ValueError("bad id")
    return s


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:format=duration", "-of", "json", str(path)],
        capture_output=True, check=True, timeout=30).stdout
    info = json.loads(out)
    if not info.get("streams"):
        raise ValueError("that file has no video in it")
    s = info["streams"][0]
    duration = float(info.get("format", {}).get("duration") or 0)
    return {"width": s["width"], "height": s["height"], "duration": duration}


def _scale_filter(fit: str) -> str:
    size = f"{WIDTH}:{HEIGHT}"
    if fit == "fill":     # cover the panel, crop the overflow (centre)
        return f"scale={size}:force_original_aspect_ratio=increase:flags=area,crop={size}"
    if fit == "stretch":  # squash the whole picture onto the panel
        return f"scale={size}:flags=area"
    # fit: whole picture visible, black bars at the sides
    return (f"scale={size}:force_original_aspect_ratio=decrease:flags=area,"
            f"pad={size}:(ow-iw)/2:(oh-ih)/2:black")


def extract(path: Path, start: float, length: float, frames: int, fit: str) -> list[bytes]:
    """Return `frames` raw RGB24 frames of WIDTH x HEIGHT sampled evenly over the clip."""
    fps = frames / length
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{length:.3f}",
           "-i", str(path), "-an",
           "-vf", f"fps={fps:.5f},{_scale_filter(fit)},format=rgb24",
           "-frames:v", str(frames), "-f", "rawvideo", "-"]
    out = subprocess.run(cmd, capture_output=True, check=True, timeout=180).stdout
    size = WIDTH * HEIGHT * 3
    result = [out[i:i + size] for i in range(0, len(out) - size + 1, size)]
    if not result:
        raise ValueError("no frames came out of that part of the video")
    return result


def quantize(raw: bytes, threshold: int, dither: bool, width: int = WIDTH,
             height: int = HEIGHT) -> Image.Image:
    """Reduce to on/off per channel. `threshold` shifts the cut-off (lower = brighter)."""
    bias = 128 - threshold
    img = Image.new("RGB", (width, height))
    px = img.load()
    i = 0
    for y in range(height):
        for x in range(width):
            if dither:
                cut = (BAYER4[y % 4][x % 4] + 0.5) * 16  # 8..248
            else:
                cut = 128
            px[x, y] = tuple(255 if raw[i + c] + bias >= cut else 0 for c in range(3))
            i += 3
    return img


def is_still(path: Path) -> bool:
    """True for a single-frame picture Pillow can open (PNG, JPEG, WebP, BMP, ...)."""
    try:
        with Image.open(path) as im:
            return not getattr(im, "is_animated", False)
    except Exception:  # noqa: BLE001
        return False


def _flatten(src: Image.Image) -> Image.Image:
    im = ImageOps.exif_transpose(src)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, (0, 0, 0, 255)), im)
    return im.convert("RGB")


def border_color(im: Image.Image) -> tuple[int, int, int]:
    """Median colour around the picture's edge: a good guess at its background."""
    small = im.resize((64, max(2, round(64 * im.height / im.width))))
    w, h = small.size
    edge = ([small.getpixel((x, 0)) for x in range(w)] + [small.getpixel((x, h - 1)) for x in range(w)]
            + [small.getpixel((0, y)) for y in range(h)] + [small.getpixel((w - 1, y)) for y in range(h)])
    return tuple(sorted(c[i] for c in edge)[len(edge) // 2] for i in range(3))


def still_info(path: Path) -> dict:
    with Image.open(path) as src:
        im = _flatten(src)
    r, g, b = border_color(im)
    return {"width": im.width, "height": im.height, "duration": 0,
            "light_background": (0.299 * r + 0.587 * g + 0.114 * b) > 150}


def render_still(path: Path, fit: str, threshold: int, dither: bool,
                 remove_bg: bool = False, ink: tuple[int, int, int] | None = None) -> Image.Image:
    """remove_bg: pixels close to the edge colour become black (LEDs off).
    ink: anything that is not background but would come out black is lit in this
    colour instead, e.g. navy lettering on cream -> white lettering on black."""
    with Image.open(path) as src:
        im = _flatten(src)
    bg = border_color(im) if (remove_bg or ink) else None
    lz = Image.LANCZOS
    if fit == "scroll":
        w = max(1, min(MAX_STILL_WIDTH, round(im.width * HEIGHT / im.height)))
        im = im.resize((w, HEIGHT), lz)
        if w < WIDTH:
            im = ImageOps.pad(im, (WIDTH, HEIGHT), lz, color=(0, 0, 0))
    elif fit == "vscroll":
        h = max(1, min(MAX_STILL_HEIGHT, round(im.height * WIDTH / im.width)))
        im = im.resize((WIDTH, h), lz)
        if h < HEIGHT:
            im = ImageOps.pad(im, (WIDTH, HEIGHT), lz, color=bg or (0, 0, 0))
    elif fit == "stretch":
        im = im.resize((WIDTH, HEIGHT), lz)
    elif fit == "fill":
        im = ImageOps.fit(im, (WIDTH, HEIGHT), lz)
    else:
        im = ImageOps.pad(im, (WIDTH, HEIGHT), lz, color=bg or (0, 0, 0))
    out = quantize(im.tobytes(), threshold, dither, im.width, im.height)
    if bg is None:
        return out
    # Background test on the scaled picture: blended edge pixels count as
    # content, which slightly thickens thin lettering (helps at 16 px).
    tol2 = 60 ** 2
    src_px, out_px = im.load(), out.load()
    for y in range(im.height):
        for x in range(im.width):
            p = src_px[x, y]
            is_bg = sum((p[i] - bg[i]) ** 2 for i in range(3)) < tol2
            if is_bg and remove_bg:
                out_px[x, y] = (0, 0, 0)
            elif not is_bg and ink and out_px[x, y] == (0, 0, 0):
                out_px[x, y] = ink
    return out


def vertical_scroll_frames(img: Image.Image) -> list[Image.Image]:
    """Scroll a 96-wide, taller-than-16 picture up through the panel: it enters
    from below the bottom edge and leaves entirely off the top. The sign then
    loops back to the start, which is blank, so there's a clean gap each pass."""
    canvas = Image.new("RGB", (WIDTH, img.height + 2 * HEIGHT))
    canvas.paste(img, (0, HEIGHT))
    travel = img.height + HEIGHT          # window y: 0 (all blank) .. travel (all blank)
    step = max(1, -(-travel // VSCROLL_MAX_SLIDES))  # ceil division
    # stop one step short of the final blank window: frame 0 is already blank
    return [canvas.crop((0, y, WIDTH, y + HEIGHT)) for y in range(0, travel, step)]


def render(path: Path, start: float, length: float, frames: int, fit: str,
           threshold: int, dither: bool) -> list[Image.Image]:
    return [quantize(r, threshold, dither) for r in extract(path, start, length, frames, fit)]


def save_frames(frames: list[Image.Image], dest: Path) -> None:
    """Store frames as one vertical PNG strip (lossless, tiny)."""
    sheet = Image.new("RGB", (WIDTH, HEIGHT * len(frames)))
    for i, f in enumerate(frames):
        sheet.paste(f, (0, i * HEIGHT))
    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest)


def load_frames(path: Path) -> list[Image.Image]:
    sheet = Image.open(path).convert("RGB")
    return [sheet.crop((0, y, WIDTH, y + HEIGHT)) for y in range(0, sheet.height, HEIGHT)]


def sweep(directory: Path, keep: set[str], max_age_s: float) -> None:
    """Delete files whose stem is not in `keep` and that are older than max_age_s."""
    if not directory.exists():
        return
    cutoff = time.time() - max_age_s
    for f in directory.iterdir():
        if f.stem not in keep and f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)
