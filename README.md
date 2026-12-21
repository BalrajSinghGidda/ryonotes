# Ryonotes

Notes native to the Ryoku desktop — lithic style, system palette, local markdown vault, and two-way Trilium sync.

Ryonotes is built to belong on Ryoku: it follows the Ryofiles shape language (numbered sidebar sections, framed panes, ruler ticks, barcode footer) and wears the desktop's own matugen palette, recoloring live when the wallpaper scheme changes. Local notes are plain markdown files in `~/Notes` — yours forever, readable by any other notes app. Trilium notes live in their own separate mode and sync with a local TriliumNext server.

![Ryonotes](docs/screenshot.png)

## Local vault

- **Plain markdown** — notes are `*.md` files in your vault folder (`~/Notes` by default; click the path pill or 05 VAULT → Open folder… to switch folders, recent vaults remembered), read recursively, shown as a collapsible folder tree
- **Live system palette** — watches `~/.cache/ryoku/colors.json` and recolors with the desktop; no hard-coded hex
- **Autosave** — saves shortly after you stop typing, with atomic writes and a guard against clobbering external changes (conflicts are stashed, never silently lost)
- **Search** — filters live across note titles *and* contents
- **Edit / split / preview** — markdown preview renders headings, bold/italic, code, lists, quotes, and `[[wikilinks]]` in palette colors
- **Wikilinks & backlinks** — click a `[[wikilink]]` in preview to open (or create) that note; the sidebar shows everything linking back
- **Tags** — `#tags` from note text and frontmatter, with counts; click to filter
- **Daily note** — one keypress to today's note in `~/Notes/daily/`
- **Quick capture** — a global keybind appends a timestamped line to today's daily note, updating it live if it's open
- **Rename that sticks** — rename a note and the file, its `# H1`, and every `[[wikilink]]` pointing at it update together; editing the H1 auto-renames the file on autosave
- **Folder view** — click a folder to see its subfolders and note previews in the main pane
- **Welcome screen** — big 力, quick actions, and recent notes when no tab is open
- **Tabs** — open multiple notes at once; tabs, cursor, and scroll position are remembered across restarts
- **Safe delete** — trashed notes go to `~/Notes/.trash`, visible in the sidebar with restore and clear-trash

## Graph view

- Dynamic force-directed graph at 60fps, always centered, scroll to zoom, drag empty space to pan
- Single-click highlights a node, double-click opens it, dragging never opens anything
- Works on both sides: local wikilinks, and in Trilium mode the whole tree as a tree map or link map, like Trilium's Note Map

## Trilium mode

- **Separate mode, separate world** — LOCAL | TRILIUM toggle; Trilium notes never mix into the local tree, Recent, or search
- Connects to a local TriliumNext server over ETAPI (token kept in the system keyring)
- Browse the full Trilium tree; a note can be both note and folder, and new notes/folders are created as children of the selected note
- **Two-way sync, newest change wins** — auto-push shortly after autosave, auto-pull on a poll that refreshes the open note, conflict popup when both sides changed, internal links converted to `[[wikilinks]]`

## The shell remembers

Collapsible sidebar, collapsible sidebar sections, open tabs, and tree traversal on both sides are remembered across refresh, mode switches, and restarts.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+N` | New note |
| `Ctrl+E` | Cycle edit → split → preview |
| `Ctrl+S` | Force save |
| `Ctrl+Delete` | Move note to trash |
| `Ctrl+D` | Today's daily note |
| `Ctrl+R` / `F2` | Rename note |
| `Ctrl+G` | Graph view |
| `Ctrl+W` | Close tab |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Next / previous tab |
| `Ctrl+\` | Show / hide sidebar |
| `Super+Shift+N` | Quick-capture to today's daily note |

## Running it

Requirements: Python 3, GTK4, libadwaita, and PyGObject — all standard on the Ryoku desktop. Trilium mode additionally needs a TriliumNext server (localhost works fine) and an ETAPI token.

```bash
git clone https://github.com/BalrajSinghGidda/ryonotes.git
cd ryonotes
python3 -m ryonotes
```

Local notes are read from `~/Notes` (`*.md`, recursive). If the folder doesn't exist yet, create it and drop in a markdown file to get started.

## Roadmap

See [PLAN.md](PLAN.md) for the full plan.

- **Phase 2** — wikilinks/backlinks, tags, daily note, quick-capture ✅
- **Phase 3** — Trilium sync via ETAPI, separate mode, two-way auto-sync ✅
- **Local polish** — rename, folder view, dynamic graph view ✅
- **Next** — button rearrangement, then PKGBUILD and AUR packaging

## Status

Phases 2 and 3 are done and pushed: local vault with wikilinks, tags, daily notes and quick-capture; Trilium mode with two-way sync; folder view and a 60fps graph on both sides. Built on Ryoku in one very long day, because answers were needed more than sleep.
