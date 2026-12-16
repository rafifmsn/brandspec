"""Comprehensive tests for tamper-proofing, DSL v1.1, batch/audit CLI, and full kit export."""

from __future__ import annotations

from importlib import resources
import io
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

from fontTools.fontBuilder import FontBuilder
from fontTools.otlLib import builder as otl_builder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables import otTables
import numpy as np
from PIL import Image
import pytest

from brandspec import BrandManifest, audit_svg, export_brand_bundle
from brandspec.cli import main
from brandspec.engines.lockup.compiler import compile_lockup
from brandspec.engines.lockup.schema import LockupSpec
from brandspec.engines.mark.compiler import compile_spec
from brandspec.engines.mark.schema import MarkSpec
from brandspec.engines.wordmark.compiler import compile_wordmark
from brandspec.engines.wordmark.schema import WordmarkSpec
from brandspec.inspect import analyze_compiled
from conftest import build_fixture_ttf

ARCHETYPES_DIR = Path(str(resources.files("brandspec").joinpath("engines/mark/archetypes")))
REPO_ROOT = Path(__file__).resolve().parents[1]


def _build_gpos_fixture_ttf(dest: Path, fmt: int = 1) -> Path:
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "A", "V"])
    fb.setupCharacterMap({ord("A"): "A", ord("V"): "V"})

    glyphs = {}
    pen_nd = TTGlyphPen(None)
    pen_nd.moveTo((50, 0))
    pen_nd.lineTo((50, 700))
    pen_nd.lineTo((450, 700))
    pen_nd.lineTo((450, 0))
    pen_nd.closePath()
    glyphs[".notdef"] = pen_nd.glyph()

    pen_a = TTGlyphPen(None)
    pen_a.moveTo((40, 0))
    pen_a.lineTo((300, 720))
    pen_a.lineTo((560, 0))
    pen_a.lineTo((440, 0))
    pen_a.lineTo((300, 420))
    pen_a.lineTo((160, 0))
    pen_a.closePath()
    glyphs["A"] = pen_a.glyph()

    pen_v = TTGlyphPen(None)
    pen_v.moveTo((40, 720))
    pen_v.lineTo((160, 720))
    pen_v.lineTo((300, 200))
    pen_v.lineTo((440, 720))
    pen_v.lineTo((560, 720))
    pen_v.lineTo((300, 0))
    pen_v.closePath()
    glyphs["V"] = pen_v.glyph()

    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({".notdef": (500, 50), "A": (600, 40), "V": (600, 40)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "GposGeom", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()

    glyph_map = fb.font.getReverseGlyphMap()
    if fmt == 1:
        subtable = otl_builder.buildPairPosGlyphsSubtable(
            {("A", "V"): (otl_builder.buildValue({"XAdvance": -180}), None)},
            glyph_map,
        )
    else:
        subtable = otTables.PairPos()
        subtable.Format = 2
        subtable.Coverage = otl_builder.buildCoverage(["A"], glyph_map)
        subtable.ValueFormat1 = 0x0004
        subtable.ValueFormat2 = 0
        cdef1 = otTables.ClassDef()
        cdef1.classDefs = {"A": 1}
        cdef2 = otTables.ClassDef()
        cdef2.classDefs = {"V": 1}
        subtable.ClassDef1 = cdef1
        subtable.ClassDef2 = cdef2
        subtable.Class1Count = 2
        subtable.Class2Count = 2
        zero_rec = otTables.Class2Record()
        zero_rec.Value1 = otl_builder.buildValue({"XAdvance": 0})
        kern_rec = otTables.Class2Record()
        kern_rec.Value1 = otl_builder.buildValue({"XAdvance": -180})
        r0 = otTables.Class1Record()
        r0.Class2Record = [zero_rec, zero_rec]
        r1 = otTables.Class1Record()
        r1.Class2Record = [zero_rec, kern_rec]
        subtable.Class1Record = [r0, r1]

    lookup = otl_builder.buildLookup([subtable])
    lookup_list = otTables.LookupList()
    lookup_list.Lookup = [lookup]
    lookup_list.LookupCount = 1
    gpos_table = otTables.GPOS()
    gpos_table.Version = 0x00010000
    gpos_table.LookupList = lookup_list
    feat = otTables.Feature()
    feat.FeatureParams = None
    feat.LookupListIndex = [0]
    feat.LookupCount = 1
    frec = otTables.FeatureRecord()
    frec.FeatureTag = "kern"
    frec.Feature = feat
    flist = otTables.FeatureList()
    flist.FeatureRecord = [frec]
    flist.FeatureCount = 1
    gpos_table.FeatureList = flist
    slist = otTables.ScriptList()
    slist.ScriptRecord = []
    slist.ScriptCount = 0
    gpos_table.ScriptList = slist

    from fontTools.ttLib import newTable

    gpos = newTable("GPOS")
    gpos.table = gpos_table
    fb.font["GPOS"] = gpos
    fb.save(dest)
    return dest


def test_phase1_xml_escaping_and_schema_guards() -> None:
    spec = MarkSpec.model_validate(
        {
            "name": "A&B <Labs>",
            "concept": "XML escaping test",
            "layers": [
                {
                    "id": "disc",
                    "op": "unite",
                    "shapes": [{"type": "circle", "center": [0, 0], "radius": 3}],
                }
            ],
        }
    )
    compiled = compile_spec(spec)
    root = ET.fromstring(compiled.svg_markup)
    title = root.find("{http://www.w3.org/2000/svg}title")
    assert title is not None and title.text == "A&B <Labs>"
    ET.fromstring(compiled.overlay_svg_markup)

    # Full-circle arc_band with width >= 2*radius must be a solid disc (no pinhole)
    solid_arc = MarkSpec.model_validate(
        {
            "name": "Solid Arc",
            "concept": "Wide full circle arc_band",
            "layers": [
                {
                    "id": "ring",
                    "op": "unite",
                    "shapes": [
                        {
                            "type": "arc_band",
                            "center": [0, 0],
                            "radius": 1.0,
                            "start_deg": 0,
                            "end_deg": 360,
                            "width": 2.4,
                        }
                    ],
                }
            ],
        }
    )
    assert compile_spec(solid_arc).contour_count == 1

    # Duplicate layer IDs
    with pytest.raises(ValueError, match="Duplicate layer id"):
        MarkSpec.model_validate(
            {
                "name": "Dup",
                "concept": "dup",
                "layers": [
                    {"id": "a", "shapes": [{"type": "circle", "radius": 2}]},
                    {"id": "a", "shapes": [{"type": "circle", "radius": 1}]},
                ],
            }
        )

    # Layer 0 cannot subtract
    with pytest.raises(ValueError, match="First layer"):
        MarkSpec.model_validate(
            {
                "name": "BadFirst",
                "concept": "bad",
                "layers": [{"id": "a", "op": "subtract", "shapes": [{"type": "circle", "radius": 2}]}],
            }
        )

    # Unknown halo_target caught at schema validation
    with pytest.raises(ValueError, match="Unknown halo_target"):
        MarkSpec.model_validate(
            {
                "name": "BadTarget",
                "concept": "bad",
                "layers": [
                    {"id": "a", "shapes": [{"type": "circle", "radius": 2}]},
                    {
                        "id": "b",
                        "halo": 0.3,
                        "halo_targets": ["missing"],
                        "shapes": [{"type": "circle", "radius": 1}],
                    },
                ],
            }
        )

    # Padding guard
    with pytest.raises(ValueError, match="padding"):
        MarkSpec.model_validate(
            {
                "name": "BadPad",
                "concept": "bad",
                "layers": [{"id": "a", "shapes": [{"type": "circle", "radius": 2}]}],
                "post": {"canvas_size": 1000, "padding": 460},
            }
        )

    # Shape parameter guards
    with pytest.raises(ValueError, match="inner_radius"):
        MarkSpec.model_validate(
            {
                "name": "BadRing",
                "concept": "bad",
                "layers": [{"id": "a", "shapes": [{"type": "ring", "outer_radius": 2, "inner_radius": 2}]}],
            }
        )
    with pytest.raises(ValueError, match="inner_radius"):
        MarkSpec.model_validate(
            {
                "name": "BadBlades",
                "concept": "bad",
                "layers": [
                    {"id": "a", "shapes": [{"type": "radial_blades", "inner_radius": 3, "outer_radius": 2}]}
                ],
            }
        )
    with pytest.raises(ValueError, match="min_width"):
        MarkSpec.model_validate(
            {
                "name": "BadScreen",
                "concept": "bad",
                "layers": [{"id": "a", "shapes": [{"type": "line_screen", "min_width": 0.6, "max_width": 0.2}]}],
            }
        )


def test_phase1_intersect_and_xor_preserve_halo_targets() -> None:
    spec = MarkSpec.model_validate(
        {
            "name": "Xor Halo",
            "concept": "halo_targets still work after xor and intersect",
            "layers": [
                {"id": "base", "op": "unite", "shapes": [{"type": "rect", "width": 5, "height": 5}]},
                {"id": "cut", "op": "xor", "shapes": [{"type": "circle", "radius": 2}]},
                {"id": "clip", "op": "intersect", "shapes": [{"type": "circle", "radius": 3.5}]},
                {
                    "id": "bar",
                    "op": "unite",
                    "halo": 0.35,
                    "halo_targets": ["base"],
                    "shapes": [{"type": "rect", "width": 1, "height": 6}],
                },
            ],
        }
    )
    compiled = compile_spec(spec)
    assert compiled.contour_count >= 1
    ET.fromstring(compiled.svg_markup)


@pytest.mark.parametrize("gpos_fmt", [1, 2])
def test_phase1_wordmark_gpos_kerning_and_concave_ink_trap(tmp_path: Path, gpos_fmt: int) -> None:
    gpos_font = _build_gpos_fixture_ttf(tmp_path / f"gpos-f{gpos_fmt}.ttf", fmt=gpos_fmt)
    plain_font = build_fixture_ttf(tmp_path / "plain.ttf")

    wm_gpos = compile_wordmark(
        WordmarkSpec.model_validate({"name": "AV&Co", "text": "AV", "font_path": str(gpos_font)})
    )
    wm_plain = compile_wordmark(
        WordmarkSpec.model_validate({"name": "AV&Co", "text": "AV", "font_path": str(plain_font)})
    )
    ET.fromstring(wm_gpos.svg_markup)
    # GPOS kerning (-180 units) must make AV narrower than unkerned AV
    gpos_w = wm_gpos.design_path.bounds[2] - wm_gpos.design_path.bounds[0]
    plain_w = wm_plain.design_path.bounds[2] - wm_plain.design_path.bounds[0]
    assert gpos_w < plain_w - 5.0

    # Concavity-aware ink trap should carve inner crotch of A without chopping off outer top apex
    wm_no_trap = compile_wordmark(
        WordmarkSpec.model_validate({"name": "A", "text": "A", "font_path": str(plain_font)})
    )
    wm_trapped = compile_wordmark(
        WordmarkSpec.model_validate(
            {
                "name": "A",
                "text": "A",
                "font_path": str(plain_font),
                "ink_trap": {"depth_u": 0.16, "width_u": 0.12, "angle_threshold_deg": 75.0},
            }
        )
    )
    assert wm_trapped.svg_d != wm_no_trap.svg_d
    # Outer apex y-min (top of A) must stay intact (not sliced shorter)
    assert abs(wm_trapped.design_path.bounds[1] - wm_no_trap.design_path.bounds[1]) < 1e-2
    assert analyze_compiled(wm_trapped).profile == "wordmark"


def test_phase1_multi_fill_lockup_merges_defs_and_escapes_title(tmp_path: Path) -> None:
    font_file = build_fixture_ttf(tmp_path / "geom.ttf")
    wm_path = tmp_path / "wm.spec.json"
    wm_path.write_text(
        json.dumps({"name": "A&V", "text": "AVI", "font_path": str(font_file)}),
        encoding="utf-8",
    )
    lockup = compile_lockup(
        LockupSpec.model_validate(
            {
                "name": "A&V Lockup",
                "mark_spec": str(ARCHETYPES_DIR / "ribbon-weave.json"),
                "wordmark_spec": str(wm_path),
                "mark_fill": {
                    "type": "linear",
                    "stops": [{"offset": 0, "color": "#111111"}, {"offset": 1, "color": "#2563eb"}],
                },
                "wordmark_fill": {
                    "type": "radial",
                    "stops": [{"offset": 0, "color": "#222222"}, {"offset": 1, "color": "#555555"}],
                },
            }
        ),
        base_dir=tmp_path,
    )
    root = ET.fromstring(lockup.svg_markup)
    defs_nodes = root.findall("{http://www.w3.org/2000/svg}defs")
    assert len(defs_nodes) == 1
    assert analyze_compiled(lockup).profile == "lockup"
    assert analyze_compiled(lockup).passed


def test_phase3_dsl_v11_shapes_transforms_offset_and_layer_fills() -> None:
    spec = MarkSpec.model_validate(
        {
            "name": "DSL v1.1 Showcase",
            "concept": "Squircle, hollow ellipse, tapered curve_path, transform, offset, and multi-fill",
            "unit": 40,
            "layers": [
                {
                    "id": "frame",
                    "op": "unite",
                    "fill": "#111827",
                    "shapes": [
                        {"type": "squircle", "center": [0, 0], "width": 6.0, "height": 6.0, "exponent": 4.5}
                    ],
                },
                {
                    "id": "hole",
                    "op": "subtract",
                    "offset": -0.1,
                    "shapes": [
                        {"type": "squircle", "center": [0, 0], "width": 4.2, "height": 4.2, "exponent": 4.5}
                    ],
                },
                {
                    "id": "orbit",
                    "op": "unite",
                    "halo": 0.3,
                    "fill": {
                        "type": "linear",
                        "angle_deg": 45,
                        "stops": [{"offset": 0.0, "color": "#2563eb"}, {"offset": 1.0, "color": "#06b6d4"}],
                    },
                    "transform": {"skew_x_deg": -10.0, "rotate_deg": 15.0, "pivot": [0, 0]},
                    "shapes": [
                        {
                            "type": "ellipse",
                            "center": [0, 0],
                            "rx": 3.4,
                            "ry": 1.6,
                            "inner_rx": 2.4,
                            "inner_ry": 0.9,
                        }
                    ],
                },
                {
                    "id": "swoosh",
                    "op": "unite",
                    "fill": "#f97316",
                    "shapes": [
                        {
                            "type": "curve_path",
                            "mode": "smooth",
                            "points": [[-2.0, 1.0], [0.0, -0.5], [2.2, -1.4]],
                            "width": 0.9,
                            "end_width": 0.15,
                            "cap": "round",
                        }
                    ],
                },
            ],
            "post": {"canvas_size": 1000, "padding": 100},
        }
    )
    compiled = compile_spec(spec)
    root = ET.fromstring(compiled.svg_markup)
    assert len(root.findall("{http://www.w3.org/2000/svg}defs")) == 1
    paths = list(root.iter("{http://www.w3.org/2000/svg}path"))
    assert len(paths) == 3
    assert analyze_compiled(compiled).ink_ratio > 0.2

    # Post-boolean corner_radius & non-origin symmetry center
    corner_spec = MarkSpec.model_validate(
        {
            "name": "Post Fillet",
            "concept": "Post-boolean corner filleting with non-origin symmetry",
            "layers": [
                {
                    "id": "bar",
                    "op": "unite",
                    "shapes": [{"type": "rect", "center": [1.5, 0], "width": 2.0, "height": 1.0}],
                    "symmetry": {"type": "rotate", "count": 3, "center": [0.5, 0.0]},
                }
            ],
            "post": {"corner_radius": 0.15},
        }
    )
    c_sharp = compile_spec(
        corner_spec.model_copy(update={"post": corner_spec.post.model_copy(update={"corner_radius": 0.0})})
    )
    c_round = compile_spec(corner_spec)
    assert c_round.svg_d != c_sharp.svg_d
    assert "C " in c_round.svg_d or "Q " in c_round.svg_d


def test_phase2_batch_stdin_and_skill_archetype_refs(tmp_path: Path, monkeypatch, capsys) -> None:
    specs_array = [
        json.loads((ARCHETYPES_DIR / "ribbon-weave.json").read_text(encoding="utf-8")),
        json.loads((ARCHETYPES_DIR / "solaris-aperture.json").read_text(encoding="utf-8")),
        {"name": "Broken Spec", "concept": "bad", "layers": [{"id": "x", "op": "subtract", "shapes": []}]},
    ]
    arr_file = tmp_path / "candidates.json"
    arr_file.write_text(json.dumps(specs_array), encoding="utf-8")

    batch_out = tmp_path / "batch-out"
    rc = main(["batch", str(arr_file), "--out-dir", str(batch_out)])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 3
    assert payload["passed_count"] == 2
    assert (batch_out / "contact_sheet.png").is_file()
    assert (batch_out / "batch.json").is_file()
    with Image.open(batch_out / "contact_sheet.png") as img:
        assert img.width > 600 and img.height > 200

    # Stdin build & check
    single_json = (ARCHETYPES_DIR / "ribbon-weave.json").read_text(encoding="utf-8")
    monkeypatch.setattr("sys.stdin", io.StringIO(single_json))
    assert main(["check", "-"]) == 0
    check_out = json.loads(capsys.readouterr().out)
    assert check_out["passed"] is True

    stdin_out = tmp_path / "stdin-build"
    monkeypatch.setattr("sys.stdin", io.StringIO(single_json))
    assert main(["build", "-", "--out-dir", str(stdin_out)]) == 0
    assert (stdin_out / "logo.svg").is_file()

    # Every bundled archetype referenced in SKILL.md must exist
    skill_text = (REPO_ROOT / "skills" / "brandspec" / "SKILL.md").read_text(encoding="utf-8")
    referenced = re.findall(r"`([a-z0-9-]+\.json)`", skill_text)
    for ref in referenced:
        if ref in {
            "spec.json",
            "brand.json",
            "candidates.json",
            "wordmark.spec.json",
            "lockup.spec.json",
            "metrics.json",
            "meta.json",
        }:
            continue
        assert (ARCHETYPES_DIR / ref).is_file(), f"SKILL.md references missing archetype {ref}"


def test_phase4_audit_cli_detects_fake_cutouts_and_verifies_symmetry(tmp_path: Path, capsys) -> None:
    # 1. Clean 3-fold rotational brandspec mark passes audit & symmetry
    tri_spec = MarkSpec.model_validate(
        json.loads((ARCHETYPES_DIR / "miter-triangle.json").read_text(encoding="utf-8"))
    )
    tri_svg = tmp_path / "tri.svg"
    tri_svg.write_text(compile_spec(tri_spec).svg_markup, encoding="utf-8")
    assert main(["audit", str(tri_svg), "--symmetry", "rotate_3", "--strict"]) == 0
    tri_report = json.loads(capsys.readouterr().out)
    assert tri_report["valid_xml"] is True
    assert tri_report["transparency_clean"] is True
    assert tri_report["symmetry_iou"] >= 0.95

    # 2. Fake white cutout on dark shape must be flagged
    fake_svg = tmp_path / "fake.svg"
    fake_svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        '<circle cx="100" cy="100" r="80" fill="#000000"/>'
        '<circle cx="100" cy="100" r="40" fill="#ffffff"/>'
        "</svg>",
        encoding="utf-8",
    )
    assert main(["audit", str(fake_svg), "--strict"]) == 2
    fake_report = json.loads(capsys.readouterr().out)
    assert fake_report["fake_white_cutout"] is True
    assert fake_report["transparency_clean"] is False

    # 3. Opaque background rect + un-outlined text must be flagged
    bg_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        '<rect width="200" height="200" fill="#ffffff"/>'
        '<rect x="40" y="40" width="120" height="120" fill="#111111"/>'
        '<text x="50" y="100">ACME</text>'
        "</svg>"
    )
    bg_report = audit_svg(bg_svg)
    assert bg_report.opaque_background_fill is True
    assert bg_report.has_text_element is True
    assert bg_report.passed is False

    # 4. Asymmetric SVG fails mirror_x check
    asym_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        '<rect x="30" y="30" width="50" height="140" fill="#111111"/>'
        '<rect x="80" y="120" width="90" height="50" fill="#111111"/>'
        "</svg>"
    )
    asym_report = audit_svg(asym_svg, symmetry="mirror_x")
    assert asym_report.symmetry_iou is not None and asym_report.symmetry_iou < 0.85
    assert asym_report.passed is False


def test_production_kit_export_full_folders_icons_pattern_and_lockup_only(tmp_path: Path) -> None:
    font_file = build_fixture_ttf(tmp_path / "fonts" / "brand.ttf")

    # Multi-fill mark so color variant PNGs & SVGs are also verified
    mark_path = tmp_path / "mark.spec.json"
    mark_path.write_text(
        json.dumps(
            {
                "name": "A&B Mark",
                "concept": "Two-tone square mark",
                "layers": [
                    {
                        "id": "outer",
                        "op": "unite",
                        "fill": "#111827",
                        "shapes": [{"type": "squircle", "width": 5, "height": 5}],
                    },
                    {
                        "id": "window",
                        "op": "subtract",
                        "shapes": [{"type": "squircle", "width": 3.4, "height": 3.4}],
                    },
                    {
                        "id": "inner",
                        "op": "unite",
                        "halo": 0.35,
                        "fill": "#2563eb",
                        "shapes": [{"type": "circle", "radius": 1.1}],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    wm_path = tmp_path / "wm.spec.json"
    wm_path.write_text(
        json.dumps({"name": "A&B Wordmark", "text": "AVI", "font_path": str(font_file)}),
        encoding="utf-8",
    )

    lockup_h_path = tmp_path / "lockup-h.spec.json"
    lockup_h_path.write_text(
        json.dumps(
            {
                "name": "A&B Horiz",
                "mark_spec": str(mark_path),
                "wordmark_spec": str(wm_path),
                "layout": "horizontal",
            }
        ),
        encoding="utf-8",
    )

    icons_path = tmp_path / "icons.spec.json"
    icons_path.write_text(
        json.dumps(
            {
                "name": "A&B Icons",
                "inherits_mark": str(mark_path),
                "icons": [
                    {
                        "id": "plus",
                        "layers": [
                            {
                                "id": "bars",
                                "shapes": [
                                    {"type": "rect", "width": 14, "height": 2},
                                    {"type": "rect", "width": 2, "height": 14},
                                ],
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    pattern_path = tmp_path / "pattern.spec.json"
    pattern_path.write_text(
        json.dumps(
            {
                "name": "A&B Grid",
                "tile_width": 4,
                "tile_height": 4,
                "layers": [{"id": "dot", "shapes": [{"type": "circle", "radius": 0.8}]}],
            }
        ),
        encoding="utf-8",
    )

    manifest_path = tmp_path / "brand.json"
    manifest_path.write_text(
        json.dumps(
            {
                "name": "A&B Studio",
                "tagline": "Deterministic brand geometry",
                "mark": str(mark_path),
                "wordmark": str(wm_path),
                "lockups": {"horizontal": str(lockup_h_path)},
                "icons": str(icons_path),
                "pattern": str(pattern_path),
                "png_widths": [256],
                "jpg_widths": [256],
            }
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "prod-kit"
    zip_path = tmp_path / "prod-kit.zip"
    assert main(["export", str(manifest_path), "--out-dir", str(out_dir), "--zip", str(zip_path)]) == 0

    expected_files = [
        "svg/mark/mark-dark.svg",
        "svg/mark/mark-light.svg",
        "svg/mark/mark-mono.svg",
        "svg/mark/mark-color.svg",
        "png/mark/mark-dark-256w.png",
        "png/mark/mark-light-256w.png",
        "png/mark/mark-color-256w.png",
        "jpg/mark/mark-on-light-256w.jpg",
        "jpg/mark/mark-on-dark-256w.jpg",
        "svg/wordmark/wordmark-dark.svg",
        "svg/lockup/lockup-horizontal-dark.svg",
        "svg/icons/plus.svg",
        "png/icons/icons-sheet.png",
        "svg/pattern/tile.svg",
        "svg/pattern/pattern.svg",
        "web/favicon.svg",
        "web/favicon.ico",
        "web/apple-touch-icon.png",
        "web/icon-192.png",
        "web/icon-512.png",
        "web/icon-maskable-512.png",
        "web/og-card.png",
        "web/tokens.css",
        "source/brand.json",
        "source/specs/icons.spec.json",
        "source/specs/pattern.spec.json",
        "source/fonts/brand.ttf",
    ]
    for rel in expected_files:
        assert (out_dir / rel).is_file(), f"Missing exported file: {rel}"

    # Every emitted SVG must be valid XML (no double-escaping or malformed '&')
    for svg_file in out_dir.rglob("*.svg"):
        text = svg_file.read_text(encoding="utf-8")
        root = ET.fromstring(text)
        title_el = root.find("{http://www.w3.org/2000/svg}title")
        if title_el is not None and title_el.text:
            assert "&amp;" not in title_el.text, f"Double-escaped title in {svg_file}: {title_el.text}"

    # Mark SVG passes full production audit
    mark_audit = audit_svg((out_dir / "svg/mark/mark-dark.svg").read_text(encoding="utf-8"))
    assert mark_audit.passed, f"Exported mark failed audit: {mark_audit}"

    # OG card has actual rendered wordmark/text pixels in right half
    with Image.open(out_dir / "web/og-card.png") as og_img:
        assert og_img.size == (1200, 630)
        right_half = np.asarray(og_img.convert("RGB"))[:, 450:1100, :]
        # Must contain bright foreground pixels from vector wordmark + tagline
        assert np.any(right_half > 180)

    # Offline round-trip rebuild from source/brand.json reproduces icons & pattern too
    repro_dir = tmp_path / "repro-kit"
    assert main(["export", str(out_dir / "source/brand.json"), "--out-dir", str(repro_dir)]) == 0
    assert (repro_dir / "svg/icons/plus.svg").is_file()
    assert (repro_dir / "svg/pattern/pattern.svg").is_file()
    assert (repro_dir / "web/og-card.png").is_file()

    # Lockup-only manifest still generates complete web/ assets
    lockup_only_manifest = BrandManifest.model_validate(
        {"name": "Lockup Only", "lockups": {"primary": str(lockup_h_path)}, "png_widths": [256], "jpg_widths": [256]}
    )
    mem_zip = export_brand_bundle(lockup_only_manifest, base_dir=tmp_path)
    assert isinstance(mem_zip, bytes)
    with zipfile.ZipFile(io.BytesIO(mem_zip)) as zf:
        names = set(zf.namelist())
        assert "web/favicon.svg" in names
        assert "web/favicon.ico" in names
        assert "web/og-card.png" in names
