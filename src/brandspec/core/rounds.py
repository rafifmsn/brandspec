"""Shared round candidate snapshot helpers for multi-round studio reviews."""

from __future__ import annotations

import json
from pathlib import Path
import re

PRIMARY_SVG_NAMES = (
    "logo.svg",
    "wordmark.svg",
    "lockup.svg",
)
ALLOWED_CANDIDATE_FILES = {
    "logo.svg",
    "wordmark.svg",
    "lockup.svg",
    "lockup-clearspace.svg",
    "sheet.png",
    "overlay.svg",
    "metrics.json",
    "meta.json",
    "spec.json",
}
SNAPSHOT_CANDIDATE_FILES = ALLOWED_CANDIDATE_FILES - {"sheet.png"}
ROUND_DIR_RE = re.compile(r"^round-(\d+)$")


def resolve_primary_svg(cdir: Path) -> str | None:
    """Return the primary SVG filename inside a candidate directory, or None."""
    meta_path = cdir / "meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            meta = None
        if isinstance(meta, dict):
            declared = meta.get("primary_svg")
            if (
                isinstance(declared, str)
                and declared in ALLOWED_CANDIDATE_FILES
                and (cdir / declared).is_file()
            ):
                return declared
    for fname in PRIMARY_SVG_NAMES:
        if (cdir / fname).is_file():
            return fname
    return None


def candidate_dir_map(root_dir: Path) -> dict[str, Path]:
    """Return mapping of candidate ID to directory inside root_dir."""
    root = root_dir.resolve()
    if not root.is_dir():
        return {}
    if resolve_primary_svg(root) is not None:
        return {"default": root}
    mapping: dict[str, Path] = {}
    for child in sorted(root.iterdir(), key=lambda p: p.name):
        if child.is_dir() and child.name != "rounds" and resolve_primary_svg(child) is not None:
            mapping[child.name] = child
    return mapping


def snapshot_round_candidates(root_dir: Path, round_num: int) -> None:
    """Snapshot current candidate artifacts into rounds/round-<n>/ for branching."""
    cdirs = candidate_dir_map(root_dir)
    if not cdirs:
        return
    round_dir = root_dir / "rounds" / f"round-{round_num}"
    for cid, src_dir in cdirs.items():
        dst_dir = round_dir / cid
        dst_dir.mkdir(parents=True, exist_ok=True)
        for fname in SNAPSHOT_CANDIDATE_FILES:
            src_file = src_dir / fname
            if src_file.is_file():
                (dst_dir / fname).write_bytes(src_file.read_bytes())


def snapshot_prior_round_before_build(out_dir: Path) -> None:
    """Preserve prior reviewed candidates before overwriting out_dir with a new build."""
    review_path = out_dir / "review.json"
    if not review_path.is_file():
        return
    try:
        review = json.loads(review_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(review, dict) or "round" not in review:
        return
    round_num = int(review["round"])
    round_dir = out_dir / "rounds" / f"round-{round_num}"
    if not round_dir.exists():
        snapshot_round_candidates(out_dir, round_num)
