"""Deterministic manifest-driven brand bundle exporter (folder and ZIP)."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import zipfile

from PIL import Image, ImageDraw, ImageFont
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


def _load_pil_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _render_og_card(
    manifest: BrandManifest,
    tokens: TokensSpec,
    mark_light_svg: str,
    wordmark_light_svg: str | None = None,
    wordmark_aspect: float | None = None,
) -> Image.Image:
    w, h = manifest.og_size
    img = Image.new("RGB", (w, h), tokens.bg_canvas)
    draw = ImageDraw.Draw(img)

    margin = 48
    draw.rectangle(
        [margin, margin, w - margin, h - margin],
        fill=tokens.bg_surface,
        outline=tokens.border,
        width=2,
    )

    mark_size = max(96, int(h * 0.36))
    mark_rgba = _rasterize_rgba(mark_light_svg, mark_size, mark_size)
    mark_x = margin + 64
    mark_y = (h - mark_size) // 2
    img.paste(mark_rgba, (mark_x, mark_y), mask=mark_rgba)

    text_x = mark_x + mark_size + 56
    avail_w = max(120, (w - margin - 56) - text_x)
    tagline_font = _load_pil_font(max(18, int(h * 0.042)))

    if wordmark_light_svg is not None and wordmark_aspect is not None and wordmark_aspect > 0:
        wm_h = min(int(h * 0.16), max(36, int(avail_w / wordmark_aspect)))
        wm_w = min(avail_w, max(48, int(round(wm_h * wordmark_aspect))))
        wm_h = max(24, int(round(wm_w / wordmark_aspect)))
        wm_rgba = _rasterize_rgba(wordmark_light_svg, wm_w, wm_h)
        block_h = wm_h + (44 if manifest.tagline else 0)
        wm_y = (h - block_h) // 2
        img.paste(wm_rgba, (text_x, wm_y), mask=wm_rgba)
        if manifest.tagline:
            draw.text((text_x, wm_y + wm_h + 18), manifest.tagline, fill=tokens.text_secondary, font=tagline_font)
    else:
        title_font = _load_pil_font(max(28, int(h * 0.085)))
        title_y = h // 2 - (44 if manifest.tagline else 28)
        draw.text((text_x, title_y), manifest.name, fill=tokens.text_primary, font=title_font)
        if manifest.tagline:
            draw.text((text_x, title_y + int(h * 0.105)), manifest.tagline, fill=tokens.text_secondary, font=tagline_font)
    return img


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
    wm_light_svg: str | None = None
    wm_aspect: float | None = None

    if manifest.mark:
        mark_path = _resolve_rel(base_dir, manifest.mark)
        mark_spec = MarkSpec.model_validate(json.loads(mark_path.read_text(encoding="utf-8")))
        compiled_mark = compile_spec(mark_spec)
        size = compiled_mark.spec.post.canvas_size
        has_mark_color = any(layer.fill is not None for layer in mark_spec.layers) or _has_distinct_color_fill(
            mark_spec.post.fill, tokens
        )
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
            color_svg=compiled_mark.svg_markup if has_mark_color else None,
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
        _, wm_light_svg = _emit_vector_family(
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
            color_svg=compiled_wm.svg_markup if has_wm_color else None,
        )
        wm_aspect = compiled_wm.canvas_width / max(1, compiled_wm.canvas_height)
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
            _emit_vector_family(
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
                color_svg=compiled_lockup.svg_markup if has_lockup_color else None,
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
            if wm_light_svg is None:
                derived_wm = compile_wordmark(l_wm_spec, base_dir=l_wm_path.parent)
                wm_light_svg = render_svg_doc(
                    derived_wm.svg_d,
                    (derived_wm.canvas_width, derived_wm.canvas_height),
                    fill=tokens.mark_dark,
                    title=safe_title,
                )
                wm_aspect = derived_wm.canvas_width / max(1, derived_wm.canvas_height)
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
        files["web/og-card.png"] = _png_bytes(
            _render_og_card(
                manifest,
                tokens,
                mark_light_svg,
                wordmark_light_svg=wm_light_svg,
                wordmark_aspect=wm_aspect,
            )
        )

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
