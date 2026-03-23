"""Analyze conflict type and difficulty."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import List

from .parser import ConflictBlock


class ConflictType(Enum):
    FORMATTING = "formatting"         # Whitespace/style differences only
    IMPORT_ORDER = "import_order"     # Import statement ordering
    BOTH_ADDED = "both_added"         # Both sides added new content
    BOTH_MODIFIED = "both_modified"   # Both sides changed same lines
    ONE_MODIFIED = "one_modified"     # Only one side made changes
    SEMANTIC = "semantic"             # Genuine semantic conflict
    CONFIG = "config"                 # Configuration file conflict
    TRIVIAL = "trivial"              # Identical content on both sides


@dataclass
class ConflictAnalysis:
    """Analysis of a conflict block."""
    conflict_type: ConflictType
    difficulty: int  # 1-5 scale
    description: str
    auto_resolvable: bool
    suggested_strategy: str
    details: List[str]


def analyze_conflict(block: ConflictBlock) -> ConflictAnalysis:
    """Analyze a conflict block to determine type and difficulty.

    Returns a ConflictAnalysis with classification, difficulty score,
    and resolution suggestions.
    """
    ours = block.ours_text
    theirs = block.theirs_text

    # Check for identical content
    if ours == theirs:
        return ConflictAnalysis(
            conflict_type=ConflictType.TRIVIAL,
            difficulty=1,
            description="Both sides are identical",
            auto_resolvable=True,
            suggested_strategy="take-ours",
            details=["Content is the same on both sides; take either."],
        )

    # Check for formatting-only differences
    if _is_formatting_only(ours, theirs):
        return ConflictAnalysis(
            conflict_type=ConflictType.FORMATTING,
            difficulty=1,
            description="Formatting/whitespace differences only",
            auto_resolvable=True,
            suggested_strategy="take-ours",
            details=["Only whitespace or formatting changed.",
                      "Both versions are functionally equivalent."],
        )

    # Check for import-related conflicts
    if _is_import_conflict(ours, theirs):
        return ConflictAnalysis(
            conflict_type=ConflictType.IMPORT_ORDER,
            difficulty=2,
            description="Import statement ordering conflict",
            auto_resolvable=True,
            suggested_strategy="smart-merge",
            details=["Both sides modified import statements.",
                      "Can be auto-merged by combining unique imports."],
        )

    # Check for config file conflicts
    if _is_config_conflict(ours, theirs):
        return ConflictAnalysis(
            conflict_type=ConflictType.CONFIG,
            difficulty=3,
            description="Configuration file conflict",
            auto_resolvable=False,
            suggested_strategy="take-both",
            details=["Configuration values differ between branches.",
                      "Review each value to determine correct setting."],
        )

    # Check for both-added (no overlap)
    if _is_both_added(block):
        return ConflictAnalysis(
            conflict_type=ConflictType.BOTH_ADDED,
            difficulty=2,
            description="Both sides added new content (parallel work)",
            auto_resolvable=True,
            suggested_strategy="take-both",
            details=["Both branches added new, non-overlapping content.",
                      "Concatenating both sections should be safe."],
        )

    # Check if only one side modified
    if block.has_base:
        if block.base_text == ours:
            return ConflictAnalysis(
                conflict_type=ConflictType.ONE_MODIFIED,
                difficulty=1,
                description="Only 'theirs' side made changes",
                auto_resolvable=True,
                suggested_strategy="take-theirs",
                details=["Our side matches the base; only theirs has changes."],
            )
        if block.base_text == theirs:
            return ConflictAnalysis(
                conflict_type=ConflictType.ONE_MODIFIED,
                difficulty=1,
                description="Only 'ours' side made changes",
                auto_resolvable=True,
                suggested_strategy="take-ours",
                details=["Their side matches the base; only ours has changes."],
            )

    # Check for both-modified
    if _lines_overlap(ours, theirs):
        return ConflictAnalysis(
            conflict_type=ConflictType.BOTH_MODIFIED,
            difficulty=4,
            description="Both sides modified overlapping content",
            auto_resolvable=False,
            suggested_strategy="manual",
            details=["Both branches changed the same lines differently.",
                      "Manual review required to combine changes."],
        )

    # Default: semantic conflict
    difficulty = _estimate_difficulty(ours, theirs)
    return ConflictAnalysis(
        conflict_type=ConflictType.SEMANTIC,
        difficulty=difficulty,
        description="Semantic conflict requiring manual resolution",
        auto_resolvable=False,
        suggested_strategy="manual",
        details=["The changes appear to be functionally different.",
                  "Careful review of both versions is needed.",
                  f"Ours: {len(block.ours_lines)} lines, Theirs: {len(block.theirs_lines)} lines."],
    )


def _is_formatting_only(ours: str, theirs: str) -> bool:
    """Check if differences are whitespace/formatting only."""
    # Normalize: strip all whitespace and compare
    ours_normalized = re.sub(r"\s+", " ", ours.strip())
    theirs_normalized = re.sub(r"\s+", " ", theirs.strip())
    return ours_normalized == theirs_normalized


def _is_import_conflict(ours: str, theirs: str) -> bool:
    """Check if the conflict is about import statements."""
    ours_lines = [l.strip() for l in ours.strip().splitlines()]
    theirs_lines = [l.strip() for l in theirs.strip().splitlines()]

    import_patterns = [
        re.compile(r"^(import\s|from\s)"),            # Python
        re.compile(r"^(const|let|var)\s+.+=\s*require"),  # JS require
        re.compile(r"^import\s+.+\s+from\s+"),        # JS/TS ES import
        re.compile(r"^#include\s"),                     # C/C++
        re.compile(r"^using\s"),                        # C#
        re.compile(r"^use\s"),                          # Rust
    ]

    def is_import(line: str) -> bool:
        return any(p.match(line) for p in import_patterns)

    ours_all_imports = all(is_import(l) or not l for l in ours_lines)
    theirs_all_imports = all(is_import(l) or not l for l in theirs_lines)

    return ours_all_imports and theirs_all_imports


def _is_config_conflict(ours: str, theirs: str) -> bool:
    """Check if the conflict looks like a config file."""
    config_patterns = [
        re.compile(r"^\s*[\w.-]+\s*[:=]"),  # key: value or key=value
        re.compile(r'^\s*"[\w.-]+"\s*:'),    # JSON-style "key":
    ]

    ours_lines = ours.strip().splitlines()
    theirs_lines = theirs.strip().splitlines()

    def looks_like_config(lines):
        if not lines:
            return False
        config_count = sum(
            1 for l in lines
            if any(p.match(l) for p in config_patterns)
        )
        return config_count > len(lines) * 0.5

    return looks_like_config(ours_lines) or looks_like_config(theirs_lines)


def _is_both_added(block: ConflictBlock) -> bool:
    """Check if both sides added new content (not present in base)."""
    if block.has_base and not block.base_text.strip():
        return True
    # Without base info, check if neither side shares lines with the other
    ours_set = set(l.strip() for l in block.ours_lines if l.strip())
    theirs_set = set(l.strip() for l in block.theirs_lines if l.strip())
    if not ours_set or not theirs_set:
        return False
    overlap = ours_set & theirs_set
    return len(overlap) < min(len(ours_set), len(theirs_set)) * 0.2


def _lines_overlap(ours: str, theirs: str) -> bool:
    """Check if the two versions share significant content."""
    ours_set = set(l.strip() for l in ours.splitlines() if l.strip())
    theirs_set = set(l.strip() for l in theirs.splitlines() if l.strip())
    if not ours_set or not theirs_set:
        return False
    overlap = ours_set & theirs_set
    return len(overlap) > min(len(ours_set), len(theirs_set)) * 0.3


def _estimate_difficulty(ours: str, theirs: str) -> int:
    """Estimate difficulty on 1-5 scale based on heuristics."""
    ours_lines = len(ours.strip().splitlines())
    theirs_lines = len(theirs.strip().splitlines())
    total = ours_lines + theirs_lines

    if total <= 2:
        return 2
    elif total <= 6:
        return 3
    elif total <= 20:
        return 4
    else:
        return 5
