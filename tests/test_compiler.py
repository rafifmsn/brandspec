"""Determinism, schema, and archetype compilation tests for brandspec."""

from __future__ import annotations

from importlib import resources
import json
from pathlib import Path

import pathops
import pytest

from brandspec.core.paths import dilate_path
from brandspec.engines.mark.compiler import compile_spec
from brandspec.engines.mark.schema import MarkSpec
from brandspec.inspect import analyze_compiled

ARCHETYPES_DIR = Path(str(resources.files("brandspec").joinpath("engines/mark/archetypes")))


def test_all_archetypes_compile_deterministically() -> None:
    files = sorted(ARCHETYPES_DIR.glob("*.json"))
    assert len(files) >= 8

    for spec_file in files:
        raw = json.loads(spec_file.read_text(encoding="utf-8"))
        spec = MarkSpec.model_validate(raw)

        first = compile_spec(spec)
        second = compile_spec(spec)

        assert first.svg_markup == second.svg_markup, f"Non-deterministic SVG for {spec_file.name}"
        assert len(first.svg_d) > 20

        metrics = analyze_compiled(first)
        assert metrics.ink_ratio > 0.1
        assert metrics.tiny_island_count == 0, f"Slivers detected in {spec_file.name}: {metrics}"
        assert metrics.passed, f"Metrics failed for {spec_file.name}: {metrics}"


def test_halo_carves_uniform_clearance() -> None:
    spec = MarkSpec.model_validate(
        {
            "name": "Halo Test",
            "concept": "Crossing bars with halo",
            "unit": 40,
            "layers": [
                {
                    "id": "back",
                    "op": "unite",
                    "shapes": [{"type": "rect", "center": [0, 0], "width": 6, "height": 1}],
                },
                {
                    "id": "front",
                    "op": "unite",
                    "halo": 0.4,
                    "shapes": [{"type": "rect", "center": [0, 0], "width": 1, "height": 6}],
                },
            ],
        }
    )
    compiled = compile_spec(spec)
    metrics = analyze_compiled(compiled)
    assert metrics.island_count == 3
    assert metrics.passed


def test_halo_targets_scopes_clearance_without_self_cut() -> None:
    spec = MarkSpec.model_validate(
        {
            "name": "Scoped Halo Test",
            "concept": "Overpass carves only crossing band without cutting base bar",
            "unit": 40,
            "layers": [
                {
                    "id": "base-bar",
                    "op": "unite",
                    "shapes": [{"type": "rect", "center": [0, 0], "width": 6, "height": 1}],
                },
                {
                    "id": "cross-bar",
                    "op": "unite",
                    "halo": 0.4,
                    "shapes": [{"type": "rect", "center": [0, 0], "width": 1, "height": 6}],
                },
                {
                    "id": "overpass",
                    "op": "unite",
                    "halo": 0.4,
                    "halo_targets": ["cross-bar"],
                    "shapes": [{"type": "rect", "center": [0, 0], "width": 2.4, "height": 1}],
                },
            ],
        }
    )
    compiled = compile_spec(spec)
    metrics = analyze_compiled(compiled)
    assert metrics.island_count == 3
    assert metrics.passed


def _angular_weave_spec(halo_join: str | None = None, halo_cap: str | None = None) -> MarkSpec:
    foreground: dict = {
        "id": "front-angle",
        "op": "unite",
        "halo": 0.4,
        "shapes": [
            {
                "type": "grid_path",
                "points": [[-2.0, -2.0], [0.0, 0.0], [2.0, -1.0]],
                "closed": False,
                "width": 1.0,
                "cap": "butt",
                "join": "miter",
            }
        ],
    }
    if halo_join is not None:
        foreground["halo_join"] = halo_join
    if halo_cap is not None:
        foreground["halo_cap"] = halo_cap

    return MarkSpec.model_validate(
        {
            "name": "Angular Weave Test",
            "concept": "Sharp isometric crossing grid_path weave",
            "unit": 40,
            "grid": {"type": "isometric", "divisions": 8},
            "layers": [
                {
                    "id": "back-bar",
                    "op": "unite",
                    "shapes": [
                        {
                            "type": "grid_path",
                            "points": [[-3.0, 0.0], [3.0, 0.0]],
                            "closed": False,
                            "width": 1.0,
                            "cap": "butt",
                            "join": "miter",
                        }
                    ],
                },
                foreground,
            ],
        }
    )


def test_halo_join_miter_preserves_sharp_channels() -> None:
    miter_compiled = compile_spec(_angular_weave_spec(halo_join="miter"))
    round_compiled = compile_spec(_angular_weave_spec(halo_join="round"))

    miter_metrics = analyze_compiled(miter_compiled)
    assert miter_metrics.passed, f"Metrics failed for miter halo: {miter_metrics}"
    assert miter_compiled.svg_d != round_compiled.svg_d
    assert "Q " not in miter_compiled.svg_d and "C " not in miter_compiled.svg_d
    assert "Q " in round_compiled.svg_d or "C " in round_compiled.svg_d


def test_halo_join_defaults_to_round() -> None:
    default_compiled = compile_spec(_angular_weave_spec())
    explicit_round = compile_spec(_angular_weave_spec(halo_join="round", halo_cap="round"))

    assert default_compiled.svg_markup == explicit_round.svg_markup


def test_halo_join_applies_to_subtract_layer() -> None:
    def make_subtract_spec(halo_join: str) -> MarkSpec:
        return MarkSpec.model_validate(
            {
                "name": "Subtract Halo Test",
                "concept": "Dilated miter subtraction mask",
                "unit": 40,
                "layers": [
                    {
                        "id": "block",
                        "op": "unite",
                        "shapes": [{"type": "rect", "center": [0, 0], "width": 6, "height": 4}],
                    },
                    {
                        "id": "notch",
                        "op": "subtract",
                        "halo": 0.4,
                        "halo_join": halo_join,
                        "shapes": [
                            {
                                "type": "grid_path",
                                "points": [[-1.5, -2.5], [0.0, 0.0], [1.5, -2.5]],
                                "closed": False,
                                "width": 0.8,
                                "cap": "butt",
                                "join": "miter",
                            }
                        ],
                    },
                ],
            }
        )

    miter_compiled = compile_spec(make_subtract_spec("miter"))
    round_compiled = compile_spec(make_subtract_spec("round"))

    assert analyze_compiled(miter_compiled).passed
    assert miter_compiled.svg_d != round_compiled.svg_d
    assert "Q " not in miter_compiled.svg_d and "C " not in miter_compiled.svg_d


def test_dilate_path_edge_cases() -> None:
    open_path = pathops.Path()
    open_path.moveTo(0.0, 0.0)
    open_path.lineTo(40.0, 0.0)
    open_path.lineTo(40.0, 40.0)

    assert dilate_path(open_path, 0.0, join="miter", cap="square") is open_path

    bevel_square = dilate_path(open_path, 10.0, join="bevel", cap="square")
    round_butt = dilate_path(open_path, 10.0, join="round", cap="butt")
    assert bevel_square.bounds is not None
    assert round_butt.bounds is not None
    assert bevel_square.bounds != round_butt.bounds

    with pytest.raises(ValueError, match="halo join"):
        dilate_path(open_path, 10.0, join="invalid")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="halo cap"):
        dilate_path(open_path, 10.0, cap="invalid")  # type: ignore[arg-type]


def test_solid_and_gradient_fills_compile_deterministically() -> None:
    base = {
        "name": "Fill Test",
        "concept": "Color and gradient fill check",
        "unit": 40,
        "layers": [
            {
                "id": "disc",
                "op": "unite",
                "shapes": [{"type": "ring", "center": [0, 0], "outer_radius": 3, "inner_radius": 1.5}],
            }
        ],
    }

    light_spec = MarkSpec.model_validate({**base, "post": {"fill": "#f5f5f5"}})
    light_compiled = compile_spec(light_spec)
    assert 'fill="#f5f5f5"' in light_compiled.svg_markup
    light_metrics = analyze_compiled(light_compiled)
    assert light_metrics.passed
    assert light_metrics.ink_ratio > 0.5

    grad_spec = MarkSpec.model_validate(
        {
            **base,
            "post": {
                "fill": {
                    "type": "linear",
                    "angle_deg": 45,
                    "stops": [
                        {"offset": 0.0, "color": "#112233"},
                        {"offset": 1.0, "color": "#44aaff"},
                    ],
                }
            },
        }
    )
    first = compile_spec(grad_spec)
    second = compile_spec(grad_spec)
    assert first.svg_markup == second.svg_markup
    assert '<linearGradient id="brand-fill"' in first.svg_markup
    assert 'fill="url(#brand-fill)"' in first.svg_markup
    assert analyze_compiled(first).passed

    radial_spec = MarkSpec.model_validate(
        {
            **base,
            "post": {
                "fill": {
                    "type": "radial",
                    "stops": [
                        {"offset": 0.0, "color": "#ff0055"},
                        {"offset": 1.0, "color": "#110022"},
                    ],
                }
            },
        }
    )
    radial_compiled = compile_spec(radial_spec)
    assert '<radialGradient id="brand-fill"' in radial_compiled.svg_markup


def test_multi_layer_svg_emits_data_layer_ids() -> None:
    spec = MarkSpec.model_validate(
        {
            "name": "Layered Mark",
            "concept": "Two colored bars with halo clearance",
            "unit": 40,
            "layers": [
                {
                    "id": "base-bar",
                    "op": "unite",
                    "fill": "#0ea5e9",
                    "shapes": [{"type": "rect", "center": [0, 0], "width": 6, "height": 1.2}],
                },
                {
                    "id": "top-bar",
                    "op": "unite",
                    "halo": 0.35,
                    "fill": {
                        "type": "linear",
                        "angle_deg": 45,
                        "stops": [
                            {"offset": 0.0, "color": "#6366f1"},
                            {"offset": 1.0, "color": "#ec4899"},
                        ],
                    },
                    "shapes": [{"type": "rect", "center": [0, 0], "width": 1.2, "height": 6}],
                },
            ],
        }
    )
    compiled = compile_spec(spec)
    assert 'data-layer-id="base-bar"' in compiled.svg_markup
    assert 'data-layer-id="top-bar"' in compiled.svg_markup
    assert analyze_compiled(compiled).passed


def test_boolean_sliver_pruning_removes_halo_corner_specks_and_preserves_dots() -> None:
    raw_spec = {
        "name": "Halo Sliver Repro",
        "concept": "Bar with slight protrusion past a halo carve that leaves a tiny corner speck",
        "unit": 40,
        "layers": [
            {
                "id": "base",
                "op": "unite",
                "shapes": [{"type": "rect", "center": [0, 0], "width": 6.0, "height": 1.2}],
            },
            {
                "id": "cutter",
                "op": "unite",
                "halo": 0.35,
                "halo_join": "miter",
                "shapes": [{"type": "rect", "center": [2.25, 0.32], "width": 0.72, "height": 3.4}],
            },
        ],
    }

    unpruned = compile_spec(MarkSpec.model_validate({**raw_spec, "post": {"prune_slivers": False}}))
    pruned = compile_spec(MarkSpec.model_validate({**raw_spec, "post": {"prune_slivers": True}}))

    unpruned_metrics = analyze_compiled(unpruned)
    pruned_metrics = analyze_compiled(pruned)

    assert unpruned.contour_count > pruned.contour_count
    assert pruned_metrics.tiny_island_count == 0
    assert pruned_metrics.passed

    intentional_dot_spec = MarkSpec.model_validate(
        {
            "name": "Intentional Accent Dot",
            "concept": "Frame plus small intentional circle dot with unrelated notch cut",
            "unit": 40,
            "layers": [
                {
                    "id": "stem-and-dot",
                    "op": "unite",
                    "shapes": [
                        {"type": "ring", "center": [0, 0], "outer_radius": 2.4, "inner_radius": 1.3},
                        {"type": "circle", "center": [2.8, -2.0], "radius": 0.35},
                    ],
                },
                {
                    "id": "notch",
                    "op": "subtract",
                    "shapes": [{"type": "rect", "center": [0, 2.0], "width": 1.0, "height": 1.4}],
                },
            ],
        }
    )
    dot_compiled = compile_spec(intentional_dot_spec)
    dot_metrics = analyze_compiled(dot_compiled)
    assert dot_metrics.island_count == 2
    assert dot_metrics.tiny_island_count == 0
    assert dot_metrics.passed
