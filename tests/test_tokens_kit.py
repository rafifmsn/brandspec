"""Tests for tokens contrast audit, palette extraction, and kit export."""

from __future__ import annotations

from importlib import resources
import json
from pathlib import Path

import numpy as np
from PIL import Image

import io
import zipfile

from brandspec import BrandManifest, export_brand_bundle
from brandspec.cli import main
from conftest import build_fixture_ttf

ARCHETYPES_DIR = Path(str(resources.files("brandspec").joinpath("engines/mark/archetypes")))


def test_contrast_audit_flags_low_contrast_pair(tmp_path: Path) -> None:
    good_tokens = tmp_path / "good.tokens.spec.json"
    good_tokens.write_text(
        json.dumps(
            {
                "name": "Good",
                "bg_canvas": "#0b0c0e",
                "bg_surface": "#121316",
                "border": "#26282e",
                "text_primary": "#f3f4f6",
                "text_secondary": "#d1d5db",
                "mark_light": "#111111",
                "mark_dark": "#f3f4f6",
            }
        ),
        encoding="utf-8",
    )
    assert main(["tokens", "check", str(good_tokens)]) == 0

    bad_tokens = tmp_path / "bad.tokens.spec.json"
    bad_tokens.write_text(
        json.dumps(
            {
                "name": "Low Contrast",
                "bg_canvas": "#121316",
                "bg_surface": "#181a1f",
                "border": "#26282e",
                "text_primary": "#26282e",
                "text_secondary": "#2f3239",
                "mark_light": "#e5e7eb",
                "mark_dark": "#1f2228",
            }
        ),
        encoding="utf-8",
    )
    assert main(["tokens", "check", str(bad_tokens)]) == 2


def test_palette_extract_returns_deterministic_hex_tokens(tmp_path: Path) -> None:
    color_img = tmp_path / "brand-ref.png"
    arr = np.zeros((48, 48, 3), dtype=np.uint8)
    arr[:24, :24] = [15, 18, 24]
    arr[:24, 24:] = [240, 244, 248]
    arr[24:, :24] = [30, 90, 200]
    arr[24:, 24:] = [180, 184, 190]
    Image.fromarray(arr, mode="RGB").save(color_img)

    out_a = tmp_path / "a.tokens.spec.json"
    out_b = tmp_path / "b.tokens.spec.json"
    assert main(["palette", "extract", str(color_img), "--colors", "4", "--out", str(out_a)]) == 0
    assert main(["palette", "extract", str(color_img), "--colors", "4", "--out", str(out_b)]) == 0
    assert out_a.read_text(encoding="utf-8") == out_b.read_text(encoding="utf-8")
    assert main(["tokens", "check", str(out_a)]) == 0

    gray_img = tmp_path / "gray.png"
    gray_arr = np.zeros((32, 32, 3), dtype=np.uint8)
    gray_arr[:16, :] = [20, 20, 20]
    gray_arr[16:, :] = [235, 235, 235]
    Image.fromarray(gray_arr, mode="RGB").save(gray_img)
    gray_out = tmp_path / "gray.tokens.spec.json"
    assert main(["palette", "extract", str(gray_img), "--colors", "4", "--out", str(gray_out)]) == 0
    gray_data = json.loads(gray_out.read_text(encoding="utf-8"))
    assert gray_data["accent"] is None
    assert main(["tokens", "check", str(gray_out)]) == 0


def test_kit_export_generates_structured_svg_png_jpg_web_and_source(tmp_path: Path) -> None:
    tokens_path = tmp_path / "tokens.spec.json"
    tokens_path.write_text(
        json.dumps(
            {
                "name": "Ribbon",
                "bg_canvas": "#0b0c0e",
                "bg_surface": "#121316",
                "border": "#26282e",
                "text_primary": "#f3f4f6",
                "text_secondary": "#d1d5db",
                "mark_light": "#111111",
                "mark_dark": "#ffffff",
                "accent": "#60a5fa",
            }
        ),
        encoding="utf-8",
    )

    kit_spec_path = tmp_path / "kit.spec.json"
    kit_spec_path.write_text(
        json.dumps(
            {
                "brand_name": "Ribbon Studio",
                "tagline": "Deterministic brand geometry",
                "mark_spec": str(ARCHETYPES_DIR / "ribbon-weave.json"),
                "tokens_spec": str(tokens_path),
                "pwa_padding": 0.25,
            }
        ),
        encoding="utf-8",
    )

    kit_out = tmp_path / "kit-out"
    assert main(["kit", "build", str(kit_spec_path), "--out-dir", str(kit_out)]) == 0

    for rel in (
        "svg/mark/mark-dark.svg",
        "svg/mark/mark-light.svg",
        "svg/mark/mark-mono.svg",
        "png/mark/mark-dark-512w.png",
        "png/mark/mark-light-1024w.png",
        "jpg/mark/mark-on-light-1024w.jpg",
        "jpg/mark/mark-on-dark-1024w.jpg",
        "web/favicon.ico",
        "web/favicon.svg",
        "web/apple-touch-icon.png",
        "web/icon-192.png",
        "web/icon-512.png",
        "web/icon-maskable-512.png",
        "web/og-card.png",
        "web/tokens.css",
        "source/brand.json",
        "source/specs/mark.spec.json",
        "source/specs/tokens.spec.json",
    ):
        assert (kit_out / rel).is_file(), f"Missing {rel}"

    with Image.open(kit_out / "png/mark/mark-dark-512w.png") as png_img:
        assert png_img.mode == "RGBA"
        assert png_img.size == (512, 512)
        assert png_img.getpixel((0, 0))[3] == 0
    with Image.open(kit_out / "jpg/mark/mark-on-light-1024w.jpg") as jpg_light:
        assert jpg_light.format == "JPEG"
        assert jpg_light.size == (1024, 1024)
        assert jpg_light.getpixel((0, 0)) == (255, 255, 255)
    with Image.open(kit_out / "web/favicon.ico") as ico:
        assert ico.format == "ICO"
    with Image.open(kit_out / "web/icon-192.png") as p192:
        assert p192.size == (192, 192)
    with Image.open(kit_out / "web/icon-maskable-512.png") as maskable:
        assert maskable.size == (512, 512)
        arr = np.asarray(maskable.convert("RGB"))
        bg = arr[0, 0]
        assert np.all(arr[:100, :] == bg)
    with Image.open(kit_out / "web/og-card.png") as og:
        assert og.size == (1200, 630)

    css = (kit_out / "web/tokens.css").read_text(encoding="utf-8")
    assert "--brand-bg-canvas: #0b0c0e;" in css
    assert "--brand-accent: #60a5fa;" in css


def test_brand_manifest_export_zip_fonts_and_offline_repro(tmp_path: Path) -> None:
    font_file = build_fixture_ttf(tmp_path / "ext-fonts" / "custom-geom.ttf")
    wm_spec_path = tmp_path / "wordmark.spec.json"
    wm_spec_path.write_text(
        json.dumps({"name": "Avi", "text": "AVI", "font_path": str(font_file), "unit": 40.0}),
        encoding="utf-8",
    )
    lockup_path = tmp_path / "lockup-horiz.spec.json"
    lockup_path.write_text(
        json.dumps(
            {
                "name": "Avi Horizontal",
                "mark_spec": str(ARCHETYPES_DIR / "ribbon-weave.json"),
                "wordmark_spec": str(wm_spec_path),
                "layout": "horizontal",
            }
        ),
        encoding="utf-8",
    )
    manifest_path = tmp_path / "brand.json"
    manifest_path.write_text(
        json.dumps(
            {
                "name": "Avi Brand",
                "mark": str(ARCHETYPES_DIR / "ribbon-weave.json"),
                "wordmark": str(wm_spec_path),
                "lockups": {"horizontal": str(lockup_path)},
                "png_widths": [512],
                "jpg_widths": [512],
            }
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "bundle"
    zip_path = tmp_path / "avi-brand.zip"
    assert main(["export", str(manifest_path), "--out-dir", str(out_dir), "--zip", str(zip_path)]) == 0
    assert zip_path.is_file()
    assert (out_dir / "source/fonts/custom-geom.ttf").is_file()
    assert (out_dir / "source/fonts/manifest.json").is_file()

    with Image.open(out_dir / "png/lockup/lockup-horizontal-dark-512w.png") as lockup_png:
        assert lockup_png.width == 512
        assert lockup_png.height < lockup_png.width

    manifest = BrandManifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))
    mem_zip = export_brand_bundle(manifest, base_dir=tmp_path)
    assert isinstance(mem_zip, bytes)
    assert mem_zip == zip_path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(mem_zip)) as zf:
        names = set(zf.namelist())
        assert "source/fonts/custom-geom.ttf" in names
        assert "svg/lockup/lockup-horizontal-dark.svg" in names
        assert "jpg/lockup/lockup-horizontal-on-dark-512w.jpg" in names

    # Delete original external font and prove source/brand.json reproduces offline
    font_file.unlink()
    repro_dir = tmp_path / "repro"
    assert main(["export", str(out_dir / "source/brand.json"), "--out-dir", str(repro_dir)]) == 0
    assert (repro_dir / "svg/lockup/lockup-horizontal-dark.svg").is_file()

    # Verify --no-fonts omits source/fonts
    no_fonts_zip = tmp_path / "no-fonts.zip"
    assert main(["export", str(out_dir / "source/brand.json"), "--zip", str(no_fonts_zip), "--no-fonts"]) == 0
    with zipfile.ZipFile(no_fonts_zip) as zf:
        assert not any(n.startswith("source/fonts/") for n in zf.namelist())


def test_og_card_borderless_centered_variants_and_contrast_fallback(tmp_path: Path) -> None:
    from brandspec import build_brand_bundle

    # 1. Mark-only monochrome: flat bg_canvas, no container border, centered mark only
    mark_only_manifest = BrandManifest(
        name="Aero Wing",
        tagline="Twin parallel swept aerodynamic crescent wings",
        mark=str(ARCHETYPES_DIR / "ribbon-weave.json"),
    )
    files_a = build_brand_bundle(mark_only_manifest, base_dir=tmp_path)
    files_b = build_brand_bundle(mark_only_manifest, base_dir=tmp_path)
    assert files_a["web/og-card.png"] == files_b["web/og-card.png"]

    with Image.open(io.BytesIO(files_a["web/og-card.png"])) as og:
        assert og.size == (1200, 630)
        arr = np.asarray(og.convert("RGB"))
        bg = arr[0, 0]
        assert tuple(int(c) for c in bg) == (11, 12, 14)
        # Flat borderless backdrop across outer margins (no inset border at margin=48)
        assert np.all(arr[:80, :] == bg)
        assert np.all(arr[-80:, :] == bg)
        # Bright mark ink is centered horizontally (no right-aligned Pillow text)
        ink_mask = arr.max(axis=2) > 160
        ys, xs = np.nonzero(ink_mask)
        assert len(xs) > 5000
        assert abs(float(xs.mean()) - 600.0) < 25.0
        assert abs(float(ys.mean()) - 315.0) < 25.0
        assert int(xs.max()) < 950

    # 2. Wordmark-only manifest emits centered web/og-card.png
    font_file = build_fixture_ttf(tmp_path / "wm-font.ttf")
    wm_path = tmp_path / "wordmark.spec.json"
    wm_path.write_text(
        json.dumps({"name": "Avi", "text": "AVI", "font_path": str(font_file), "unit": 40.0}),
        encoding="utf-8",
    )
    wm_only_manifest = BrandManifest(name="Avi", wordmark=str(wm_path))
    wm_files = build_brand_bundle(wm_only_manifest, base_dir=tmp_path)
    assert "web/og-card.png" in wm_files
    with Image.open(io.BytesIO(wm_files["web/og-card.png"])) as wm_og:
        assert wm_og.size == (1200, 630)
        wm_arr = np.asarray(wm_og.convert("RGB"))
        ys, xs = np.nonzero(wm_arr.max(axis=2) > 160)
        assert len(xs) > 1000
        assert abs(float(xs.mean()) - 600.0) < 35.0

    # 3. Mark + wordmark (without explicit lockup) emits balanced centered pair
    pair_manifest = BrandManifest(
        name="Avi",
        mark=str(ARCHETYPES_DIR / "ribbon-weave.json"),
        wordmark=str(wm_path),
    )
    pair_files = build_brand_bundle(pair_manifest, base_dir=tmp_path)
    with Image.open(io.BytesIO(pair_files["web/og-card.png"])) as pair_og:
        assert pair_og.size == (1200, 630)
        pair_arr = np.asarray(pair_og.convert("RGB"))
        ys, xs = np.nonzero(pair_arr.max(axis=2) > 160)
        assert xs.min() < 500 and xs.max() > 700
        bbox_cx = 0.5 * (int(xs.min()) + int(xs.max()))
        bbox_cy = 0.5 * (int(ys.min()) + int(ys.max()))
        assert abs(bbox_cx - 600.0) <= 3.0
        assert abs(bbox_cy - 315.0) <= 3.0

    # 4. Bright gradient mark keeps real color on flat dark bg_canvas
    grad_spec = json.loads((ARCHETYPES_DIR / "ribbon-weave.json").read_text(encoding="utf-8"))
    grad_spec["post"]["fill"] = {
        "type": "linear",
        "angle_deg": 135,
        "stops": [{"offset": 0.0, "color": "#38bdf8"}, {"offset": 1.0, "color": "#818cf8"}],
    }
    grad_path = tmp_path / "grad-mark.spec.json"
    grad_path.write_text(json.dumps(grad_spec), encoding="utf-8")
    grad_files = build_brand_bundle(BrandManifest(name="Grad", mark=str(grad_path)), base_dir=tmp_path)
    with Image.open(io.BytesIO(grad_files["web/og-card.png"])) as grad_og:
        g_arr = np.asarray(grad_og.convert("RGB"))
        assert tuple(int(c) for c in g_arr[0, 0]) == (11, 12, 14)
        assert int(g_arr[:, :, 2].max()) > 220

    # 5. Dark solid brand color falls back to light monochrome ink on flat dark bg_canvas
    dark_spec = json.loads((ARCHETYPES_DIR / "ribbon-weave.json").read_text(encoding="utf-8"))
    dark_spec["post"]["fill"] = "#1e293b"
    dark_path = tmp_path / "dark-mark.spec.json"
    dark_path.write_text(json.dumps(dark_spec), encoding="utf-8")
    dark_files = build_brand_bundle(BrandManifest(name="Slate", mark=str(dark_path)), base_dir=tmp_path)
    with Image.open(io.BytesIO(dark_files["web/og-card.png"])) as dark_og:
        d_arr = np.asarray(dark_og.convert("RGB"))
        assert tuple(int(c) for c in d_arr[0, 0]) == (11, 12, 14)
        assert int(d_arr.max()) > 220

    # 6. Explicit light bg_canvas in tokens uses flat light backdrop with dark ink
    light_tokens = tmp_path / "light.tokens.spec.json"
    light_tokens.write_text(json.dumps({"name": "Light", "bg_canvas": "#ffffff"}), encoding="utf-8")
    light_files = build_brand_bundle(
        BrandManifest(
            name="Light Brand",
            mark=str(ARCHETYPES_DIR / "ribbon-weave.json"),
            tokens=str(light_tokens),
        ),
        base_dir=tmp_path,
    )
    with Image.open(io.BytesIO(light_files["web/og-card.png"])) as light_og:
        l_arr = np.asarray(light_og.convert("RGB"))
        assert tuple(int(c) for c in l_arr[0, 0]) == (255, 255, 255)
        assert int(l_arr.min()) < 40
