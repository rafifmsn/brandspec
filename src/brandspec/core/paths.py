"""Shared Skia path builders, corner fillets, halo dilation, symmetry, and SVG serialization."""

from __future__ import annotations

import math
import re
from typing import Annotated, Literal, Union
from xml.sax.saxutils import escape

import pathops
from pydantic import AfterValidator, BaseModel, Field, model_validator

from .grid import Point2D

KAPPA = 0.5522847498307936

CapStyle = Literal["butt", "round", "square"]
JoinStyle = Literal["miter", "round", "bevel"]

LINE_CAP_MAP: dict[CapStyle, pathops.LineCap] = {
    "butt": pathops.LineCap.BUTT_CAP,
    "round": pathops.LineCap.ROUND_CAP,
    "square": pathops.LineCap.SQUARE_CAP,
}

LINE_JOIN_MAP: dict[JoinStyle, pathops.LineJoin] = {
    "miter": pathops.LineJoin.MITER_JOIN,
    "round": pathops.LineJoin.ROUND_JOIN,
    "bevel": pathops.LineJoin.BEVEL_JOIN,
}


class SymmetrySpec(BaseModel):
    type: Literal[
        "none",
        "mirror_x",
        "mirror_y",
        "mirror_xy",
        "rotate",
        "glide_x",
    ] = "none"
    count: int = Field(default=4, ge=2, le=36)
    step_deg: float | None = None
    scale_step: float = Field(default=1.0, gt=0.1, le=2.0)
    offset: float = 0.0
    center: Point2D = (0.0, 0.0)


HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _validate_hex_color(value: str) -> str:
    if not HEX_COLOR_RE.match(value):
        raise ValueError(f"Expected #RRGGBB hex color, got {value!r}")
    return value.lower()


HexColorStr = Annotated[str, AfterValidator(_validate_hex_color)]


class GradientStop(BaseModel):
    offset: float = Field(ge=0.0, le=1.0)
    color: HexColorStr


class GradientSpec(BaseModel):
    type: Literal["linear", "radial"] = "linear"
    angle_deg: float = 0.0
    stops: list[GradientStop] = Field(min_length=2)


FillSpec = Union[HexColorStr, GradientSpec]


class PostProcessSpec(BaseModel):
    canvas_size: int = Field(default=1000, ge=256, le=4096)
    padding: float = Field(default=100.0, ge=0.0)
    optical_center: bool = True
    invert: bool = False
    precision: int = Field(default=2, ge=0, le=5)
    fill: FillSpec = "#000000"
    corner_radius: float = Field(default=0.0, ge=0.0)
    prune_slivers: bool = True

    @model_validator(mode="after")
    def _validate_padding_bounds(self) -> "PostProcessSpec":
        max_pad = self.canvas_size * 0.45
        if self.padding >= max_pad:
            raise ValueError(
                f"padding ({self.padding}) must be less than 45% of canvas_size ({max_pad:.1f})."
            )
        return self


def circle_path(cx: float, cy: float, radius: float) -> pathops.Path:
    """Create an exact 4-cubic circle path."""
    k = radius * KAPPA
    p = pathops.Path()
    p.moveTo(cx, cy - radius)
    p.cubicTo(cx + k, cy - radius, cx + radius, cy - k, cx + radius, cy)
    p.cubicTo(cx + radius, cy + k, cx + k, cy + radius, cx, cy + radius)
    p.cubicTo(cx - k, cy + radius, cx - radius, cy + k, cx - radius, cy)
    p.cubicTo(cx - radius, cy - k, cx - k, cy - radius, cx, cy - radius)
    p.close()
    return p


def add_rounded_polygon(
    pts: list[Point2D],
    closed: bool,
    corner_radius: float,
) -> pathops.Path:
    """Trace a polyline or polygon with exact cubic Bezier corner fillets."""
    p = pathops.Path()
    n = len(pts)
    if n < 2:
        return p

    if corner_radius <= 1e-6 or n < 3:
        p.moveTo(*pts[0])
        for x, y in pts[1:]:
            p.lineTo(x, y)
        if closed:
            p.close()
        return p

    def seg_unit(a: Point2D, b: Point2D) -> tuple[float, float, float]:
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy)
        return (dx / d, dy / d, d) if d > 1e-9 else (0.0, 0.0, 0.0)

    fillets: dict[int, tuple[Point2D, Point2D, Point2D, Point2D]] = {}
    indices = range(n) if closed else range(1, n - 1)
    for i in indices:
        prev_pt = pts[(i - 1) % n]
        curr_pt = pts[i]
        next_pt = pts[(i + 1) % n]
        ux1, uy1, d1 = seg_unit(curr_pt, prev_pt)
        ux2, uy2, d2 = seg_unit(curr_pt, next_pt)
        if d1 < 1e-6 or d2 < 1e-6:
            continue
        dot = max(-1.0, min(1.0, ux1 * ux2 + uy1 * uy2))
        angle = math.acos(dot)
        if angle < 1e-4 or abs(angle - math.pi) < 1e-4:
            continue
        half_tan = math.tan(angle / 2.0)
        trim = min(corner_radius / half_tan, d1 * 0.45, d2 * 0.45)
        r_actual = trim * half_tan
        phi = math.pi - angle
        handle = r_actual * (4.0 / 3.0) * math.tan(phi / 4.0)
        p_in = (curr_pt[0] + ux1 * trim, curr_pt[1] + uy1 * trim)
        p_out = (curr_pt[0] + ux2 * trim, curr_pt[1] + uy2 * trim)
        c1 = (p_in[0] - ux1 * handle, p_in[1] - uy1 * handle)
        c2 = (p_out[0] - ux2 * handle, p_out[1] - uy2 * handle)
        fillets[i] = (p_in, c1, c2, p_out)

    if closed:
        start_pt = fillets[0][3] if 0 in fillets else pts[0]
        p.moveTo(*start_pt)
        for i in range(1, n + 1):
            idx = i % n
            if idx in fillets:
                p_in, c1, c2, p_out = fillets[idx]
                p.lineTo(*p_in)
                p.cubicTo(*c1, *c2, *p_out)
            else:
                p.lineTo(*pts[idx])
        p.close()
    else:
        p.moveTo(*pts[0])
        for i in range(1, n - 1):
            if i in fillets:
                p_in, c1, c2, p_out = fillets[i]
                p.lineTo(*p_in)
                p.cubicTo(*c1, *c2, *p_out)
            else:
                p.lineTo(*pts[i])
        p.lineTo(*pts[-1])

    return p


def dilate_path(
    path: pathops.Path,
    halo_radius: float,
    join: JoinStyle = "round",
    cap: CapStyle = "round",
    miter_limit: float = 4.0,
) -> pathops.Path:
    """Expand a closed path outward by halo_radius for clean negative-space carving."""
    if halo_radius <= 1e-6:
        return path
    if join not in LINE_JOIN_MAP:
        raise ValueError(f"Unsupported halo join style: {join!r}")
    if cap not in LINE_CAP_MAP:
        raise ValueError(f"Unsupported halo cap style: {cap!r}")
    ring = pathops.Path()
    ring.addPath(path)
    ring.stroke(
        2.0 * halo_radius,
        LINE_CAP_MAP[cap],
        LINE_JOIN_MAP[join],
        miter_limit,
    )
    ring.convertConicsToQuads(0.05)
    ring = pathops.simplify(ring, fix_winding=True)
    return pathops.op(path, ring, pathops.PathOp.UNION)


def offset_path(
    path: pathops.Path,
    delta: float,
    join: JoinStyle = "round",
    cap: CapStyle = "round",
    miter_limit: float = 4.0,
) -> pathops.Path:
    """Offset a closed path outward (delta > 0) or inward/inset (delta < 0)."""
    if abs(delta) <= 1e-6:
        return path
    if delta > 0.0:
        return dilate_path(path, delta, join=join, cap=cap, miter_limit=miter_limit)
    if join not in LINE_JOIN_MAP:
        raise ValueError(f"Unsupported offset join style: {join!r}")
    if cap not in LINE_CAP_MAP:
        raise ValueError(f"Unsupported offset cap style: {cap!r}")
    ring = pathops.Path()
    ring.addPath(path)
    ring.stroke(
        2.0 * abs(delta),
        LINE_CAP_MAP[cap],
        LINE_JOIN_MAP[join],
        miter_limit,
    )
    ring.convertConicsToQuads(0.05)
    ring = pathops.simplify(ring, fix_winding=True)
    out = pathops.op(path, ring, pathops.PathOp.DIFFERENCE)
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def prune_boolean_slivers(
    after: pathops.Path,
    before: pathops.Path,
    max_area_ratio: float = 0.01,
    max_prior_ratio: float = 0.25,
) -> pathops.Path:
    """Drop microscopic orphan outer contours introduced by boolean carving."""
    simplified = pathops.simplify(after, fix_winding=True)
    contours = list(simplified.contours)
    if len(contours) <= 1:
        return after

    solids = [c for c in contours if not c.clockwise and c.area > 0.0]
    holes = [c for c in contours if c.clockwise and c.area > 0.0]
    if len(solids) <= 1:
        return after

    before_simplified = pathops.simplify(before, fix_winding=True)
    before_solids = [c.area for c in before_simplified.contours if not c.clockwise and c.area > 0.0]
    if not before_solids:
        return after

    total_solid_area = sum(c.area for c in solids)
    min_before_area = min(before_solids)
    threshold = min(total_solid_area * max_area_ratio, min_before_area * max_prior_ratio)
    if threshold <= 0.0:
        return after

    def _encloses_any_hole(solid: pathops.Path) -> bool:
        sb = solid.bounds
        if sb is None:
            return False
        sx0, sy0, sx1, sy1 = sb
        for hole in holes:
            hb = hole.bounds
            if hb is None:
                continue
            hx0, hy0, hx1, hy1 = hb
            if hx0 >= sx0 - 1e-4 and hy0 >= sy0 - 1e-4 and hx1 <= sx1 + 1e-4 and hy1 <= sy1 + 1e-4:
                return True
        return False

    largest_area = max(c.area for c in solids)
    kept: list[pathops.Path] = []
    pruned = False
    for contour in contours:
        is_sliver = (
            (not contour.clockwise)
            and contour.area < threshold
            and contour.area < largest_area * 0.5
            and not _encloses_any_hole(contour)
        )
        if is_sliver:
            pruned = True
            continue
        kept.append(contour)

    if not pruned or not kept:
        return after

    out = pathops.Path()
    for contour in kept:
        out.addPath(contour)
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def round_path_corners(path: pathops.Path, corner_radius: float) -> pathops.Path:
    """Fillet sharp line-to-line vertices in polygon contours while leaving curved contours intact."""
    if corner_radius <= 1e-6:
        return path
    out = pathops.Path()
    for contour in path.contours:
        segs = list(contour.segments)
        has_curves = any(verb in {"qCurveTo", "curveTo"} for verb, _ in segs)
        is_closed = any(verb == "closePath" for verb, _ in segs)
        if has_curves or not is_closed:
            out.addPath(contour)
            continue
        pts: list[Point2D] = []
        for verb, seg_pts in segs:
            if verb in {"moveTo", "lineTo"} and seg_pts:
                pt = (float(seg_pts[0][0]), float(seg_pts[0][1]))
                if not pts or math.hypot(pt[0] - pts[-1][0], pt[1] - pts[-1][1]) > 1e-4:
                    pts.append(pt)
        if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 1e-4:
            pts.pop()
        if len(pts) < 3:
            out.addPath(contour)
            continue
        rounded = add_rounded_polygon(pts, True, corner_radius)
        out.addPath(rounded)
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def apply_symmetry(
    path: pathops.Path,
    sym: SymmetrySpec | None,
    unit: float,
    center_xy: Point2D = (0.0, 0.0),
) -> pathops.Path:
    """Apply geometric symmetry transformation to a compiled path around center_xy."""
    if sym is None or sym.type == "none":
        return path

    cx, cy = center_xy
    shifted = (
        path.transform(1.0, 0.0, 0.0, 1.0, -cx, -cy)
        if (abs(cx) > 1e-9 or abs(cy) > 1e-9)
        else path
    )

    builder = pathops.OpBuilder()
    if sym.type == "mirror_x":
        dx = sym.offset * unit
        builder.add(shifted, pathops.PathOp.UNION)
        builder.add(shifted.transform(-1, 0, 0, 1, dx, 0), pathops.PathOp.UNION)
    elif sym.type == "mirror_y":
        dy = sym.offset * unit
        builder.add(shifted, pathops.PathOp.UNION)
        builder.add(shifted.transform(1, 0, 0, -1, 0, dy), pathops.PathOp.UNION)
    elif sym.type == "mirror_xy":
        builder.add(shifted, pathops.PathOp.UNION)
        builder.add(shifted.transform(-1, 0, 0, 1, 0, 0), pathops.PathOp.UNION)
        builder.add(shifted.transform(1, 0, 0, -1, 0, 0), pathops.PathOp.UNION)
        builder.add(shifted.transform(-1, 0, 0, -1, 0, 0), pathops.PathOp.UNION)
    elif sym.type == "rotate":
        step = sym.step_deg if sym.step_deg is not None else (360.0 / sym.count)
        for k in range(sym.count):
            rad = math.radians(k * step)
            scale = sym.scale_step**k
            ca = math.cos(rad) * scale
            sa = math.sin(rad) * scale
            builder.add(shifted.transform(ca, sa, -sa, ca, 0, 0), pathops.PathOp.UNION)
    elif sym.type == "glide_x":
        dx = (sym.offset if abs(sym.offset) > 1e-6 else 2.0) * unit
        for k in range(sym.count):
            sy = -1.0 if k % 2 == 1 else 1.0
            builder.add(shifted.transform(1, 0, 0, sy, k * dx, 0), pathops.PathOp.UNION)

    out = builder.resolve()
    if abs(cx) > 1e-9 or abs(cy) > 1e-9:
        out = out.transform(1.0, 0.0, 0.0, 1.0, cx, cy)
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def _fmt(value: float, precision: int) -> str:
    rounded = round(value, precision)
    if abs(rounded) < 10 ** (-precision):
        rounded = 0.0
    text = f"{rounded:.{precision}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def path_to_svg_d(path: pathops.Path, precision: int = 2) -> str:
    """Serialize a pathops.Path to a canonical SVG path d string."""
    parts: list[str] = []
    for verb, pts in path.segments:
        if verb == "moveTo":
            x, y = pts[0]
            parts.append(f"M {_fmt(x, precision)} {_fmt(y, precision)}")
        elif verb == "lineTo":
            x, y = pts[0]
            parts.append(f"L {_fmt(x, precision)} {_fmt(y, precision)}")
        elif verb == "qCurveTo":
            if pts and pts[-1] is None:
                off = pts[:-1]
                if len(off) >= 2:
                    sx = 0.5 * (off[-1][0] + off[0][0])
                    sy = 0.5 * (off[-1][1] + off[0][1])
                    parts.append(f"M {_fmt(sx, precision)} {_fmt(sy, precision)}")
                    for i in range(len(off)):
                        cx, cy = off[i]
                        nx, ny = off[(i + 1) % len(off)]
                        mx, my = 0.5 * (cx + nx), 0.5 * (cy + ny)
                        parts.append(
                            f"Q {_fmt(cx, precision)} {_fmt(cy, precision)} "
                            f"{_fmt(mx, precision)} {_fmt(my, precision)}"
                        )
            elif len(pts) == 2:
                (x1, y1), (x2, y2) = pts
                parts.append(
                    f"Q {_fmt(x1, precision)} {_fmt(y1, precision)} "
                    f"{_fmt(x2, precision)} {_fmt(y2, precision)}"
                )
            elif len(pts) > 2:
                for i in range(len(pts) - 2):
                    cx, cy = pts[i]
                    nx, ny = pts[i + 1]
                    mx, my = 0.5 * (cx + nx), 0.5 * (cy + ny)
                    parts.append(
                        f"Q {_fmt(cx, precision)} {_fmt(cy, precision)} "
                        f"{_fmt(mx, precision)} {_fmt(my, precision)}"
                    )
                (x1, y1), (x2, y2) = pts[-2], pts[-1]
                parts.append(
                    f"Q {_fmt(x1, precision)} {_fmt(y1, precision)} "
                    f"{_fmt(x2, precision)} {_fmt(y2, precision)}"
                )
        elif verb == "curveTo":
            (x1, y1), (x2, y2), (x3, y3) = pts
            parts.append(
                f"C {_fmt(x1, precision)} {_fmt(y1, precision)} "
                f"{_fmt(x2, precision)} {_fmt(y2, precision)} "
                f"{_fmt(x3, precision)} {_fmt(y3, precision)}"
            )
        elif verb == "closePath":
            parts.append("Z")
    return " ".join(parts)


def render_fill_def_element(
    fill: FillSpec | str | None,
    grad_id: str = "brand-fill",
) -> tuple[str, str]:
    """Return inner gradient definition markup (without <defs> wrapper) and fill attribute value."""
    if fill is None:
        return "", "#000000"
    if isinstance(fill, str):
        return "", fill
    stops_xml = "".join(
        f'<stop offset="{round(stop.offset * 100.0, 2)}%" stop-color="{stop.color}"/>'
        for stop in sorted(fill.stops, key=lambda s: s.offset)
    )
    if fill.type == "radial":
        return (
            f'<radialGradient id="{grad_id}" cx="50%" cy="50%" r="50%">{stops_xml}</radialGradient>',
            f"url(#{grad_id})",
        )
    rad = math.radians(fill.angle_deg)
    dx = 0.5 * math.cos(rad)
    dy = 0.5 * math.sin(rad)
    x1 = round((0.5 - dx) * 100.0, 2)
    y1 = round((0.5 - dy) * 100.0, 2)
    x2 = round((0.5 + dx) * 100.0, 2)
    y2 = round((0.5 + dy) * 100.0, 2)
    return (
        f'<linearGradient id="{grad_id}" '
        f'x1="{x1}%" y1="{y1}%" x2="{x2}%" y2="{y2}%">{stops_xml}</linearGradient>',
        f"url(#{grad_id})",
    )


def render_fill_defs_and_attr(
    fill: FillSpec | str | None,
    grad_id: str = "brand-fill",
) -> tuple[str, str]:
    """Return SVG <defs> markup (if gradient) and the fill attribute value."""
    inner, attr = render_fill_def_element(fill, grad_id=grad_id)
    if not inner:
        return "", attr
    return f"<defs>{inner}</defs>", attr


def render_svg_doc(
    svg_d: str,
    canvas_size: int | tuple[int, int],
    fill: FillSpec | str = "#000000",
    background: str | None = None,
    extra_before: str = "",
    title: str = "",
) -> str:
    """Wrap an SVG path string into a standalone SVG document."""
    if isinstance(canvas_size, tuple):
        canvas_w, canvas_h = int(canvas_size[0]), int(canvas_size[1])
    else:
        canvas_w = canvas_h = int(canvas_size)
    bg = f'<rect width="{canvas_w}" height="{canvas_h}" fill="{background}"/>' if background else ""
    title_el = f"<title>{escape(title)}</title>" if title else ""
    defs_el, fill_attr = render_fill_defs_and_attr(fill)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {canvas_w} {canvas_h}" '
        f'width="{canvas_w}" height="{canvas_h}">'
        f"{title_el}{defs_el}{bg}{extra_before}"
        f'<path d="{svg_d}" fill="{fill_attr}" fill-rule="nonzero"/>'
        f"</svg>"
    )


def render_multi_path_svg_doc(
    layers: list[tuple[str, str, FillSpec | str]],
    canvas_size: int | tuple[int, int],
    background: str | None = None,
    extra_before: str = "",
    title: str = "",
) -> str:
    """Wrap multiple (layer_id, svg_d, fill) entries into a standalone SVG with a single <defs>."""
    if isinstance(canvas_size, tuple):
        canvas_w, canvas_h = int(canvas_size[0]), int(canvas_size[1])
    else:
        canvas_w = canvas_h = int(canvas_size)
    bg = f'<rect width="{canvas_w}" height="{canvas_h}" fill="{background}"/>' if background else ""
    title_el = f"<title>{escape(title)}</title>" if title else ""
    def_items: list[str] = []
    path_els: list[str] = []
    for idx, (layer_id, svg_d, fill) in enumerate(layers):
        if not svg_d:
            continue
        safe_grad_id = re.sub(r"[^a-zA-Z0-9_-]+", "-", layer_id).strip("-") or f"layer-{idx}"
        inner_def, fill_attr = render_fill_def_element(fill, grad_id=f"brand-fill-{safe_grad_id}-{idx}")
        if inner_def:
            def_items.append(inner_def)
        path_els.append(
            f'<path data-layer-id="{escape(layer_id)}" d="{svg_d}" fill="{fill_attr}" fill-rule="nonzero"/>'
        )
    defs_el = f"<defs>{''.join(def_items)}</defs>" if def_items else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {canvas_w} {canvas_h}" '
        f'width="{canvas_w}" height="{canvas_h}">'
        f"{title_el}{defs_el}{bg}{extra_before}"
        f"<g>{''.join(path_els)}</g>"
        f"</svg>"
    )
