"""Build the "professor dashes past, revealing 'Back soon'" animation.

Original 16-px pixel art drawn for the 96x16 sign. Run with the service up:

    .venv/bin/python make_professor.py            # build + save as a message
    .venv/bin/python make_professor.py --preview  # also write a preview GIF

Tweak the art in the grids below; '.' is an LED that's off.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image

import ledsign
import video
from ledsign import HEIGHT, WIDTH

API = "http://127.0.0.1:8765"
MEDIA_DIR = Path(__file__).resolve().parent / "data" / "media"

PALETTE = {
    ".": None,
    "W": (255, 255, 255),  # hair, beard, shoes
    "Y": (255, 255, 0),    # skin
    "C": (0, 255, 255),    # glasses
    "M": (255, 0, 255),    # jacket
    "G": (0, 255, 0),      # tie
    "R": (255, 0, 0),      # book
    "B": (0, 0, 255),      # trousers
}

# Upper body, facing right (10 rows x 12). Two arm poses for the swing.
UPPER_A = [
    "...WWWW.....",
    "..WWYYYY....",
    "..WYYCCCY...",
    "..WYYYYYYY..",
    "...YYYYYY...",
    "....WWWW....",
    "...MMGMM.RR.",
    "..MMMGMMYRR.",
    ".YMMMMMM.RR.",   # back hand swung behind
    "..MMMMMM....",
]
UPPER_B = UPPER_A[:8] + [
    "..MMMMMMM...",   # back arm forward, hidden by the body
    "..MMMMMM....",
]

# Legs. Stride: 5 rows (body sits 1 px lower). Passing: 6 rows (body bobs up).
STRIDE = [
    "...BBBBB....",
    "..BB...BB...",
    ".BB.....BB..",
    ".BB......BB.",
    "WW.......WW.",
]
PASSING = [
    "...BBBBB....",
    "....BBBB....",
    "....BBB.....",
    "....BBB.....",
    "....BBB.....",
    "....WWWW....",
]
SPRITE_W = 12


def pose(upper: list[str], legs: list[str]) -> list[str]:
    rows = upper + legs
    return ["." * SPRITE_W] * (HEIGHT - len(rows)) + rows


CYCLE = [pose(UPPER_A, STRIDE), pose(UPPER_B, PASSING),
         pose(UPPER_B, STRIDE), pose(UPPER_A, PASSING)]


def draw_sprite(img: Image.Image, grid: list[str], x0: int) -> None:
    px = img.load()
    for y, row in enumerate(grid):
        for dx, ch in enumerate(row):
            c = PALETTE[ch]
            x = x0 + dx
            if c and 0 <= x < WIDTH:
                px[x, y] = c


def build(step: int = 6, hold: int = 12, text: str = "Back soon",
          color: str = "yellow") -> list[Image.Image]:
    words = ledsign.render_text(text, color, center=True)  # exactly 96 wide
    frames = []
    for i, x in enumerate(range(-SPRITE_W, WIDTH + 1, step)):
        f = Image.new("RGB", (WIDTH, HEIGHT))
        # reveal the words behind the runner (left of his back edge)
        reveal = max(0, min(WIDTH, x + 2))
        if reveal:
            f.paste(words.crop((0, 0, reveal, HEIGHT)), (0, 0))
        draw_sprite(f, CYCLE[i % len(CYCLE)], x)
        frames.append(f)
    frames += [words.copy() for _ in range(hold)]
    return frames


def api(method: str, path: str, body=None) -> dict:
    req = urllib.request.Request(API + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", metavar="GIF", help="also write an enlarged preview GIF here")
    ap.add_argument("--delay", type=int, default=120, help="frame delay sent to the sign")
    a = ap.parse_args()

    frames = build()
    media = video.new_id()
    video.save_frames(frames, MEDIA_DIR / f"{media}.png")
    print(f"{len(frames)} frames, {27 + len(frames) * WIDTH * HEIGHT * 3 // 8} bytes, media {media}")

    if a.preview:
        big = [f.resize((WIDTH * 6, HEIGHT * 6), Image.NEAREST) for f in frames]
        big[0].save(a.preview, save_all=True, append_images=big[1:],
                    duration=a.delay, loop=0, disposal=2)
        print("preview:", a.preview)

    state = api("GET", "/api/state")
    presets = [p for p in state["presets"] if p["id"] != "professor"]
    presets.append({"id": "professor", "name": "Back soon (professor)", "text": "",
                    "color": "white", "effect": "video", "mode": "static",
                    "speed": a.delay, "media": media})
    res = api("PUT", "/api/presets", presets)
    if "error" in res:
        sys.exit(res["error"])
    print("saved as message 'Back soon (professor)'")


if __name__ == "__main__":
    main()
