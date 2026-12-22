#!/usr/bin/env python3
"""Deterministic local HER carousel renderer.

Renders canonical content.json slide copy into archival 4:5 JPEG placards.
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
    y += 38
    draw.line((left, y, right, y), fill=RULE, width=2)
    y += 52

    body_lines = _wrap(draw, str(slide["body"]), body_font, body_width)
    if y + sum(22 if not line else 47 for line in body_lines) > HEIGHT - 145:
        raise ValueError(f"Slide {index} copy exceeds the safe text area")
    for line in body_lines:
        if not line:
            y += 22
            continue
        draw.text((left, y), line, font=body_font, fill=INK)
        y += 47
        if y > HEIGHT - 170:
            raise ValueError(f"Slide {index} copy exceeds the safe text area")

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
