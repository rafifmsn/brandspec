"""Boolean layer compilation, optical normalization, and SVG generation for marks."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass

import numpy as np
import pathops
from PIL import Image
import resvg_py

from ...core.grid import GridSpec, grid_overlay_svg, grid_to_xy
from ...core.paths import (
    FillSpec,
    SymmetrySpec,
    apply_symmetry,
    dilate_path,
    offset_path,
    path_to_svg_d,
    prune_boolean_slivers,
    render_multi_path_svg_doc,
    render_svg_doc,
    round_path_corners,
)
from .geometry import build_shape
from .schema import LayerSpec, MarkSpec, TransformSpec


@dataclass(frozen=True)
class CompiledMark:
    spec: MarkSpec
    path: pathops.Path
    svg_d: str
    svg_markup: str
    overlay_svg_markup: str
    affine: tuple[float, float, float, float, float, float]
    contour_count: int


CompiledLogo = CompiledMark


def _union_shapes(shapes: list, grid: GridSpec, unit: float) -> pathops.Path:
    builder = pathops.OpBuilder()
    for s in shapes:
        builder.add(build_shape(s, grid, unit), pathops.PathOp.UNION)
    out = builder.resolve()
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def _apply_layer_transform(
    path: pathops.Path,
    transform: TransformSpec | None,
    grid: GridSpec,
    unit: float,
) -> pathops.Path:
    if transform is None:
        return path
    px, py = grid_to_xy(transform.pivot, grid, unit)
    tx_grid, ty_grid = grid_to_xy(transform.translate, grid, unit)
    # Build composite affine: T(pivot + translate) @ R(rotate) @ Skew(sx, sy) @ S(scale_x, scale_y) @ T(-pivot)
    sx, sy = transform.scale_x, transform.scale_y
    shx = math.tan(math.radians(transform.skew_x_deg))
    shy = math.tan(math.radians(transform.skew_y_deg))
    rad = math.radians(transform.rotate_deg)
    cr, sr = math.cos(rad), math.sin(rad)

    # Skew @ Scale:
    # [1  shx] [sx 0 ] = [sx       shx*sy]
    # [shy  1] [0  sy]   [shy*sx   sy    ]
    m00 = sx
    m01 = shx * sy
    m10 = shy * sx
    m11 = sy

    # R @ (Skew @ Scale):
    # [cr -sr] [m00 m01]
    # [sr  cr] [m10 m11]
    a = cr * m00 - sr * m10
    c = cr * m01 - sr * m11
    b = sr * m00 + cr * m10
    d = sr * m01 + cr * m11

    e = px + tx_grid - (a * px + c * py)
    f = py + ty_grid - (b * px + d * py)
    return path.transform(a, b, c, d, e, f)


def _compile_layer(layer: LayerSpec, grid: GridSpec, unit: float) -> pathops.Path:
    layer_path = _union_shapes(layer.shapes, grid, unit)
    if layer.transform is not None:
        layer_path = _apply_layer_transform(layer_path, layer.transform, grid, unit)
    if abs(layer.offset) > 1e-6:
        layer_path = offset_path(
            layer_path,
            layer.offset * unit,
            join=layer.halo_join,
            cap=layer.halo_cap,
            miter_limit=layer.halo_miter_limit,
        )
    if layer.clip_to:
        clip_path = _union_shapes(layer.clip_to, grid, unit)
        layer_path = pathops.op(layer_path, clip_path, pathops.PathOp.INTERSECTION)
    if layer.symmetry is not None:
        sym_center = grid_to_xy(layer.symmetry.center, grid, unit)
        layer_path = apply_symmetry(layer_path, layer.symmetry, unit, center_xy=sym_center)
    layer_path.convertConicsToQuads(0.05)
    return pathops.simplify(layer_path, fix_winding=True)


def _merge_parts(parts: dict[str, pathops.Path]) -> pathops.Path:
    builder = pathops.OpBuilder()
    for part in parts.values():
        builder.add(part, pathops.PathOp.UNION)
    out = builder.resolve()
    out.convertConicsToQuads(0.05)
    return pathops.simplify(out, fix_winding=True)


def compile_layer_parts(
    layers: list[LayerSpec],
    grid: GridSpec,
    unit: float,
    symmetry: SymmetrySpec | None = None,
    prune_slivers: bool = True,
) -> tuple[pathops.Path, dict[str, pathops.Path], dict[str, FillSpec | None]]:
    """Compile boolean layers preserving individual named parts and optional per-layer fills."""
    parts: dict[str, pathops.Path] = {}
    fills: dict[str, FillSpec | None] = {}

    def _carve(before: pathops.Path, op_result: pathops.Path) -> pathops.Path:
        return prune_boolean_slivers(op_result, before) if prune_slivers else op_result

    for layer in layers:
        layer_path = _compile_layer(layer, grid, unit)
        if not parts:
            parts[layer.id] = layer_path
            fills[layer.id] = layer.fill
            continue

        if layer.op == "unite":
            if layer.halo > 0.0:
                carve = dilate_path(
                    layer_path,
                    layer.halo * unit,
                    join=layer.halo_join,
                    cap=layer.halo_cap,
                    miter_limit=layer.halo_miter_limit,
                )
                targets = list(parts.keys()) if layer.halo_targets is None else layer.halo_targets
                for tid in targets:
                    if tid not in parts:
                        raise ValueError(
                            f"Unknown halo_target '{tid}' in layer '{layer.id}'"
                        )
                    prev_part = parts[tid]
                    parts[tid] = _carve(
                        prev_part,
                        pathops.op(prev_part, carve, pathops.PathOp.DIFFERENCE),
                    )
            parts[layer.id] = layer_path
            fills[layer.id] = layer.fill
        elif layer.op == "subtract":
            target = (
                dilate_path(
                    layer_path,
                    layer.halo * unit,
                    join=layer.halo_join,
                    cap=layer.halo_cap,
                    miter_limit=layer.halo_miter_limit,
                )
                if layer.halo > 0.0
                else layer_path
            )
            targets = list(parts.keys()) if layer.halo_targets is None else layer.halo_targets
            for tid in targets:
                if tid not in parts:
                    raise ValueError(
                        f"Unknown halo_target '{tid}' in layer '{layer.id}'"
                    )
                prev_part = parts[tid]
                parts[tid] = _carve(
                    prev_part,
                    pathops.op(prev_part, target, pathops.PathOp.DIFFERENCE),
                )
        elif layer.op == "intersect":
            for tid in list(parts.keys()):
                prev_part = parts[tid]
                parts[tid] = _carve(
                    prev_part,
                    pathops.op(prev_part, layer_path, pathops.PathOp.INTERSECTION),
                )
        elif layer.op == "xor":
            merged_before = _merge_parts(parts)
            for tid in list(parts.keys()):
                prev_part = parts[tid]
                parts[tid] = _carve(
                    prev_part,
                    pathops.op(prev_part, layer_path, pathops.PathOp.DIFFERENCE),
                )
            parts[layer.id] = _carve(
                layer_path,
                pathops.op(layer_path, merged_before, pathops.PathOp.DIFFERENCE),
            )
            fills[layer.id] = layer.fill

    if symmetry is not None and symmetry.type != "none":
        sym_center = grid_to_xy(symmetry.center, grid, unit)
        for tid in list(parts.keys()):
            if parts[tid].bounds is not None and len(list(parts[tid].contours)) > 0:
                parts[tid] = apply_symmetry(parts[tid], symmetry, unit, center_xy=sym_center)

    acc = _merge_parts(parts)
    acc.convertConicsToQuads(0.05)
    acc = pathops.simplify(acc, fix_winding=True)
    return acc, parts, fills


def compile_layers(
    layers: list[LayerSpec],
    grid: GridSpec,
    unit: float,
    symmetry: SymmetrySpec | None = None,
    prune_slivers: bool = True,
) -> pathops.Path:
    """Compile boolean layers on a grid into a simplified design-space path."""
    acc, _, _ = compile_layer_parts(
        layers, grid, unit, symmetry, prune_slivers=prune_slivers
    )
    return acc


def _compute_optical_nudge(svg_d: str, canvas_size: int, max_nudge: float) -> tuple[float, float]:
    sample_size = 200
    svg_doc = render_svg_doc(svg_d, canvas_size, fill="#000000", background="#ffffff")
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_doc, width=sample_size, height=sample_size)
    arr = np.asarray(Image.open(io.BytesIO(png_bytes)).convert("L"))
    ink = arr < 128
    if not np.any(ink):
        return (0.0, 0.0)
    ys, xs = np.nonzero(ink)
    cx = float(np.mean(xs)) * (canvas_size / sample_size)
    cy = float(np.mean(ys)) * (canvas_size / sample_size)
    target = 0.5 * canvas_size
    dx = max(-max_nudge, min(max_nudge, target - cx))
    dy = max(-max_nudge, min(max_nudge, target - cy))
    return (dx, dy)


def compile_mark_design_path(spec: MarkSpec) -> pathops.Path:
    """Compile a MarkSpec into its un-normalized centered design-space path."""
    acc = compile_layers(
        spec.layers,
        spec.grid,
        spec.unit,
        spec.symmetry,
        prune_slivers=spec.post.prune_slivers,
    )

    if spec.post.corner_radius > 1e-6:
        acc = round_path_corners(acc, spec.post.corner_radius * spec.unit)

    if spec.post.invert and acc.bounds is not None:
        x0, y0, x1, y1 = acc.bounds
        margin = spec.unit
        frame = pathops.Path()
        frame.moveTo(x0 - margin, y0 - margin)
        frame.lineTo(x1 + margin, y0 - margin)
        frame.lineTo(x1 + margin, y1 + margin)
        frame.lineTo(x0 - margin, y1 + margin)
        frame.close()
        acc = pathops.op(frame, acc, pathops.PathOp.DIFFERENCE)
        acc.convertConicsToQuads(0.05)
        acc = pathops.simplify(acc, fix_winding=True)

    if acc.bounds is None or len(list(acc.contours)) == 0:
        raise ValueError("Compiled geometry is empty after boolean operations.")
    return acc


def compile_spec(spec: MarkSpec) -> CompiledMark:
    """Compile a validated MarkSpec into normalized vector paths and SVGs."""
    has_layer_fills = any(layer.fill is not None for layer in spec.layers) and not spec.post.invert
    if has_layer_fills:
        acc, parts, fills = compile_layer_parts(
            spec.layers,
            spec.grid,
            spec.unit,
            spec.symmetry,
            prune_slivers=spec.post.prune_slivers,
        )
        if spec.post.corner_radius > 1e-6:
            acc = round_path_corners(acc, spec.post.corner_radius * spec.unit)
            for tid in list(parts.keys()):
                if parts[tid].bounds is not None and len(list(parts[tid].contours)) > 0:
                    parts[tid] = round_path_corners(parts[tid], spec.post.corner_radius * spec.unit)
        if acc.bounds is None or len(list(acc.contours)) == 0:
            raise ValueError("Compiled geometry is empty after boolean operations.")
    else:
        acc = compile_mark_design_path(spec)
        parts = {}
        fills = {}

    min_x, min_y, max_x, max_y = acc.bounds
    w = max(max_x - min_x, 1e-6)
    h = max(max_y - min_y, 1e-6)

    canvas = spec.post.canvas_size
    usable = max(10.0, canvas - 2.0 * spec.post.padding)
    scale = usable / max(w, h)
    cx_src = 0.5 * (min_x + max_x)
    cy_src = 0.5 * (min_y + max_y)
    tx = 0.5 * canvas - scale * cx_src
    ty = 0.5 * canvas - scale * cy_src

    affine = (scale, 0.0, 0.0, scale, tx, ty)
    norm_path = acc.transform(*affine)
    norm_path.convertConicsToQuads(0.05)
    norm_path = pathops.simplify(norm_path, fix_winding=True)

    if spec.post.optical_center:
        draft_d = path_to_svg_d(norm_path, spec.post.precision)
        dx, dy = _compute_optical_nudge(draft_d, canvas, spec.post.padding * 0.45)
        if abs(dx) > 0.5 or abs(dy) > 0.5:
            affine = (scale, 0.0, 0.0, scale, tx + dx, ty + dy)
            norm_path = norm_path.transform(1.0, 0.0, 0.0, 1.0, dx, dy)
            norm_path.convertConicsToQuads(0.05)
            norm_path = pathops.simplify(norm_path, fix_winding=True)

    svg_d = path_to_svg_d(norm_path, spec.post.precision)
    if has_layer_fills:
        rendered_layers: list[tuple[str, str, FillSpec | str]] = []
        for tid, part_path in parts.items():
            if part_path.bounds is None or len(list(part_path.contours)) == 0:
                continue
            norm_part = part_path.transform(*affine)
            norm_part.convertConicsToQuads(0.05)
            norm_part = pathops.simplify(norm_part, fix_winding=True)
            part_d = path_to_svg_d(norm_part, spec.post.precision)
            if part_d:
                eff_fill = fills.get(tid) if fills.get(tid) is not None else spec.post.fill
                rendered_layers.append((tid, part_d, eff_fill))
        svg_markup = render_multi_path_svg_doc(rendered_layers, canvas, title=spec.name)
    else:
        svg_markup = render_svg_doc(svg_d, canvas, fill=spec.post.fill, title=spec.name)
    grid_svg = grid_overlay_svg(spec.grid, spec.unit, affine, canvas)
    overlay_svg_markup = render_svg_doc(
        svg_d,
        canvas,
        fill="#111111",
        background="#ffffff",
        extra_before=grid_svg,
        title=f"{spec.name} (construction grid)",
    )
    contour_count = len(list(norm_path.contours))

    return CompiledMark(
        spec=spec,
        path=norm_path,
        svg_d=svg_d,
        svg_markup=svg_markup,
        overlay_svg_markup=overlay_svg_markup,
        affine=affine,
        contour_count=contour_count,
    )
