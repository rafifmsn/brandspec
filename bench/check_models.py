"""Verify live OpenRouter model IDs and pricing for the 3-arm benchmark."""

from __future__ import annotations

import json
import os
from pathlib import Path
import urllib.request


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> None:
    load_env(Path(__file__).resolve().parent / ".env")
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("OPENROUTER_API_KEY not set in bench/.env")

    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/models",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    models = {m["id"]: m for m in data.get("data", [])}
    targets = [
        "recraft/recraft-v4.1-vector",
        "recraft/recraft-v4-vector",
        "anthropic/claude-sonnet-5.5",
        "anthropic/claude-sonnet-4.5",
        "google/gemini-4-carbon",
        "google/gemini-4-hydrogen",
    ]
    for tid in targets:
        if tid in models:
            m = models[tid]
            print(f"FOUND  {tid}  pricing={m.get('pricing')}")
        else:
            print(f"MISS   {tid}")

    print("\nMatching recraft / sonnet / gemini-4 models:")
    for mid in sorted(models):
        low = mid.lower()
        if "recraft" in low or "claude-sonnet" in low or "gemini-4" in low or "gemini-3" in low:
            print(" ", mid, models[mid].get("pricing"))


if __name__ == "__main__":
    main()
