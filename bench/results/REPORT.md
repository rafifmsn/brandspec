# Monochrome Geometric Logo Benchmark Report

Evaluated **12 frozen prompts** across 3 stateless arms:
- **Arm 1 (`recraft`)**: `recraft/recraft-v4.1-vector` (native vector API)
- **Arm 2 (`raw_svg`)**: `anthropic/claude-sonnet-5.5` writing raw `<svg>` directly (control)
- **Arm 3 (`brandspec`)**: `anthropic/claude-sonnet-5.5` writing `brandspec` JSON compiled locally
- **Axis 1 Blind VLM Judge**: `google/gemini-4-carbon` (position-swapped A/B pairs)

## Headline Scorecard

| Arm | Valid XML | Transparency Clean | Avg Symmetry IoU | Production Audit Pass | Blind VLM Win-Rate | Avg VLM Score | Avg Paths | Avg Latency | Total Cost |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `recraft` | 12/12 | 12/12 | 0.8423 | **5/12** | **64.6%** | 5.38/10 | 7.8 | 8.04s | $0.9600 |
| `raw_svg` | 12/12 | 12/12 | 0.9387 | **8/12** | **39.6%** | 4.60/10 | 2.2 | 4.08s | $0.0597 |
| `brandspec` | 12/12 | 12/12 | 0.9814 | **9/12** | **45.8%** | 4.83/10 | 1.0 | 9.17s | $0.2778 |

## Per-Prompt Breakdown

| Prompt | Symmetry | Recraft Audit | Raw SVG Audit | BrandSpec Audit | Comparison Sheet |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `01-iso-ribbon-knot` | `rotate_3` | PASS (sym=0.93) | FAIL (sym=0.91) | FAIL (sym=0.95) | [comparison.png](01-iso-ribbon-knot/comparison.png) |
| `02-arch-portal` | `mirror_x` | FAIL (sym=0.88) | PASS (sym=0.96) | PASS (sym=1.00) | [comparison.png](02-arch-portal/comparison.png) |
| `03-polar-aperture-4` | `rotate_4` | FAIL (sym=0.85) | PASS (sym=0.96) | PASS (sym=0.99) | [comparison.png](03-polar-aperture-4/comparison.png) |
| `04-vesica-orbit` | `rotate_2` | FAIL (sym=0.82) | FAIL (sym=0.87) | PASS (sym=0.98) | [comparison.png](04-vesica-orbit/comparison.png) |
| `05-squircle-beacon` | `mirror_x` | PASS (sym=0.97) | FAIL (sym=0.98) | FAIL (sym=0.97) | [comparison.png](05-squircle-beacon/comparison.png) |
| `06-chevron-bridge` | `mirror_x` | PASS (sym=0.96) | PASS (sym=0.97) | PASS (sym=0.97) | [comparison.png](06-chevron-bridge/comparison.png) |
| `07-hex-chamber` | `rotate_6` | FAIL (sym=0.78) | FAIL (sym=0.87) | PASS (sym=0.98) | [comparison.png](07-hex-chamber/comparison.png) |
| `08-tapered-crest` | `-` | FAIL | PASS | FAIL | [comparison.png](08-tapered-crest/comparison.png) |
| `09-iso-cube-cut` | `-` | PASS | PASS | PASS | [comparison.png](09-iso-cube-cut/comparison.png) |
| `10-quad-clover-xor` | `mirror_xy` | FAIL (sym=0.94) | PASS (sym=0.98) | PASS (sym=0.99) | [comparison.png](10-quad-clover-xor/comparison.png) |
| `11-crescent-sails` | `-` | PASS | PASS | PASS | [comparison.png](11-crescent-sails/comparison.png) |
| `12-split-monolith` | `mirror_y` | FAIL (sym=0.46) | PASS (sym=0.96) | PASS (sym=0.99) | [comparison.png](12-split-monolith/comparison.png) |
