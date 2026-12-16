"""Generate publication-grade benchmark charts and visual sample strip from frozen JSON results."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = REPO_ROOT / "bench" / "results"
DOCS_DIR = REPO_ROOT / "docs"

NAVY = "#1d3b8b"
TEAL = "#0d7368"
BLUE = "#0077be"
SLATE = "#94a3b8"
LIGHT_SLATE = "#cbd5e1"
TEXT = "#1e293b"
MUTED = "#64748b"
GRID = "#e2e8f0"


def _style_axis(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(LIGHT_SLATE)
    ax.spines["bottom"].set_color(LIGHT_SLATE)
    ax.tick_params(colors="#475569", labelsize=9.5)
    ax.grid(axis=grid_axis, linestyle="--", color=GRID, alpha=0.9, zorder=0)
    ax.set_axisbelow(True)


def build_chart() -> Path:
    run_data = json.loads((RESULTS_DIR / "run_summary.json").read_text(encoding="utf-8"))
    judge_data = json.loads((RESULTS_DIR / "judge_summary.json").read_text(encoding="utf-8"))
    records = run_data["records"]
    n = len(records)

    arms = ["recraft", "raw_svg", "brandspec"]
    arm_labels = ["Recraft v4.1\nVector", "Sonnet 5.5\nRaw SVG", "Sonnet 5.5 +\nBrandSpec"]

    audit_pass_pct = []
    avg_sym_pct = []
    vlm_win_pct = []
    avg_paths = []
    total_costs = []
    avg_latencies = []

    wins = {a: 0.0 for a in arms}
    matches = {a: 0 for a in arms}
    for item in judge_data["results"]:
        for m in item["matches"]:
            a1, a2, w = m["arm_1"], m["arm_2"], m["consensus_winner"]
            matches[a1] += 1
            matches[a2] += 1
            if w == a1:
                wins[a1] += 1.0
            elif w == a2:
                wins[a2] += 1.0
            else:
                wins[a1] += 0.5
                wins[a2] += 0.5

    for arm in arms:
        audits = [r["audits"][arm] for r in records]
        metas = [r["meta"][arm] for r in records]
        sym_vals = [a["symmetry_iou"] for a in audits if a.get("symmetry_iou") is not None]
        audit_pass_pct.append(100.0 * sum(1 for a in audits if a["passed"]) / n)
        avg_sym_pct.append(100.0 * sum(sym_vals) / len(sym_vals))
        vlm_win_pct.append(100.0 * wins[arm] / matches[arm])
        avg_paths.append(sum(a["path_count"] for a in audits) / n)
        total_costs.append(sum(m.get("cost_usd", 0.0) for m in metas))
        avg_latencies.append(sum(m.get("latency_s", 0.0) for m in metas) / n)

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, axes = plt.subplots(1, 3, figsize=(17.2, 5.0), dpi=220, facecolor="#ffffff")
    fig.subplots_adjust(left=0.042, right=0.980, top=0.86, bottom=0.16, wspace=0.44)

    # Panel 1: Grouped Bar - Quality vs Production Readiness (%)
    ax = axes[0]
    _style_axis(ax, "y")
    x = np.arange(len(arms))
    w = 0.22
    gap = 0.25
    b1 = ax.bar(x - gap, audit_pass_pct, width=w, color=TEAL, label="Production Audit Pass", zorder=3)
    b2 = ax.bar(x, avg_sym_pct, width=w, color=NAVY, label="Avg Symmetry IoU", zorder=3)
    b3 = ax.bar(x + gap, vlm_win_pct, width=w, color=SLATE, label="Blind VLM Win-Rate", zorder=3)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                h + 1.8,
                f"{h:.1f}%",
                ha="center",
                va="bottom",
                fontsize=7.6,
                color=TEXT,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(arm_labels, fontsize=9.0, color=TEXT)
    ax.set_ylim(0, 114)
    ax.set_ylabel("Score (%)", fontsize=10, color="#475569")
    ax.set_title("Production Readiness vs. Aesthetics (12 Marks)", fontsize=11.5, color=TEXT, pad=12)
    ax.legend(frameon=False, fontsize=8.3, loc="upper left", ncol=1)

    # Panel 2: Per-Prompt Symmetry IoU (9 symmetry-constrained marks)
    ax = axes[1]
    _style_axis(ax, "x")
    sym_records = [r for r in records if r.get("symmetry") is not None]
    label_map = {
        "01-iso-ribbon-knot": "Iso Ribbon (3x)",
        "02-arch-portal": "Arch Portal (X)",
        "03-polar-aperture-4": "Polar Aperture (4x)",
        "04-vesica-orbit": "Vesica Orbit (2x)",
        "05-squircle-beacon": "Squircle Beacon (X)",
        "06-chevron-bridge": "Chevron Bridge (X)",
        "07-hex-chamber": "Hex Chamber (6x)",
        "10-quad-clover-xor": "Quad Clover (XY)",
        "12-split-monolith": "Split Monolith (Y)",
    }
    short_names = [label_map.get(r["id"], r["id"]) for r in sym_records]
    y_pos = np.arange(len(sym_records))
    rec_sym = [r["audits"]["recraft"]["symmetry_iou"] * 100.0 for r in sym_records]
    raw_sym = [r["audits"]["raw_svg"]["symmetry_iou"] * 100.0 for r in sym_records]
    bs_sym = [r["audits"]["brandspec"]["symmetry_iou"] * 100.0 for r in sym_records]

    ax.axvline(92.0, color="#dc2626", linestyle=":", linewidth=1.2, alpha=0.75, zorder=2, label="Pass gate (92%)")
    for idx in range(len(sym_records)):
        lo = min(rec_sym[idx], raw_sym[idx], bs_sym[idx])
        hi = max(rec_sym[idx], raw_sym[idx], bs_sym[idx])
        ax.plot([lo, hi], [y_pos[idx], y_pos[idx]], color=LIGHT_SLATE, linewidth=1.5, zorder=2)

    ax.scatter(rec_sym, y_pos, color=SLATE, s=46, zorder=4, label="Recraft v4.1")
    ax.scatter(raw_sym, y_pos, color=NAVY, s=46, marker="s", zorder=4, label="Sonnet Raw SVG")
    ax.scatter(bs_sym, y_pos, color=TEAL, s=58, marker="D", zorder=5, label="BrandSpec")

    ax.set_yticks(y_pos)
    ax.set_yticklabels(short_names, fontsize=8.4, color=TEXT)
    ax.invert_yaxis()
    ax.set_xlim(40, 103)
    ax.set_xlabel("Symmetry IoU (%)", fontsize=10, color="#475569")
    ax.set_title("Per-Prompt Symmetry Precision (9 Marks)", fontsize=11.5, color=TEXT, pad=12)
    ax.legend(frameon=False, fontsize=8.2, loc="center left")

    # Panel 3: Vector Path Cleanliness & Cost (Horizontal Bars)
    ax = axes[2]
    _style_axis(ax, "x")
    y3 = np.arange(len(arms))
    colors3 = [SLATE, NAVY, TEAL]
    bars3 = ax.barh(y3, avg_paths, height=0.48, color=colors3, zorder=3)
    for bar, p_cnt, cost, lat, col in zip(bars3, avg_paths, total_costs, avg_latencies, colors3):
        txt_col = TEAL if col == TEAL else TEXT
        unit_lbl = "path" if abs(p_cnt - 1.0) < 0.05 else "paths"
        ax.text(
            p_cnt + 0.25,
            bar.get_y() + bar.get_height() / 2.0,
            f"{p_cnt:.1f} {unit_lbl} (${cost:.2f}, {lat:.1f}s/mark)",
            va="center",
            ha="left",
            fontsize=8.8,
            color=txt_col,
        )
    ax.set_yticks(y3)
    ax.set_yticklabels(arm_labels, fontsize=9.0, color=TEXT)
    ax.invert_yaxis()
    ax.set_xlim(0, 14.5)
    ax.set_xlabel("Average SVG <path> Count (Lower = Cleaner)", fontsize=10, color="#475569")
    ax.set_title("Vector Complexity, Cost & Latency", fontsize=11.5, color=TEXT, pad=12)

    out_path = DOCS_DIR / "benchmarks.png"
    fig.savefig(out_path, dpi=220, facecolor="#ffffff")
    plt.close(fig)
    return out_path


def build_curated_visual_strip() -> Path:
    """Build a compact landscape 3-row x 6-column visual comparison grid matching benchmarks.png."""
    run_data = json.loads((RESULTS_DIR / "run_summary.json").read_text(encoding="utf-8"))
    rec_map = {r["id"]: r for r in run_data["records"]}
    featured = [
        ("02-arch-portal", "Arch Portal\n(mirror_x)"),
        ("04-vesica-orbit", "Vesica Orbit\n(rotate_2)"),
        ("07-hex-chamber", "Hex Chamber\n(rotate_6)"),
        ("09-iso-cube-cut", "Iso Cube Cut\n(asymmetric)"),
        ("10-quad-clover-xor", "Quad Clover\n(mirror_xy)"),
        ("12-split-monolith", "Split Monolith\n(mirror_y)"),
    ]
    arms = [
        ("recraft", "Recraft v4.1\nVector", SLATE),
        ("raw_svg", "Sonnet 5.5\nRaw SVG", NAVY),
        ("brandspec", "Sonnet 5.5 +\nBrandSpec", TEAL),
    ]

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, axes = plt.subplots(
        len(arms),
        len(featured),
        figsize=(15.0, 6.2),
        dpi=200,
        facecolor="#ffffff",
    )
    fig.subplots_adjust(left=0.105, right=0.985, top=0.885, bottom=0.055, wspace=0.10, hspace=0.22)

    for row, (arm, row_label, accent) in enumerate(arms):
        for col, (pid, col_label) in enumerate(featured):
            ax = axes[row, col]
            rec = rec_map[pid]
            audit = rec["audits"][arm]
            passed = audit.get("passed", False)

            w_path = RESULTS_DIR / pid / f"{arm}-white.png"
            if w_path.is_file():
                arr = np.asarray(Image.open(w_path).convert("RGB"))
                # Tight crop excess white margin slightly while preserving centered proportions
                h_img, w_img = arr.shape[:2]
                crop = int(h_img * 0.06)
                ax.imshow(arr[crop : h_img - crop, crop : w_img - crop])
            ax.set_xticks([])
            ax.set_yticks([])

            border_col = TEAL if passed else LIGHT_SLATE
            lw = 1.6 if passed else 0.9
            for spine in ax.spines.values():
                spine.set_color(border_col)
                spine.set_linewidth(lw)

            if row == 0:
                ax.set_title(col_label, fontsize=9.2, color=TEXT, pad=7)
            if col == 0:
                ax.set_ylabel(
                    row_label,
                    fontsize=9.5,
                    fontweight="bold" if arm == "brandspec" else "normal",
                    color=accent if arm == "brandspec" else TEXT,
                    rotation=0,
                    ha="right",
                    va="center",
                    labelpad=14,
                )

            tag = "PASS" if passed else "FAIL"
            sym_v = audit.get("symmetry_iou")
            sym_s = f" {sym_v * 100:.0f}%" if sym_v is not None else ""
            p_cnt = audit.get("path_count", 0)
            p_lbl = "1 path" if p_cnt == 1 else f"{p_cnt} paths"
            status_col = TEAL if passed else "#b91c1c"
            ax.set_xlabel(f"{tag}{sym_s} | {p_lbl}", fontsize=7.8, color=status_col, labelpad=4)

    out_path = DOCS_DIR / "benchmarks-samples.png"
    fig.savefig(out_path, dpi=200, facecolor="#ffffff")
    plt.close(fig)
    return out_path


def main() -> None:
    p1 = build_chart()
    p2 = build_curated_visual_strip()
    print(f"Generated {p1} and {p2}")


if __name__ == "__main__":
    main()
