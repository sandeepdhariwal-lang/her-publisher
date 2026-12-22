#!/usr/bin/env python3
"""Deterministic local HER carousel renderer.

Renders canonical editorial copy and original schematic diagrams. Diagrams are
editorial illustrations, not documentary evidence or measured reconstructions.
No network, cloud storage, or publishing calls are made.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from her_platform.editorial import EditorialLifecycle, EditorialError

WIDTH, HEIGHT = 1080, 1350
BACKGROUND = (244, 243, 239)
INK = (28, 28, 26)
MUTED = (105, 102, 96)
ACCENT = (168, 76, 48)
RULE = (212, 208, 200)


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/HelveticaNeue.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont,
          max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.splitlines():
        if not paragraph:
            lines.append("")
            continue
        words = paragraph.split()
        current = ""
        for word in words:
            trial = f"{current} {word}".strip()
            if current and draw.textbbox((0, 0), trial, font=font)[2] > max_width:
                lines.append(current)
                current = word
            else:
                current = trial
        if current:
            lines.append(current)
    return lines


def _wheel(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int,
           spokes: int = 12, line_width: int = 3) -> None:
    draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius),
                 outline=INK, width=line_width)
    draw.ellipse((cx-radius+13, cy-radius+13, cx+radius-13, cy+radius-13),
                 outline=RULE, width=2)
    draw.ellipse((cx-8, cy-8, cx+8, cy+8), outline=ACCENT, width=3)
    import math
    for index in range(spokes):
        angle = 2 * math.pi * index / spokes
        x = cx + int((radius-7) * math.cos(angle))
        y = cy + int((radius-7) * math.sin(angle))
        draw.line((cx, cy, x, y), fill=INK, width=line_width)


def _draw_visual(draw: ImageDraw.ImageDraw, index: int) -> None:
    """Draw a restrained, explicitly schematic visual for each story role."""
    top, bottom = 935, 1168
    draw.line((92, top, 988, top), fill=RULE, width=2)
    draw.text((92, top + 13), "INTERPRETIVE DIAGRAM · NOT TO SCALE",
              font=_font(14, True), fill=MUTED)

    if index == 1:
        # Platform, two wheels and abstracted superstructure; no lost tower.
        base_y = 1112
        draw.line((220, base_y, 850, base_y), fill=INK, width=5)
        draw.line((270, 1065, 800, 1065), fill=INK, width=4)
        draw.line((310, 1065, 360, 1018, 710, 1018, 760, 1065),
                  fill=INK, width=3)
        draw.line((390, 1018, 390, 985, 680, 985, 680, 1018),
                  fill=RULE, width=3)
        _wheel(draw, 390, 1112, 42, spokes=12, line_width=3)
        _wheel(draw, 690, 1112, 42, spokes=12, line_width=3)
        draw.line((815, 1085, 880, 1085), fill=ACCENT, width=3)
        draw.polygon([(880, 1085), (864, 1076), (864, 1094)], fill=ACCENT)
        draw.text((440, 1138), "SURYA’S CHARIOT · ARCHITECTURAL IDEA",
                  font=_font(13, True), fill=MUTED, anchor="mm")
    elif index == 2:
        # Exactly 24 radial markers; deliberately a schematic count diagram.
        _wheel(draw, 540, 1065, 88, spokes=24, line_width=4)
        draw.text((540, 1065), "24", font=_font(34, True),
                  fill=ACCENT, anchor="mm")
        draw.text((700, 1065), "CARVED WHEELS",
                  font=_font(20, True), fill=INK, anchor="lm")
        draw.line((635, 1065, 680, 1065), fill=ACCENT, width=3)
    elif index == 3:
        # Relative sequence only; boxes intentionally equal-sized.
        labels = ["VIMANA", "JAGAMOHANA", "NATA-MANDIRA"]
        meanings = ["SANCTUARY", "AUDIENCE HALL", "DANCE HALL"]
        starts = [130, 435, 740]
        for x, label, meaning in zip(starts, labels, meanings):
            draw.rectangle((x, 1010, x+210, 1080), outline=INK, width=3)
            draw.text((x+105, 1045), label, font=_font(16, True),
                      fill=INK, anchor="mm")
            draw.text((x+105, 1105), meaning, font=_font(13),
                      fill=MUTED, anchor="mm")
        for x in (350, 655):
            draw.line((x, 1045, x+70, 1045), fill=ACCENT, width=3)
            draw.polygon([(x+70, 1045), (x+57, 1037), (x+57, 1053)],
                         fill=ACCENT)
    elif index == 4:
        # Condition key: absent/ghosted tower, surviving hall, roofless hall.
        draw.rectangle((135, 1020, 355, 1110), outline=RULE, width=3)
        draw.line((135, 1020, 245, 965, 355, 1020), fill=RULE, width=3)
        draw.line((135, 1020, 355, 1110), fill=RULE, width=1)
        draw.line((355, 1110, 135, 1020), fill=RULE, width=1)
        draw.text((245, 1134), "LOST", font=_font(14, True),
                  fill=MUTED, anchor="mm")

        draw.rectangle((430, 1000, 650, 1110), outline=INK, width=4)
        draw.line((430, 1000, 540, 965, 650, 1000), fill=INK, width=4)
        draw.text((540, 1134), "SURVIVING", font=_font(14, True),
                  fill=INK, anchor="mm")

        draw.line((735, 1020, 845, 965, 955, 1020), fill=ACCENT, width=3)
        draw.line((735, 1020, 735, 1110, 955, 1110, 955, 1020),
                  fill=INK, width=3)
        draw.text((845, 1134), "ROOFLESS", font=_font(14, True),
                  fill=ACCENT, anchor="mm")


def render_slide(slide: dict, index: int, total: int, content_id: str,
                 output: Path) -> None:
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    left, right = 92, WIDTH - 92
    body_width = right - left

    label_font = _font(20, True)
    title_font = _font(57, True)
    body_font = _font(29)
    footer_font = _font(17)

    draw.text((left, 88), "HERITAGE ENGINEERING", font=label_font, fill=ACCENT)
    draw.text((right - 110, 91), f"{index:02d} / {total:02d}",
              font=footer_font, fill=MUTED)
    draw.line((left, 139, right, 139), fill=INK, width=2)

    y = 205
    title_lines = _wrap(draw, str(slide["headline"]), title_font, body_width)
    if y + len(title_lines) * 75 + 90 > HEIGHT - 220:
        raise ValueError(f"Slide {index} headline exceeds the safe text area")
    for line in title_lines:
        draw.text((left, y), line, font=title_font, fill=INK)
        y += 75
    y += 24
    draw.line((left, y, right, y), fill=RULE, width=2)
    y += 35

    body_lines = _wrap(draw, str(slide["body"]), body_font, body_width)
    body_height = sum(22 if not line else 43 for line in body_lines)
    if y + body_height > 910:
        raise ValueError(f"Slide {index} copy leaves insufficient room for its diagram")
    for line in body_lines:
        if not line:
            y += 18
            continue
        draw.text((left, y), line, font=body_font, fill=INK)
        y += 43

    _draw_visual(draw, index)

    footer_y = HEIGHT - 105
    draw.line((left, footer_y - 24, right, footer_y - 24), fill=RULE, width=1)
    draw.text((left, footer_y), content_id, font=footer_font, fill=MUTED)
    draw.text((right - 100, footer_y), "YANTRA CODEX", font=footer_font, fill=MUTED)

    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, "JPEG", quality=92, optimize=True, progressive=True,
               subsampling=0)


def render_package(package_dir: Path, output_dir: Path) -> list[Path]:
    content_path = package_dir / "content.json"
    data = json.loads(content_path.read_text(encoding="utf-8"))
    lifecycle = EditorialLifecycle(package_dir)
    if lifecycle.load_state().get("status") != "content_approved":
        raise EditorialError("Rendering requires content_approved status; approve content first")
    errors = lifecycle.validate()
    if errors:
        raise EditorialError("Content validation failed: " + "; ".join(errors))
    slides = data.get("slides")
    if not isinstance(slides, list) or not slides:
        raise ValueError("content.json must contain a non-empty slides list")
    for index, slide in enumerate(slides, 1):
        if not isinstance(slide, dict) or slide.get("slide_number") != index:
            raise ValueError("Slides must be objects in contiguous slide_number order")
        if not isinstance(slide.get("headline"), str) or not isinstance(slide.get("body"), str):
            raise ValueError(f"Slide {index} requires headline and body text")
    if len(slides) != 4:
        raise ValueError("The current HER visual system supports exactly four slide roles")

    rendered = []
    for index, slide in enumerate(slides, 1):
        path = output_dir / f"slide-{index}.jpg"
        render_slide(slide, index, len(slides), data["content_id"], path)
        rendered.append(path)

    manifest = {
        "schema_version": "1.0",
        "content_id": data["content_id"],
        "revision": data["revision"],
        "format": "carousel",
        "visual_mode": "original_schematic_diagrams",
        "slides": [
            {"index": index, "file": path.name}
            for index, path in enumerate(rendered, 1)
        ],
    }
    (output_dir / "package.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a HER editorial package locally")
    parser.add_argument("package_dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths = render_package(args.package_dir, args.output)
    print(f"[PASS] rendered {len(paths)} slides to {args.output}")
    for path in paths:
        print(f"  {path.name}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
