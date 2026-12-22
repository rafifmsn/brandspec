"""Deterministic manifest-driven brand bundle exporter (folder and ZIP)."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image
import resvg_py

from ...core.paths import render_svg_doc
from ..icons.compiler import compile_icon_set
from ..icons.schema import IconSetSpec
from ..lockup.compiler import compile_lockup
from ..lockup.schema import LockupSpec
from ..mark.compiler import compile_spec
from ..mark.schema import MarkSpec
from ..pattern.compiler import compile_pattern
from ..pattern.schema import PatternSpec
from ..tokens.contrast import relative_luminance
from ..tokens.schema import TokensSpec
from ..wordmark.compiler import compile_wordmark
from ..wordmark.schema import WordmarkSpec
from .schema import BrandManifest, KitSpec


def _resolve_rel(base_dir: Path, raw_path: str) -> Path:
    p = Path(raw_path).expanduser()
    return p if p.is_absolute() else (base_dir / p)


def _rasterize_rgba(svg_text: str, width: int, height: int) -> Image.Image:
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_text, width=width, height=height)
    return Image.open(io.BytesIO(png_bytes)).convert("RGBA")


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _jpg_bytes(svg_text: str, width: int, height: int, bg_hex: str) -> bytes:
    rgba = _rasterize_rgba(svg_text, width, height)
    bg = Image.new("RGB", (width, height), bg_hex)
    bg.paste(rgba, (0, 0), mask=rgba)
    buf = io.BytesIO()
    bg.save(buf, format="JPEG", quality=95, subsampling=0)
    return buf.getvalue()


def _compose_square_icon(
    svg_text: str,
    size: int,
    bg_hex: str,
    padding_ratio: float,
) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), bg_hex)
    inner_size = max(1, int(round(size * (1.0 - 2.0 * padding_ratio))))
    mark_img = _rasterize_rgba(svg_text, inner_size, inner_size)
    offset = (size - inner_size) // 2
    canvas.paste(mark_img, (offset, offset), mask=mark_img)
    return canvas


def _render_tokens_css(tokens: TokensSpec) -> str:
    lines = [
        ":root {",
        f"  --brand-bg-canvas: {tokens.bg_canvas};",
        f"  --brand-bg-surface: {tokens.bg_surface};",
        f"  --brand-border: {tokens.border};",
        f"  --brand-text-primary: {tokens.text_primary};",
        f"  --brand-text-secondary: {tokens.text_secondary};",
        f"  --brand-mark-light: {tokens.mark_light};",
        f"  --brand-mark-dark: {tokens.mark_dark};",
    ]
    if tokens.accent is not None:
        lines.append(f"  --brand-accent: {tokens.accent};")
    lines.append("}")
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class _OgAsset:
    dark_svg: str
    light_svg: str
    canvas_w: int
    canvas_h: int
    color_svg: str | None = None


def _probe_ink(
    svg_text: str,
    canvas_w: int,
    canvas_h: int,
) -> tuple[tuple[float, float, float, float], np.ndarray]:
    max_dim = 256
    if canvas_w >= canvas_h:
        probe_w = max_dim
        probe_h = max(16, int(round(max_dim * canvas_h / max(1, canvas_w))))
    else:
        probe_h = max_dim
        probe_w = max(16, int(round(max_dim * canvas_w / max(1, canvas_h))))
    arr = np.asarray(_rasterize_rgba(svg_text, probe_w, probe_h))
    alpha = arr[:, :, 3]
    ys, xs = np.nonzero(alpha > 8)
    if len(xs) == 0:
        return (0.0, 0.0, 1.0, 1.0), np.empty((0, 3), dtype=np.uint8)
    bbox = (
        float(xs.min()) / probe_w,
        float(ys.min()) / probe_h,
        float(xs.max() + 1) / probe_w,
        float(ys.max() + 1) / probe_h,
    )
    solid_mask = alpha > 128
    if not np.any(solid_mask):
        solid_mask = alpha > 32
    ink_rgb = arr[solid_mask, :3]
    return bbox, ink_rgb


def _ink_contrast_p15(ink_rgb: np.ndarray, bg_hex: str) -> float:
    if ink_rgb.size == 0:
        return 0.0
    s = ink_rgb.astype(np.float32) / 255.0
    lin = np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)
    lum_fg = 0.2126 * lin[:, 0] + 0.7152 * lin[:, 1] + 0.0722 * lin[:, 2]
    lum_bg = relative_luminance(bg_hex)
    hi = np.maximum(lum_fg, lum_bg)
    lo = np.minimum(lum_fg, lum_bg)
    ratios = (hi + 0.05) / (lo + 0.05)
    return float(np.percentile(ratios, 15))


def _resolve_asset_svg(asset: _OgAsset, bg_hex: str) -> str:
    fallback_svg = asset.light_svg if relative_luminance(bg_hex) < 0.35 else asset.dark_svg
    if asset.color_svg is None:
        return fallback_svg
    _, ink_rgb = _probe_ink(asset.color_svg, asset.canvas_w, asset.canvas_h)
    if _ink_contrast_p15(ink_rgb, bg_hex) >= 2.8:
        return asset.color_svg
    return fallback_svg


def _rasterize_ink_crop(
    svg_text: str,
    canvas_w: int,
    canvas_h: int,
    max_ink_w: float,
    max_ink_h: float,
) -> Image.Image:
    (nx0, ny0, nx1, ny1), _ = _probe_ink(svg_text, canvas_w, canvas_h)
    ink_w_units = max(1e-4, canvas_w * (nx1 - nx0))
    ink_h_units = max(1e-4, canvas_h * (ny1 - ny0))
    scale = min(max_ink_w / ink_w_units, max_ink_h / ink_h_units)
    render_w = max(1, int(round(canvas_w * scale)))
    render_h = max(1, int(round(canvas_h * scale)))
    rgba = _rasterize_rgba(svg_text, render_w, render_h)
    arr = np.asarray(rgba)
    ys, xs = np.nonzero(arr[:, :, 3] > 4)
    if len(xs) == 0:
        return rgba
    return rgba.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def _pick_lockup_asset(
    lockups: dict[str, _OgAsset],
    og_size: tuple[int, int],
) -> _OgAsset | None:
    if not lockups:
        return None
    w, h = og_size
    preferred = ("horizontal", "primary") if w >= h else ("stacked", "primary")
    for key in preferred:
        if key in lockups:
            return lockups[key]
    return lockups[sorted(lockups)[0]]


def _render_og_card(
    manifest: BrandManifest,
    tokens: TokensSpec,
    mark_asset: _OgAsset | None = None,
    wordmark_asset: _OgAsset | None = None,
    lockup_assets: dict[str, _OgAsset] | None = None,
) -> Image.Image | None:
    w, h = manifest.og_size
    bg_hex = tokens.bg_canvas

    lockup = _pick_lockup_asset(lockup_assets or {}, manifest.og_size)
    if lockup is not None:
        svg_text = _resolve_asset_svg(lockup, bg_hex)
        img = Image.new("RGB", (w, h), bg_hex)
        crop = _rasterize_ink_crop(svg_text, lockup.canvas_w, lockup.canvas_h, w * 0.66, h * 0.42)
        img.paste(crop, ((w - crop.width) // 2, (h - crop.height) // 2), mask=crop)
        return img

    if mark_asset is not None and wordmark_asset is not None:
        mark_svg = _resolve_asset_svg(mark_asset, bg_hex)
        wm_svg = _resolve_asset_svg(wordmark_asset, bg_hex)

        (mx0, my0, mx1, my1), _ = _probe_ink(mark_svg, mark_asset.canvas_w, mark_asset.canvas_h)
        (wx0, wy0, wx1, wy1), _ = _probe_ink(wm_svg, wordmark_asset.canvas_w, wordmark_asset.canvas_h)
        m_aspect = max(1e-4, mark_asset.canvas_w * (mx1 - mx0)) / max(
            1e-4, mark_asset.canvas_h * (my1 - my0)
        )
        w_aspect = max(1e-4, wordmark_asset.canvas_w * (wx1 - wx0)) / max(
            1e-4, wordmark_asset.canvas_h * (wy1 - wy0)
        )

        base_m_h = float(h) * 0.30
        base_w_h = base_m_h * 0.56
        base_gap = base_m_h * 0.28
        pair_w = base_m_h * m_aspect + base_gap + base_w_h * w_aspect
        pair_h = max(base_m_h, base_w_h)
        fit = min((w * 0.68) / max(1.0, pair_w), (h * 0.38) / max(1.0, pair_h))

        m_crop = _rasterize_ink_crop(
            mark_svg,
            mark_asset.canvas_w,
            mark_asset.canvas_h,
            base_m_h * m_aspect * fit + 2.0,
            base_m_h * fit,
        )
        w_crop = _rasterize_ink_crop(
            wm_svg,
            wordmark_asset.canvas_w,
            wordmark_asset.canvas_h,
            base_w_h * w_aspect * fit + 2.0,
            base_w_h * fit,
        )
        gap_px = max(12, int(round(base_gap * fit)))
        total_w = m_crop.width + gap_px + w_crop.width
        start_x = (w - total_w) // 2

        img = Image.new("RGB", (w, h), bg_hex)
        img.paste(m_crop, (start_x, (h - m_crop.height) // 2), mask=m_crop)
        img.paste(w_crop, (start_x + m_crop.width + gap_px, (h - w_crop.height) // 2), mask=w_crop)
        return img

    if mark_asset is not None:
        svg_text = _resolve_asset_svg(mark_asset, bg_hex)
        img = Image.new("RGB", (w, h), bg_hex)
        crop = _rasterize_ink_crop(
            svg_text, mark_asset.canvas_w, mark_asset.canvas_h, w * 0.44, h * 0.44
        )
        img.paste(crop, ((w - crop.width) // 2, (h - crop.height) // 2), mask=crop)
        return img

    if wordmark_asset is not None:
        svg_text = _resolve_asset_svg(wordmark_asset, bg_hex)
        img = Image.new("RGB", (w, h), bg_hex)
        crop = _rasterize_ink_crop(
            svg_text, wordmark_asset.canvas_w, wordmark_asset.canvas_h, w * 0.66, h * 0.32
        )
        img.paste(crop, ((w - crop.width) // 2, (h - crop.height) // 2), mask=crop)
        return img

    return None


def _scaled_height(cw: int, ch: int, target_w: int) -> int:
    return max(1, int(round(target_w * (ch / max(1, cw)))))


def _emit_vector_family(
    files: dict[str, bytes],
    category: str,
    stem: str,
    svg_d: str,
    canvas_w: int,
    canvas_h: int,
    tokens: TokensSpec,
    title: str,
    png_widths: list[int],
    jpg_widths: list[int],
    color_svg: str | None = None,
) -> tuple[str, str]:
    """Emit dark/light/mono/(color) SVGs, transparent PNGs, and light/dark JPGs."""
    dark_svg = render_svg_doc(svg_d, (canvas_w, canvas_h), fill=tokens.mark_light, title=title)
    light_svg = render_svg_doc(svg_d, (canvas_w, canvas_h), fill=tokens.mark_dark, title=title)
    mono_svg = render_svg_doc(svg_d, (canvas_w, canvas_h), fill="#000000", title=title)

    files[f"svg/{category}/{stem}-dark.svg"] = dark_svg.encode("utf-8")
    files[f"svg/{category}/{stem}-light.svg"] = light_svg.encode("utf-8")
    files[f"svg/{category}/{stem}-mono.svg"] = mono_svg.encode("utf-8")
    has_color_variant = color_svg is not None and color_svg not in {dark_svg, light_svg, mono_svg}
    if has_color_variant and color_svg is not None:
        files[f"svg/{category}/{stem}-color.svg"] = color_svg.encode("utf-8")

    for w in png_widths:
        h = _scaled_height(canvas_w, canvas_h, w)
        files[f"png/{category}/{stem}-dark-{w}w.png"] = _png_bytes(_rasterize_rgba(dark_svg, w, h))
        files[f"png/{category}/{stem}-light-{w}w.png"] = _png_bytes(_rasterize_rgba(light_svg, w, h))
        if has_color_variant and color_svg is not None:
            files[f"png/{category}/{stem}-color-{w}w.png"] = _png_bytes(
                _rasterize_rgba(color_svg, w, h)
            )

    for w in jpg_widths:
        h = _scaled_height(canvas_w, canvas_h, w)
        files[f"jpg/{category}/{stem}-on-light-{w}w.jpg"] = _jpg_bytes(dark_svg, w, h, "#ffffff")
        files[f"jpg/{category}/{stem}-on-dark-{w}w.jpg"] = _jpg_bytes(
            light_svg, w, h, tokens.bg_canvas
        )

    return dark_svg, light_svg


def _bundle_font(
    files: dict[str, bytes],
    font_path: Path,
    bundled_fonts: dict[str, dict[str, str]],
) -> str:
    """Copy a font file into source/fonts/ and return its relative path from source/specs/."""
    resolved = font_path.resolve()
    key = str(resolved)
    if key in bundled_fonts:
        return f"../fonts/{bundled_fonts[key]['filename']}"

    raw = resolved.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    filename = resolved.name
    existing_names = {meta["filename"] for meta in bundled_fonts.values()}
    if filename in existing_names:
        filename = f"{resolved.stem}-{sha256[:8]}{resolved.suffix}"

    rel_zip = f"source/fonts/{filename}"
    files[rel_zip] = raw
    bundled_fonts[key] = {"filename": filename, "path": rel_zip, "sha256": sha256}
    return f"../fonts/{filename}"


def _bundle_spec_file(
    files: dict[str, bytes],
    resolved_src: Path,
    payload: dict[str, object],
    default_name: str,
    prefix: str,
    registry: dict[str, str],
) -> str:
    """Write a spec JSON into source/specs/ deduplicated by resolved source path."""
    key = str(resolved_src.resolve())
    if key in registry:
        return registry[key]
    existing = set(registry.values())
    filename = default_name
    if filename in existing:
        stem = resolved_src.stem.replace(".spec", "")
        filename = f"{prefix}-{stem}.spec.json"
        idx = 2
        while filename in existing:
            filename = f"{prefix}-{stem}-{idx}.spec.json"
            idx += 1
    files[f"source/specs/{filename}"] = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
    registry[key] = filename
    return filename


def _has_distinct_color_fill(fill: object, tokens: TokensSpec) -> bool:
    if not isinstance(fill, str):
        return True
    return fill.lower() not in {"#000000", tokens.mark_light.lower(), tokens.mark_dark.lower()}


def build_brand_bundle(
    manifest: BrandManifest,
    base_dir: Path,
    include_fonts: bool = True,
) -> dict[str, bytes]:
    """Compile a BrandManifest directly from JSON specs into an in-memory file map."""
    lockups_map = manifest.resolved_lockups()
    if not (manifest.mark or manifest.wordmark or lockups_map or manifest.icons or manifest.pattern):
        raise ValueError(
            "BrandManifest requires at least one of mark, wordmark, lockup, lockups, icons, or pattern."
        )

    tokens = (
        TokensSpec.model_validate(
            json.loads(_resolve_rel(base_dir, manifest.tokens).read_text(encoding="utf-8"))
        )
        if manifest.tokens
        else TokensSpec()
    )

    files: dict[str, bytes] = {}
    safe_title = manifest.name
    source_manifest: dict[str, object] = {
        "schemaVersion": 1,
        "name": manifest.name,
        "tagline": manifest.tagline,
        "png_widths": list(manifest.png_widths),
        "jpg_widths": list(manifest.jpg_widths),
        "og_size": list(manifest.og_size),
        "pwa_padding": manifest.pwa_padding,
    }
    bundled_fonts: dict[str, dict[str, str]] = {}
    bundled_marks: dict[str, str] = {}
    bundled_wordmarks: dict[str, str] = {}

    if manifest.tokens:
        files["source/specs/tokens.spec.json"] = (
            json.dumps(tokens.model_dump(mode="json", exclude_none=True), indent=2) + "\n"
        ).encode("utf-8")
        source_manifest["tokens"] = "./specs/tokens.spec.json"

    mark_dark_svg: str | None = None
    mark_light_svg: str | None = None
    og_mark_asset: _OgAsset | None = None
    og_wordmark_asset: _OgAsset | None = None
    og_lockup_assets: dict[str, _OgAsset] = {}

    if manifest.mark:
        mark_path = _resolve_rel(base_dir, manifest.mark)
        mark_spec = MarkSpec.model_validate(json.loads(mark_path.read_text(encoding="utf-8")))
        compiled_mark = compile_spec(mark_spec)
        size = compiled_mark.spec.post.canvas_size
        has_mark_color = any(layer.fill is not None for layer in mark_spec.layers) or _has_distinct_color_fill(
            mark_spec.post.fill, tokens
        )
        mark_color_svg = compiled_mark.svg_markup if has_mark_color else None
        mark_dark_svg, mark_light_svg = _emit_vector_family(
            files=files,
            category="mark",
            stem="mark",
            svg_d=compiled_mark.svg_d,
            canvas_w=size,
            canvas_h=size,
            tokens=tokens,
            title=safe_title,
            png_widths=manifest.png_widths,
            jpg_widths=manifest.jpg_widths,
            color_svg=mark_color_svg,
        )
        og_mark_asset = _OgAsset(
            dark_svg=mark_dark_svg,
            light_svg=mark_light_svg,
            canvas_w=size,
            canvas_h=size,
            color_svg=mark_color_svg,
        )
        mark_filename = _bundle_spec_file(
            files,
            mark_path,
            mark_spec.model_dump(mode="json", exclude_none=True),
            "mark.spec.json",
            "mark",
            bundled_marks,
        )
        source_manifest["mark"] = f"./specs/{mark_filename}"

    if manifest.wordmark:
        wm_path = _resolve_rel(base_dir, manifest.wordmark)
        wm_spec = WordmarkSpec.model_validate(json.loads(wm_path.read_text(encoding="utf-8")))
        compiled_wm = compile_wordmark(wm_spec, base_dir=wm_path.parent)
        has_wm_color = _has_distinct_color_fill(wm_spec.post.fill, tokens)
        wm_color_svg = compiled_wm.svg_markup if has_wm_color else None
        wm_dark_svg, wm_light_svg = _emit_vector_family(
            files=files,
            category="wordmark",
            stem="wordmark",
            svg_d=compiled_wm.svg_d,
            canvas_w=compiled_wm.canvas_width,
            canvas_h=compiled_wm.canvas_height,
            tokens=tokens,
            title=safe_title,
            png_widths=manifest.png_widths,
            jpg_widths=manifest.jpg_widths,
            color_svg=wm_color_svg,
        )
        og_wordmark_asset = _OgAsset(
            dark_svg=wm_dark_svg,
            light_svg=wm_light_svg,
            canvas_w=compiled_wm.canvas_width,
            canvas_h=compiled_wm.canvas_height,
            color_svg=wm_color_svg,
        )
        wm_dump = wm_spec.model_dump(mode="json", exclude_none=True)
        if include_fonts:
            resolved_font = _resolve_rel(wm_path.parent, wm_spec.font_path)
            wm_dump["font_path"] = _bundle_font(files, resolved_font, bundled_fonts)
        wm_filename = _bundle_spec_file(
            files,
            wm_path,
            wm_dump,
            "wordmark.spec.json",
            "wordmark",
            bundled_wordmarks,
        )
        source_manifest["wordmark"] = f"./specs/{wm_filename}"

    if lockups_map:
        source_lockups: dict[str, str] = {}
        for variant, raw_lockup_path in sorted(lockups_map.items()):
            lockup_path = _resolve_rel(base_dir, raw_lockup_path)
            lockup_spec = LockupSpec.model_validate(
                json.loads(lockup_path.read_text(encoding="utf-8"))
            )
            compiled_lockup = compile_lockup(lockup_spec, base_dir=lockup_path.parent)
            stem = f"lockup-{variant}" if variant != "primary" else "lockup"
            has_lockup_color = (
                lockup_spec.mark_fill is not None
                or lockup_spec.wordmark_fill is not None
                or (lockup_spec.fill is not None and _has_distinct_color_fill(lockup_spec.fill, tokens))
            )
            lockup_color_svg = compiled_lockup.svg_markup if has_lockup_color else None
            l_dark_svg, l_light_svg = _emit_vector_family(
                files=files,
                category="lockup",
                stem=stem,
                svg_d=compiled_lockup.svg_d,
                canvas_w=compiled_lockup.canvas_width,
                canvas_h=compiled_lockup.canvas_height,
                tokens=tokens,
                title=safe_title,
                png_widths=manifest.png_widths,
                jpg_widths=manifest.jpg_widths,
                color_svg=lockup_color_svg,
            )
            og_lockup_assets[variant] = _OgAsset(
                dark_svg=l_dark_svg,
                light_svg=l_light_svg,
                canvas_w=compiled_lockup.canvas_width,
                canvas_h=compiled_lockup.canvas_height,
                color_svg=lockup_color_svg,
            )

            l_dump = lockup_spec.model_dump(mode="json", exclude_none=True)
            l_mark_path = _resolve_rel(lockup_path.parent, lockup_spec.mark_spec)
            l_mark_spec = MarkSpec.model_validate(
                json.loads(l_mark_path.read_text(encoding="utf-8"))
            )
            if mark_dark_svg is None or mark_light_svg is None:
                derived_mark = compile_spec(l_mark_spec)
                d_size = derived_mark.spec.post.canvas_size
                mark_dark_svg = render_svg_doc(
                    derived_mark.svg_d, (d_size, d_size), fill=tokens.mark_light, title=safe_title
                )
                mark_light_svg = render_svg_doc(
                    derived_mark.svg_d, (d_size, d_size), fill=tokens.mark_dark, title=safe_title
                )
            l_mark_file = _bundle_spec_file(
                files,
                l_mark_path,
                l_mark_spec.model_dump(mode="json", exclude_none=True),
                "mark.spec.json",
                "mark",
                bundled_marks,
            )
            l_dump["mark_spec"] = f"./{l_mark_file}"

            l_wm_path = _resolve_rel(lockup_path.parent, lockup_spec.wordmark_spec)
            l_wm_spec = WordmarkSpec.model_validate(
                json.loads(l_wm_path.read_text(encoding="utf-8"))
            )
            l_wm_dump = l_wm_spec.model_dump(mode="json", exclude_none=True)
            if include_fonts:
                resolved_font = _resolve_rel(l_wm_path.parent, l_wm_spec.font_path)
                l_wm_dump["font_path"] = _bundle_font(files, resolved_font, bundled_fonts)
            l_wm_file = _bundle_spec_file(
                files,
                l_wm_path,
                l_wm_dump,
                "wordmark.spec.json",
                "wordmark",
                bundled_wordmarks,
            )
            l_dump["wordmark_spec"] = f"./{l_wm_file}"

            spec_rel = f"source/specs/{stem}.spec.json"
            files[spec_rel] = (json.dumps(l_dump, indent=2) + "\n").encode("utf-8")
            source_lockups[variant] = f"./specs/{stem}.spec.json"
        source_manifest["lockups"] = source_lockups

    if manifest.icons:
        icons_path = _resolve_rel(base_dir, manifest.icons)
        icons_spec = IconSetSpec.model_validate(json.loads(icons_path.read_text(encoding="utf-8")))
        compiled_icons = compile_icon_set(icons_spec, base_dir=icons_path.parent)
        for icon in compiled_icons.icons:
            files[f"svg/icons/{icon.id}.svg"] = icon.svg_markup.encode("utf-8")
        files["png/icons/icons-sheet.png"] = _png_bytes(compiled_icons.sheet_image)
        icons_dump = icons_spec.model_dump(mode="json", exclude_none=True)
        if icons_spec.inherits_mark:
            inh_path = _resolve_rel(icons_path.parent, icons_spec.inherits_mark)
            inh_spec = MarkSpec.model_validate(json.loads(inh_path.read_text(encoding="utf-8")))
            inh_file = _bundle_spec_file(
                files,
                inh_path,
                inh_spec.model_dump(mode="json", exclude_none=True),
                "mark.spec.json",
                "mark",
                bundled_marks,
            )
            icons_dump["inherits_mark"] = f"./{inh_file}"
        files["source/specs/icons.spec.json"] = (
            json.dumps(icons_dump, indent=2) + "\n"
        ).encode("utf-8")
        source_manifest["icons"] = "./specs/icons.spec.json"

    if manifest.pattern:
        pat_path = _resolve_rel(base_dir, manifest.pattern)
        pat_spec = PatternSpec.model_validate(json.loads(pat_path.read_text(encoding="utf-8")))
        compiled_pat = compile_pattern(pat_spec)
        files["svg/pattern/tile.svg"] = compiled_pat.tile_svg_markup.encode("utf-8")
        files["svg/pattern/pattern.svg"] = compiled_pat.pattern_svg_markup.encode("utf-8")
        files["source/specs/pattern.spec.json"] = (
            json.dumps(pat_spec.model_dump(mode="json", exclude_none=True), indent=2) + "\n"
        ).encode("utf-8")
        source_manifest["pattern"] = "./specs/pattern.spec.json"

    if mark_dark_svg is not None and mark_light_svg is not None:
        files["web/favicon.svg"] = mark_dark_svg.encode("utf-8")

        ico_buf = io.BytesIO()
        _compose_square_icon(mark_dark_svg, 64, "#ffffff", 0.1).save(
            ico_buf, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)]
        )
        files["web/favicon.ico"] = ico_buf.getvalue()

        files["web/apple-touch-icon.png"] = _png_bytes(
            _compose_square_icon(mark_light_svg, 180, tokens.bg_canvas, 0.14)
        )
        files["web/icon-192.png"] = _png_bytes(
            _compose_square_icon(mark_light_svg, 192, tokens.bg_canvas, 0.14)
        )
        files["web/icon-512.png"] = _png_bytes(
            _compose_square_icon(mark_light_svg, 512, tokens.bg_canvas, 0.14)
        )
        files["web/icon-maskable-512.png"] = _png_bytes(
            _compose_square_icon(mark_light_svg, 512, tokens.bg_canvas, manifest.pwa_padding)
        )

    og_img = _render_og_card(
        manifest,
        tokens,
        mark_asset=og_mark_asset,
        wordmark_asset=og_wordmark_asset,
        lockup_assets=og_lockup_assets,
    )
    if og_img is not None:
        files["web/og-card.png"] = _png_bytes(og_img)

    files["web/tokens.css"] = _render_tokens_css(tokens).encode("utf-8")
    files["source/brand.json"] = (json.dumps(source_manifest, indent=2) + "\n").encode("utf-8")
    if bundled_fonts:
        files["source/fonts/manifest.json"] = (
            json.dumps(list(bundled_fonts.values()), indent=2) + "\n"
        ).encode("utf-8")

    return files


def _pack_zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path in sorted(files):
            info = zipfile.ZipInfo(rel_path, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, files[rel_path])
    return buf.getvalue()


def export_brand_bundle(
    manifest: BrandManifest,
    base_dir: Path,
    out_dir: Path | None = None,
    zip_path: Path | None = None,
    include_fonts: bool = True,
) -> dict[str, Path] | bytes:
    """Export a BrandManifest to a folder, a deterministic ZIP file, or in-memory ZIP bytes."""
    files = build_brand_bundle(manifest, base_dir=base_dir, include_fonts=include_fonts)
    if out_dir is None and zip_path is None:
        return _pack_zip_bytes(files)

    written: dict[str, Path] = {}
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for rel_path, data in sorted(files.items()):
            dest = out_dir / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            written[rel_path] = dest

    if zip_path is not None:
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        zip_path.write_bytes(_pack_zip_bytes(files))
        written["zip"] = zip_path

    return written


def export_kit(
    spec: KitSpec,
    base_dir: Path,
    out_dir: Path | None = None,
    zip_path: Path | None = None,
    include_fonts: bool = True,
) -> dict[str, Path] | bytes:
    """Export a KitSpec using the unified manifest bundle exporter."""
    return export_brand_bundle(
        spec.to_manifest(),
        base_dir=base_dir,
        out_dir=out_dir,
        zip_path=zip_path,
        include_fonts=include_fonts,
    )
