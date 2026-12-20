# Ryonotes

Notes native to the Ryoku desktop — lithic style, system palette, local markdown vault first, Trilium sync later.

Ryonotes is built to belong on Ryoku: it follows the Ryofiles shape language (numbered sidebar sections, framed panes, ruler ticks, barcode footer) and wears the desktop's own matugen palette, recoloring live when the wallpaper scheme changes. Underneath, your notes are just plain markdown files in `~/Notes` — yours forever, readable by any other notes app, and easy to sync with git.

![Ryonotes](docs/screenshot.png)

## Features

- **Local markdown vault** — notes are `*.md` files in `~/Notes`, read recursively
- **Live system palette** — watches `~/.cache/ryoku/colors.json` and recolors with the desktop; no hard-coded hex
- **Autosave** — saves 0.7s after you stop typing, with atomic writes so a crash can't eat a note; word count and save time in the status bar
- **Search** — filters live across note titles *and* contents
- **Recent notes** — your 3 most recently modified notes, one click away
- **Edit / split / preview** — markdown preview renders headings, bold/italic, code, lists, quotes, and `[[wikilinks]]` in palette colors, live as you type
- **Wikilinks & backlinks** — click a `[[wikilink]]` in preview to open (or create) that note; the sidebar shows everything linking back
- **Tags** — `#tags` from note text and frontmatter, with counts; click to filter
- **Daily note** — one keypress to today's note in `~/Notes/daily/`
- **Safe delete** — trashed notes go to `~/Notes/.trash`, never hard-deleted

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+N` | New note |
| `Ctrl+E` | Cycle edit → split → preview |
| `Ctrl+S` | Force save |
| `Ctrl+Delete` | Move note to trash |
| `Ctrl+D` | Today's daily note |

## Running it

Requirements: Python 3, GTK4, libadwaita, and PyGObject — all standard on the Ryoku desktop.

```bash
git clone https://github.com/BalrajSinghGidda/ryonotes.git
cd ryonotes
python3 -m ryonotes
```

Notes are read from `~/Notes` (`*.md`, recursive). If the folder doesn't exist yet, create it and drop in a markdown file to get started.

## Roadmap

See [PLAN.md](PLAN.md) for the full plan. Next up:

- **Phase 2** — wikilinks/backlinks, tags, daily note ✅ (quick-capture keybind still to come)
- **Phase 3** — Trilium sync via ETAPI, as a second storage backend
- **Phase 4** — PKGBUILD and AUR packaging

## Status

Phase 2 is done: vault, editing with autosave, search, preview, wikilinks, backlinks, tags, and daily notes all work. Built in one late night on Ryoku, because answers were needed more than sleep.
