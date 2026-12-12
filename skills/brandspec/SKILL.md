---
name: brandspec
description: Design and compile deterministic monochrome brand marks from a structured geometric DSL (`spec.json`) using `brandspec`, then visually audit the generated inspection sheet and metrics.
---

# BrandSpec Mark Design and Compilation Skill

Use this skill whenever asked to design, iterate on, or generate a minimalist geometric, optical-effect, or modular monogram logomark in the style of Jens Muller's *Logo Modernism* and contemporary studio identities.

Never write raw SVG `<path d="...">` coordinates by hand.
Always express the construction in a `spec.json` recipe and compile it deterministically with `brandspec`.

## Available CLI Commands

Prefer `brandspec` if it is on `PATH`.
Before starting a new brand session, update the skill and CLI so you are running the latest spec and Studio:

```bash
npx skills update brandspec && uv tool upgrade brandspec
```

Otherwise run `uvx brandspec ...` directly (or `.venv/bin/brandspec ...` inside a local repository clone):

```bash
brandspec archetypes            # or: uvx brandspec archetypes
brandspec init <archetype> --out <path/to/spec.json>
brandspec build <path/to/spec.json> --out-dir <path/to/out>
brandspec check <path/to/spec.json>
brandspec schema <engine>       # mark, wordmark, lockup, tokens, kit, icons, pattern, sweep, manifest
brandspec sweep <path/to/spec.json> --set layers.1.halo=0.35,0.4,0.45 --out-dir <path/to/out>
brandspec wordmark fonts        # list local .ttf/.otf paths
brandspec wordmark build <wordmark.spec.json> --out-dir <path/to/out>
brandspec lockup build <lockup.spec.json> --out-dir <path/to/out>
brandspec review --dir <path/to/out> --wait
brandspec export <brand.json> --out-dir <path/to/kit> --zip <path/to/kit.zip>
```

Each `build` outputs deterministic iteration artifacts:
- Primary SVG (`logo.svg` for marks on a `1000x1000` viewBox; `wordmark.svg` and `lockup.svg` with tight aspect-ratio viewBoxes).
- `sheet.png`: Aspect-aware visual audit image for headless inspection (excluded from round snapshots and final export kits).
- `metrics.json`: Automated checks (`ink_ratio`, `ink_ratio_24px`, `bbox_aspect`, `island_count`, `tiny_island_count`, `optical_drift_pct`, `warnings`, `passed`).
- `meta.json` and `spec.json`: Studio metadata (`kind`, `primary_svg`, `canvas_width`, `canvas_height`) and locked specification for exact reproduction.

## Agency-Grade Design Standards

Passing `metrics.json` is necessary, not sufficient.
Every mark must read as bespoke studio craft rather than procedural output.
Read [references/archetype-craft.md](references/archetype-craft.md) before designing bespoke collections or large archetype libraries.

1. **Lead with one spatial or conceptual tension**: Begin with a single visual idea (cutaway volume, folded plane, cast shadow, tangent motion, figure-ground inversion, architectural aperture) instead of playing with symmetry or repetition first.
2. **Keep element count disciplined**: Construct each mark from 1 to 3 bold cohesive shapes or a single unified rotated/mirrored module.
Avoid disconnected floating blades, tiny accent dots, or cluttered interior micro-details.
3. **Use exact boolean math for curves**: Never eyeball lumpy polygon curves.
Build smooth tapered arcs, crescents, sails, and lenses from exact circle-pair intersections (`clip_to`), circle-circle subtractions, or exact-tangent `arc_band` sweeps.
4. **Design for the 16px test and dark-mode inversion**: Keep primary strokes bold (`>= 0.75` units) and negative-space channels generous (`>= 0.34` units) so the outer silhouette stays unmistakable at 16x16px on both light and dark backgrounds.
5. **Apply optical correction over naive symmetry**: Use subtle offsets, asymmetric vanishing points, mitered halos (`halo_join: "miter"`), and intentional overshoot so forms look balanced to the eye rather than stiffly mechanical.

## Anti-Patterns to Reject

Do not ship marks that fall into these traps:
- **Raw textures and visual noise**: Checkerboards, dense `line_screen` fills, `halftone_grid` dot matrices, or vibrating 12+ blade vortices that blur to gray at 16px.
- **Generic UI icons and clipart**: Settings gears, Wi-Fi/RSS arcs, play triangles, paper-plane send arrows, AI four-point sparkles, stacked-layers icons, atomic orbits, or stock camera shutters.
- **Plain alphabet letters with a lazy cut**: Standard geometric letters (A, B, C, E, F, G, K, M, N, Q, S, V, X) with a single notch or rounded corner.
If designing a monogram, engineer swept calligraphic tension (such as two-circle crescent trajectories) or true figure-ground interlock.
- **Literal knockoffs and unmotivated swirls**: Never clone named brand marks or output arbitrary spirals, broken mazes, or accidental-looking ring overlaps.

## Modernist Construction Rules

1. **One unit governs everything**: Express stroke widths, gaps, radii, and clearances as clean multiples of the grid unit (`1.0`, `0.5`, `0.4`).
2. **Use `halo` and `halo_targets` for interlocking gaps**: Put crossing or foreground elements in their own `unite` layer with `"halo": 0.34` to `"halo": 0.45`.
For sharp angular or isometric weaves, set `"halo_join": "miter"` so the outward dilation preserves crisp parallel negative-space channels instead of curved shoulder notches.
Use `"halo_targets": ["<layer-id>"]` when a layer should carve only one specific underlying layer.
3. **Proven high-craft boolean recipes** (study these bundled reference specs in `src/brandspec/engines/mark/archetypes/`):
   - *Cutaway 3D volumes & facets*: `canyon-cube.json`, `faceted-crystal.json`.
   - *Architectural folds, depth & cast shadow*: `pleated-fold.json`, `portal-shadow.json`, `gallery-corridor.json`.
   - *Exact circle-pair crescents & vesica lenses*: `arc-x.json`, `leaf-vein.json`, `lens-propeller.json`.
   - *Torus spiral slicing & rotational apertures*: `spiral-aperture.json`, `woven-aperture.json`.
   - *Quarter-disc modular rhythms & figure-ground `xor`*: `pinwheel.json`, `bauhaus-tiles.json`, `split-orbit.json`, `xor-meet.json`.
4. **Use `grid_path` with `corner_radius` cleanly**: Prefer filled polygons (`width: 0`) with modest fillets (`corner_radius: 0.12` to `0.35`) for faceted 3D planes, or single continuous polylines for seamless uniform-stroke ribbons.
5. **Reserve `line_screen` and `halftone_grid` for explicit optical briefs**: Only use them when the user specifically asks for an optical-art or kinetic pattern effect, and keep line counts low enough that gaps survive 24px rasterization.

## Schema Quick Reference (`schemaVersion: 1`)

Run `brandspec schema <engine>` to inspect the full JSON Schema for `mark`, `wordmark`, `lockup`, `tokens`, `kit`, `icons`, `pattern`, `sweep`, or `manifest`.

- **Grids (`grid.type`)**, origin `(0, 0)` is centered:
  - `"square"`: `[x, y]` in grid units (`+x` right, `+y` down).
  - `"isometric"`: `[q, r]` axial 30-degree coordinates (`(1,0)` down-right 30 deg, `(0,1)` straight down, `(1,-1)` up-right 30 deg).
  - `"polar"`: `[ring, angle_deg]` (`0` deg = 12 o'clock, increasing clockwise).
- **Shapes (`type`)**:
  - `grid_path`: `points`, `closed`, `width` (`0` = filled polygon), `corner_radius`, `cap`, `join`.
  - `arc_band`: `center`, `radius`, `start_deg`, `end_deg`, `width`, `fill_sector`, `cap` (`0` deg = 12 o'clock, clockwise).
  - `circle`: `center`, `radius`.
  - `ring`: `center`, `outer_radius`, `inner_radius`.
  - `rect`: `center`, `width`, `height`, `corner_radius`, `angle_deg`.
  - `polygon`: `center`, `sides`, `radius`, `angle_deg`, `corner_radius`.
  - `line_screen`: `center`, `angle_deg`, `count`, `pitch`, `length`, `min_width`, `max_width`, `profile` (`constant`, `linear`, `center_bulge`, `center_pinch`, `sine`, `exponential`), `invert_profile`.
  - `radial_blades`: `center`, `count`, `inner_radius`, `outer_radius`, `angle_deg`, `twist_deg`, `inner_width_deg`, `outer_width_deg`, `curve_bias`.
  - `halftone_grid`: `center`, `cols`, `rows`, `pitch`, `shape` (`circle`, `square`, `diamond`), `min_size`, `max_size`, `field` (`radial_decay`, `radial_grow`, `linear_x`, `linear_y`, `diagonal`, `sine_ripple`).
- **Layers (`layers[]`)**: `id`, `op` (`"unite"`, `"subtract"`, `"intersect"`, `"xor"`), `halo`, `halo_join` (`"round"`, `"miter"`, `"bevel"`), `halo_cap` (`"round"`, `"butt"`, `"square"`), `halo_targets`, `shapes`, `clip_to`, `symmetry`.
- **Symmetry (`symmetry.type`)**: `"none"`, `"mirror_x"`, `"mirror_y"`, `"mirror_xy"`, `"rotate"` (`count`, `step_deg`, `scale_step`), `"glide_x"`.
- **Post-process (`post`)**: `canvas_size`, `padding` (in pixels, default `100`), `optical_center`, `invert`, `precision`, `fill` (default `"#000000"`, or `{"type": "linear"|"radial", "angle_deg": 0, "stops": [{"offset": 0, "color": "#..."}, ...]}`).

## Logotypes and Lockups

- **Standalone wordmarks (`WordmarkSpec`)**: Use any `.ttf` or `.otf` font path (`font_path`) when a logotype-only identity or paired wordmark is appropriate.
Supports `case` (`as_is`, `upper`, `lower`), `tracking_em`, `kerning_pairs`, `ink_trap`, and `stencil_cuts`.
- **Optical lockups (`LockupSpec`)**: Pair `mark_spec` + `wordmark_spec` (`horizontal`, `stacked`, `badge`).
Prefer `align: "optical_center"` or `"cap_height"` / `"x_height"` and fine-tune perceptual balance with `offset_x_u` / `offset_y_u` after inspecting `sheet.png`.

## Agent Workflow

1. **Define the concept and boolean blueprint**: Before writing JSON, state the visual metaphor, how positive and negative space interact, and the exact geometric relationships (shared radii, 30/45/60-degree angles, exact tangent points, or uniform seam widths).
2. **Build and visually inspect**: Compile with `brandspec build` (or a batch contact sheet) and inspect both `metrics.json` and the rendered image using your image reader.
Always inspect marks large (300px+), inverted on dark, and small (32px and 16px).
3. **Critique ruthlessly and refine**: Reject any mark that reads as a UI icon, a plain letter, a dense texture, a lumpy curve, or a weak silhouette at 16px.
Replace weak concepts completely rather than tweaking broken geometry.
4. **Scale in batches of 10**: When asked for a large library (e.g., 50 archetypes), never dump 50 uninspected specs in one pass.
Build, render, visually audit, and prune in batches of 10 across distinct conceptual territories (see [references/archetype-craft.md](references/archetype-craft.md)) before merging the final contact sheet.
5. **Interactive review rounds (`brandspec review`)**: Run `brandspec review --dir <path/to/out> --wait` to block for a single `POST /api/review` submission and print JSON (omit `--wait` to keep Studio open across rounds).
Each submission writes `review.json` (`schemaVersion: 2`, with `status` of `revise` or `reject`, `message`, `selected_candidate`, `pins`, and `frame_overrides`) and snapshots `rounds/round-N/` inside `--dir`, while canvas and Bento layouts persist in `studio.json`.
Advancing to Round 2 requires rebuilding into `--dir` (or clearing `review.json`).
6. **Final production export (`brandspec export`)**: Write a `brand.json` (`BrandManifest`) referencing the approved `mark`, `wordmark`, `lockups`, and `tokens` specs, then run `brandspec export brand.json --out-dir <kit-dir> --zip <brand-kit.zip>` (pass `--no-fonts` to skip bundling `.ttf`/`.otf` files into `source/fonts/`).
This outputs structured `svg/`, transparent `png/`, light and dark `jpg/`, logomark-only `web/` assets (`favicon.ico`, `favicon.svg`, PWA icons, `og-card.png`, `tokens.css`), and a self-contained `source/` directory that reproduces the entire kit offline.
