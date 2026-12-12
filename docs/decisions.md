# Architecture and Design Decisions

## Product Positioning: Agent-First Compiler Over Browser Suite

BrandSpec does not try to replace Figma, Illustrator, or Coolors.co.
Browser design suites optimize for manual mouse dragging and visual palette browsing by humans, which demands heavy frontend frameworks and large dependency trees.
BrandSpec occupies the deterministic compiler layer for AI agents.
Agents handle coordinate math, color extraction from reference images, multi-variant parameter sweeps, and automated legibility and contrast checks in Python.
Humans focus strictly on creative direction: inspecting compiled sheets, comparing candidates, dropping coordinate-pinned notes, and signing off on deliverables.

## Runtime and Distribution: Pure Python Single Wheel

The CLI and all compilation engines must run with zero Node.js or browser build-tool runtime dependencies when installed via `uv tool install brandspec` or `uvx brandspec`.
Python stdlib `http.server.ThreadingHTTPServer` serves prebuilt static assets from `src/brandspec/studio/assets/` (compiled at dev time from `frontend/` via React + TypeScript + Vite).
Bundling the compiled static assets directly inside the Python wheel ensures instant cold startup and zero Node.js requirement for end users.

## Wordmarks and Presentation: `fontTools` Plus Infinite-Canvas Bento Over Satori

Satori converts HTML/CSS into SVG, but it requires Node.js and yields layout trees rather than editable glyph contours.
For production vector typography, `engines/wordmark` uses `fontTools` and `skia-pathops` in pure Python so agents can carve real ink traps, add stencil cuts, adjust optical kerning, and output clean flattened SVG paths.
Presentation previews render inside the `studio` browser UI using a drag-to-reorder Bento grid and live SVG/surface color overrides without introducing Node.js at runtime.

## Schema Composition: Modular Specs Over Monolith

`MarkSpec` (`schemaVersion: 1`) remains focused on single-mark geometry so agents can iterate without navigating unrelated token or export blocks.
New engines (`tokens`, `wordmark`, `lockup`, `kit`, `icons`, `pattern`) use dedicated sibling schema files (`*.spec.json`) composed optionally by a root `brand.json` manifest.
Sweep configurations stay external via CLI `--set` flags or a separate `sweep.json` file rather than embedding sweep matrices inside `MarkSpec`.

## Studio Visual Design System and Anti-Slop Rules

The `studio` web interface uses Starwind UI components (`tailwind-variants`) styled with Tailwind CSS v4 dark-mode tokens from `frontend/src/styles/starwind.css` and inline SVG Remix Icons (`frontend/src/components/RemixIcons.tsx`).
Implementing agents must adhere strictly to these tokens and constraints:

| Token | Dark Value | Role |
| :--- | :--- | :--- |
| `--background` | `oklch(0.125 0 0)` | Root viewport background |
| `--sidebar-background` | `oklch(0.155 0 0)` | Floating docks, topbar pills, and tool rail |
| `--card` | `oklch(0.165 0 0)` | Secondary buttons, inputs, and recessed wells |
| `--popover` | `oklch(0.195 0 0)` | Floating popovers and dialogs |
| `--secondary` | `oklch(0.22 0 0)` | Hover surfaces and sidebar active items (`--sidebar-accent`) |
| `--accent` | `oklch(0.265 0 0)` | Active monochrome tabs, tools, and toggle controls |
| `--border` | `oklch(1 0 0 / 8%)` | Default `1px solid` hairline dividers and panel edges |
| `--input` | `oklch(1 0 0 / 13%)` | Interactive control and active state borders |
| `--foreground` | `oklch(0.96 0 0)` | Primary text and high-contrast submit CTA background |
| `--muted-foreground` | `oklch(0.68 0 0)` | Secondary labels, inactive tabs, and quiet metadata |

Typography uses a single sans-serif family throughout (`"Instrument Sans", system-ui, -apple-system, "Segoe UI", sans-serif`).
Do not load or pair a monospace font anywhere in the UI; apply `font-variant-numeric: tabular-nums` on the same sans-serif font for all coordinates, ratios, and counts.
Reject AI-slop clutter: omit decorative status dots, sparkle icons, gradient text, nested cards-inside-cards, unrequested notification bells, and filler copy.
Use clean `16px` to `24px` panel spacing, `1px` hairline separation, and clear functional controls only.

## Skill Packaging: Single Source via Hatchling

`skills/brandspec/SKILL.md` remains the sole canonical skill file in git so both repo clones and `npx skills add rafifmsn/brandspec` stay aligned.
`pyproject.toml` maps `skills/brandspec/SKILL.md` into the wheel via `[tool.hatch.build.targets.wheel.force-include]` so `brandspec install-skill` reads it from `importlib.resources` with zero duplicate files checked into git.
