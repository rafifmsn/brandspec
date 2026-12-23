---
name: brandspec
description: Design and compile deterministic monochrome or layered brand marks from a structured geometric DSL (`spec.json`) using `brandspec`, then visually audit the generated inspection sheet and metrics.
---

# BrandSpec Mark Design and Compilation Skill

Use this skill whenever asked to design, iterate on, or generate a minimalist geometric, optical-effect, or modular monogram logomark in the style of Jens Muller's *Logo Modernism* and contemporary studio identities.

Never write raw SVG `<path d="...">` coordinates by hand.
Always express the construction in a `spec.json` recipe and compile it deterministically with `brandspec`.

## Choose the Right Workflow (Fast Path vs. Studio Path)

Avoid unnecessary tool loops.
Pick the lightest path that fits the request:

1. **Fast Path (default for 1 to 4 marks or quick repo logos):**
   Write 1 to 4 candidate specs as a single JSON array (or separate files) and compile them in **one** command with `brandspec batch`:
   ```bash
   brandspec batch candidates.json --out-dir out/candidates
   ```
   Open **one** image (`out/candidates/contact_sheet.png`), which shows positive, dark-inverted, and 24px previews plus PASS/WARN metrics for every candidate side by side.
   Never present a candidate to the user or open Studio while `metrics.json` reports `passed: false`, `tiny_island_count > 0`, or visual slivers/clipping on `sheet.png`; adjust geometry or `halo` overlap and rebuild until clean.
   Refine the winning spec with `brandspec build --strict` (or `brandspec build - --strict` from stdin) and copy the final `logo.svg` into the project.
   Do not launch Studio or write a `brand.json` manifest unless the user asks for interactive curation or a full export bundle.

2. **Studio Path (opt-in for 5+ candidates, multi-round human curation, or full kits):**
   Use `brandspec review --dir <out-dir> --wait` when the user wants to browse many variants in a browser, drop pins, or compare rounds.
   Use `brandspec export brand.json --out-dir <kit-dir> --zip <kit.zip>` only when producing a complete multi-format brand kit (`svg/`, `png/`, `jpg/`, `web/`, `source/`).

## Minimal Starter `spec.json`

Use this minimal structure directly without needing `brandspec init` or `brandspec schema` first:

```json
{
  "schemaVersion": 1,
  "name": "Example Mark",
  "concept": "Interlocking geometric weave with exact mitered halo clearance",
  "category": "geometric",
  "unit": 40,
  "grid": { "type": "square", "divisions": 8 },
  "layers": [
    {
      "id": "base",
      "op": "unite",
      "shapes": [
        { "type": "rect", "center": [0, 0], "width": 6, "height": 1.1, "corner_radius": 0.15 }
      ]
    },
    {
      "id": "cross",
      "op": "unite",
      "halo": 0.38,
      "halo_join": "miter",
      "shapes": [
        { "type": "rect", "center": [0, 0], "width": 1.1, "height": 6, "corner_radius": 0.15 }
      ]
    }
  ],
  "post": { "canvas_size": 1000, "padding": 120, "optical_center": true, "precision": 2 }
}
```

## Available CLI Commands

Prefer `brandspec` if it is on `PATH`; otherwise run `uvx brandspec ...` (or `.venv/bin/brandspec ...` inside a local clone):

```bash
brandspec batch candidates.json --out-dir out/batch
brandspec build spec.json --out-dir out/mark --strict  # or '-' for stdin
brandspec check spec.json                          # validate + metrics only
brandspec audit path/to/any.svg --symmetry rotate_3
brandspec sweep spec.json --set layers.1.halo=0.34,0.4,0.46 --out-dir out/sweep
brandspec archetypes
brandspec init <archetype> --out spec.json
brandspec schema <engine>                          # mark, wordmark, lockup, tokens, kit, icons, pattern, sweep, manifest
brandspec wordmark fonts
brandspec wordmark build wordmark.spec.json --out-dir out/wordmark
brandspec lockup build lockup.spec.json --out-dir out/lockup
brandspec review --dir out/batch --wait            # opt-in localhost Studio
brandspec export brand.json --out-dir out/kit --zip out/kit.zip
```

Each `build` outputs deterministic artifacts:
- Primary SVG (`logo.svg` for marks on a `1000x1000` viewBox; `wordmark.svg` and `lockup.svg` with tight aspect-ratio viewBoxes).
- `sheet.png`: 4-panel visual audit image for headless inspection.
- `metrics.json`: Automated checks (`ink_ratio`, `ink_ratio_24px`, `bbox_aspect`, `island_count`, `island_count_24px`, `tiny_island_count`, `optical_drift_pct`, `warnings`, `passed`).
- `meta.json` and `spec.json`: Studio metadata and locked specification for exact reproduction.

## Agency-Grade Design Standards

Passing `metrics.json` is necessary, not sufficient.
Every mark must read as bespoke studio craft rather than procedural output.
Read [references/archetype-craft.md](references/archetype-craft.md) before designing large archetype libraries.

1. **Lead with one spatial or conceptual tension:** Begin with a single visual idea (cutaway volume, folded plane, cast shadow, tangent motion, figure-ground inversion, architectural aperture) instead of playing with symmetry or repetition first.
2. **Keep element count disciplined:** Construct each mark from 1 to 3 bold cohesive shapes or a single unified rotated/mirrored module.
Avoid disconnected floating blades, tiny accent dots, or cluttered interior micro-details.
3. **Use exact curves and boolean math:** Never eyeball lumpy polygon curves.
Use `curve_path` (smooth Catmull-Rom or cubic splines, with optional tapered `end_width`), `squircle`, `ellipse`, exact circle-pair intersections (`clip_to`), or exact-tangent `arc_band` sweeps.
4. **Design for the 16px/24px test and dark-mode inversion:** Keep primary strokes bold (`>= 0.75` units) and negative-space channels generous (`>= 0.34` units) so the outer silhouette stays unmistakable at 24px on both light and dark backgrounds.
5. **Apply optical correction over naive symmetry:** Use subtle offsets, asymmetric vanishing points, mitered halos (`halo_join: "miter"`), and intentional overshoot so forms look balanced to the eye rather than stiffly mechanical.

## Anti-Patterns to Reject

Do not ship marks that fall into these traps:
- **Raw textures and visual noise:** Checkerboards, dense `line_screen` fills, `halftone_grid` dot matrices, or vibrating 12+ blade vortices that blur to gray at 16px.
- **Generic UI icons and clipart:** Settings gears, Wi-Fi/RSS arcs, play triangles, paper-plane send arrows, AI four-point sparkles, stacked-layers icons, atomic orbits, or stock camera shutters.
- **Plain alphabet letters with a lazy cut:** Standard geometric letters with a single notch or rounded corner.
If designing a monogram, engineer swept calligraphic tension or true figure-ground interlock.
- **Literal knockoffs and unmotivated swirls:** Never clone named brand marks or output arbitrary spirals, broken mazes, or accidental-looking ring overlaps.

## Modernist Construction Rules

1. **One unit governs everything:** Express stroke widths, gaps, radii, and clearances as clean multiples of the grid unit (`1.0`, `0.5`, `0.4`).
2. **Use `halo` and `halo_targets` for interlocking gaps:** Put crossing or foreground elements in their own `unite` layer with `"halo": 0.34` to `"halo": 0.45`.
For sharp angular or isometric weaves, set `"halo_join": "miter"` so the outward dilation preserves crisp parallel negative-space channels.
Use `"halo_targets": ["<layer-id>"]` when a layer should carve only one specific underlying layer.
3. **Proven high-craft boolean recipes** (bundled in `src/brandspec/engines/mark/archetypes/`):
   - *Cutaway 3D volumes and facets:* `canyon-cube.json`, `faceted-crystal.json`, `iso-impossible.json`.
   - *Architectural folds, depth, and cast shadow:* `pleated-fold.json`, `portal-shadow.json`, `gallery-corridor.json`.
   - *Exact circle-pair crescents and vesica lenses:* `crescent-pair.json`, `leaf-vein.json`, `lens-propeller.json`.
   - *Torus spiral slicing and rotational apertures:* `spiral-aperture.json`, `woven-aperture.json`, `solaris-aperture.json`.
   - *Modular rhythms and figure-ground `xor`:* `turbo-fan-4.json`, `split-orbit.json`, `xor-meet.json`.
4. **Use `grid_path` and `curve_path` cleanly:** Prefer filled polygons (`width: 0`) with modest fillets (`corner_radius: 0.12` to `0.35`) for faceted planes, `curve_path` with `end_width` for tapered swooshes/ribbons, and `post.corner_radius` to soften sharp post-boolean junctions.
5. **Reserve `line_screen` and `halftone_grid` for explicit optical briefs:** Only use them when specifically asked for an optical-art or kinetic pattern effect, and keep line counts low enough that gaps survive 24px rasterization.

## Schema Quick Reference (`schemaVersion: 1`)

Run `brandspec schema <engine>` to inspect the full JSON Schema for any engine.

- **Grids (`grid.type`)**, origin `(0, 0)` is centered:
  - `"square"`: `[x, y]` in grid units (`+x` right, `+y` down).
  - `"isometric"`: `[q, r]` axial 30-degree coordinates (`(1,0)` down-right 30 deg, `(0,1)` straight down, `(1,-1)` up-right 30 deg).
  - `"polar"`: `[ring, angle_deg]` (`0` deg = 12 o'clock, increasing clockwise).
- **Shapes (`type`):**
  - `grid_path`: `points`, `closed`, `width` (`0` = filled polygon), `corner_radius`, `cap`, `join`, `miter_limit`.
  - `curve_path`: `points`, `mode` (`"smooth"` Catmull-Rom or `"cubic"`), `closed`, `tension`, `width` (`0` = filled), `end_width` (tapered ribbon on open paths), `cap`, `join`, `miter_limit`.
  - `arc_band`: `center`, `radius`, `start_deg`, `end_deg`, `width`, `fill_sector`, `cap` (`0` deg = 12 o'clock, clockwise).
  - `circle`: `center`, `radius`.
  - `ring`: `center`, `outer_radius`, `inner_radius`.
  - `ellipse`: `center`, `rx`, `ry`, `angle_deg`, optional `inner_rx`, `inner_ry`.
  - `squircle`: `center`, `width`, `height`, `exponent` (default `4.0`), `angle_deg`.
  - `rect`: `center`, `width`, `height`, `corner_radius`, `angle_deg`.
  - `polygon`: `center`, `sides`, `radius`, `angle_deg`, `corner_radius`.
  - `line_screen`: `center`, `angle_deg`, `count`, `pitch`, `length`, `min_width`, `max_width`, `profile`, `invert_profile`.
  - `radial_blades`: `center`, `count`, `inner_radius`, `outer_radius`, `angle_deg`, `twist_deg`, `inner_width_deg`, `outer_width_deg`, `curve_bias`.
  - `halftone_grid`: `center`, `cols`, `rows`, `pitch`, `shape`, `min_size`, `max_size`, `field`, `mask`.
- **Layers (`layers[]`):** `id` (unique; first layer must use `op: "unite"`), `op` (`"unite"`, `"subtract"`, `"intersect"`, `"xor"`), `halo`, `halo_join`, `halo_cap`, `halo_miter_limit`, `halo_targets`, `offset` (`>0` expand, `<0` inset), `transform` (`translate`, `rotate_deg`, `scale_x`, `scale_y`, `skew_x_deg`, `skew_y_deg`, `pivot`), `fill` (optional per-layer color/gradient), `shapes`, `clip_to`, `symmetry`.
- **Symmetry (`symmetry.type`):** `"none"`, `"mirror_x"`, `"mirror_y"`, `"mirror_xy"`, `"rotate"` (`count`, `step_deg`, `scale_step`), `"glide_x"`, plus optional `center` pivot in grid coords.
- **Post-process (`post`):** `canvas_size`, `padding` (pixels, `< 45%` of `canvas_size`), `optical_center`, `invert`, `precision`, `corner_radius`, `fill`, `prune_slivers` (default `true`, drops microscopic boolean-carve dust specks).

## Logotypes and Lockups

- **Standalone wordmarks (`WordmarkSpec`):** Uses any `.ttf` or `.otf` font path (`font_path`) with automatic OpenType `GPOS` and legacy `kern` pair kerning.
Supports `case` (`as_is`, `upper`, `lower`), `tracking_em`, `kerning_pairs`, concavity-aware `ink_trap`, and `stencil_cuts`.
- **Optical lockups (`LockupSpec`):** Pair `mark_spec` + `wordmark_spec` (`horizontal`, `stacked`, `badge`).
Prefer `align: "optical_center"` or `"cap_height"` / `"x_height"` and fine-tune perceptual balance with `offset_x_u` / `offset_y_u` after inspecting `sheet.png`.
