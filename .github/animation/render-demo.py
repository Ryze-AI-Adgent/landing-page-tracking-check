from __future__ import annotations

import json
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 760, 372
PALETTE = {
    "background": "#0d1320",
    "surface": "#161f30",
    "outline": "#34435c",
    "text": "#f0f3f8",
    "muted": "#a7b6cf",
    "green": "#83e3b2",
    "amber": "#ffcc7b",
    "cursor": "#7dbeff",
}


def create_gif(source: Path, destination: Path) -> None:
    data = json.loads(source.read_text(encoding="utf-8"))
    title_font = ImageFont.load_default(size=25)
    mono = ImageFont.load_default(size=17)
    small = ImageFont.load_default(size=13)
    command = textwrap.wrap(data["command"], width=75, break_on_hyphens=False)
    lines = [
        (color, part)
        for color, line in data["result"]
        for part in textwrap.wrap(line, width=79, break_on_hyphens=False)
    ]
    if len(command) + len(lines) > 10 or not lines:
        raise ValueError("A preview must show one command and at most ten terminal lines.")
    frames = []
    steps = (
        (0, 0, "READY", 430),
        (max(12, len(data["command"]) // 2), 0, "INPUT", 560),
        (len(data["command"]), 0, "RUNNING", 520),
        (len(data["command"]), max(1, len(lines) - 2), "OUTPUT", 780),
        (len(data["command"]), len(lines), f"EXIT {data['exit_code']}", 2700),
    )
    for length, shown, badge, duration in steps:
        frame = Image.new("RGB", (WIDTH, HEIGHT), PALETTE["background"])
        draw = ImageDraw.Draw(frame)
        draw.text((26, 17), data["title"], font=title_font, fill=PALETTE["text"])
        draw.text((27, 52), data["mode"], font=small, fill=PALETTE["muted"])
        draw.rounded_rectangle((24, 80, 736, 327), radius=13, fill=PALETTE["surface"], outline=PALETTE["outline"])
        draw.line((24, 111, 736, 111), fill=PALETTE["outline"])
        for x, color in [(41, "amber"), (54, "cursor"), (67, "green")]:
            draw.ellipse((x, 93, x + 5, 98), fill=PALETTE[color])
        draw.text((88, 88), "Terminal replay", font=small, fill=PALETTE["muted"])
        draw.text((717, 88), badge, font=small, fill=PALETTE["cursor"], anchor="ra")
        typed = textwrap.wrap(data["command"][:length], width=75, break_on_hyphens=False) or [""]
        row_y = 123
        for index, value in enumerate(typed):
            literal = ("$ " if index == 0 else "  ") + value
            draw.text((39, row_y), literal, font=mono, fill=PALETTE["text"])
            if index == len(typed) - 1 and not shown:
                right = round(39 + draw.textlength(literal, font=mono) + 2)
                draw.rectangle((right, row_y + 3, right + 6, row_y + 17), fill=PALETTE["cursor"])
            row_y += 19
        row_y = 126 + 19 * len(command) + 7
        for color, line in lines[:shown]:
            draw.text((40, row_y), line, font=mono, fill=PALETTE[color])
            row_y += 18
        draw.text((26, 341), data["footer"], font=small, fill=PALETTE["muted"])
        frames.append((frame, duration))

    destination.parent.mkdir(exist_ok=True, parents=True)
    head, *rest = frames
    head[0].save(
        destination, save_all=True, append_images=[frame for frame, _ in rest],
        duration=[duration for _, duration in frames], loop=0, optimize=True, disposal=2
    )


if __name__ == "__main__":
    create_gif(BASE / "demo.json", BASE.parents[1] / "assets" / "features" / "first-run.gif")
