"""Blinded, position-swapped VLM pairwise judge and shareable Markdown report generator."""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re
import time
from typing import Any
import urllib.error
import urllib.request

from PIL import Image

BENCH_DIR = Path(__file__).resolve().parent
DEFAULT_JUDGE_MODEL = "google/gemini-4-carbon"

ARMS = ("recraft", "raw_svg", "brandspec")
PAIRS = (("recraft", "raw_svg"), ("recraft", "brandspec"), ("raw_svg", "brandspec"))

JUDGE_SYSTEM_PROMPT = (
    "You are an impartial senior brand identity director evaluating two anonymized monochrome geometric logo candidates "
    "(Candidate A on the left, Candidate B on the right) for the same design brief.\n"
    "Judge ONLY visual craft, prompt adherence, geometric precision, optical balance, and 24px icon readability.\n"
    "Return ONLY valid JSON with keys:\n"
    '{"winner": "A" | "B" | "TIE", "score_a": 1-10, "score_b": 1-10, "reason": "1 concise sentence"}'
)


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _img_data_url(path: Path) -> str:
    img = Image.open(path).convert("RGB").resize((256, 256))
    import io

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _post_chat(api_key: str, model: str, messages: list[dict[str, Any]]) -> tuple[dict[str, Any], float]:
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": 0.0,
            "max_tokens": 1024,
            "reasoning": {"effort": "low"},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/rafifmsn/brandspec",
            "X-Title": "brandspec-benchmark-judge",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            res = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {err_body[:400]}") from exc

    content = res["choices"][0]["message"].get("content", "")
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    usage = res.get("usage") or {}
    cost = usage.get("cost")
    if cost is None:
        pt = int(usage.get("prompt_tokens", 0))
        ct = int(usage.get("completion_tokens", 0))
        cost = (pt * 4.0 + ct * 20.0) / 1_000_000.0

    m = re.search(r"\{[\s\S]*\}", str(content))
    if not m:
        return {"winner": "TIE", "score_a": 5, "score_b": 5, "reason": f"Unparsed: {str(content)[:80]}"}, float(cost)
    try:
        parsed = json.loads(m.group(0))
    except json.JSONDecodeError:
        parsed = {"winner": "TIE", "score_a": 5, "score_b": 5, "reason": "Malformed JSON"}
    return parsed, float(cost)


def judge_pair(
    api_key: str,
    model: str,
    prompt_text: str,
    img_a: Path,
    img_b: Path,
) -> tuple[dict[str, Any], float]:
    messages = [
        {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": f"Design brief:\n{prompt_text}\n\nImage 1 is Candidate A. Image 2 is Candidate B."},
                {"type": "image_url", "image_url": {"url": _img_data_url(img_a)}},
                {"type": "image_url", "image_url": {"url": _img_data_url(img_b)}},
            ],
        },
    ]
    return _post_chat(api_key, model, messages)


def generate_report(out_root: Path, run_summary: dict[str, Any], judge_data: dict[str, Any]) -> Path:
    records = run_summary["records"]
    n = max(1, len(records))

    arm_stats: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        audits = [r["audits"][arm] for r in records]
        metas = [r["meta"][arm] for r in records]
        sym_vals = [a["symmetry_iou"] for a in audits if a.get("symmetry_iou") is not None]
        arm_stats[arm] = {
            "valid_xml": sum(1 for a in audits if a["valid_xml"]),
            "transparency_clean": sum(1 for a in audits if a["transparency_clean"]),
            "audit_pass": sum(1 for a in audits if a["passed"]),
            "avg_sym_iou": round(sum(sym_vals) / len(sym_vals), 4) if sym_vals else None,
            "avg_paths": round(sum(a["path_count"] for a in audits) / n, 1),
            "avg_latency": round(sum(m.get("latency_s", 0.0) for m in metas) / n, 2),
            "total_cost": round(sum(m.get("cost_usd", 0.0) for m in metas), 4),
            "vlm_wins": 0.0,
            "vlm_matches": 0,
            "vlm_scores": [],
        }

    for j_item in judge_data.get("results", []):
        for match in j_item.get("matches", []):
            a1, a2 = match["arm_1"], match["arm_2"]
            w = match["consensus_winner"]
            arm_stats[a1]["vlm_matches"] += 1
            arm_stats[a2]["vlm_matches"] += 1
            if w == a1:
                arm_stats[a1]["vlm_wins"] += 1.0
            elif w == a2:
                arm_stats[a2]["vlm_wins"] += 1.0
            else:
                arm_stats[a1]["vlm_wins"] += 0.5
                arm_stats[a2]["vlm_wins"] += 0.5
            arm_stats[a1]["vlm_scores"].append(match["avg_score_1"])
            arm_stats[a2]["vlm_scores"].append(match["avg_score_2"])

    lines: list[str] = [
        "# Monochrome Geometric Logo Benchmark Report",
        "",
        f"Evaluated **{len(records)} frozen prompts** across 3 stateless arms:",
        f"- **Arm 1 (`recraft`)**: `{run_summary['recraft_model']}` (native vector API)",
        f"- **Arm 2 (`raw_svg`)**: `{run_summary['llm_model']}` writing raw `<svg>` directly (control)",
        f"- **Arm 3 (`brandspec`)**: `{run_summary['llm_model']}` writing `brandspec` JSON compiled locally",
        f"- **Axis 1 Blind VLM Judge**: `{judge_data.get('judge_model', 'none')}` (position-swapped A/B pairs)",
        "",
        "## Headline Scorecard",
        "",
        "| Arm | Valid XML | Transparency Clean | Avg Symmetry IoU | Production Audit Pass | Blind VLM Win-Rate | Avg VLM Score | Avg Paths | Avg Latency | Total Cost |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm in ARMS:
        s = arm_stats[arm]
        win_rate = f"{(100.0 * s['vlm_wins'] / s['vlm_matches']):.1f}%" if s["vlm_matches"] else "n/a"
        avg_vlm = f"{(sum(s['vlm_scores']) / len(s['vlm_scores'])):.2f}/10" if s["vlm_scores"] else "n/a"
        sym_s = f"{s['avg_sym_iou']:.4f}" if s["avg_sym_iou"] is not None else "n/a"
        lines.append(
            f"| `{arm}` | {s['valid_xml']}/{n} | {s['transparency_clean']}/{n} | {sym_s} | "
            f"**{s['audit_pass']}/{n}** | **{win_rate}** | {avg_vlm} | {s['avg_paths']} | "
            f"{s['avg_latency']}s | ${s['total_cost']:.4f} |"
        )

    lines.extend(["", "## Per-Prompt Breakdown", ""])
    lines.append("| Prompt | Symmetry | Recraft Audit | Raw SVG Audit | BrandSpec Audit | Comparison Sheet |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for r in records:
        pid = r["id"]
        sym = r.get("symmetry") or "-"
        cells = []
        for arm in ARMS:
            a = r["audits"][arm]
            tag = "PASS" if a["passed"] else "FAIL"
            extra = f" (sym={a['symmetry_iou']:.2f})" if a.get("symmetry_iou") is not None else ""
            if not a["transparency_clean"]:
                extra += " [LEAK]"
            cells.append(f"{tag}{extra}")
        lines.append(f"| `{pid}` | `{sym}` | {cells[0]} | {cells[1]} | {cells[2]} | [comparison.png]({pid}/comparison.png) |")

    report_path = out_root / "REPORT.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run blinded position-swapped VLM pairwise judge.")
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results"))
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    parser.add_argument("--max-budget", type=float, default=2.50)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    load_env(BENCH_DIR / ".env")
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("OPENROUTER_API_KEY not found in bench/.env")

    out_root = Path(args.out_dir)
    run_summary = json.loads((out_root / "run_summary.json").read_text(encoding="utf-8"))
    judge_file = out_root / "judge_summary.json"
    existing_map: dict[str, dict[str, Any]] = {}
    if judge_file.is_file() and not args.force:
        prev = json.loads(judge_file.read_text(encoding="utf-8"))
        for item in prev.get("results", []):
            existing_map[item["id"]] = item

    total_spend = 0.0
    results: list[dict[str, Any]] = []

    for rec in run_summary["records"]:
        pid = rec["id"]
        if pid in existing_map and not args.force:
            results.append(existing_map[pid])
            print(f"[skip] judge {pid}")
            continue

        pdir = out_root / pid
        matches: list[dict[str, Any]] = []
        for a1, a2 in PAIRS:
            img1 = pdir / f"{a1}-white.png"
            img2 = pdir / f"{a2}-white.png"
            if not img1.is_file() or not img2.is_file():
                winner = a1 if img1.is_file() else (a2 if img2.is_file() else "TIE")
                matches.append(
                    {
                        "arm_1": a1,
                        "arm_2": a2,
                        "consensus_winner": winner,
                        "avg_score_1": 5.0 if img1.is_file() else 0.0,
                        "avg_score_2": 5.0 if img2.is_file() else 0.0,
                        "reason": "Missing render",
                    }
                )
                continue

            if total_spend >= args.max_budget:
                raise SystemExit(f"Judge budget circuit breaker hit: ${total_spend:.4f}")

            print(f"[judge] {pid}: {a1} vs {a2} (2x swapped) ...", flush=True)
            r_fwd, c1 = judge_pair(api_key, args.judge_model, rec["prompt"], img1, img2)
            r_rev, c2 = judge_pair(api_key, args.judge_model, rec["prompt"], img2, img1)
            total_spend += c1 + c2

            # Map winners back to arm names
            w_fwd = a1 if r_fwd.get("winner") == "A" else (a2 if r_fwd.get("winner") == "B" else "TIE")
            w_rev = a2 if r_rev.get("winner") == "A" else (a1 if r_rev.get("winner") == "B" else "TIE")
            consensus = w_fwd if w_fwd == w_rev else "TIE"
            s1 = 0.5 * (float(r_fwd.get("score_a", 5)) + float(r_rev.get("score_b", 5)))
            s2 = 0.5 * (float(r_fwd.get("score_b", 5)) + float(r_rev.get("score_a", 5)))
            matches.append(
                {
                    "arm_1": a1,
                    "arm_2": a2,
                    "forward": r_fwd,
                    "reverse": r_rev,
                    "consensus_winner": consensus,
                    "avg_score_1": round(s1, 2),
                    "avg_score_2": round(s2, 2),
                }
            )

        results.append({"id": pid, "matches": matches})

    judge_data = {
        "judge_model": args.judge_model,
        "judge_spend_usd": round(total_spend, 6),
        "results": results,
    }
    judge_file.write_text(json.dumps(judge_data, indent=2) + "\n", encoding="utf-8")
    report_path = generate_report(out_root, run_summary, judge_data)
    print(f"\nJudge finished. Spend: ${total_spend:.4f}. Report written to {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
