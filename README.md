# merge-muse

[![Built with Claude Code](https://img.shields.io/badge/Built%20with-Claude%20Code-blue?logo=anthropic&logoColor=white)](https://claude.ai/code)


Interactive terminal tool for resolving git merge conflicts with smart suggestions. Analyzes conflict types, suggests resolution strategies, and learns from your choices.

## Features

- **Smart analysis**: Classifies conflicts (formatting, imports, parallel additions, semantic) and scores difficulty 1-5
- **Auto-resolve**: Automatically resolves trivial conflicts (formatting, imports, one-sided changes)
- **Interactive UI**: Side-by-side diff with Rich panels, one-key resolution choices
- **History tracking**: Remembers past resolutions per repo, suggests strategies based on patterns
- **Multiple strategies**: take-ours, take-theirs, take-both, interleave, smart-merge, manual edit
- **Supports diff3**: Handles both 2-way and 3-way conflict markers

## Installation

```bash
pip install -e .
```

## Usage

### Resolve all conflicts in current repo

```bash
merge-muse resolve
```

### Resolve a specific file

```bash
merge-muse resolve path/to/conflicted_file.py
```

### Auto-resolve trivial conflicts

```bash
merge-muse resolve --auto
```

### Analyze without resolving

```bash
merge-muse analyze path/to/file.py
```

### View resolution history

```bash
merge-muse stats
```

## Interactive Controls

When resolving a conflict:

| Key | Action |
|-----|--------|
| `o` | Take ours |
| `t` | Take theirs |
| `b` | Take both (concatenate) |
| `i` | Interleave lines |
| `s` | Smart merge (auto-detect best strategy) |
| `e` | Edit manually |
| `a` | Auto-resolve (when available) |
| `n` | Skip to next conflict |
| `q` | Quit |

## Conflict Types

| Type | Description | Auto-resolvable |
|------|-------------|-----------------|
| Trivial | Both sides identical | Yes |
| Formatting | Whitespace-only differences | Yes |
| Import Order | Import statement reordering | Yes |
| One Modified | Only one side changed (diff3) | Yes |
| Both Added | Parallel new content | Yes |
| Config | Configuration value conflicts | No |
| Both Modified | Overlapping changes | No |
| Semantic | Genuine semantic conflict | No |

## License

MIT
