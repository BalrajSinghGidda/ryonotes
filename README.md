# Ryonotes

Notes native to the Ryoku desktop — lithic style, system palette, local markdown vault, and two-way Trilium sync.

Ryonotes is built to belong on Ryoku: it follows the Ryofiles shape language (numbered sidebar sections, framed panes, ruler ticks, barcode footer) and wears the desktop's own matugen palette, recoloring live when the wallpaper scheme changes. Local notes are plain markdown files in your vault folder (`~/Notes` by default, switchable in-app) — yours forever, readable by any other notes app. Trilium notes live in their own separate mode and sync with a local TriliumNext server.

![Ryonotes editor, dark](docs/screenshot.png)

## Screenshots

The palette is the desktop's own, so every pane follows the wallpaper scheme — dark and light below are the same app, recolored live.

| Welcome (dark) | Welcome (light) |
| --- | --- |
| ![Welcome, dark](docs/welcome-dark.png) | ![Welcome, light](docs/welcome-light.png) |

| Editor + tabs + split preview (dark) | Editor + tabs + split preview (light) |
| --- | --- |
| ![Editor, dark](docs/editor-dark.png) | ![Editor, light](docs/editor-light.png) |

| Folder view (dark) | Folder view (light) |
| --- | --- |
| ![Folder view, dark](docs/folder-dark.png) | ![Folder view, light](docs/folder-light.png) |

| Graph (dark) | Graph (light) |
| --- | --- |
| ![Graph, dark](docs/graph-dark.png) | ![Graph, light](docs/graph-light.png) |

| Trilium mode (dark) | Trilium mode (light) |
| --- | --- |
| ![Trilium mode, dark](docs/trilium-dark.png) | ![Trilium mode, light](docs/trilium-light.png) |

| Trilium note map (dark) | Trilium note map (light) |
| --- | --- |
| ![Trilium graph, dark](docs/trilium-graph-dark.png) | ![Trilium graph, light](docs/trilium-graph-light.png) |


## Local vault

- **Plain markdown** — notes are `*.md` files in your vault folder (`~/Notes` by default; click the path pill or 05 VAULT → Open folder… to switch folders, recent vaults remembered), read recursively, shown as a collapsible folder tree
- **Live system palette** — watches `~/.cache/ryoku/colors.json` and recolors with the desktop; no hard-coded hex
- **Autosave** — saves shortly after you stop typing, with atomic writes and a guard against clobbering external changes (conflicts are stashed, never silently lost)
- **Search** — filters live across note titles *and* contents
- **Edit / split / preview** — markdown preview renders headings, bold/italic, code, lists, quotes, and `[[wikilinks]]` in palette colors
- **Wikilinks & backlinks** — click a `[[wikilink]]` in preview to open (or create) that note; the sidebar shows everything linking back
- **Tags** — `#tags` from note text and frontmatter, with counts; click to filter
- **Daily note** — one keypress to today's note in `daily/` inside the vault
- **Quick capture** — a global keybind appends a timestamped line to today's daily note, updating it live if it's open
- **Rename that sticks** — rename a note and the file, its `# H1`, and every `[[wikilink]]` pointing at it update together; editing the H1 auto-renames the file on autosave
- **Folder view** — click a folder to see its subfolders and note previews in the main pane
- **Welcome screen** — big 力, quick actions, and recent notes when no tab is open
- **Image paste** — Ctrl+V an image (or drag one in) and it lands in `assets/` with the markdown reference inserted; preview renders it inline
- **Vim keys** — modal editing (Esc for normal mode): motions `hjkl w b e 0 ^ $ gg G`, operators `d y c` with counts, `dd yy p x u`, visual `v`/`V`, `:w` / `:q`, `/` to search; mode shown in the footer, toggle with Ctrl+Alt+V or by clicking the mode label
- **Tabs** — open multiple notes at once; open tabs and the active tab are remembered across restarts
- **Safe delete** — trashed notes go to `.trash/` inside the vault, visible in the sidebar with restore and clear-trash

## Graph view

- Dynamic force-directed graph at 60fps, always centered, scroll to zoom, drag empty space to pan; the layout pre-settles before first paint and is kept between visits, so it never jiggles on open
- Single-click highlights a node, double-click opens it, dragging never opens anything
- Works on both sides: local wikilinks, and in Trilium mode the whole tree as a tree map or link map, like Trilium's Note Map

## Trilium mode

- **Separate mode, separate world** — LOCAL | TRILIUM toggle; Trilium notes never mix into the local tree, Recent, or search
- Connects to a local TriliumNext server over ETAPI (token kept in the system keyring)
- Browse the full Trilium tree; a note can be both note and folder, and new notes/folders are created as children of the selected note
- **Two-way sync, baseline-hash based** — auto-push shortly after autosave, auto-pull on a poll that refreshes the open note; if both sides changed since the last sync, the Trilium version is kept and your local version is saved as a conflict copy, internal links converted to `[[wikilinks]]`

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
| `Esc` / `i` | Vim normal / insert mode |
| `Ctrl+Alt+V` | Toggle vim keys |

## Running it

Requirements: Python 3, GTK4, libadwaita, PyGObject, and libsecret (Trilium token storage) — all standard on the Ryoku desktop. Trilium mode additionally needs a TriliumNext server (localhost works fine) and an ETAPI token.

```bash
git clone https://github.com/BalrajSinghGidda/ryonotes.git
cd ryonotes
python3 -m ryonotes
```

Local notes are read from your vault folder (`~/Notes` by default, `*.md`, recursive). Click the path pill in the top bar to open a different folder; the choice and recent vaults are remembered.

## Roadmap

See [PLAN.md](PLAN.md) for the full plan.

- **Phase 2** — wikilinks/backlinks, tags, daily note, quick-capture ✅
- **Phase 3** — Trilium sync via ETAPI, separate mode, two-way auto-sync ✅
- **Local polish** — rename, folder view, dynamic graph view ✅
- **Editor polish** — regrouped top bar, sidebar trash with restore/clear, note tabs, welcome screen, switchable vault folder ✅
- **Next** — AUR submission (`PKGBUILD` is in the repo root; MIT licensed)

## Status

Phases 2 and 3 are done and pushed: local vault with wikilinks, tags, daily notes and quick-capture; Trilium mode with two-way sync; folder view, tabs, welcome screen, switchable vault, and a 60fps graph on both sides. Built on Ryoku in one very long day, because answers were needed more than sleep.

## Packaging

```bash
makepkg -si
```

## License

MIT — see [LICENSE](LICENSE). Copyright © 2026 Balraj Singh Gidda.
