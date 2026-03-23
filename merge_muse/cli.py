"""Click CLI for merge-muse."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console

from .parser import parse_conflict_file, find_conflicted_files, reconstruct_file
from .analyzer import analyze_conflict
from .resolver import auto_resolve
from .history import get_stats, record_resolution
from .ui import prompt_resolution, display_stats, display_conflict

console = Console()


@click.group()
@click.version_option(version="1.0.0", prog_name="merge-muse")
def main():
    """Interactive terminal tool for resolving git merge conflicts with smart suggestions."""
    pass


@main.command()
@click.argument("file", required=False, type=click.Path())
@click.option("--auto", "auto_resolve_flag", is_flag=True,
              help="Auto-resolve trivial conflicts without prompting.")
@click.option("--dry-run", is_flag=True,
              help="Show what would be resolved without writing files.")
def resolve(file: str, auto_resolve_flag: bool, dry_run: bool):
    """Resolve merge conflicts interactively.

    Without FILE, scans current directory for all conflicted files.
    With FILE, resolves conflicts in that specific file.
    """
    if file:
        files = [file]
    else:
        files = find_conflicted_files(".")
        if not files:
            console.print("[green]No merge conflicts found.[/green]")
            return

    console.print(f"[bold]Found {len(files)} file(s) with conflicts[/bold]")

    total_conflicts = 0
    total_resolved = 0
    total_auto = 0

    for filepath in files:
        path = Path(filepath)
        if not path.exists():
            console.print(f"[red]File not found: {filepath}[/red]")
            continue

        content = path.read_text(encoding="utf-8", errors="replace")
        parsed = parse_conflict_file(filepath)

        if not parsed.has_conflicts:
            console.print(f"[dim]No conflicts in {filepath}[/dim]")
            continue

        console.print(f"\n[bold]{filepath}[/bold]: {parsed.conflict_count} conflict(s)")
        total_conflicts += parsed.conflict_count

        resolutions = {}

        for idx, block in enumerate(parsed.conflicts):
            analysis = analyze_conflict(block)

            # Try auto-resolve if flag is set
            if auto_resolve_flag and analysis.auto_resolvable:
                resolved = auto_resolve(block)
                if resolved is not None:
                    resolutions[idx] = resolved
                    total_auto += 1
                    total_resolved += 1
                    console.print(
                        f"  [green]Auto-resolved[/green] conflict {idx + 1}: "
                        f"{analysis.conflict_type.value} -> {analysis.suggested_strategy}"
                    )
                    record_resolution(
                        filepath=filepath,
                        conflict_type=analysis.conflict_type.value,
                        strategy=f"auto-{analysis.suggested_strategy}",
                        difficulty=analysis.difficulty,
                        ours_lines=len(block.ours_lines),
                        theirs_lines=len(block.theirs_lines),
                        auto_resolved=True,
                    )
                    continue

            # Interactive resolution
            try:
                resolved = prompt_resolution(
                    block, idx, parsed.conflict_count, filepath
                )
                if resolved is not None:
                    resolutions[idx] = resolved
                    total_resolved += 1
            except KeyboardInterrupt:
                console.print("\n[yellow]Aborted.[/yellow]")
                break

        # Apply resolutions
        if resolutions and not dry_run:
            new_content = reconstruct_file(content, parsed.conflicts, resolutions)
            path.write_text(new_content, encoding="utf-8")
            console.print(
                f"[green]Wrote {len(resolutions)}/{parsed.conflict_count} "
                f"resolutions to {filepath}[/green]"
            )
        elif resolutions and dry_run:
            console.print(
                f"[yellow]Dry run: would resolve {len(resolutions)}/{parsed.conflict_count} "
                f"conflicts in {filepath}[/yellow]"
            )

    # Summary
    console.print()
    console.rule("[bold]Summary[/bold]")
    console.print(f"  Conflicts found:    {total_conflicts}")
    console.print(f"  Resolved:           {total_resolved}")
    console.print(f"  Auto-resolved:      {total_auto}")
    console.print(f"  Remaining:          {total_conflicts - total_resolved}")


@main.command()
def stats():
    """Show conflict resolution history and statistics."""
    stats_data = get_stats()
    display_stats(stats_data)


@main.command()
@click.argument("file", type=click.Path(exists=True))
def analyze(file: str):
    """Analyze conflicts in a file without resolving them."""
    parsed = parse_conflict_file(file)

    if not parsed.has_conflicts:
        console.print(f"[green]No conflicts in {file}[/green]")
        return

    console.print(f"[bold]{file}[/bold]: {parsed.conflict_count} conflict(s)\n")

    for idx, block in enumerate(parsed.conflicts):
        analysis = analyze_conflict(block)
        display_conflict(block, idx, parsed.conflict_count, file)
        console.print()


if __name__ == "__main__":
    main()
