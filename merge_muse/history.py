"""Track conflict resolution history per repository."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


HISTORY_FILE = ".merge_muse_history.json"


def _get_repo_root() -> Optional[str]:
    """Get the root directory of the current git repository."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except FileNotFoundError:
        pass
    return None


def _get_history_path() -> Optional[Path]:
    """Get the path to the history file in the repo root."""
    root = _get_repo_root()
    if root:
        return Path(root) / HISTORY_FILE
    return None


def load_history() -> List[Dict[str, Any]]:
    """Load conflict resolution history from the current repo."""
    path = _get_history_path()
    if not path or not path.exists():
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def save_history(history: List[Dict[str, Any]]) -> bool:
    """Save conflict resolution history to the current repo."""
    path = _get_history_path()
    if not path:
        return False

    try:
        path.write_text(
            json.dumps(history, indent=2, default=str),
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def record_resolution(
    filepath: str,
    conflict_type: str,
    strategy: str,
    difficulty: int,
    ours_lines: int,
    theirs_lines: int,
    auto_resolved: bool = False,
) -> None:
    """Record a conflict resolution event."""
    history = load_history()

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "file": filepath,
        "conflict_type": conflict_type,
        "strategy": strategy,
        "difficulty": difficulty,
        "ours_lines": ours_lines,
        "theirs_lines": theirs_lines,
        "auto_resolved": auto_resolved,
    }

    # Get git context
    try:
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True,
        )
        if branch.returncode == 0:
            entry["branch"] = branch.stdout.strip()
    except FileNotFoundError:
        pass

    history.append(entry)

    # Keep only last 500 entries
    if len(history) > 500:
        history = history[-500:]

    save_history(history)


def get_stats() -> Dict[str, Any]:
    """Get conflict resolution statistics."""
    history = load_history()

    if not history:
        return {
            "total_resolved": 0,
            "message": "No conflict resolution history found.",
        }

    total = len(history)
    auto_resolved = sum(1 for h in history if h.get("auto_resolved", False))
    manual = total - auto_resolved

    # Strategy distribution
    strategies: Dict[str, int] = {}
    for h in history:
        s = h.get("strategy", "unknown")
        strategies[s] = strategies.get(s, 0) + 1

    # Conflict type distribution
    types: Dict[str, int] = {}
    for h in history:
        t = h.get("conflict_type", "unknown")
        types[t] = types.get(t, 0) + 1

    # Average difficulty
    difficulties = [h.get("difficulty", 0) for h in history if h.get("difficulty")]
    avg_difficulty = sum(difficulties) / len(difficulties) if difficulties else 0

    # Most conflicted files
    file_counts: Dict[str, int] = {}
    for h in history:
        f = h.get("file", "unknown")
        file_counts[f] = file_counts.get(f, 0) + 1

    top_files = sorted(file_counts.items(), key=lambda x: x[1], reverse=True)[:10]

    # Recent activity
    recent = history[-10:] if len(history) >= 10 else history

    return {
        "total_resolved": total,
        "auto_resolved": auto_resolved,
        "manual_resolved": manual,
        "auto_rate": f"{(auto_resolved / total * 100):.1f}%" if total else "0%",
        "avg_difficulty": round(avg_difficulty, 1),
        "strategy_distribution": strategies,
        "type_distribution": types,
        "top_conflicted_files": top_files,
        "recent": recent,
    }


def suggest_strategy(filepath: str, conflict_type: str) -> Optional[str]:
    """Suggest a strategy based on past resolutions for similar conflicts."""
    history = load_history()

    # Find past resolutions with same file and/or conflict type
    relevant = [
        h for h in history
        if h.get("conflict_type") == conflict_type
    ]

    # Also check same file
    file_specific = [h for h in relevant if h.get("file") == filepath]

    # Prefer file-specific history
    source = file_specific if file_specific else relevant

    if not source:
        return None

    # Find most common strategy
    strat_counts: Dict[str, int] = {}
    for h in source:
        s = h.get("strategy", "")
        if s:
            strat_counts[s] = strat_counts.get(s, 0) + 1

    if strat_counts:
        best = max(strat_counts, key=strat_counts.get)
        count = strat_counts[best]
        return f"{best} (used {count} times before)"

    return None
