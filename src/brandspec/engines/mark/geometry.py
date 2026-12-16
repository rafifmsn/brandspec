"""Constructive geometry shape builders for the mark engine."""

from __future__ import annotations

import math

import pathops

from ...core.grid import GridSpec, Point2D, grid_to_xy
from ...core.paths import KAPPA, LINE_CAP_MAP, LINE_JOIN_MAP, add_rounded_polygon, circle_path
from .fields import build_halftone_grid, build_line_screen, build_radial_blades
from .schema import (
    ArcBandShape,
    CircleShape,
    CurvePathShape,
    EllipseShape,
    GridPathShape,
    HalftoneGridShape,
    LineScreenShape,
    PolygonShape,
    RadialBladesShape,
    RectShape,
    RingShape,
    ShapeSpec,
    SquircleShape,
)


def _stroke_and_simplify(
    path: pathops.Path,
    width: float,
    cap: str,
    join: str,
    miter_limit: float = 4.0,
) -> pathops.Path:
    out = pathops.Path()
    out.addPath(path)
    out.stroke(width, LINE_CAP_MAP[cap], LINE_JOIN_MAP[join], miter_limit)
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def _arc_point(cx: float, cy: float, r: float, deg: float) -> Point2D:
    rad = math.radians(deg)
    return (cx + r * math.sin(rad), cy - r * math.cos(rad))


def _build_arc_band(
    shape: ArcBandShape,
    grid: GridSpec,
    unit: float,
) -> pathops.Path:
    cx, cy = grid_to_xy(shape.center, grid, unit)
    r = shape.radius * unit
    sweep_deg = shape.end_deg - shape.start_deg
    if abs(sweep_deg) >= 359.999:
        outer = circle_path(cx, cy, r + (0.0 if shape.fill_sector else 0.5 * shape.width * unit))
        if shape.fill_sector:
            return outer
        inner_r = r - 0.5 * shape.width * unit
        if inner_r <= 1e-6:
            return outer
        return pathops.op(outer, circle_path(cx, cy, inner_r), pathops.PathOp.DIFFERENCE)

    p = pathops.Path()
    start_pt = _arc_point(cx, cy, r, shape.start_deg)
    end_pt = _arc_point(cx, cy, r, shape.end_deg)
    large_arc = pathops.ArcSize.LARGE if abs(sweep_deg) > 180.0 else pathops.ArcSize.SMALL
    direction = pathops.Direction.CW if sweep_deg >= 0 else pathops.Direction.CCW

    if shape.fill_sector:
        p.moveTo(cx, cy)
        p.lineTo(*start_pt)
        p.arcTo(r, r, 0.0, large_arc, direction, *end_pt)
        p.close()
        p.convertConicsToQuads(0.05)
        return pathops.simplify(p, fix_winding=True)

    p.moveTo(*start_pt)
    p.arcTo(r, r, 0.0, large_arc, direction, *end_pt)
    return _stroke_and_simplify(p, shape.width * unit, shape.cap, "round")


def _rotate_translate(
    path: pathops.Path,
    angle_deg: float,
    cx: float,
    cy: float,
) -> pathops.Path:
    if abs(angle_deg) < 1e-6 and abs(cx) < 1e-6 and abs(cy) < 1e-6:
        return path
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    return path.transform(c, s, -s, c, cx, cy)


def _ellipse_path(rx: float, ry: float) -> pathops.Path:
    kx = rx * KAPPA
    ky = ry * KAPPA
    p = pathops.Path()
    p.moveTo(0.0, -ry)
    p.cubicTo(kx, -ry, rx, -ky, rx, 0.0)
    p.cubicTo(rx, ky, kx, ry, 0.0, ry)
    p.cubicTo(-kx, ry, -rx, ky, -rx, 0.0)
    p.cubicTo(-rx, -ky, -kx, -ry, 0.0, -ry)
    p.close()
    return p


def _catmull_rom_cubics(
    pts: list[Point2D],
    closed: bool,
    tension: float = 0.5,
) -> list[tuple[Point2D, Point2D, Point2D, Point2D]]:
    """Convert anchor points into C1-continuous cubic Bezier segments."""
    n = len(pts)
    if n < 2:
        return []
    if n == 2:
        p0, p1 = pts[0], pts[1]
        c1 = (p0[0] + (p1[0] - p0[0]) / 3.0, p0[1] + (p1[1] - p0[1]) / 3.0)
        c2 = (p0[0] + 2.0 * (p1[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p1[1] - p0[1]) / 3.0)
        return [(p0, c1, c2, p1)]

    seg_count = n if closed else (n - 1)
    factor = tension / 3.0
    cubics: list[tuple[Point2D, Point2D, Point2D, Point2D]] = []
    for i in range(seg_count):
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        if closed:
            p0 = pts[(i - 1) % n]
            p3 = pts[(i + 2) % n]
        else:
            p0 = pts[i - 1] if i > 0 else (2.0 * p1[0] - p2[0], 2.0 * p1[1] - p2[1])
            p3 = pts[i + 2] if i + 2 < n else (2.0 * p2[0] - p1[0], 2.0 * p2[1] - p1[1])
        c1 = (p1[0] + (p2[0] - p0[0]) * factor, p1[1] + (p2[1] - p0[1]) * factor)
        c2 = (p2[0] - (p3[0] - p1[0]) * factor, p2[1] - (p3[1] - p1[1]) * factor)
        cubics.append((p1, c1, c2, p2))
    return cubics


def _eval_cubic(
    p0: Point2D, c1: Point2D, c2: Point2D, p3: Point2D, t: float
) -> tuple[Point2D, Point2D]:
    u = 1.0 - t
    x = u**3 * p0[0] + 3 * u**2 * t * c1[0] + 3 * u * t**2 * c2[0] + t**3 * p3[0]
    y = u**3 * p0[1] + 3 * u**2 * t * c1[1] + 3 * u * t**2 * c2[1] + t**3 * p3[1]
    dx = 3 * u**2 * (c1[0] - p0[0]) + 6 * u * t * (c2[0] - c1[0]) + 3 * t**2 * (p3[0] - c2[0])
    dy = 3 * u**2 * (c1[1] - p0[1]) + 6 * u * t * (c2[1] - c1[1]) + 3 * t**2 * (p3[1] - c2[1])
    return (x, y), (dx, dy)


def _build_tapered_curve(
    cubics: list[tuple[Point2D, Point2D, Point2D, Point2D]],
    start_w: float,
    end_w: float,
    cap: str,
) -> pathops.Path:
    samples_per_seg = 24
    spine_pts: list[Point2D] = []
    tangents: list[Point2D] = []
    for seg_idx, (p0, c1, c2, p3) in enumerate(cubics):
        start_step = 0 if seg_idx == 0 else 1
        for k in range(start_step, samples_per_seg + 1):
            t = k / samples_per_seg
            pt, tan = _eval_cubic(p0, c1, c2, p3, t)
            spine_pts.append(pt)
            tangents.append(tan)

    arc_lens = [0.0]
    for i in range(1, len(spine_pts)):
        d = math.hypot(
            spine_pts[i][0] - spine_pts[i - 1][0],
            spine_pts[i][1] - spine_pts[i - 1][1],
        )
        arc_lens.append(arc_lens[-1] + d)
    total_len = max(arc_lens[-1], 1e-6)

    left_pts: list[Point2D] = []
    right_pts: list[Point2D] = []
    for i, (pt, tan) in enumerate(zip(spine_pts, tangents)):
        tx, ty = tan
        tn = math.hypot(tx, ty)
        if tn < 1e-6:
            if i + 1 < len(spine_pts):
                tx = spine_pts[i + 1][0] - pt[0]
                ty = spine_pts[i + 1][1] - pt[1]
            elif i > 0:
                tx = pt[0] - spine_pts[i - 1][0]
                ty = pt[1] - spine_pts[i - 1][1]
            tn = max(math.hypot(tx, ty), 1e-6)
        nx, ny = -ty / tn, tx / tn
        s = arc_lens[i] / total_len
        hw = 0.5 * (start_w + (end_w - start_w) * s)
        left_pts.append((pt[0] + nx * hw, pt[1] + ny * hw))
        right_pts.append((pt[0] - nx * hw, pt[1] - ny * hw))

    ribbon = pathops.Path()
    ribbon.moveTo(*left_pts[0])
    for pt in left_pts[1:]:
        ribbon.lineTo(*pt)
    for pt in reversed(right_pts):
        ribbon.lineTo(*pt)
    ribbon.close()

    builder = pathops.OpBuilder()
    builder.add(pathops.simplify(ribbon, fix_winding=True), pathops.PathOp.UNION)
    if cap == "round":
        if start_w > 1e-3:
            builder.add(circle_path(spine_pts[0][0], spine_pts[0][1], 0.5 * start_w), pathops.PathOp.UNION)
        if end_w > 1e-3:
            builder.add(circle_path(spine_pts[-1][0], spine_pts[-1][1], 0.5 * end_w), pathops.PathOp.UNION)
    out = builder.resolve()
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def _build_squircle(shape: SquircleShape, grid: GridSpec, unit: float) -> pathops.Path:
    cx, cy = grid_to_xy(shape.center, grid, unit)
    a = 0.5 * shape.width * unit
    b = 0.5 * shape.height * unit
    exp = 2.0 / shape.exponent
    sample_count = 24
    pts: list[Point2D] = []
    for k in range(sample_count):
        theta = (2.0 * math.pi * k) / sample_count
        ct, st = math.cos(theta), math.sin(theta)
        x = a * math.copysign(abs(ct) ** exp, ct)
        y = b * math.copysign(abs(st) ** exp, st)
        pts.append((x, y))
    cubics = _catmull_rom_cubics(pts, closed=True, tension=0.5)
    p = pathops.Path()
    p.moveTo(*cubics[0][0])
    for _, c1, c2, p2 in cubics:
        p.cubicTo(*c1, *c2, *p2)
    p.close()
    return pathops.simplify(_rotate_translate(p, shape.angle_deg, cx, cy), fix_winding=True)


def _build_curve_path(shape: CurvePathShape, grid: GridSpec, unit: float) -> pathops.Path:
    pts = [grid_to_xy(pt, grid, unit) for pt in shape.points]
    cubics: list[tuple[Point2D, Point2D, Point2D, Point2D]] = []
    if shape.mode == "smooth":
        cubics = _catmull_rom_cubics(pts, closed=shape.closed, tension=shape.tension)
    else:
        n = len(pts)
        idx = 0
        while idx + 3 < n:
            cubics.append((pts[idx], pts[idx + 1], pts[idx + 2], pts[idx + 3]))
            idx += 3
        if shape.closed and n % 3 == 0:
            cubics.append((pts[n - 3], pts[n - 2], pts[n - 1], pts[0]))

    if (
        shape.width > 1e-6
        and shape.end_width is not None
        and abs(shape.end_width - shape.width) > 1e-6
    ):
        return _build_tapered_curve(
            cubics,
            start_w=shape.width * unit,
            end_w=shape.end_width * unit,
            cap=shape.cap,
        )

    p = pathops.Path()
    p.moveTo(*cubics[0][0])
    for _, c1, c2, p2 in cubics:
        p.cubicTo(*c1, *c2, *p2)
    if shape.closed:
        p.close()

    if shape.width <= 1e-6:
        if not shape.closed:
            p.close()
        return pathops.simplify(p, fix_winding=True)
    return _stroke_and_simplify(p, shape.width * unit, shape.cap, shape.join, shape.miter_limit)


def build_shape(shape: ShapeSpec, grid: GridSpec, unit: float) -> pathops.Path:
    """Compile any ShapeSpec into a simplified filled pathops.Path."""
    if isinstance(shape, GridPathShape):
        pts = [grid_to_xy(pt, grid, unit) for pt in shape.points]
        p = add_rounded_polygon(pts, shape.closed, shape.corner_radius * unit)
        if shape.width <= 1e-6:
            if not shape.closed:
                p.close()
            return pathops.simplify(p, fix_winding=True)
        return _stroke_and_simplify(p, shape.width * unit, shape.cap, shape.join, shape.miter_limit)

    if isinstance(shape, ArcBandShape):
        return _build_arc_band(shape, grid, unit)

    if isinstance(shape, CircleShape):
        cx, cy = grid_to_xy(shape.center, grid, unit)
        return circle_path(cx, cy, shape.radius * unit)

    if isinstance(shape, RingShape):
        if shape.inner_radius >= shape.outer_radius:
            raise ValueError("ring inner_radius must be less than outer_radius")
        cx, cy = grid_to_xy(shape.center, grid, unit)
        outer = circle_path(cx, cy, shape.outer_radius * unit)
        inner = circle_path(cx, cy, shape.inner_radius * unit)
        return pathops.op(outer, inner, pathops.PathOp.DIFFERENCE)

    if isinstance(shape, EllipseShape):
        cx, cy = grid_to_xy(shape.center, grid, unit)
        outer = _rotate_translate(_ellipse_path(shape.rx * unit, shape.ry * unit), shape.angle_deg, cx, cy)
        if shape.inner_rx is not None and shape.inner_ry is not None:
            inner = _rotate_translate(
                _ellipse_path(shape.inner_rx * unit, shape.inner_ry * unit),
                shape.angle_deg,
                cx,
                cy,
            )
            return pathops.op(outer, inner, pathops.PathOp.DIFFERENCE)
        return pathops.simplify(outer, fix_winding=True)

    if isinstance(shape, SquircleShape):
        return _build_squircle(shape, grid, unit)

    if isinstance(shape, CurvePathShape):
        return _build_curve_path(shape, grid, unit)

    if isinstance(shape, RectShape):
        cx, cy = grid_to_xy(shape.center, grid, unit)
        hw = 0.5 * shape.width * unit
        hh = 0.5 * shape.height * unit
        pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
        local = add_rounded_polygon(pts, True, shape.corner_radius * unit)
        return pathops.simplify(_rotate_translate(local, shape.angle_deg, cx, cy), fix_winding=True)

    if isinstance(shape, PolygonShape):
        cx, cy = grid_to_xy(shape.center, grid, unit)
        r = shape.radius * unit
        pts: list[Point2D] = []
        for k in range(shape.sides):
            rad = math.radians(shape.angle_deg + k * (360.0 / shape.sides))
            pts.append((r * math.sin(rad), -r * math.cos(rad)))
        p = add_rounded_polygon(pts, True, shape.corner_radius * unit)
        out = p.transform(1, 0, 0, 1, cx, cy)
        return pathops.simplify(out, fix_winding=True)

    if isinstance(shape, LineScreenShape):
        return build_line_screen(shape, grid, unit)

    if isinstance(shape, RadialBladesShape):
        return build_radial_blades(shape, grid, unit)

    if isinstance(shape, HalftoneGridShape):
        return build_halftone_grid(shape, grid, unit)

    raise ValueError(f"Unsupported shape type: {type(shape)}")
