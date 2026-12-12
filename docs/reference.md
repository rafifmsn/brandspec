# CLI and Specification Reference

This reference covers the full `brandspec` CLI surface, declarative JSON DSL primitives, and Python library export API.
For day-to-day usage, AI agents load these conventions automatically from `skills/brandspec/SKILL.md` and `brandspec schema <engine>`.

## CLI Commands

| Command | Description |
| :--- | :--- |
| `brandspec archetypes` | Lists all bundled mark starter templates. |
| `brandspec init <archetype> --out <path>` | Copies a bundled archetype spec to a working `spec.json`. |
| `brandspec build <spec.json> [--out-dir <dir>] [--strict]` | Compiles `logo.svg`, `sheet.png`, `metrics.json`, `meta.json`, and locked `spec.json`. Exits with code `2` under `--strict` if any quality warning triggers. |
| `brandspec check <spec.json>` | Validates the schema and prints `metrics.json` without writing output files. |
| `brandspec schema <engine>` | Prints the JSON Schema for `mark`, `wordmark`, `lockup`, `tokens`, `kit`, `icons`, `pattern`, `sweep`, or `manifest`. |
| `brandspec sweep <spec.json> [--set path=v1,v2] [--sweep <sweep.json>]` | Compiles a bounded parameter matrix (`--max-variants`, `--only-passed`, `--review`) into studio-ready variants and `contact_sheet.png`. |
| `brandspec review --dir <dir> [--wait] [--timeout 900]` | Starts the localhost review console and optionally blocks until human pin feedback is submitted to `review.json`. |
| `brandspec serve --dir <dir> [--port 8420]` | Serves compiled outputs in the localhost review UI. |
| `brandspec export <brand.json> [--out-dir <dir>] [--zip <file.zip>] [--no-fonts]` | Compiles a `BrandManifest` (or `KitSpec`) directly from JSON specs into structured `svg/`, `png/`, `jpg/`, `web/`, and reproducible `source/` assets. |
| `brandspec kit build <spec.json> [--out-dir <dir>] [--zip <file.zip>] [--no-fonts]` | Alias for `brandspec export`. |
| `brandspec tokens check <tokens.spec.json>` | Audits WCAG 2.1 and APCA contrast across declared token and surface pairs. |
| `brandspec palette extract <image> [--colors 6] [--out <path>]` | Quantizes a reference image into deterministic hex `tokens.spec.json`. |
| `brandspec wordmark fonts [--query <text>] [--json]` | Lists available `.ttf` and `.otf` system font paths for wordmarks. |
| `brandspec wordmark build <wordmark.spec.json> [--out-dir <dir>]` | Outlines static `.ttf`/`.otf` glyphs via `fontTools` into a tight aspect-ratio `wordmark.svg` with kerning, ink traps, stencil cuts, and `sheet.png`. |
| `brandspec lockup build <lockup.spec.json> [--out-dir <dir>]` | Pairs mark and wordmark into tight aspect-ratio horizontal, stacked, or badge `lockup.svg`, `lockup-clearspace.svg`, and `sheet.png`. |
| `brandspec icons build <icons.spec.json> [--out-dir <dir>]` | Compiles matched `24x24` icon sets inheriting mark geometry defaults. |
| `brandspec pattern build <pattern.spec.json> [--out-dir <dir>]` | Compiles 3x3 periodic-wrapped seamless tiling SVG patterns. |
| `brandspec install-skill [--target <preset-or-path>] [--force]` | Installs the bundled `SKILL.md` for AI agents (`agents`, `project`, `claude`, `cursor`, `codex`, `antigravity`, or a custom path). |

## On-the-Fly Python Library Export

Applications can store only the JSON specs (plus any static font files) and generate a deterministic ZIP archive in memory on demand:

```python
from pathlib import Path
from brandspec import BrandManifest, export_brand_bundle

manifest = BrandManifest.model_validate_json(Path("brand.json").read_text())
zip_bytes = export_brand_bundle(manifest, base_dir=Path("."))
```

## Mark DSL Specification

All coordinates, widths, and clearances are expressed in multiples of `unit` on a centered grid origin `(0, 0)`.

### Grids

- `square`: `[x, y]` in grid units (`+x` right, `+y` down).
- `isometric`: `[q, r]` 30-degree axial coordinates (`(1, 0)` down-right 30 deg, `(0, 1)` straight down, `(1, -1)` up-right 30 deg).
- `polar`: `[ring, angle_deg]` (`0` deg at 12 o'clock, increasing clockwise).

### Shapes

- `grid_path`: Continuous open or closed polyline through grid points with optional `width` (`0` for filled polygon), `corner_radius`, `cap` (`butt`, `round`, `square`), and `join` (`miter`, `round`, `bevel`).
- `arc_band`: Circular arc or filled pie wedge defined by `center`, `radius`, `start_deg`, `end_deg`, `width`, and `fill_sector`.
- `circle`, `ring`, `rect`, `polygon`: Standard geometric primitives with optional `angle_deg` and `corner_radius`.
- `line_screen`: Parallel stripes modulated by `constant`, `linear`, `center_bulge`, `center_pinch`, `sine`, or `exponential` thickness profiles.
- `radial_blades`: N-fold twisted curved blades arranged radially around a center.
- `halftone_grid`: Grid of `circle`, `square`, or `diamond` cells scaled by `radial_decay`, `radial_grow`, `linear_x`, `linear_y`, `diagonal`, or `sine_ripple`.

### Layered Booleans, `halo`, and `halo_targets`

Each entry in `layers` supports `op` (`unite`, `subtract`, `intersect`, `xor`), optional `clip_to` silhouette masks, and optional per-layer `symmetry` (`none`, `mirror_x`, `mirror_y`, `mirror_xy`, `rotate`, `glide_x`).
Setting `"halo": 0.38` on a `unite` layer automatically dilates that layer outward and subtracts the clearance gap from earlier layers before uniting.
Use `"halo_join"` (`"round"`, `"miter"`, `"bevel"`) and `"halo_cap"` (`"round"`, `"butt"`, `"square"`) to control offset corner and cap geometry.
To weave bands over and under each other without cutting earlier segments of the same band, set `"halo_targets": ["<crossing-layer-id>"]` so the clearance carve applies only to the specified target layers.
