"""Rasterization, 4-panel visual inspection sheet, and deterministic quality metrics."""

from __future__ import annotations

import io
from dataclasses import asdict, dataclass

import numpy as np
from PIL import Image, ImageDraw
import resvg_py

from ..core.paths import render_svg_doc
from ..engines.mark.compiler import CompiledMark


@dataclass(frozen=True)
class QualityMetrics:
    ink_ratio: float
    ink_ratio_24px: float
    bbox_aspect: float
    island_count: int
    tiny_island_count: int
    contour_count: int
    optical_drift_pct: float
    warnings: list[str]
    passed: bool
    island_count_24px: int = 0
    profile: str = "mark"

    def to_dict(self) -> dict:
        return asdict(self)


def _compiled_canvas_dims(compiled: object) -> tuple[int, int]:
    if hasattr(compiled, "canvas_width") and hasattr(compiled, "canvas_height"):
        return int(compiled.canvas_width), int(compiled.canvas_height)  # type: ignore[attr-defined]
    spec = getattr(compiled, "spec", None)
    size = (
        spec.post.canvas_size
        if spec is not None and hasattr(spec, "post")
        else getattr(spec, "canvas_size", 1000)
    )
    return int(size), int(size)


def _fit_dims(cw: int, ch: int, max_side: int) -> tuple[int, int]:
    if cw >= ch:
        return max_side, max(1, int(round(max_side * (ch / max(1, cw)))))
    return max(1, int(round(max_side * (cw / max(1, ch))))), max_side


def _rasterize(
    svg_str: str,
    width: int,
    height: int | None = None,
    background: str | None = "#ffffff",
) -> Image.Image:
    h = width if height is None else height
    png_bytes = resvg_py.svg_to_bytes(
        svg_string=svg_str,
        width=width,
        height=h,
        background=background,
    )
    return Image.open(io.BytesIO(png_bytes)).convert("RGB")


def _count_islands(mask: np.ndarray) -> tuple[int, int]:
    """Count 4-connected foreground islands and micro-speck islands (<0.15% pixels)."""
    h, w = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    min_speck = max(4, int(0.0015 * h * w))
    total = 0
    tiny = 0

    ys, xs = np.nonzero(mask)
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if visited[sy, sx]:
            continue
        total += 1
        area = 0
        stack = [(sy, sx)]
        visited[sy, sx] = True
        while stack:
            cy, cx = stack.pop()
            area += 1
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    stack.append((ny, nx))
        if area < min_speck:
            tiny += 1

    return total, tiny


def _infer_metrics_profile(compiled: object) -> str:
    if hasattr(compiled, "clearspace_svg_markup"):
        return "lockup"
    if hasattr(compiled, "baseline_y_design"):
        return "wordmark"
    if not hasattr(compiled, "spec"):
        return "icon"
    return "mark"


def analyze_compiled(compiled: CompiledMark, profile: str | None = None) -> QualityMetrics:
    """Compute geometric & visual quality metrics from a black silhouette pass."""
    eff_profile = profile or _infer_metrics_profile(compiled)
    cw, ch = _compiled_canvas_dims(compiled)
    if hasattr(compiled, "svg_d") and hasattr(compiled, "spec"):
        silhouette_svg = render_svg_doc(
            compiled.svg_d,
            (cw, ch),
            fill="#000000",
            background="#ffffff",
        )
    else:
        silhouette_svg = compiled.svg_markup
    rw, rh = _fit_dims(cw, ch, 240)
    pos_img = _rasterize(silhouette_svg, rw, rh, background="#ffffff").convert("L")
    arr = np.asarray(pos_img)
    ink = arr < 128

    ys, xs = np.nonzero(ink)
    if len(xs) == 0:
        return QualityMetrics(
            ink_ratio=0.0,
            ink_ratio_24px=0.0,
            bbox_aspect=0.0,
            island_count=0,
            tiny_island_count=0,
            contour_count=compiled.contour_count,
            optical_drift_pct=100.0,
            warnings=["Empty raster output"],
            passed=False,
            island_count_24px=0,
            profile=eff_profile,
        )

    bw = int(xs.max() - xs.min() + 1)
    bh = int(ys.max() - ys.min() + 1)
    bbox_ink = float(np.mean(ink[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]))
    aspect = round(max(bw, bh) / max(1, min(bw, bh)), 2)

    cx_ink = float(np.mean(xs)) / float(rw)
    cy_ink = float(np.mean(ys)) / float(rh)
    drift = float(np.hypot(cx_ink - 0.5, cy_ink - 0.5) * 100.0)

    islands, tiny = _count_islands(ink)

    rw24, rh24 = _fit_dims(cw, ch, 24)
    img_24 = _rasterize(silhouette_svg, rw24, rh24, background="#ffffff").convert("L")
    arr_24 = np.asarray(img_24)
    ink_24_mask = arr_24 < 160
    ink_24 = float(np.mean(ink_24_mask))
    islands_24, _ = _count_islands(ink_24_mask)

    warnings: list[str] = []
    if eff_profile in {"wordmark", "lockup"}:
        if bbox_ink < 0.08:
            warnings.append(f"Too sparse inside bounding box (ink={bbox_ink:.2f} < 0.08)")
        if bbox_ink > 0.78:
            warnings.append(f"Too heavy inside bounding box (ink={bbox_ink:.2f} > 0.78)")
        if tiny > 0:
            warnings.append(f"Detected {tiny} tiny sliver/speck island(s)")
        if aspect > 12.0:
            warnings.append(f"Extreme aspect ratio ({aspect:.2f}) weakens lockup readability")
    else:
        if bbox_ink < 0.16:
            warnings.append(f"Too sparse inside bounding box (ink={bbox_ink:.2f} < 0.16)")
        if bbox_ink > 0.72:
            warnings.append(f"Too heavy inside bounding box (ink={bbox_ink:.2f} > 0.72)")
        if tiny > 0:
            warnings.append(f"Detected {tiny} tiny sliver/speck island(s)")
        if ink_24 < 0.06:
            warnings.append(f"Lines nearly vanish at 24px (ink_24={ink_24:.2f})")
        if ink_24 > 0.74:
            warnings.append(f"Negative space collapses at 24px (ink_24={ink_24:.2f})")
        if aspect > 2.6:
            warnings.append(f"Extreme aspect ratio ({aspect:.2f}) weakens compact mark legibility")

    return QualityMetrics(
        ink_ratio=round(bbox_ink, 3),
        ink_ratio_24px=round(ink_24, 3),
        bbox_aspect=aspect,
        island_count=islands,
        tiny_island_count=tiny,
        contour_count=compiled.contour_count,
        optical_drift_pct=round(drift, 2),
        warnings=warnings,
        passed=len(warnings) == 0,
        island_count_24px=islands_24,
        profile=eff_profile,
    )


def render_inspection_sheet(compiled: object) -> Image.Image:
    """Build an aspect-aware visual inspection sheet for marks, wordmarks, or lockups."""
    spec = compiled.spec  # type: ignore[attr-defined]
    cw, ch = _compiled_canvas_dims(compiled)
    pad = 24
    header_h = 36

    if hasattr(compiled, "overlay_svg_markup"):
        p1_svg = compiled.overlay_svg_markup  # type: ignore[attr-defined]
        p1_label = "1. Construction Grid"
    elif hasattr(compiled, "clearspace_svg_markup"):
        p1_svg = compiled.clearspace_svg_markup  # type: ignore[attr-defined]
        p1_label = "1. Clearspace Guides"
    else:
        p1_svg = compiled.svg_markup  # type: ignore[attr-defined]
        p1_label = "1. Geometry"

    inv_svg = render_svg_doc(
        compiled.svg_d,  # type: ignore[attr-defined]
        (cw, ch),
        fill="#ffffff",
        background="#111111",
    )

    if hasattr(spec, "category") and hasattr(spec, "grid"):
        header_meta = f"{spec.category}  |  grid={spec.grid.type}"
    elif hasattr(spec, "layout"):
        header_meta = f"lockup ({spec.layout})  |  align={spec.align}  |  {cw}x{ch}"
    else:
        header_meta = f"wordmark  |  {cw}x{ch}"

    is_wide = cw > ch * 1.35
    if is_wide:
        panel_w = 720
        panel_h = max(160, min(320, int(round(panel_w * (ch / max(1, cw))))))
        p1 = _rasterize(p1_svg, panel_w, panel_h, background="#ffffff")
        p2 = _rasterize(compiled.svg_markup, panel_w, panel_h, background="#ffffff")  # type: ignore[attr-defined]
        p3 = _rasterize(inv_svg, panel_w, panel_h, background="#111111")

        strip_h = max(140, int(round(panel_h * 0.75)))
        strip = Image.new("RGB", (panel_w, strip_h), (245, 246, 248))
        widths = (280, 160, 96)
        x_cursor = 28
        for sw in widths:
            sh = max(12, int(round(sw * (ch / max(1, cw)))))
            s_pos = _rasterize(compiled.svg_markup, sw, sh, background="#ffffff")  # type: ignore[attr-defined]
            s_inv = _rasterize(inv_svg, sw, sh, background="#111111")
            top_y = max(24, (strip_h // 2 - sh) // 2 + 12)
            bot_y = min(strip_h - sh - 8, strip_h // 2 + (strip_h // 2 - sh) // 2)
            strip.paste(s_pos, (x_cursor, top_y))
            strip.paste(s_inv, (x_cursor, bot_y))
            x_cursor += sw + 32

        panels = [
            (p1, p1_label, panel_h),
            (p2, f"2. Positive ({panel_w}px)", panel_h),
            (p3, f"3. Inverted ({panel_w}px)", panel_h),
            (strip, "4. Scale Test (280 / 160 / 96px)", strip_h),
        ]
        total_w = pad * 2 + panel_w
        total_h = header_h + pad + sum(h + pad for _, _, h in panels)
        sheet = Image.new("RGB", (total_w, total_h), (236, 239, 244))
        draw = ImageDraw.Draw(sheet)
        draw.text((pad, 12), f"{spec.name}  |  {header_meta}", fill=(25, 28, 32))

        y_cursor = header_h + pad
        for img, label, h in panels:
            sheet.paste(img, (pad, y_cursor))
            draw.rectangle([pad, y_cursor, pad + panel_w - 1, y_cursor + h - 1], outline=(200, 206, 214))
            draw.text((pad + 8, y_cursor + 6), label, fill=(100, 110, 125))
            y_cursor += h + pad
        return sheet

    panel_size = 400
    rw, rh = _fit_dims(cw, ch, panel_size)
    ox, oy = (panel_size - rw) // 2, (panel_size - rh) // 2

    def _fit_panel(svg_str: str, bg_hex: str, bg_rgb: tuple[int, int, int]) -> Image.Image:
        img = _rasterize(svg_str, rw, rh, background=bg_hex)
        if rw == panel_size and rh == panel_size:
            return img
        frame = Image.new("RGB", (panel_size, panel_size), bg_rgb)
        frame.paste(img, (ox, oy))
        return frame

    p1 = _fit_panel(p1_svg, "#ffffff", (255, 255, 255))
    p2 = _fit_panel(compiled.svg_markup, "#ffffff", (255, 255, 255))  # type: ignore[attr-defined]
    p3 = _fit_panel(inv_svg, "#111111", (17, 17, 17))

    strip = Image.new("RGB", (panel_size, panel_size), (245, 246, 248))
    for max_s, bx, by_pos, by_inv in ((96, 48, 84, 224), (48, 188, 108, 248), (24, 276, 120, 260)):
        sw, sh = _fit_dims(cw, ch, max_s)
        s_pos = _rasterize(compiled.svg_markup, sw, sh, background="#ffffff")  # type: ignore[attr-defined]
        s_inv = _rasterize(inv_svg, sw, sh, background="#111111")
        strip.paste(s_pos, (bx + (max_s - sw) // 2, by_pos + (max_s - sh) // 2))
        strip.paste(s_inv, (bx + (max_s - sw) // 2, by_inv + (max_s - sh) // 2))

    total_w = pad * 3 + panel_size * 2
    total_h = header_h + pad * 3 + panel_size * 2
    sheet = Image.new("RGB", (total_w, total_h), (236, 239, 244))
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 12), f"{spec.name}  |  {header_meta}", fill=(25, 28, 32))

    positions = [
        (pad, header_h + pad, p1, p1_label),
        (pad * 2 + panel_size, header_h + pad, p2, "2. Positive (400px)"),
        (pad, header_h + pad * 2 + panel_size, p3, "3. Inverted (400px)"),
        (pad * 2 + panel_size, header_h + pad * 2 + panel_size, strip, "4. Scale Test (96 / 48 / 24px)"),
    ]
    for x, y, img, label in positions:
        sheet.paste(img, (x, y))
        draw.rectangle([x, y, x + panel_size - 1, y + panel_size - 1], outline=(200, 206, 214))
        draw.text((x + 8, y + 6), label, fill=(100, 110, 125))

    return sheet
