<p align="center">
  <img src="https://dl.rafifmsn.com/public/brandspec-thumb-1.jpg" alt="BrandSpec" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/rafifmsn/brandspec/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/rafifmsn/brandspec/ci.yml?branch=main&label=CI" alt="CI" />
  </a>
  <a href="https://pypi.org/project/brandspec/">
    <img src="https://img.shields.io/pypi/v/brandspec" alt="PyPI" />
  </a>
  <a href="https://github.com/rafifmsn/brandspec/blob/main/pyproject.toml">
    <img src="https://img.shields.io/badge/python-3.11%20|%203.12%20|%203.13-blue.svg" alt="Python 3.11+" />
  </a>
  <a href="https://github.com/rafifmsn/brandspec/blob/main/LICENSE">
    <img src="https://img.shields.io/badge/License-GPLv3-blue.svg" alt="License: GPL v3" />
  </a>
</p>

<p align="center">
  An agent-first deterministic brand engineering toolkit. Instead of letting AI agents write fragile raw SVG coordinates or guess spacing, <code>brandspec</code> pairs structured design skills and declarative JSON schemas with an exact geometry compiler and automated visual audit gate.
</p>

<p align="center">
  <a href="#motivation">Motivation</a> &middot;
  <a href="#how-it-works">How It Works</a> &middot;
  <a href="#installation">Installation</a> &middot;
  <a href="#documentation">Documentation</a> &middot;
  <a href="https://github.com/rafifmsn/brandspec/blob/main/docs/benchmarks.md">Benchmarks</a> &middot;
  <a href="#development">Development</a>
</p>

## Motivation

Native vector models like Recraft, QuiverAI, or open-weights options like StarVector excel at freeform illustration and fast zero-shot exploration, though they are probabilistic, hard to lock to an exact unit grid, and either sit behind metered APIs or require GPU weights.
BrandSpec is not trying to out-illustrate native vector diffusion; it is a deterministic brand engineering toolchain for coding agents, solo developers, and open-source repositories that need Git-tracked geometric marks, automated 24px and symmetry audits, outlined OpenType wordmarks, lockups, review loops, and repeatable offline delivery kits.
When you want deterministic, repeatable vector control directly inside a coding agent's CLI loop, separating design intent (declarative JSON) from exact path math works better.

## How It Works

You do not write specs or memorize CLI flags yourself; the bundled skill teaches your coding agent how to drive `brandspec` end to end.

1. **You provide**: A brand name, visual direction, and optionally a static `.ttf`/`.otf` font file or reference image.
2. **Your agent compiles and audits**: It writes structured JSON specs, compiles marks, wordmarks, and lockups into clean flattened SVGs, and checks automated legibility metrics plus an aspect-aware `sheet.png` preview.
3. **You review and export**: Approve directly from the preview images in chat (no browser required), or open the optional localhost Studio (`brandspec review`) for infinite-canvas comparison, color overrides, and pin comments, then export a complete delivery folder or `.zip` (`svg/`, transparent `png/`, light and dark `jpg/`, logomark-only `web/` icons, and a reproducible `source/` bundle).

<p align="center">
  <img src="https://dl.rafifmsn.com/public/brandspec-thumb-2.png" alt="BrandSpec Monochrome Marks, Layered Color Marks, Wordmark Lockups, and Infinite-Canvas Studio" width="100%" />
</p>

## Installation

Requires Python 3.11 to 3.13 and [`uv`](https://docs.astral.sh/uv/).

#### Step 1: Install the CLI

**Global install from PyPI (recommended):**

```bash
uv tool install brandspec
```

**Or run without installing via `uvx`:**

```bash
uvx brandspec archetypes
```

#### Step 2: Install the Agent Skill

```bash
npx skills add rafifmsn/brandspec
```

## Documentation

- [Benchmarks](https://github.com/rafifmsn/brandspec/blob/main/docs/benchmarks.md): Controlled 12-prompt comparison across Recraft v4.1 Vector, raw Frontier LLM SVG, and BrandSpec JSON with automated hygiene audits and blind pairwise VLM judging.
- [CLI and Spec Reference](https://github.com/rafifmsn/brandspec/blob/main/docs/reference.md): CLI command table, grid/shape DSL reference, and Python library export and audit API.
- [Studio Guide](https://github.com/rafifmsn/brandspec/blob/main/docs/studio.md): Infinite-canvas shortcuts, solid/gradient pickers, round branching, and Bento exports.
- [Architecture Decisions](https://github.com/rafifmsn/brandspec/blob/main/docs/decisions.md): Design trade-offs and runtime constraints.
- [Roadmap](https://github.com/rafifmsn/brandspec/blob/main/docs/roadmap.md): Planned milestones for color depth, canonicalization helpers, and brand system outputs.

### CLI Commands

<details>
<summary>Show all 20 commands</summary>

| Command | Description |
| :--- | :--- |
| `brandspec archetypes` | Lists all bundled mark starter templates. |
| `brandspec init <archetype> --out <path>` | Copies a bundled archetype spec to a working `spec.json`. |
| `brandspec build <spec.json\|-> [--out-dir <dir>] [--strict]` | Compiles `logo.svg`, `sheet.png`, `metrics.json`, `meta.json`, and locked `spec.json` (accepts `-` for stdin). Exits with code `2` under `--strict` if any quality warning triggers. |
| `brandspec batch <specs...\|-> [--out-dir <dir>] [--strict]` | Compiles multiple mark specs (files, JSON array, directory, or `-` stdin) in one pass into Studio-compatible folders and a combined positive/dark/24px `contact_sheet.png`. |
| `brandspec check <spec.json\|->` | Validates the schema and prints `metrics.json` without writing output files (accepts `-` for stdin). |
| `brandspec audit <file.svg\|-> [--symmetry <mode>] [--profile mark\|wordmark\|lockup] [--strict]` | Audits any external or compiled SVG for XML validity, embedded `<image>`/`<text>`, opaque backgrounds, fake white cutouts, 24px legibility, and centroid-centered symmetry IoU. |
| `brandspec schema <engine>` | Prints the JSON Schema for `mark`, `wordmark`, `lockup`, `tokens`, `kit`, `icons`, `pattern`, `sweep`, or `manifest`. |
| `brandspec sweep <spec.json> [--set path=v1,v2] [--sweep <sweep.json>]` | Compiles a bounded parameter matrix (`--max-variants`, `--only-passed`, `--review`) into studio-ready variants and `contact_sheet.png`. |
| `brandspec review --dir <dir> [--wait] [--timeout 900]` | Starts the localhost review console and optionally blocks until human pin feedback is submitted to `review.json`. |
| `brandspec serve --dir <dir> [--port 8420]` | Serves compiled outputs in the localhost review UI. |
| `brandspec export <brand.json> [--out-dir <dir>] [--zip <file.zip>] [--no-fonts]` | Compiles a `BrandManifest` (or `KitSpec`) directly from JSON specs into structured `svg/`, `png/`, `jpg/`, `web/`, and reproducible `source/` assets (including `icons` and `pattern` manifests). |
| `brandspec kit build <spec.json> [--out-dir <dir>] [--zip <file.zip>] [--no-fonts]` | Alias for `brandspec export`. |
| `brandspec tokens check <tokens.spec.json>` | Audits WCAG 2.1 and APCA contrast across declared token and surface pairs. |
| `brandspec palette extract <image> [--colors 6] [--out <path>]` | Quantizes a reference image into deterministic hex `tokens.spec.json`. |
| `brandspec wordmark fonts [--query <text>] [--json]` | Lists available `.ttf` and `.otf` system font paths for wordmarks. |
| `brandspec wordmark build <wordmark.spec.json> [--out-dir <dir>]` | Outlines static `.ttf`/`.otf` glyphs via `fontTools` into a tight aspect-ratio `wordmark.svg` with OpenType `GPOS` and legacy `kern` kerning, concavity-aware ink traps, stencil cuts, and `sheet.png`. |
| `brandspec lockup build <lockup.spec.json> [--out-dir <dir>]` | Pairs mark and wordmark into tight aspect-ratio horizontal, stacked, or badge `lockup.svg`, `lockup-clearspace.svg`, and `sheet.png`. |
| `brandspec icons build <icons.spec.json> [--out-dir <dir>]` | Compiles matched `24x24` icon sets inheriting mark geometry defaults. |
| `brandspec pattern build <pattern.spec.json> [--out-dir <dir>]` | Compiles 3x3 periodic-wrapped seamless tiling SVG patterns. |
| `brandspec install-skill [--target <preset-or-path>] [--force]` | Installs the bundled `SKILL.md` for AI agents (`agents`, `project`, `claude`, `cursor`, `codex`, `antigravity`, or a custom path). |

</details>

## Development

Run tests and build the wheel locally from a cloned repository:

```bash
uv sync --extra dev
uv run pytest -v
uv build
```
