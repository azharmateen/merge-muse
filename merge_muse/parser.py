"""Parse conflict markers from files: extract ours, theirs, base sections."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


@dataclass
class ConflictBlock:
    """A single conflict region within a file."""
    start_line: int             # line number where <<<<<<< starts (1-based)
    end_line: int               # line number where >>>>>>> ends (1-based)
    ours_label: str             # label from <<<<<<< line
    theirs_label: str           # label from >>>>>>> line
    ours_lines: List[str]       # lines from our branch
    theirs_lines: List[str]     # lines from their branch
    base_lines: List[str]       # lines from common ancestor (diff3 format)
    has_base: bool = False      # True if ||||||| section exists

    @property
    def ours_text(self) -> str:
        return "".join(self.ours_lines)

    @property
    def theirs_text(self) -> str:
        return "".join(self.theirs_lines)

    @property
    def base_text(self) -> str:
        return "".join(self.base_lines)


@dataclass
class ParsedFile:
    """Result of parsing a file for conflicts."""
    filepath: str
    conflicts: List[ConflictBlock] = field(default_factory=list)
    non_conflict_lines: int = 0
    total_lines: int = 0

    @property
    def conflict_count(self) -> int:
        return len(self.conflicts)

    @property
    def has_conflicts(self) -> bool:
        return len(self.conflicts) > 0


# Patterns for conflict markers
RE_OURS_START = re.compile(r"^<{7}\s*(.*?)\s*$")
RE_BASE_START = re.compile(r"^\|{7}\s*(.*?)\s*$")
RE_SEPARATOR = re.compile(r"^={7}\s*$")
RE_THEIRS_END = re.compile(r"^>{7}\s*(.*?)\s*$")


def parse_conflict_string(content: str, filepath: str = "<string>") -> ParsedFile:
    """Parse conflict markers from a string.

    Handles standard 2-way conflicts:
        <<<<<<< ours
        our changes
        =======
        their changes
        >>>>>>> theirs

    And diff3-style 3-way conflicts:
        <<<<<<< ours
        our changes
        ||||||| base
        base content
        =======
        their changes
        >>>>>>> theirs
    """
    lines = content.splitlines(keepends=True)
    return _parse_lines(lines, filepath)


def parse_conflict_file(filepath: str) -> ParsedFile:
    """Parse conflict markers from a file on disk."""
    path = Path(filepath)
    if not path.exists():
        return ParsedFile(filepath=filepath)

    content = path.read_text(encoding="utf-8", errors="replace")
    return parse_conflict_string(content, filepath)


def _parse_lines(lines: List[str], filepath: str) -> ParsedFile:
    """Parse lines for conflict markers."""
    conflicts: List[ConflictBlock] = []
    non_conflict = 0
    i = 0

    while i < len(lines):
        line = lines[i]
        m_ours = RE_OURS_START.match(line.rstrip("\n\r"))

        if m_ours:
            conflict, end_i = _parse_one_conflict(lines, i, m_ours.group(1))
            if conflict:
                conflicts.append(conflict)
                i = end_i + 1
                continue

        non_conflict += 1
        i += 1

    return ParsedFile(
        filepath=filepath,
        conflicts=conflicts,
        non_conflict_lines=non_conflict,
        total_lines=len(lines),
    )


def _parse_one_conflict(lines: List[str], start: int,
                         ours_label: str) -> tuple:
    """Parse one conflict block starting at the <<<<<<< line.

    Returns (ConflictBlock, end_line_index) or (None, start).
    """
    ours_lines: List[str] = []
    base_lines: List[str] = []
    theirs_lines: List[str] = []
    has_base = False
    theirs_label = ""

    # States: collecting_ours -> collecting_base -> collecting_theirs
    state = "ours"
    i = start + 1

    while i < len(lines):
        line = lines[i]
        stripped = line.rstrip("\n\r")

        # Check for base section (diff3)
        m_base = RE_BASE_START.match(stripped)
        if m_base and state == "ours":
            has_base = True
            state = "base"
            i += 1
            continue

        # Check for separator
        if RE_SEPARATOR.match(stripped) and state in ("ours", "base"):
            state = "theirs"
            i += 1
            continue

        # Check for end marker
        m_end = RE_THEIRS_END.match(stripped)
        if m_end and state == "theirs":
            theirs_label = m_end.group(1)
            block = ConflictBlock(
                start_line=start + 1,
                end_line=i + 1,
                ours_label=ours_label,
                theirs_label=theirs_label,
                ours_lines=ours_lines,
                theirs_lines=theirs_lines,
                base_lines=base_lines,
                has_base=has_base,
            )
            return block, i

        # Collect lines into current section
        if state == "ours":
            ours_lines.append(line)
        elif state == "base":
            base_lines.append(line)
        elif state == "theirs":
            theirs_lines.append(line)

        i += 1

    # Unclosed conflict — return None
    return None, start


def reconstruct_file(content: str, conflicts: List[ConflictBlock],
                     resolutions: dict) -> str:
    """Reconstruct a file with conflicts replaced by resolutions.

    Args:
        content: Original file content with conflict markers.
        conflicts: Parsed conflict blocks.
        resolutions: Dict mapping conflict index (0-based) to resolution text.

    Returns:
        File content with conflicts replaced.
    """
    lines = content.splitlines(keepends=True)
    result_lines: List[str] = []

    # Build a set of line ranges to skip (0-indexed)
    skip_ranges: dict = {}
    for idx, conflict in enumerate(conflicts):
        start_0 = conflict.start_line - 1
        end_0 = conflict.end_line - 1
        if idx in resolutions:
            skip_ranges[start_0] = (end_0, resolutions[idx])

    i = 0
    while i < len(lines):
        if i in skip_ranges:
            end_0, resolution_text = skip_ranges[i]
            # Add resolution text
            if resolution_text and not resolution_text.endswith("\n"):
                resolution_text += "\n"
            result_lines.append(resolution_text)
            i = end_0 + 1
        else:
            result_lines.append(lines[i])
            i += 1

    return "".join(result_lines)


def find_conflicted_files(directory: str = ".") -> List[str]:
    """Find files with git conflict markers in a directory."""
    import subprocess

    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", "--diff-filter=U"],
            capture_output=True, text=True, cwd=directory,
        )
        if result.returncode == 0 and result.stdout.strip():
            return [
                str(Path(directory) / f)
                for f in result.stdout.strip().split("\n")
                if f.strip()
            ]
    except FileNotFoundError:
        pass

    # Fallback: scan for conflict markers
    conflicted = []
    for path in Path(directory).rglob("*"):
        if path.is_file() and not any(
            part.startswith(".") for part in path.parts[1:]
        ):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
                if RE_OURS_START.search(text):
                    conflicted.append(str(path))
            except (OSError, UnicodeDecodeError):
                pass

    return conflicted
