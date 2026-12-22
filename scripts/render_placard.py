import argparse
import json
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = (244, 243, 239)       # #F4F3EF
INK = (28, 28, 26)         # Charcoal technical ink
MUTED = (105, 102, 96)     # Warm archival grey
ACCENT = (168, 76, 48)     # Restrained terracotta accent
RULE = (212, 208, 200)     # Hairline grid divider


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        ["/System/Library/Fonts/Supplemental/HelveticaNeue.ttc",
         "/System/Library/Fonts/Helvetica.ttc"]
        if not bold
        else ["/System/Library/Fonts/Supplemental/HelveticaNeue.ttc",
              "/System/Library/Fonts/Helvetica.ttc"]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size, index=1 if bold else 0)
            except Exception:
                return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def render_slide_2(entry: dict, out_path: Path) -> None:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    margin_x = 96
    content_w = W - (margin_x * 2)

    f_index = load_font(22, bold=True)
    f_title = load_font(54, bold=True)
    f_meta = load_font(22, bold=False)
    f_body = load_font(31, bold=False)
    f_foot = load_font(20, bold=False)

    s2 = entry["Slide_2_Text"]

    # Top index tag
    y = 140
    draw.text((margin_x, y), s2["Header"].upper(), font=f_index, fill=ACCENT)
    y += 48
    draw.line([(margin_x, y), (margin_x + content_w, y)], fill=INK, width=2)

    # Monument title
    y += 56
    for line in textwrap.wrap(s2["Title"], width=22):
        draw.text((margin_x, y), line, font=f_title, fill=INK)
        y += 66

    # Metadata bar
    y += 28
    meta_line = f"{entry['Location']}  ·  {entry['Coordinates']}"
    draw.text((margin_x, y), meta_line, font=f_meta, fill=MUTED)
    y += 52
    draw.line([(margin_x, y), (margin_x + content_w, y)], fill=RULE, width=1)

    # 3 high-signal engineering paragraphs
    y += 64
    for point in s2["Points"]:
        for line in textwrap.wrap(point, width=42):
            draw.text((margin_x, y), line, font=f_body, fill=INK)
            y += 46
        y += 38

    # Archival footer
    foot_y = H - 120
    draw.line([(margin_x, foot_y - 28), (margin_x + content_w, foot_y - 28)], fill=RULE, width=1)
    draw.text((margin_x, foot_y), f"HERITAGE ENGINEERING  ·  {entry['Case_ID']}", font=f_foot, fill=MUTED)
    draw.text((margin_x + content_w - 190, foot_y), entry["Era"].split("(")[0].strip().upper(), font=f_foot, fill=MUTED)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    print(f"[RENDERED] {out_path} ({W}x{H}, #F4F3EF)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("plate_id", help="e.g. HER-07")
    parser.add_argument("--data", default="data/her_plates_prompts.json")
    args = parser.parse_args()

    plate_id = args.plate_id.strip().upper()
    records = json.loads(Path(args.data).read_text())
    match = next((r for r in records if r["Case_ID"].upper() == plate_id), None)
    if not match:
        raise SystemExit(f"Case_ID {plate_id} not found in {args.data}")

    out_file = Path("raw_slides") / plate_id / "slide-2.png"
    render_slide_2(match, out_file)


if __name__ == "__main__":
    main()
