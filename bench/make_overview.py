"""Render a single 12x3 master visual comparison grid of all benchmark outputs."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

BENCH_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BENCH_DIR / "results"


def main() -> None:
    summary = json.loads((RESULTS_DIR / "run_summary.json").read_text(encoding="utf-8"))
    records = summary["records"]

    arms = [
        ("recraft", "Arm 1: Recraft v4.1 Vector"),
        ("raw_svg", "Arm 2: Sonnet 5.5 Raw SVG"),
        ("brandspec", "Arm 3: Sonnet 5.5 + BrandSpec"),
    ]
    label_w = 210
    cell_w = 190
    cell_h = 196
    pad = 12
    header_h = 48

    width = pad + label_w + len(arms) * (cell_w + pad)
    height = header_h + pad + len(records) * (cell_h + pad)
    canvas = Image.new("RGB", (width, height), (15, 17, 21))
    draw = ImageDraw.Draw(canvas)

    draw.text((pad, 16), "Prompt / Symmetry", fill=(209, 213, 219))
    for col, (_, title) in enumerate(arms):
        x = pad + label_w + col * (cell_w + pad)
        draw.text((x + 6, 16), title, fill=(243, 244, 246))

    for row, rec in enumerate(records):
        pid = rec["id"]
        y = header_h + pad + row * (cell_h + pad)
        draw.rectangle([pad, y, pad + label_w - 8, y + cell_h - 1], fill=(22, 24, 30), outline=(42, 46, 54))
        draw.text((pad + 10, y + 66), pid, fill=(243, 244, 246))
        sym = rec.get("symmetry") or "asymmetric"
        draw.text((pad + 10, y + 88), f"sym: {sym}", fill=(156, 163, 175))
        draw.text((pad + 10, y + 108), f"cat: {rec['category']}", fill=(156, 163, 175))

        for col, (arm, _) in enumerate(arms):
            x = pad + label_w + col * (cell_w + pad)
            audit = rec["audits"][arm]
            passed = audit.get("passed", False)
            border = (34, 197, 94) if passed else (239, 68, 68)
            draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], fill=(24, 26, 32), outline=border, width=2)

            img_path = RESULTS_DIR / pid / f"{arm}-white.png"
            if img_path.is_file():
                thumb = Image.open(img_path).convert("RGB").resize((152, 152))
                canvas.paste(thumb, (x + (cell_w - 152) // 2, y + 8))

            tag = "PASS" if passed else "FAIL"
            sym_v = audit.get("symmetry_iou")
            sym_s = f" sym={sym_v:.2f}" if sym_v is not None else ""
            draw.text((x + 10, y + 168), f"{tag}{sym_s}  p={audit.get('path_count', 0)}", fill=border)

    out_path = RESULTS_DIR / "overview-12x3.png"
    canvas.save(out_path, format="PNG")
    print(f"Wrote {out_path} ({width}x{height})")


if __name__ == "__main__":
    main()
