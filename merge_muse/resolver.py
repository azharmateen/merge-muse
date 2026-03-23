"""Resolution strategies for merge conflicts."""

from __future__ import annotations

import re
from typing import List, Optional

from .parser import ConflictBlock
from .analyzer import ConflictType, analyze_conflict


def take_ours(block: ConflictBlock) -> str:
    """Resolve by taking our side."""
    return block.ours_text


def take_theirs(block: ConflictBlock) -> str:
    """Resolve by taking their side."""
    return block.theirs_text


def take_both(block: ConflictBlock, ours_first: bool = True) -> str:
    """Resolve by concatenating both sides."""
    if ours_first:
        return block.ours_text + block.theirs_text
    return block.theirs_text + block.ours_text


def interleave(block: ConflictBlock) -> str:
    """Interleave lines from both sides (useful for parallel additions)."""
    result_lines: List[str] = []
    ours = block.ours_lines
    theirs = block.theirs_lines
    max_len = max(len(ours), len(theirs))

    for i in range(max_len):
        if i < len(ours):
            result_lines.append(ours[i])
        if i < len(theirs) and (i >= len(ours) or theirs[i] != ours[i]):
            result_lines.append(theirs[i])

    return "".join(result_lines)


def smart_merge(block: ConflictBlock) -> str:
    """Intelligently merge based on conflict type.

    Handles imports, config files, and trivial conflicts automatically.
    Falls back to take-both for unrecognized patterns.
    """
    analysis = analyze_conflict(block)

    if analysis.conflict_type == ConflictType.TRIVIAL:
        return take_ours(block)

    if analysis.conflict_type == ConflictType.FORMATTING:
        return take_ours(block)

    if analysis.conflict_type == ConflictType.IMPORT_ORDER:
        return _merge_imports(block)

    if analysis.conflict_type == ConflictType.ONE_MODIFIED:
        if analysis.suggested_strategy == "take-theirs":
            return take_theirs(block)
        return take_ours(block)

    if analysis.conflict_type == ConflictType.BOTH_ADDED:
        return take_both(block)

    if analysis.conflict_type == ConflictType.CONFIG:
        return _merge_config(block)

    # Default: take both
    return take_both(block)


def _merge_imports(block: ConflictBlock) -> str:
    """Merge import statements by combining unique imports, sorted."""
    ours_lines = [l.rstrip("\n\r") for l in block.ours_lines if l.strip()]
    theirs_lines = [l.rstrip("\n\r") for l in block.theirs_lines if l.strip()]

    # Combine unique imports preserving first-seen order
    seen = set()
    merged: List[str] = []

    for line in ours_lines + theirs_lines:
        normalized = line.strip()
        if normalized not in seen:
            seen.add(normalized)
            merged.append(line)

    # Sort by import path/module for cleanliness
    def sort_key(line: str) -> str:
        # Extract the module name for sorting
        m = re.search(r"(?:from|import)\s+(\S+)", line)
        return m.group(1).lower() if m else line.lower()

    merged.sort(key=sort_key)

    return "\n".join(merged) + "\n"


def _merge_config(block: ConflictBlock) -> str:
    """Merge config-style conflicts by taking theirs for changed keys,
    keeping both for new keys."""
    ours_dict = _parse_kv_lines(block.ours_lines)
    theirs_dict = _parse_kv_lines(block.theirs_lines)

    if not ours_dict and not theirs_dict:
        return take_both(block)

    # Merge: theirs wins for conflicts, both kept for unique keys
    merged = {}
    all_keys = list(dict.fromkeys(list(ours_dict.keys()) + list(theirs_dict.keys())))

    for key in all_keys:
        if key in theirs_dict:
            merged[key] = theirs_dict[key]
        elif key in ours_dict:
            merged[key] = ours_dict[key]

    # Reconstruct with original formatting
    lines = []
    for key, value in merged.items():
        lines.append(value["raw"])

    return "\n".join(lines) + "\n"


def _parse_kv_lines(lines: List[str]) -> dict:
    """Parse key-value lines into a dict preserving raw text."""
    result = {}
    for line in lines:
        text = line.rstrip("\n\r")
        if not text.strip():
            continue

        # Try key: value
        m = re.match(r"^\s*([\w.-]+)\s*[:=]\s*(.*)", text)
        if m:
            result[m.group(1)] = {"value": m.group(2), "raw": text}
            continue

        # Try "key": value (JSON)
        m = re.match(r'^\s*"([\w.-]+)"\s*:\s*(.*)', text)
        if m:
            result[m.group(1)] = {"value": m.group(2), "raw": text}

    return result


def auto_resolve(block: ConflictBlock) -> Optional[str]:
    """Attempt automatic resolution. Returns resolved text or None if manual needed."""
    analysis = analyze_conflict(block)

    if not analysis.auto_resolvable:
        return None

    return smart_merge(block)


def get_strategies() -> List[dict]:
    """Return list of available resolution strategies with descriptions."""
    return [
        {
            "key": "o",
            "name": "take-ours",
            "description": "Keep our version (discard theirs)",
            "function": take_ours,
        },
        {
            "key": "t",
            "name": "take-theirs",
            "description": "Keep their version (discard ours)",
            "function": take_theirs,
        },
        {
            "key": "b",
            "name": "take-both",
            "description": "Keep both versions (ours first, then theirs)",
            "function": take_both,
        },
        {
            "key": "i",
            "name": "interleave",
            "description": "Interleave lines from both sides",
            "function": interleave,
        },
        {
            "key": "s",
            "name": "smart-merge",
            "description": "Auto-detect and merge intelligently",
            "function": smart_merge,
        },
    ]
