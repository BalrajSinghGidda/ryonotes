# Ryonotes — plan (2026-12-20)

A notes app native to the Ryoku desktop: lithic style, system palette,
local markdown vault first, Trilium sync second.

## Decisions already made
- Stack: Python + GTK4/libadwaita (PyGObject). Inherits Ryoku's matugen
  palette automatically via ~/.config/gtk-4.0/gtk.css (Material 3 roles,
  currently bg #0b0b07, accent #c5c976, Geologica font).
- Live recolor: watch ~/.cache/ryoku/colors.json; reload CSS on change so
  the app follows wallpaper scheme changes like the shell does.
- Storage layer abstraction: `Vault` interface with two backends.
  1. LocalVault — folder of .md files (default ~/Notes), frontmatter
     title/tags, wikilinks [[...]]. Git-syncable, no lock-in.
  2. TriliumVault — TriliumNext ETAPI (token auth). Notes are HTML in a
     tree; convert HTML<->Markdown, accept lossy edges, last-write-wins
     with conflict copies. Phase 3, not MVP.
- Preview: WebKit2GTK 4.1 (installed) rendering markdown->HTML with the
  palette injected as CSS variables. Sanitize HTML, block remote content.
- Editor: Gtk.TextView for MVP (gtksourceview5 not installed; add later
  for syntax highlighting). python-markdown not installed; vendor mistune
  (single file) or depend on pacman python-markdown.

## Layout (lithic)
- Adw.NavigationSplitView: sidebar tree (folders/notes, search on top),
  editor pane, toggleable preview pane (split or switch, decide in MVP).
- Layered stone surfaces: sidebar #14140e, view #0b0b07, cards/headerbar
  #181812, borders #414136, accent #c5c976 — all from palette roles, never
  hard-coded hex in app code.
- Geologica UI font (system), monospace for editor/code.

## Modules
- app.py        entry, Adw.Application, window, shortcuts
- vault.py      Vault interface + LocalVault (scan, read, write, rename,
                delete, watch with Gio.FileMonitor)
- trilium.py    ETAPI client (phase 3)
- index.py      SQLite FTS5 search index over titles/body/tags
- theme.py      colors.json watcher + CSS provider reload
- editor.py     TextView, autosave debounce, word count
- preview.py    markdown render + WebKit view, wikilink click handling
- sidebar.py    tree model, context menus, drag/drop later

## Phases
0. Scaffold: repo, desktop entry (dev.ryoku.ryonotes), icon, empty window
   that already wears the palette. Verify recolor on wallpaper change.
1. MVP: vault picker, tree, open/edit/autosave, new/rename/delete note,
   FTS search, preview toggle. Daily-driver test for a week.
2. Polish: wikilinks + backlinks, tags from frontmatter, daily note,
   quick-capture command (ryoku-cmd-* style) + keybind, trash instead of
   hard delete, image paste into assets/.
3. Trilium: ETAPI connect screen (server URL + token in keyring), browse
   tree, pull/push single notes first, then two-way sync with conflict
   copies. Requires installing TriliumNext (not currently on ryoku).
4. Package: PKGBUILD, AUR, README with screenshots in lithic style.

## Risks / open questions
- Trilium HTML<->MD fidelity (tables, images, attributes/cloning).
- Sync conflicts if editing same note in both places.
- Large vaults: keep index incremental, lazy tree loading.
- Name: Ryonotes vs Lithic vs Ryoku Notes. Vault location default.
- Editor: split view vs toggle; vim keys or not.

## First session checklist
- [ ] mkdir ~/Projects/ryonotes, git init, GitHub repo
- [ ] hello-window with palette + recolor watcher (phase 0 proof)
- [ ] LocalVault scan of a test vault with 20 sample notes

## Later ideas (Balraj, 2026-12-20)
- Trilium as a separate mode in the program (not just a sidebar section):
  toggle between local vault mode and Trilium mode, each with its own tree.
