<p align="center">
  <img src="./brandspec-thumb-1.jpg" alt="Brandspec" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/rafifmsn/brandspec/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/rafifmsn/brandspec/ci.yml?branch=main&label=CI" alt="CI" />
  </a>
  <a href="https://pypi.org/project/brandspec/">
    <img src="https://img.shields.io/pypi/v/brandspec" alt="PyPI" />
  </a>
  <a href="./pyproject.toml">
    <img src="https://img.shields.io/badge/python-3.11%20|%203.12%20|%203.13-blue.svg" alt="Python 3.11+" />
  </a>
  <a href="./LICENSE">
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
  <a href="#development">Development</a>
</p>

## Motivation

Native vector models like Recraft, QuiverAI, or open-weights options like StarVector do a strong job generating logos, though they are probabilistic, difficult to lock to an exact unit grid, and either sit behind an API or require GPU weights.
When you want deterministic, repeatable vector control directly inside a coding agent's CLI loop, separating design intent (declarative JSON) from exact path math works better.

## How It Works

You do not write specs or memorize CLI flags yourself; the bundled skill teaches your coding agent how to drive `brandspec` end to end.

1. **You provide**: A brand name, visual direction, and optionally a static `.ttf`/`.otf` font file or reference image.
2. **Your agent compiles and audits**: It writes structured JSON specs, compiles marks, wordmarks, and lockups into clean flattened SVGs, and checks automated legibility metrics plus an aspect-aware `sheet.png` preview.
3. **You review and export**: Approve directly from the preview images in chat (no browser required), or open the optional localhost Studio (`brandspec review`) for infinite-canvas comparison, color overrides, and pin comments, then export a complete delivery folder or `.zip` (`svg/`, transparent `png/`, light and dark `jpg/`, logomark-only `web/` icons, and a reproducible `source/` bundle).

<p align="center">
  <img src="./brandspec-thumb-2.jpg" alt="Brandspec Infinite-Canvas Studio, Bento Preview, and Archetype Marks" width="100%" />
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

- [CLI and Specification Reference](docs/reference.md): Full CLI command table, grid/shape DSL reference, and Python library export API.
- [Studio Guide](docs/studio.md): Infinite-canvas shortcuts, solid/gradient pickers, round branching, and Bento exports.
- [Architecture Decisions](docs/decisions.md): Design trade-offs and runtime constraints.

## Development

Run tests and build the wheel locally from a cloned repository:

```bash
uv sync --extra dev
uv run pytest -v
uv build
```
