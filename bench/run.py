"""Headless 3-arm SVG benchmark runner (Recraft v4.1 vs Raw SVG vs brandspec JSON)."""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
from pathlib import Path
import re
import time
from typing import Any
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw
from pydantic import ValidationError
import resvg_py

from brandspec.engines.mark.compiler import compile_spec
from brandspec.engines.mark.schema import MarkSpec
from brandspec.inspect.audit import audit_svg

REPO_ROOT = Path(__file__).resolve().parents[1]
BENCH_DIR = Path(__file__).resolve().parent
SKILL_PATH = REPO_ROOT / "skills" / "brandspec" / "SKILL.md"

DEFAULT_RECRAFT_MODEL = "recraft/recraft-v4.1-vector"
DEFAULT_LLM_MODEL = "anthropic/claude-sonnet-5.5"

RAW_SVG_SYSTEM_PROMPT = (
    "You are an expert modernist brand identity designer. "
    "Output ONLY a single valid, standalone SVG document (`<svg xmlns=\"http://www.w3.org/2000/svg\" "
    "viewBox=\"0 0 1000 1000\" width=\"1000\" height=\"1000\">...</svg>`) with no markdown prose. "
    "Requirements:\n"
    "1. Use flat monochrome black (#000000) fills on a completely transparent background (no background <rect>).\n"
    "2. Never fake negative space with white fills or white strokes; use real compound paths or geometry.\n"
    "3. Center the mark cleanly with balanced padding (~10-12%) and bold geometry legible at 24x24px.\n"
    "4. Do not use <text> or <image> elements."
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


def _post_json(url: str, api_key: str, payload: dict[str, Any], timeout: int = 120) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/rafifmsn/brandspec",
            "X-Title": "brandspec-benchmark",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {err_body[:500]}") from exc


def _extract_svg(text: str) -> str:
    m = re.search(r"<svg\b[\s\S]*?</svg>", text, flags=re.IGNORECASE)
    if m:
        return m.group(0).strip()
    return text.strip()


def _extract_json_object(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1].strip()
    return text.strip()


def _call_recraft(api_key: str, model: str, prompt: str) -> tuple[str, dict[str, Any]]:
    t0 = time.perf_counter()
    res = _post_json(
        "https://openrouter.ai/api/v1/images",
        api_key,
        {
            "model": model,
            "prompt": prompt,
            "response_format": "b64_json",
        },
    )
    elapsed = round(time.perf_counter() - t0, 3)
    items = res.get("data") or []
    if not items:
        raise RuntimeError(f"Recraft returned no data: {json.dumps(res)[:400]}")
    item = items[0]
    svg_text: str
    if item.get("b64_json"):
        svg_text = base64.b64decode(item["b64_json"]).decode("utf-8", errors="replace")
    elif item.get("url"):
        url = item["url"]
        if url.startswith("data:"):
            _, b64 = url.split(",", 1)
            svg_text = base64.b64decode(b64).decode("utf-8", errors="replace")
        else:
            with urllib.request.urlopen(url, timeout=30) as r:
                svg_text = r.read().decode("utf-8", errors="replace")
    else:
        raise RuntimeError(f"Unexpected Recraft item keys: {list(item.keys())}")

    usage = res.get("usage") or {}
    cost = float(usage.get("cost", 0.035 if "v4.1-vector" in model else 0.08))
    meta = {
        "model": model,
        "latency_s": elapsed,
        "cost_usd": round(cost, 6),
        "retries": 0,
    }
    return _extract_svg(svg_text), meta


def _call_chat(
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    max_tokens: int = 4096,
) -> tuple[str, dict[str, Any]]:
    t0 = time.perf_counter()
    res = _post_json(
        "https://openrouter.ai/api/v1/chat/completions",
        api_key,
        {
            "model": model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "reasoning": {"effort": "low"},
        },
    )
    elapsed = round(time.perf_counter() - t0, 3)
    choices = res.get("choices") or []
    if not choices:
        raise RuntimeError(f"Empty chat response: {json.dumps(res)[:400]}")
    content = choices[0]["message"].get("content", "")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    usage = res.get("usage") or {}
    prompt_toks = int(usage.get("prompt_tokens", 0))
    comp_toks = int(usage.get("completion_tokens", 0))
    cost = usage.get("cost")
    if cost is None:
        # Fallback estimate for sonnet-5.5 ($2 / $10 per 1M)
        cost = (prompt_toks * 2.0 + comp_toks * 10.0) / 1_000_000.0
    meta = {
        "model": model,
        "latency_s": elapsed,
        "prompt_tokens": prompt_toks,
        "completion_tokens": comp_toks,
        "cost_usd": round(float(cost), 6),
    }
    return str(content), meta


def _run_raw_svg_arm(api_key: str, model: str, prompt: str) -> tuple[str, dict[str, Any]]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": RAW_SVG_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
    raw_text, meta = _call_chat(api_key, model, messages)
    svg_text = _extract_svg(raw_text)
    total_cost = meta["cost_usd"]
    total_lat = meta["latency_s"]
    retries = 0

    def _validate_svg(s: str) -> str | None:
        try:
            ET.fromstring(s)
            resvg_py.svg_to_bytes(svg_string=s, width=128, height=128)
            return None
        except Exception as exc:
            return str(exc)

    err = _validate_svg(svg_text)
    if err is not None:
        retries = 1
        messages.append({"role": "assistant", "content": raw_text})
        messages.append(
            {
                "role": "user",
                "content": f"Your SVG failed validation ({err}). Return ONLY a corrected standalone <svg>...</svg>.",
            }
        )
        raw_text2, meta2 = _call_chat(api_key, model, messages)
        svg_text = _extract_svg(raw_text2)
        total_cost += meta2["cost_usd"]
        total_lat += meta2["latency_s"]
        meta["prompt_tokens"] += meta2["prompt_tokens"]
        meta["completion_tokens"] += meta2["completion_tokens"]

    meta["cost_usd"] = round(total_cost, 6)
    meta["latency_s"] = round(total_lat, 3)
    meta["retries"] = retries
    return svg_text, meta


def _run_brandspec_arm(
    api_key: str,
    model: str,
    prompt: str,
    skill_text: str,
) -> tuple[str, dict[str, Any] | None, dict[str, Any]]:
    system_prompt = (
        f"{skill_text}\n\n"
        "OUTPUT FORMAT FOR THIS BENCHMARK:\n"
        "Return ONLY a single valid BrandSpec `MarkSpec` JSON object (`schemaVersion: 1`) with no prose. "
        "Keep the mark pure monochrome `#000000` (`post.fill: \"#000000\"`)."
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]
    raw_text, meta = _call_chat(api_key, model, messages)
    total_cost = meta["cost_usd"]
    total_lat = meta["latency_s"]
    retries = 0

    def _try_compile(text: str) -> tuple[str | None, dict[str, Any] | None, str | None]:
        try:
            obj = json.loads(_extract_json_object(text))
            spec = MarkSpec.model_validate(obj)
            compiled = compile_spec(spec)
            return compiled.svg_markup, spec.model_dump(mode="json", exclude_none=True), None
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            return None, None, str(exc)

    svg_markup, spec_dict, err = _try_compile(raw_text)
    if err is not None:
        retries = 1
        messages.append({"role": "assistant", "content": raw_text})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"That BrandSpec JSON failed compilation with error:\n{err}\n"
                    "Return ONLY a corrected MarkSpec JSON object."
                ),
            }
        )
        raw_text2, meta2 = _call_chat(api_key, model, messages)
        total_cost += meta2["cost_usd"]
        total_lat += meta2["latency_s"]
        meta["prompt_tokens"] += meta2["prompt_tokens"]
        meta["completion_tokens"] += meta2["completion_tokens"]
        svg_markup, spec_dict, err = _try_compile(raw_text2)

    meta["cost_usd"] = round(total_cost, 6)
    meta["latency_s"] = round(total_lat, 3)
    meta["retries"] = retries
    if err is not None or svg_markup is None:
        meta["compile_error"] = err or "Unknown compile error"
        return "", spec_dict, meta
    return svg_markup, spec_dict, meta


def _render_previews(svg_text: str, out_dir: Path, arm: str) -> bool:
    if not svg_text:
        return False
    try:
        white_png = resvg_py.svg_to_bytes(svg_string=svg_text, width=384, height=384, background="#ffffff")
        slate_png = resvg_py.svg_to_bytes(svg_string=svg_text, width=384, height=384, background="#94a3b8")
        p24_png = resvg_py.svg_to_bytes(svg_string=svg_text, width=24, height=24, background="#ffffff")
    except Exception:
        return False
    (out_dir / f"{arm}-white.png").write_bytes(white_png)
    (out_dir / f"{arm}-slate.png").write_bytes(slate_png)
    (out_dir / f"{arm}-24px.png").write_bytes(p24_png)
    return True


def render_prompt_comparison_sheet(prompt_dir: Path, prompt_item: dict[str, Any], audits: dict[str, Any]) -> None:
    arms = [
        ("recraft", "Arm 1: Recraft v4.1 Vector"),
        ("raw_svg", "Arm 2: Sonnet 5.5 Raw SVG"),
        ("brandspec", "Arm 3: Sonnet 5.5 + BrandSpec"),
    ]
    col_w = 340
    pad = 16
    header_h = 56
    panel_h = 520
    width = pad + 3 * (col_w + pad)
    height = header_h + pad + panel_h + pad

    sheet = Image.new("RGB", (width, height), (15, 17, 21))
    draw = ImageDraw.Draw(sheet)
    sym_lbl = prompt_item.get("symmetry") or "asymmetric"
    draw.text((pad, 12), f"{prompt_item['id']}  [{prompt_item['category']} | sym={sym_lbl}]", fill=(243, 244, 246))
    draw.text((pad, 32), prompt_item["prompt"][:145], fill=(156, 163, 175))

    for idx, (arm, label) in enumerate(arms):
        x = pad + idx * (col_w + pad)
        y = header_h + pad
        draw.rectangle([x, y, x + col_w - 1, y + panel_h - 1], fill=(24, 26, 32), outline=(45, 49, 58))
        draw.text((x + 12, y + 10), label, fill=(243, 244, 246))

        white_path = prompt_dir / f"{arm}-white.png"
        slate_path = prompt_dir / f"{arm}-slate.png"
        p24_path = prompt_dir / f"{arm}-24px.png"

        if white_path.is_file() and slate_path.is_file():
            img_w = Image.open(white_path).convert("RGB").resize((240, 240))
            img_s = Image.open(slate_path).convert("RGB").resize((140, 140))
            sheet.paste(img_w, (x + 50, y + 36))
            sheet.paste(img_s, (x + 24, y + 292))
            draw.text((x + 24, y + 436), "On slate (leak check)", fill=(156, 163, 175))
            if p24_path.is_file():
                img_24 = Image.open(p24_path).convert("RGB")
                draw.rectangle([x + 196, y + 292, x + 316, y + 432], fill=(32, 35, 42))
                draw.text((x + 236, y + 306), "24px", fill=(156, 163, 175))
                sheet.paste(img_24, (x + 244, y + 346))
        else:
            draw.rectangle([x + 24, y + 36, x + col_w - 24, y + 276], fill=(34, 24, 24), outline=(120, 40, 40))
            draw.text((x + 110, y + 150), "RENDER ERROR", fill=(248, 113, 113))

        a = audits.get(arm, {})
        passed = a.get("passed", False)
        status = "AUDIT PASS" if passed else "AUDIT FAIL"
        color = (74, 222, 128) if passed else (248, 113, 113)
        draw.text((x + 12, y + 462), status, fill=color)
        sym_str = f"sym={a['symmetry_iou']:.3f}" if a.get("symmetry_iou") is not None else "sym=n/a"
        leak_str = "clean" if a.get("transparency_clean") else "LEAK"
        draw.text(
            (x + 104, y + 462),
            f"{leak_str} | {sym_str} | paths={a.get('path_count', 0)}",
            fill=(209, 213, 219),
        )
        warn = (a.get("warnings") or ["OK"])[0][:52]
        draw.text((x + 12, y + 486), warn, fill=(156, 163, 175))

    sheet.save(prompt_dir / "comparison.png", format="PNG")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 3-arm SVG benchmark on OpenRouter.")
    parser.add_argument("--prompts", default=str(BENCH_DIR / "prompts.json"))
    parser.add_argument("--out-dir", default=str(BENCH_DIR / "results"))
    parser.add_argument("--recraft-model", default=DEFAULT_RECRAFT_MODEL)
    parser.add_argument("--llm-model", default=DEFAULT_LLM_MODEL)
    parser.add_argument("--limit", type=int, default=0, help="Run only first N prompts (0 = all)")
    parser.add_argument("--max-budget", type=float, default=4.50, help="Hard USD spend circuit breaker")
    parser.add_argument("--force", action="store_true", help="Re-run already completed arms")
    args = parser.parse_args()

    load_env(BENCH_DIR / ".env")
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("OPENROUTER_API_KEY not found in bench/.env")

    prompts: list[dict[str, Any]] = json.loads(Path(args.prompts).read_text(encoding="utf-8"))
    if args.limit > 0:
        prompts = prompts[: args.limit]

    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    total_spend = 0.0
    all_records: list[dict[str, Any]] = []

    for item in prompts:
        pid = item["id"]
        pdir = out_root / pid
        pdir.mkdir(parents=True, exist_ok=True)
        record_file = pdir / "record.json"
        existing: dict[str, Any] = (
            json.loads(record_file.read_text(encoding="utf-8")) if (record_file.is_file() and not args.force) else {}
        )
        arms_meta: dict[str, Any] = existing.get("meta", {})
        audits: dict[str, Any] = existing.get("audits", {})

        for arm in ("recraft", "raw_svg", "brandspec"):
            svg_path = pdir / f"{arm}.svg"
            if svg_path.is_file() and arm in arms_meta and not args.force:
                svg_text = svg_path.read_text(encoding="utf-8")
                print(f"[skip] {pid} / {arm}")
            else:
                if total_spend >= args.max_budget:
                    raise SystemExit(f"Budget circuit breaker hit: ${total_spend:.4f} >= ${args.max_budget:.2f}")
                print(f"[run ] {pid} / {arm} ...", flush=True)
                if arm == "recraft":
                    svg_text, meta = _call_recraft(api_key, args.recraft_model, item["prompt"])
                elif arm == "raw_svg":
                    svg_text, meta = _run_raw_svg_arm(api_key, args.llm_model, item["prompt"])
                else:
                    svg_text, spec_dict, meta = _run_brandspec_arm(
                        api_key, args.llm_model, item["prompt"], skill_text
                    )
                    if spec_dict is not None:
                        (pdir / "brandspec.spec.json").write_text(
                            json.dumps(spec_dict, indent=2) + "\n", encoding="utf-8"
                        )
                svg_path.write_text(svg_text, encoding="utf-8")
                arms_meta[arm] = meta
                total_spend += float(meta.get("cost_usd", 0.0))
                print(
                    f"       done in {meta.get('latency_s')}s | cost=${meta.get('cost_usd', 0):.4f} "
                    f"| total=${total_spend:.4f}",
                    flush=True,
                )

            _render_previews(svg_text, pdir, arm)
            audits[arm] = audit_svg(svg_text, symmetry=item.get("symmetry"), profile="mark").to_dict()

        render_prompt_comparison_sheet(pdir, item, audits)
        rec = {
            "id": pid,
            "category": item["category"],
            "symmetry": item.get("symmetry"),
            "prompt": item["prompt"],
            "meta": arms_meta,
            "audits": audits,
        }
        record_file.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        all_records.append(rec)

    summary_path = out_root / "run_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "recraft_model": args.recraft_model,
                "llm_model": args.llm_model,
                "prompt_count": len(all_records),
                "run_spend_usd": round(total_spend, 6),
                "records": all_records,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nCompleted {len(all_records)} prompts. Session spend: ${total_spend:.4f}. Saved to {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
