# BrandSpec Roadmap

BrandSpec is maintained as deterministic brand engineering infrastructure for coding agents and Git-tracked repositories.
Rather than competing with native vector diffusion on freeform illustration, development focuses on tightening the human-agent iteration loop, vector hygiene, and complete brand system exports.

## v0.5.4 (Current Release)

- **Studio per-layer color and gradient editing:** Parse compiled solid, linear, and radial SVG fills accurately, scope inline `<defs>` IDs per frame to eliminate multi-frame gradient collisions, support per-layer editing with canvas hover highlight, and persist `layer_fills` into `review.json`.
- **Marquee multi-select and Figma-style batch inspector:** Add cursor click-drag selection, `Ctrl/Cmd + A`, and live shared/`Mixed` editing for layout, surface fills, and mark fills across multi-frame selections.
- **Compiler boolean sliver pruning:** Deterministically prune microscopic orphan contours introduced by `halo`, `subtract`, `intersect`, and `xor` boolean carving (configurable via `post.prune_slivers`) while preserving intentional small shapes and holes.
- **OG card redesign (#39 / #40) and BrandSpec polish:** Borderless vector `web/og-card.png` export and consistent `BrandSpec` branding across Studio and documentation.

## v0.6.0 (Color Depth and Multi-Color Audits)

- **Native opacity in Python `FillSpec`:** Add optional `opacity` to solid fills, layer fills, and `GradientStop` so translucent overlapping prism and Venn marks compile deterministically from `spec.json` without Studio-only overrides.
- **Multi-color contrast and legibility checks:** Extend `brandspec audit` to check internal layer contrast and dark/light surface legibility on layered color marks in addition to monochrome silhouettes.
- **Deterministic SVG canonicalization helper (`brandspec from-svg`):** Convert external or reference SVGs into clean grid-normalized `curve_path` starter `spec.json` files so coding agents can refactor, audit, and version existing marks inside Git without blind coordinate transcription.

## v0.7.0+ (Brand System Outputs)

- **Framework-ready design tokens:** Emit CSS custom properties, Tailwind v4 `@theme` blocks, and typed token modules alongside `tokens.spec.json`.
- **Component and snippet exports:** Generate copy-paste `<BrandMark />` components and favicon HTML snippets directly inside `brandspec export`.
- **Static brand guidelines bundle:** Emit a self-contained offline HTML brand sheet inside the delivery bundle covering clearspace, minimum sizes, color contrast pairs, and typography specs.

## Non-Goals

- **Freeform illustration or mascot generation:** Use native vector diffusion models (such as Recraft or QuiverAI) for organic artwork and mascots.
- **Hosted SaaS or mandatory accounts:** BrandSpec stays local-first, CPU-only, deterministic, and zero-telemetry inside your repository and CLI workflow.
