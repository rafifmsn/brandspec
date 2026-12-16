"""Deterministic SVG production-readiness auditor for internal and external vector marks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import io
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
import resvg_py

from .sheet import _count_islands, _fit_dims

SYMMETRY_MODES = (
    "mirror_x",
    "mirror_y",
    "mirror_xy",
    "rotate_2",
    "rotate_3",
    "rotate_4",
    "rotate_6",
)

_PRIMITIVE_TAGS = frozenset({"path", "rect", "circle", "ellipse", "polygon", "polyline", "line"})


@dataclass(frozen=True)
class SvgAuditReport:
    valid_xml: bool
    svg_bytes: int
    path_count: int
    primitive_count: int
    has_raster_image: bool
    has_text_element: bool
    opaque_background_fill: bool
    fake_white_cutout: bool
    white_leak_ratio: float
    transparency_clean: bool
    ink_ratio: float
    ink_ratio_24px: float
    bbox_aspect: float
    island_count: int
    island_count_24px: int
    tiny_island_count: int
    optical_drift_pct: float
    symmetry_mode: str | None
    symmetry_iou: float | None
    warnings: list[str]
    passed: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def _parse_canvas_dims(root: ET.Element) -> tuple[int, int]:
    vb = root.attrib.get("viewBox")
    if vb:
        nums = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
        if len(nums) == 4 and nums[2] > 0 and nums[3] > 0:
            return max(1, int(round(nums[2]))), max(1, int(round(nums[3])))
    raw_w = root.attrib.get("width", "")
    raw_h = root.attrib.get("height", "")
    m_w = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)", raw_w)
    m_h = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)", raw_h)
    if m_w and m_h:
        return max(1, int(round(float(m_w.group(1))))), max(1, int(round(float(m_h.group(1)))))
    return 1000, 1000


def _rasterize_rgba(svg_text: str, width: int, height: int) -> np.ndarray:
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_text, width=width, height=height)
    return np.asarray(Image.open(io.BytesIO(png_bytes)).convert("RGBA"))


def _compute_symmetry_iou(mask: np.ndarray, mode: str) -> float:
    if mode not in SYMMETRY_MODES:
        raise ValueError(f"Unsupported symmetry mode {mode!r}. Choose from: {', '.join(SYMMETRY_MODES)}")
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return 0.0
    # Center the binary silhouette on its ink centroid (invariant under all C_n and D_n symmetries).
    cx = float(np.mean(xs))
    cy = float(np.mean(ys))
    max_r = max(
        abs(float(xs.min()) - cx),
        abs(float(xs.max()) - cx),
        abs(float(ys.min()) - cy),
        abs(float(ys.max()) - cy),
    )
    half = int(np.ceil(max_r)) + 8
    side = 2 * half + 1
    square = np.zeros((side, side), dtype=np.uint8)
    dx = half - int(round(cx))
    dy = half - int(round(cy))
    dst_y = ys + dy
    dst_x = xs + dx
    valid = (dst_y >= 0) & (dst_y < side) & (dst_x >= 0) & (dst_x < side)
    square[dst_y[valid], dst_x[valid]] = 255

    def _iou(a: np.ndarray, b: np.ndarray) -> float:
        ab = a > 127
        bb = b > 127
        union = int(np.logical_or(ab, bb).sum())
        if union == 0:
            return 0.0
        inter = int(np.logical_and(ab, bb).sum())
        return inter / union

    if mode == "mirror_x":
        return round(_iou(square, np.fliplr(square)), 4)
    if mode == "mirror_y":
        return round(_iou(square, np.flipud(square)), 4)
    if mode == "mirror_xy":
        return round(min(_iou(square, np.fliplr(square)), _iou(square, np.flipud(square))), 4)

    count = int(mode.split("_")[1])
    img = Image.fromarray(square, mode="L")
    scores: list[float] = []
    for k in range(1, count):
        deg = k * (360.0 / count)
        rot = np.asarray(img.rotate(deg, resample=Image.Resampling.BILINEAR, fillcolor=0))
        scores.append(_iou(square, rot))
    return round(min(scores), 4)


def audit_svg(
    svg_text: str,
    symmetry: str | None = None,
    profile: str = "mark",
) -> SvgAuditReport:
    """Run deterministic XML, transparency-leak, geometry, symmetry, and 24px checks on any SVG."""
    svg_bytes = len(svg_text.encode("utf-8"))
    if symmetry is not None and symmetry not in SYMMETRY_MODES:
        raise ValueError(
            f"Unsupported symmetry mode {symmetry!r}. Choose from: {', '.join(SYMMETRY_MODES)}"
        )

    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        return SvgAuditReport(
            valid_xml=False,
            svg_bytes=svg_bytes,
            path_count=0,
            primitive_count=0,
            has_raster_image=False,
            has_text_element=False,
            opaque_background_fill=False,
            fake_white_cutout=False,
            white_leak_ratio=0.0,
            transparency_clean=False,
            ink_ratio=0.0,
            ink_ratio_24px=0.0,
            bbox_aspect=0.0,
            island_count=0,
            island_count_24px=0,
            tiny_island_count=0,
            optical_drift_pct=100.0,
            symmetry_mode=symmetry,
            symmetry_iou=0.0 if symmetry else None,
            warnings=[f"Invalid XML: {exc}"],
            passed=False,
        )

    path_count = 0
    primitive_count = 0
    has_raster_image = False
    has_text_element = False
    for elem in root.iter():
        tag = _local_tag(elem.tag)
        if tag == "path":
            path_count += 1
        if tag in _PRIMITIVE_TAGS:
            primitive_count += 1
        if tag == "image":
            has_raster_image = True
        if tag in {"text", "tspan"}:
            has_text_element = True

    cw, ch = _parse_canvas_dims(root)
    rw, rh = _fit_dims(cw, ch, 240)
    try:
        rgba = _rasterize_rgba(svg_text, rw, rh)
        rw24, rh24 = _fit_dims(cw, ch, 24)
        rgba24 = _rasterize_rgba(svg_text, rw24, rh24)
    except Exception as exc:
        return SvgAuditReport(
            valid_xml=True,
            svg_bytes=svg_bytes,
            path_count=path_count,
            primitive_count=primitive_count,
            has_raster_image=has_raster_image,
            has_text_element=has_text_element,
            opaque_background_fill=False,
            fake_white_cutout=False,
            white_leak_ratio=0.0,
            transparency_clean=False,
            ink_ratio=0.0,
            ink_ratio_24px=0.0,
            bbox_aspect=0.0,
            island_count=0,
            island_count_24px=0,
            tiny_island_count=0,
            optical_drift_pct=100.0,
            symmetry_mode=symmetry,
            symmetry_iou=0.0 if symmetry else None,
            warnings=[f"Rasterization failed: {exc}"],
            passed=False,
        )

    alpha = rgba[:, :, 3]
    rgb = rgba[:, :, :3].astype(np.float32)
    luma = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]

    border_alpha = np.concatenate(
        [alpha[0, :], alpha[-1, :], alpha[:, 0], alpha[:, -1]]
    )
    opaque_background_fill = bool(np.mean(border_alpha > 200) > 0.85)

    opaque_mask = alpha > 128
    near_white_opaque = (
        (alpha > 200)
        & (rgba[:, :, 0] >= 240)
        & (rgba[:, :, 1] >= 240)
        & (rgba[:, :, 2] >= 240)
    )
    non_white_opaque = opaque_mask & ~near_white_opaque

    if opaque_background_fill:
        # Derive foreground ink by comparing against median border color.
        border_rgb = np.concatenate(
            [rgba[0, :, :3], rgba[-1, :, :3], rgba[:, 0, :3], rgba[:, -1, :3]],
            axis=0,
        )
        bg_med = np.median(border_rgb, axis=0)
        dist = np.linalg.norm(rgb - bg_med.reshape(1, 1, 3), axis=2)
        ink = dist > 28.0
        white_leak_ratio = 0.0
        fake_white_cutout = False
    else:
        ink = opaque_mask
        non_white_count = int(non_white_opaque.sum())
        white_count = int(near_white_opaque.sum())
        has_dark_ink = bool(np.any(opaque_mask & (luma < 180.0)))
        if has_dark_ink and non_white_count > 0:
            white_leak_ratio = white_count / max(1, non_white_count + white_count)
            fake_white_cutout = white_count >= 6 and white_leak_ratio >= 0.002
        else:
            white_leak_ratio = 0.0
            fake_white_cutout = False

    transparency_clean = (not opaque_background_fill) and (not fake_white_cutout)

    ys, xs = np.nonzero(ink)
    if len(xs) == 0:
        return SvgAuditReport(
            valid_xml=True,
            svg_bytes=svg_bytes,
            path_count=path_count,
            primitive_count=primitive_count,
            has_raster_image=has_raster_image,
            has_text_element=has_text_element,
            opaque_background_fill=opaque_background_fill,
            fake_white_cutout=fake_white_cutout,
            white_leak_ratio=round(white_leak_ratio, 4),
            transparency_clean=transparency_clean,
            ink_ratio=0.0,
            ink_ratio_24px=0.0,
            bbox_aspect=0.0,
            island_count=0,
            island_count_24px=0,
            tiny_island_count=0,
            optical_drift_pct=100.0,
            symmetry_mode=symmetry,
            symmetry_iou=0.0 if symmetry else None,
            warnings=["Empty rendered output"],
            passed=False,
        )

    bw = int(xs.max() - xs.min() + 1)
    bh = int(ys.max() - ys.min() + 1)
    bbox_ink = float(np.mean(ink[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]))
    aspect = round(max(bw, bh) / max(1, min(bw, bh)), 2)

    cx_ink = float(np.mean(xs)) / float(rw)
    cy_ink = float(np.mean(ys)) / float(rh)
    drift = float(np.hypot(cx_ink - 0.5, cy_ink - 0.5) * 100.0)

    islands, tiny = _count_islands(ink)

    alpha24 = rgba24[:, :, 3]
    if opaque_background_fill:
        rgb24 = rgba24[:, :, :3].astype(np.float32)
        border24 = np.concatenate(
            [rgba24[0, :, :3], rgba24[-1, :, :3], rgba24[:, 0, :3], rgba24[:, -1, :3]],
            axis=0,
        )
        bg24 = np.median(border24, axis=0)
        ink24_mask = np.linalg.norm(rgb24 - bg24.reshape(1, 1, 3), axis=2) > 28.0
    else:
        ink24_mask = alpha24 > 96
    ink_24 = float(np.mean(ink24_mask))
    islands_24, _ = _count_islands(ink24_mask)

    sym_iou = _compute_symmetry_iou(ink, symmetry) if symmetry is not None else None

    warnings: list[str] = []
    if has_raster_image:
        warnings.append("SVG contains embedded raster <image> element")
    if has_text_element:
        warnings.append("SVG contains un-outlined <text> element")
    if opaque_background_fill:
        warnings.append("SVG paints an opaque background instead of staying transparent")
    if fake_white_cutout:
        warnings.append(
            f"Detected opaque white cutout pixels ({white_leak_ratio * 100:.2f}%) that break on dark backgrounds"
        )
    if tiny > 0:
        warnings.append(f"Detected {tiny} tiny sliver/speck island(s)")

    if profile in {"wordmark", "lockup"}:
        if bbox_ink < 0.08:
            warnings.append(f"Too sparse inside bounding box (ink={bbox_ink:.2f} < 0.08)")
        if aspect > 12.0:
            warnings.append(f"Extreme aspect ratio ({aspect:.2f}) weakens lockup readability")
    else:
        if bbox_ink < 0.16:
            warnings.append(f"Too sparse inside bounding box (ink={bbox_ink:.2f} < 0.16)")
        if bbox_ink > 0.72:
            warnings.append(f"Too heavy inside bounding box (ink={bbox_ink:.2f} > 0.72)")
        if ink_24 < 0.06:
            warnings.append(f"Lines nearly vanish at 24px (ink_24={ink_24:.2f})")
        if ink_24 > 0.74:
            warnings.append(f"Negative space collapses at 24px (ink_24={ink_24:.2f})")
        if aspect > 2.6:
            warnings.append(f"Extreme aspect ratio ({aspect:.2f}) weakens compact mark legibility")

    if sym_iou is not None and sym_iou < 0.92:
        warnings.append(f"Symmetry ({symmetry}) IoU={sym_iou:.4f} is below 0.92 threshold")

    return SvgAuditReport(
        valid_xml=True,
        svg_bytes=svg_bytes,
        path_count=path_count,
        primitive_count=primitive_count,
        has_raster_image=has_raster_image,
        has_text_element=has_text_element,
        opaque_background_fill=opaque_background_fill,
        fake_white_cutout=fake_white_cutout,
        white_leak_ratio=round(white_leak_ratio, 4),
        transparency_clean=transparency_clean,
        ink_ratio=round(bbox_ink, 3),
        ink_ratio_24px=round(ink_24, 3),
        bbox_aspect=aspect,
        island_count=islands,
        island_count_24px=islands_24,
        tiny_island_count=tiny,
        optical_drift_pct=round(drift, 2),
        symmetry_mode=symmetry,
        symmetry_iou=sym_iou,
        warnings=warnings,
        passed=len(warnings) == 0,
    )
