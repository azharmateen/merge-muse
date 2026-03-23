"""Rich terminal UI for conflict resolution."""

from __future__ import annotations

from typing import List, Optional

from rich.console import Console
from rich.columns import Columns
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from .parser import ConflictBlock
from .analyzer import ConflictAnalysis, ConflictType, analyze_conflict
from .resolver import (
    auto_resolve,
    get_strategies,
    smart_merge,
    take_both,
    take_ours,
    take_theirs,
    interleave,
)
from .history import record_resolution, suggest_strategy

console = Console()

DIFFICULTY_COLORS = {
    1: "green",
    2: "cyan",
    3: "yellow",
    4: "red",
    5: "bold red",
}

TYPE_LABELS = {
    ConflictType.FORMATTING: "Formatting",
    ConflictType.IMPORT_ORDER: "Import Order",
    ConflictType.BOTH_ADDED: "Both Added",
    ConflictType.BOTH_MODIFIED: "Both Modified",
    ConflictType.ONE_MODIFIED: "One Modified",
    ConflictType.SEMANTIC: "Semantic",
    ConflictType.CONFIG: "Config",
    ConflictType.TRIVIAL: "Trivial",
}


def display_conflict(block: ConflictBlock, index: int, total: int,
                     filepath: str) -> None:
    """Display a single conflict with side-by-side diff."""
    analysis = analyze_conflict(block)
    diff_color = DIFFICULTY_COLORS.get(analysis.difficulty, "white")

    # Header
    console.print()
    console.rule(f"[bold]Conflict {index + 1}/{total}[/bold] in {filepath}")

    # Analysis info
    info_table = Table(show_header=False, box=None, padding=(0, 2))
    info_table.add_column("Label", style="dim")
    info_table.add_column("Value")
    info_table.add_row("Type:", f"[bold]{TYPE_LABELS.get(analysis.conflict_type, 'Unknown')}[/bold]")
    info_table.add_row("Difficulty:", f"[{diff_color}]{'*' * analysis.difficulty}{'.' * (5 - analysis.difficulty)} ({analysis.difficulty}/5)[/{diff_color}]")
    info_table.add_row("Lines:", f"ours={len(block.ours_lines)}, theirs={len(block.theirs_lines)}")
    info_table.add_row("Location:", f"lines {block.start_line}-{block.end_line}")
    info_table.add_row("Suggestion:", f"[bold cyan]{analysis.suggested_strategy}[/bold cyan]")

    suggestion = suggest_strategy(filepath, analysis.conflict_type.value)
    if suggestion:
        info_table.add_row("History:", f"[dim]{suggestion}[/dim]")

    if analysis.auto_resolvable:
        info_table.add_row("Auto:", "[green]Can be auto-resolved[/green]")

    console.print(info_table)
    console.print()

    # Side-by-side panels
    ours_text = block.ours_text.rstrip("\n") or "(empty)"
    theirs_text = block.theirs_text.rstrip("\n") or "(empty)"

    ours_panel = Panel(
        Syntax(ours_text, "text", theme="monokai", line_numbers=True),
        title=f"[green]OURS[/green] ({block.ours_label or 'HEAD'})",
        border_style="green",
        width=console.width // 2 - 1,
    )
    theirs_panel = Panel(
        Syntax(theirs_text, "text", theme="monokai", line_numbers=True),
        title=f"[blue]THEIRS[/blue] ({block.theirs_label or 'incoming'})",
        border_style="blue",
        width=console.width // 2 - 1,
    )

    console.print(Columns([ours_panel, theirs_panel], equal=True, expand=True))

    # Details
    for detail in analysis.details:
        console.print(f"  [dim]{detail}[/dim]")


def display_resolution_preview(resolution: str) -> None:
    """Show a preview of the resolved content."""
    console.print()
    panel = Panel(
        Syntax(resolution.rstrip("\n"), "text", theme="monokai", line_numbers=True),
        title="[yellow]Resolution Preview[/yellow]",
        border_style="yellow",
    )
    console.print(panel)


def prompt_resolution(block: ConflictBlock, index: int, total: int,
                      filepath: str) -> Optional[str]:
    """Interactive prompt for resolving a conflict.

    Returns the resolved text, or None to skip.
    """
    display_conflict(block, index, total, filepath)
    analysis = analyze_conflict(block)

    console.print()
    console.print("[bold]Choose resolution:[/bold]")
    console.print("  [green]o[/green] = Take ours    [blue]t[/blue] = Take theirs    [yellow]b[/yellow] = Take both")
    console.print("  [cyan]i[/cyan] = Interleave  [magenta]s[/magenta] = Smart merge   [white]e[/white] = Edit manually")
    console.print("  [dim]n[/dim] = Skip (next)  [dim]q[/dim] = Quit")

    if analysis.auto_resolvable:
        console.print(f"  [green]a[/green] = Auto-resolve (suggested: {analysis.suggested_strategy})")

    while True:
        choice = console.input("\n[bold]> [/bold]").strip().lower()

        resolution = None
        strategy = ""

        if choice == "o":
            resolution = take_ours(block)
            strategy = "take-ours"
        elif choice == "t":
            resolution = take_theirs(block)
            strategy = "take-theirs"
        elif choice == "b":
            resolution = take_both(block)
            strategy = "take-both"
        elif choice == "i":
            resolution = interleave(block)
            strategy = "interleave"
        elif choice == "s":
            resolution = smart_merge(block)
            strategy = "smart-merge"
        elif choice == "a" and analysis.auto_resolvable:
            resolution = auto_resolve(block)
            strategy = f"auto-{analysis.suggested_strategy}"
        elif choice == "e":
            resolution = _manual_edit(block)
            strategy = "manual-edit"
        elif choice == "n":
            return None
        elif choice == "q":
            raise KeyboardInterrupt("User quit")
        else:
            console.print("[red]Invalid choice. Try again.[/red]")
            continue

        if resolution is not None:
            display_resolution_preview(resolution)
            confirm = console.input("[bold]Accept? (y/n/r=redo): [/bold]").strip().lower()
            if confirm == "y":
                # Record to history
                record_resolution(
                    filepath=filepath,
                    conflict_type=analysis.conflict_type.value,
                    strategy=strategy,
                    difficulty=analysis.difficulty,
                    ours_lines=len(block.ours_lines),
                    theirs_lines=len(block.theirs_lines),
                    auto_resolved=choice == "a",
                )
                return resolution
            elif confirm == "r":
                display_conflict(block, index, total, filepath)
                console.print()
                console.print("[bold]Choose resolution:[/bold]")
                console.print("  [green]o[/green] = Take ours    [blue]t[/blue] = Take theirs    [yellow]b[/yellow] = Take both")
                console.print("  [cyan]i[/cyan] = Interleave  [magenta]s[/magenta] = Smart merge   [white]e[/white] = Edit manually")
                console.print("  [dim]n[/dim] = Skip (next)  [dim]q[/dim] = Quit")
                continue
            # else: loop again


def _manual_edit(block: ConflictBlock) -> str:
    """Allow manual editing via a temp file or direct input."""
    console.print("\n[bold]Enter resolved text (end with a line containing only 'END'):[/bold]")
    console.print("[dim]Tip: paste your resolution, then type END on its own line.[/dim]")

    lines: List[str] = []
    while True:
        try:
            line = input()
            if line.strip() == "END":
                break
            lines.append(line)
        except EOFError:
            break

    return "\n".join(lines) + "\n" if lines else ""


def display_stats(stats: dict) -> None:
    """Display conflict resolution statistics."""
    console.print()
    console.rule("[bold]Conflict Resolution Statistics[/bold]")

    if stats.get("total_resolved", 0) == 0:
        console.print("\n[dim]No conflict resolution history found.[/dim]")
        console.print("[dim]History is recorded per-repo in .merge_muse_history.json[/dim]")
        return

    # Summary
    table = Table(title="Summary", show_header=False)
    table.add_column("Metric", style="dim")
    table.add_column("Value", style="bold")
    table.add_row("Total resolved", str(stats["total_resolved"]))
    table.add_row("Auto-resolved", f"{stats['auto_resolved']} ({stats['auto_rate']})")
    table.add_row("Manual", str(stats["manual_resolved"]))
    table.add_row("Avg difficulty", f"{stats['avg_difficulty']}/5")
    console.print(table)

    # Strategy distribution
    if stats.get("strategy_distribution"):
        strat_table = Table(title="Strategies Used")
        strat_table.add_column("Strategy")
        strat_table.add_column("Count", justify="right")
        for strat, count in sorted(
            stats["strategy_distribution"].items(),
            key=lambda x: x[1], reverse=True,
        ):
            strat_table.add_row(strat, str(count))
        console.print(strat_table)

    # Top conflicted files
    if stats.get("top_conflicted_files"):
        file_table = Table(title="Most Conflicted Files")
        file_table.add_column("File")
        file_table.add_column("Conflicts", justify="right")
        for filepath, count in stats["top_conflicted_files"]:
            file_table.add_row(filepath, str(count))
        console.print(file_table)

    console.print()
