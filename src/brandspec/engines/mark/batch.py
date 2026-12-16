"""Fast-path multi-spec batch compiler and combined contact sheet renderer."""

from __future__ import annotations

from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
from typing import Any

from PIL import Image, ImageDraw
from pydantic import ValidationError
import resvg_py

from ...core.paths import render_svg_doc
from ...core.rounds import snapshot_prior_round_before_build
from ...inspect import analyze_compiled
from .artifacts import write_mark_artifacts
from .compiler import CompiledMark, compile_spec
from .schema import MarkSpec


@dataclass(frozen=True)
class BatchResult:
    out_dir: Path
    summary_file: Path
    contact_sheet_file: Path
    items: list[dict[str, Any]]


def _slugify(raw: str, fallback: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw.strip().lower()).strip("-")
    return slug or fallback


def _unique_slug(base: str, used: set[str]) -> str:
    if base not in used:
        used.add(base)
        return base
    idx = 2
    while f"{base}-{idx}" in used:
        idx += 1
    candidate = f"{base}-{idx}"
    used.add(candidate)
    return candidate


def _render_batch_contact_sheet(
    tiles: list[tuple[dict[str, Any], CompiledMark | None]],
) -> Image.Image:
    cols = min(3, max(1, len(tiles)))
    rows = (len(tiles) + cols - 1) // cols
    tile_w = 340
    tile_h = 256
    pad = 16
    header_h = 40

    width = pad + cols * (tile_w + pad)
    height = header_h + pad + rows * (tile_h + pad)
    sheet = Image.new("RGB", (width, height), (11, 12, 14))
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 13), f"brandspec batch ({len(tiles)} candidates)", fill=(243, 244, 246))

    for idx, (record, compiled) in enumerate(tiles):
        r = idx // cols
        c = idx % cols
        x = pad + c * (tile_w + pad)
        y = header_h + pad + r * (tile_h + pad)
        draw.rectangle(
            [x, y, x + tile_w - 1, y + tile_h - 1],
            fill=(18, 19, 22),
            outline=(38, 40, 46),
        )

        if compiled is not None:
            pos_bytes = resvg_py.svg_to_bytes(
                svg_string=compiled.svg_markup,
                width=192,
                height=192,
                background="#ffffff",
            )
            inv_svg = render_svg_doc(
                compiled.svg_d,
                compiled.spec.post.canvas_size,
                fill="#ffffff",
                background="#111111",
            )
            inv_bytes = resvg_py.svg_to_bytes(
                svg_string=inv_svg,
                width=108,
                height=108,
                background="#111111",
            )
            pos24_bytes = resvg_py.svg_to_bytes(
                svg_string=compiled.svg_markup,
                width=24,
                height=24,
                background="#ffffff",
            )
            inv24_bytes = resvg_py.svg_to_bytes(
                svg_string=inv_svg,
                width=24,
                height=24,
                background="#111111",
            )
            sheet.paste(Image.open(io.BytesIO(pos_bytes)).convert("RGB"), (x + 12, y + 12))
            sheet.paste(Image.open(io.BytesIO(inv_bytes)).convert("RGB"), (x + 216, y + 12))

            draw.rectangle([x + 216, y + 132, x + 324, y + 204], fill=(28, 30, 36))
            draw.text((x + 224, y + 138), "24px", fill=(156, 163, 175))
            sheet.paste(Image.open(io.BytesIO(pos24_bytes)).convert("RGB"), (x + 228, y + 162))
            sheet.paste(Image.open(io.BytesIO(inv24_bytes)).convert("RGB"), (x + 268, y + 162))
        else:
            draw.rectangle([x + 12, y + 12, x + 328, y + 204], fill=(24, 26, 31), outline=(58, 62, 71))
            draw.text((x + 28, y + 96), "COMPILE ERROR", fill=(239, 68, 68))

        status = "ERROR" if record.get("error") else ("PASS" if record.get("passed") else "WARN")
        status_color = (74, 222, 128) if status == "PASS" else (248, 113, 113)
        draw.text((x + 12, y + 214), f"{record['id'][:26]}", fill=(243, 244, 246))
        draw.text((x + 276, y + 214), status, fill=status_color)
        if record.get("error"):
            sub = str(record["error"])[:46]
        else:
            sub = (
                f"ink={record['ink_ratio']:.2f}  24px={record['ink_ratio_24px']:.2f}  "
                f"isl={record['island_count']}->{record['island_count_24px']}"
            )
        draw.text((x + 12, y + 234), sub, fill=(156, 163, 175))

    return sheet


def run_batch(
    entries: list[tuple[str, dict[str, Any]]],
    out_dir: Path,
) -> BatchResult:
    """Compile multiple mark spec dicts in one pass and render a combined contact sheet."""
    if not entries:
        raise ValueError("Batch requires at least one mark spec.")

    out_dir.mkdir(parents=True, exist_ok=True)
    snapshot_prior_round_before_build(out_dir)

    used_slugs: set[str] = set()
    items: list[dict[str, Any]] = []
    tiles: list[tuple[dict[str, Any], CompiledMark | None]] = []

    for idx, (raw_slug, raw_spec) in enumerate(entries, start=1):
        name_hint = raw_spec.get("name", "") if isinstance(raw_spec, dict) else ""
        slug = _unique_slug(_slugify(raw_slug or str(name_hint), f"cand-{idx:02d}"), used_slugs)
        try:
            spec = MarkSpec.model_validate(raw_spec)
            compiled = compile_spec(spec)
            metrics = analyze_compiled(compiled)
        except (ValidationError, ValueError) as exc:
            record: dict[str, Any] = {
                "id": slug,
                "passed": False,
                "warnings": [str(exc)],
                "error": str(exc),
                "ink_ratio": 0.0,
                "ink_ratio_24px": 0.0,
                "island_count": 0,
                "island_count_24px": 0,
            }
            items.append(record)
            tiles.append((record, None))
            continue

        paths = write_mark_artifacts(spec, compiled, metrics, out_dir / slug)
        record = {
            "id": slug,
            "name": spec.name,
            "svg": str(paths["svg"]),
            "sheet": str(paths["sheet"]),
            "metrics": str(paths["metrics"]),
            **metrics.to_dict(),
        }
        items.append(record)
        tiles.append((record, compiled))

    summary_file = out_dir / "batch.json"
    summary_file.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")

    contact_sheet_file = out_dir / "contact_sheet.png"
    _render_batch_contact_sheet(tiles).save(contact_sheet_file, format="PNG")

    return BatchResult(
        out_dir=out_dir,
        summary_file=summary_file,
        contact_sheet_file=contact_sheet_file,
        items=items,
    )
