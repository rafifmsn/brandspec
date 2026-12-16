# Benchmarks

BrandSpec separates design intent (declarative JSON on square, isometric, or polar grids) from exact vector math (`skia-pathops` booleans and `fontTools` glyph outlining).
To test whether a deterministic compiler actually beats raw SVG generation or native vector APIs in real engineering workflows, we evaluated 12 frozen monochrome geometric logomark prompts across three stateless arms using two independent axes: deterministic production vector audits (`brandspec audit`) and blinded, position-swapped VLM pairwise judging (`google/gemini-4-carbon`, 72 checks).

> These measurements were captured on `brandspec v0.5.3` under pure single-shot generation with zero visual self-check retries.
> Because brandspec is built for an inspect-and-refine loop (`metrics.json` and `sheet.png`), scoring 75.0% audit pass, 98.1% symmetry IoU, and 45.8% blind VLM win-rate on a blind first pass establishes a solid baseline floor rather than its ceiling.

![BrandSpec 3-Arm Benchmarks](benchmarks.png)

## Headline Scorecard

| Arm | Model | Valid XML | Transparency Clean | Avg Symmetry IoU | Production Audit Pass | Blind VLM Win-Rate | Avg VLM Score | Avg Paths | Avg Latency | Total Cost |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Arm 1 (`recraft`)** | `recraft/recraft-v4.1-vector` | 12/12 | 12/12 | 84.2% | 5/12 (41.7%) | **64.6%** | **5.38/10** | 7.8 | 8.04s | $0.9600 |
| **Arm 2 (`raw_svg`)** | `anthropic/claude-sonnet-5.5` | 12/12 | 12/12 | 93.9% | 8/12 (66.7%) | 39.6% | 4.60/10 | 2.2 | **4.08s** | **$0.0597** |
| **Arm 3 (`brandspec`)** | `anthropic/claude-sonnet-5.5` + `brandspec` | 12/12 | 12/12 | **98.1%** | **9/12 (75.0%)** | 45.8% | 4.83/10 | **1.0** | 9.17s | $0.2778 |

## Ranking and Trade-Off Analysis

The benchmark intentionally measures two orthogonal qualities because native vector models and deterministic compilers solve different stages of the brand pipeline.

1. **Production Vector Hygiene and Precision (1st: BrandSpec, 2nd: Raw SVG, 3rd: Recraft v4.1):**
   BrandSpec leads on every deterministic engineering check, passing 9/12 prompts single-shot with **98.1% average symmetry IoU** and **1.0 merged compound `<path>`** per mark.
   On strict rotational prompts (`04-vesica-orbit`, `07-hex-chamber`), BrandSpec stays locked at 98% IoU while raw LLM SVG drops to 87% and Recraft drops to 78% to 82%.
   Recraft passes only 5/12 prompts on the production gate, fragmenting marks into 7.8 paths on average (up to 25 paths on `07-hex-chamber`) and drifting off symmetry on mirror and polar tasks (`0.46` on `12-split-monolith`).
2. **Zero-Shot Aesthetic Polish (1st: Recraft v4.1, 2nd: BrandSpec, 3rd: Raw SVG):**
   Recraft wins the blinded `google/gemini-4-carbon` pairwise aesthetic preference at **64.6% win-rate** (`5.38/10`), confirming that native vector diffusion remains strongest for fast, divergent visual exploration.
3. **Controlled Ablation (Same Frontier LLM, Raw SVG vs. BrandSpec):**
   Holding the model identical (`anthropic/claude-sonnet-5.5`, `reasoning.effort="low"`, zero visual inspection loop), compiling through BrandSpec beats raw `<svg>` on **both** axes: higher Production Audit Pass (`75.0%` vs `66.7%`), higher exact symmetry (`98.1%` vs `93.9%`), cleaner geometry (`1.0` vs `2.2` paths), and higher blind VLM win-rate (`45.8%` vs `39.6%`).
   Raw SVG remains faster and cheaper per single shot (`4.08s`, `$0.06` vs `9.17s`, `$0.28`), while BrandSpec unlocks parametric Git diffs, exact boolean halos, and deterministic lockup/favicon kit generation.

## Visual Proof (Generated Marks)

Below is a 6-prompt side-by-side comparison across all three arms showing actual rendered outputs, audit pass/fail status, measured symmetry IoU, and `<path>` counts.
Notice `04-vesica-orbit` (true transparent halo gaps at crossings), `07-hex-chamber` (clean 6-fold turbine in 1 path vs. 25 fragmented paths), and `09-iso-cube-cut` (all three isometric faces plus the inner corner notch in 1 path).

![Side-by-Side Generated Marks](benchmarks-samples.png)

Inspect the complete uncurated 12x3 visual matrix and all 36 raw `.svg` files in [bench/results/overview-12x3.png](../bench/results/overview-12x3.png) and [bench/results/REPORT.md](../bench/results/REPORT.md).

## Methodology and Reproduction

All 12 prompts are frozen in [bench/prompts.json](../bench/prompts.json).
Every arm ran through stateless OpenRouter API calls with no shared workspace skills, no hidden tool loops, and at most one syntax-repair retry on invalid XML or JSON.
Visual judging anonymized and shuffled every image pair across both A/B and B/A positions (72 calls total) to eliminate position bias.

Run the benchmark and regenerate charts locally (using an ephemeral `matplotlib` environment without adding chart dependencies to `brandspec`):

```bash
# 1. Provide OPENROUTER_API_KEY in bench/.env, then run all 3 arms
uv run python bench/run.py --max-budget 4.00

# 2. Run blinded position-swapped VLM pairwise judging
uv run python bench/judge.py --max-budget 2.50

# 3. Regenerate docs/benchmarks.png and docs/benchmarks-samples.png with zero package bloat
uv run --with matplotlib python bench/plot_benchmarks.py
```
