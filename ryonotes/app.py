"""Ryonotes: lithic/Ryofiles-shaped notes window wearing the Ryoku palette."""
import sys
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from .theme import ThemeWatcher
from .preview import render as render_preview
from .vault import LocalVault, Note
from . import trilium as trilium_mod

APP_ID = "dev.ryoku.ryonotes"
DEFAULT_VAULT = Path.home() / "Notes"


def hex_rgba(h: str, a: float = 1.0):
    c = Gdk.RGBA()
    c.parse(h)
    c.alpha = a
    return c


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Ryonotes",
                         default_width=1280, default_height=800)
        self.add_css_class("ryo-window")
        self._ui_state = self._load_ui_state()
        vault_path = Path(self._ui_state.get("vault", DEFAULT_VAULT)).expanduser()
        if not vault_path.is_dir():
            vault_path = DEFAULT_VAULT
        self.vault = LocalVault(vault_path)
        self.current_title = "WELCOME"
        self.current_note = None
        self.loading = False
        self._populating = False
        self._disk_text = None
        self._note_monitor = None
        self.save_timer = None
        self._collapsed_folders = set(self._ui_state.get("collapsed_folders", []))
        self._trilium_expanded = set(self._ui_state.get("trilium_expanded", []))
        self.mode = self._ui_state.get("mode", "local")
        self._tabs = []
        for rel in self._ui_state.get("open_tabs", []):
            path = self.vault.root / rel
            if path.is_file() and all(t["path"] != path for t in self._tabs):
                self._tabs.append({"path": path, "cursor": 0, "scroll": 0.0})
        active_rel = self._ui_state.get("active_tab")
        self._active_tab = next(
            (i for i, t in enumerate(self._tabs)
             if str(t["path"].relative_to(self.vault.root)) == active_rel), 0)
        if not self._tabs:
            self._active_tab = -1
        self._trilium_selected = None  # (noteId, title)
        self.vim_enabled = self._ui_state.get("vim", True)
        self.vim_mode = "insert"  # insert | normal | visual | visual-line
        self._vim_count = ""
        self._vim_operator = None
        self._vim_pending_g = False
        self._vim_register = ("", False)  # text, linewise
        self._vim_command = None
        self._sync_running = False
        self._sync_timer = None
        self.view_mode = "edit"  # edit | split | preview
        self.draw_areas = []
        self.theme = ThemeWatcher(on_reload=self._queue_redraw)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.append(self._topbar())
        split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True)
        sidebar_scroll = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            vscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        sidebar_scroll.set_child(self._sidebar())
        self._sidebar_scroll = sidebar_scroll
        sidebar_scroll.set_visible(self._ui_state.get("sidebar", True))
        split.set_start_child(sidebar_scroll)
        split.set_end_child(self._main())
        self._split = split
        split.set_position(218)
        split.set_resize_start_child(False)
        split.set_shrink_start_child(False)
        split.set_resize_end_child(True)
        split.set_shrink_end_child(False)
        root.append(split)
        root.append(self._footer())
        self.set_content(root)
        self._vim_update_label()
        self._populate()
        if self.mode == "trilium":
            self._set_mode("trilium")
        if self._tabs:
            self._load_tab(self._active_tab)
        else:
            self._show_welcome()
        self._trilium_refresh()
        GLib.timeout_add_seconds(15, self._auto_sync_tick)

    # -- chrome ---------------------------------------------------------
    def _topbar(self):
        bar = Gtk.CenterBox(css_classes=["ryo-topbar"])

        left = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        logo = Gtk.Box(spacing=8)
        logo.append(Gtk.Label(label="力", css_classes=["ryo-logo-mark"]))
        logo.append(Gtk.Label(label="RYONOTES", css_classes=["ryo-logo"]))
        left.append(logo)
        side_btn = Gtk.Button(icon_name="sidebar-show-symbolic",
                              css_classes=["flat"],
                              tooltip_text="Toggle sidebar (Ctrl+\\)")
        side_btn.connect("clicked", lambda *_: self.toggle_sidebar())
        left.append(side_btn)
        bar.set_start_widget(left)

        self.path_label = Gtk.Button(label=f"🗀  {self.vault.root}",
                                     css_classes=["ryo-path"],
                                     tooltip_text="Open a different folder as vault")
        self.path_label.connect("clicked", lambda *_: self._open_vault_dialog())
        bar.set_center_widget(self.path_label)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        create = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        new_btn = Gtk.Button(icon_name="list-add-symbolic", css_classes=["flat"],
                             tooltip_text="New note (Ctrl+N)")
        new_btn.connect("clicked", lambda *_: self._new_note_dispatch())
        create.append(new_btn)
        folder_btn = Gtk.Button(icon_name="folder-new-symbolic",
                                css_classes=["flat"],
                                tooltip_text="New folder here (Ctrl+Shift+N)")
        folder_btn.connect("clicked", lambda *_: self._new_folder_dispatch())
        create.append(folder_btn)
        del_btn = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat"],
                             tooltip_text="Move note to trash (Ctrl+Delete)")
        del_btn.connect("clicked", lambda *_: self.delete_note())
        create.append(del_btn)
        actions.append(create)
        actions.append(Gtk.Separator(
            orientation=Gtk.Orientation.VERTICAL,
            css_classes=["ryo-topbar-sep"]))

        navigate = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        daily_btn = Gtk.Button(icon_name="x-office-calendar-symbolic",
                               css_classes=["flat"],
                               tooltip_text="Today's daily note (Ctrl+D)")
        daily_btn.connect("clicked", lambda *_: self.open_daily())
        navigate.append(daily_btn)
        graph_btn = Gtk.Button(icon_name="network-workgroup-symbolic",
                               css_classes=["flat"],
                               tooltip_text="Graph view (Ctrl+G)")
        graph_btn.connect("clicked", lambda *_: self.toggle_graph())
        navigate.append(graph_btn)
        self.view_btn = Gtk.Button(icon_name="view-dual-symbolic",
                                   css_classes=["flat"],
                                   tooltip_text="Edit / split / preview (Ctrl+E)")
        self.view_btn.connect("clicked", lambda *_: self.cycle_view())
        navigate.append(self.view_btn)
        actions.append(navigate)
        bar.set_end_widget(actions)
        return bar

    def _collapsible(self, parent, num, name, kanji, content):
        header = self._section(num, name, kanji)
        btn = Gtk.Button(css_classes=["ryo-section-btn"])
        btn.set_child(header)
        key = f"section:{name}"
        collapsed = key in self._ui_state.get("collapsed_sections", [])
        content.set_visible(not collapsed)
        def on_click(*_a):
            content.set_visible(not content.get_visible())
            secs = set(self._ui_state.get("collapsed_sections", []))
            if content.get_visible():
                secs.discard(key)
            else:
                secs.add(key)
            self._ui_state["collapsed_sections"] = sorted(secs)
            self._save_ui_state()
        btn.connect("clicked", on_click)
        parent.append(btn)
        parent.append(content)

    def _section(self, num, name, kanji):
        box = Gtk.Box(spacing=8, css_classes=["ryo-section"])
        box.append(Gtk.Label(label="⌄", css_classes=["ryo-section-num"]))
        box.append(Gtk.Label(label=num, css_classes=["ryo-section-num"]))
        box.append(Gtk.Label(label=name))
        rule = Gtk.Box(hexpand=True, valign=Gtk.Align.CENTER,
                       css_classes=["ryo-rule"])
        box.append(rule)
        box.append(Gtk.Label(label=kanji, css_classes=["ryo-section-kanji"]))
        return box

    def _sidebar(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                      css_classes=["ryo-sidebar"])
        box.set_size_request(218, -1)
        # Mode toggle: local vault vs Trilium, separate trees.
        mode_row = Gtk.Box(spacing=4, css_classes=["ryo-mode-row"])
        self.mode_local_btn = Gtk.ToggleButton(
            label="力 LOCAL", active=True, css_classes=["ryo-mode-btn"])
        self.mode_trilium_btn = Gtk.ToggleButton(
            label="樹 TRILIUM", css_classes=["ryo-mode-btn"])
        self.mode_local_btn.connect(
            "toggled", lambda b: b.get_active() and self._set_mode("local"))
        self.mode_trilium_btn.connect(
            "toggled", lambda b: b.get_active() and self._set_mode("trilium"))
        mode_row.append(self.mode_local_btn)
        mode_row.append(self.mode_trilium_btn)
        box.append(mode_row)
        self.search = Gtk.SearchEntry(placeholder_text="Search notes   /",
                                      css_classes=["ryo-search"])
        self.search.connect("search-changed", lambda *_: self._populate())
        box.append(self.search)

        # Local mode sections 01-05
        self.local_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class("navigation-sidebar")
        self.listbox.connect("row-selected", self._on_row)
        self._collapsible(self.local_box, "01", "NOTES", "記", self.listbox)
        self.recent_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._collapsible(self.local_box, "02", "RECENT", "近", self.recent_box)
        self.tags_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._collapsible(self.local_box, "03", "TAGS", "札", self.tags_box)
        self.backlinks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._collapsible(self.local_box, "04", "BACKLINKS", "戻", self.backlinks_box)
        self.vault_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._collapsible(self.local_box, "05", "VAULT", "蔵", self.vault_box)
        self.trash_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._collapsible(self.local_box, "06", "TRASH", "捨", self.trash_box)
        box.append(self.local_box)

        # Trilium mode: its own tree + actions, full sidebar height.
        self.trilium_mode_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                                        spacing=6)
        self.trilium_mode_box.append(self._section("01", "TRILIUM TREE", "樹"))
        self.trilium_status = Gtk.Label(label="— not connected", xalign=0,
                                        css_classes=["ryo-note-sub"])
        self.trilium_mode_box.append(self.trilium_status)
        self.trilium_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.trilium_mode_box.append(self.trilium_box)
        self.trilium_mode_box.append(self._section("02", "ACTIONS", "動"))
        for label, fn in (("Connect Trilium…", self._trilium_connect_dialog),
                          ("⇪ Push current note", self._trilium_push),
                          ("⇅ Sync trilium/ notes", self._trilium_sync),
                          ("↻ Refresh tree", self._trilium_refresh)):
            btn = Gtk.Button(label=label, css_classes=["ryo-link-btn"])
            btn.set_halign(Gtk.Align.START)
            btn.connect("clicked", lambda *_a, f=fn: f())
            self.trilium_mode_box.append(btn)
        self.trilium_mode_box.set_visible(False)
        box.append(self.trilium_mode_box)

        box.append(Gtk.Box(vexpand=True))
        foot = Gtk.Box(spacing=8)
        foot.append(Gtk.Label(label="Notes", css_classes=["ryo-note-sub"]))
        foot.append(Gtk.Box(hexpand=True))
        self.count_label = Gtk.Label(label="0 · 0", css_classes=["ryo-note-sub"])
        foot.append(self.count_label)
        box.append(foot)
        return box

    def _load_ui_state(self):
        import json as _json
        path = Path.home() / ".config" / "ryonotes" / "ui-state.json"
        try:
            return _json.loads(path.read_text())
        except Exception:  # noqa: BLE001
            return {}

    def _save_ui_state(self):
        import json as _json
        path = Path.home() / ".config" / "ryonotes" / "ui-state.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_json.dumps({
            "collapsed_folders": sorted(self._collapsed_folders),
            "trilium_expanded": sorted(self._trilium_expanded),
            "sidebar": self._sidebar_scroll.get_visible()
            if hasattr(self, "_sidebar_scroll") else True,
            "mode": self.mode,
            "vault": str(self.vault.root),
            "recent_vaults": self._ui_state.get("recent_vaults", []),
            "vim": getattr(self, "vim_enabled", True),
            "collapsed_sections": self._ui_state.get("collapsed_sections", []),
            "open_tabs": [str(t["path"].relative_to(self.vault.root))
                          for t in getattr(self, "_tabs", [])],
            "active_tab": (str(self._tabs[self._active_tab]["path"]
                               .relative_to(self.vault.root))
                           if getattr(self, "_tabs", [])
                           and 0 <= self._active_tab < len(self._tabs)
                           else None),
        }, indent=2))

    def toggle_sidebar(self):
        visible = not self._sidebar_scroll.get_visible()
        self._sidebar_scroll.set_visible(visible)
        if visible:
            self._split.set_position(218)
        self._save_ui_state()

    def _set_mode(self, mode):
        self.mode = mode
        self.mode_local_btn.set_active(mode == "local")
        self.mode_trilium_btn.set_active(mode == "trilium")
        self.local_box.set_visible(mode == "local")
        self.trilium_mode_box.set_visible(mode == "trilium")
        self.search.set_visible(mode == "local")
        if mode == "trilium":
            self._trilium_refresh()
        self._save_ui_state()

    def _main(self):
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True,
                        css_classes=["ryo-frame"])
        ruler = Gtk.DrawingArea(content_height=34)
        ruler.set_draw_func(self._draw_ruler)
        self.draw_areas.append(ruler)
        frame.append(ruler)
        self.tab_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4,
                               css_classes=["ryo-tabbar"])
        self.tab_scroll = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
            vscrollbar_policy=Gtk.PolicyType.NEVER)
        self.tab_scroll.set_child(self.tab_box)
        frame.append(self.tab_scroll)
        self._render_tabs()
        overlay = Gtk.Overlay(vexpand=True)
        grid = Gtk.DrawingArea()
        grid.set_draw_func(self._draw_grid)
        self.draw_areas.append(grid)
        overlay.set_child(grid)
        self.editor = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                   left_margin=44, right_margin=44,
                                   top_margin=28, bottom_margin=28,
                                   css_classes=["ryo-editor"])
        self.editor.get_buffer().set_enable_undo(True)
        self.editor.get_buffer().set_text("")
        self.editor.get_buffer().connect("changed", self._on_edit)
        paste_keys = Gtk.EventControllerKey()
        paste_keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        paste_keys.connect("key-pressed", self._editor_key)
        self.editor.add_controller(paste_keys)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._editor_drop)
        self.editor.add_controller(drop)
        self.preview = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                    editable=False, cursor_visible=False,
                                    left_margin=44, right_margin=44,
                                    top_margin=28, bottom_margin=28,
                                    css_classes=["ryo-editor"])
        click = Gtk.GestureClick()
        click.connect("released", self._preview_clicked)
        self.preview.add_controller(click)
        self.edit_scroll = Gtk.ScrolledWindow(child=self.editor, hexpand=True)
        self.preview_scroll = Gtk.ScrolledWindow(child=self.preview, hexpand=True)
        self.preview_scroll.set_visible(False)
        panes = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        panes.append(self.edit_scroll)
        panes.append(self.preview_scroll)
        self._panes = panes
        overlay.add_overlay(panes)
        self.folder_scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        self.folder_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                                  spacing=8)
        self.folder_box.set_margin_start(44); self.folder_box.set_margin_end(44)
        self.folder_box.set_margin_top(28); self.folder_box.set_margin_bottom(28)
        self.folder_scroll.set_child(self.folder_box)
        self.folder_scroll.set_visible(False)
        overlay.add_overlay(self.folder_scroll)
        self.graph_area = Gtk.DrawingArea(hexpand=True, vexpand=True)
        self.graph_area.set_draw_func(self._draw_graph)
        gclick = Gtk.GestureClick()
        gclick.connect("released", self._graph_clicked)
        self.graph_area.add_controller(gclick)
        self.graph_area.set_visible(False)
        self._graph_nodes = []
        self._graph_pos = {}
        self._graph_vel = {}
        self._graph_drag = None
        self._graph_zoom = 1.0
        self._graph_pan = [0.0, 0.0]
        self._graph_selected = None
        self._graph_panning = None
        self._graph_kind = "tree"  # trilium: tree | link
        self._graph_layout_key = None
        self._graph_needs_settle = True
        self._trilium_graph = None
        scroll = Gtk.EventControllerScroll(
            flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self._graph_scroll)
        self.graph_area.add_controller(scroll)
        self._graph_timer = None
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._graph_drag_begin)
        drag.connect("drag-update", self._graph_drag_update)
        drag.connect("drag-end", self._graph_drag_end)
        self.graph_area.add_controller(drag)
        overlay.add_overlay(self.graph_area)
        self.graph_kind_box = Gtk.Box(spacing=4)
        self.graph_kind_box.set_halign(Gtk.Align.START)
        self.graph_kind_box.set_valign(Gtk.Align.START)
        self.graph_kind_box.set_margin_start(12)
        self.graph_kind_box.set_margin_top(12)
        for label, kind in (("樹 tree", "tree"), ("🔗 link", "link")):
            b = Gtk.Button(label=label, css_classes=["ryo-mode-btn"])
            b.connect("clicked", lambda *_a, k=kind: self._set_graph_kind(k))
            self.graph_kind_box.append(b)
        self.graph_kind_box.set_visible(False)
        overlay.add_overlay(self.graph_kind_box)
        self.welcome_scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        self.welcome_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.welcome_box.set_margin_start(56); self.welcome_box.set_margin_end(56)
        self.welcome_box.set_margin_top(48); self.welcome_box.set_margin_bottom(48)
        self.welcome_scroll.set_child(self.welcome_box)
        self.welcome_scroll.set_visible(False)
        overlay.add_overlay(self.welcome_scroll)
        frame.append(overlay)
        return frame

    def _footer(self):
        bar = Gtk.Box(spacing=14, css_classes=["ryo-footer"])
        self.vim_label = Gtk.Button(css_classes=["ryo-vim-label"],
                                    tooltip_text="Vim keys on/off (Ctrl+Alt+V)")
        self.vim_label.connect("clicked", lambda *_: self.toggle_vim())
        bar.append(self.vim_label)
        self.status = Gtk.Label(label="0 notes", xalign=0)
        bar.append(self.status)
        bar.append(Gtk.Box(hexpand=True))
        bar.append(Gtk.Label(label="力と美のために",
                             css_classes=["ryo-footer-jp"]))
        barcode = Gtk.DrawingArea(content_width=150, content_height=22)
        barcode.set_draw_func(self._draw_barcode)
        self.draw_areas.append(barcode)
        bar.append(barcode)
        return bar

    # -- drawing --------------------------------------------------------
    def _queue_redraw(self):
        for area in getattr(self, "draw_areas", []):
            area.queue_draw()

    def _draw_ruler(self, _area, cr, width, height):
        p = self.theme.palette
        c = hex_rgba(p["outline"], 0.8)
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        cr.set_line_width(1)
        y = height - 8
        x = 14
        i = 0
        while x < width - 14:
            tick = 9 if i % 10 == 0 else 5 if i % 5 == 0 else 3
            cr.move_to(x, y)
            cr.line_to(x, y - tick)
            x += 9
            i += 1
        cr.stroke()
        cr.set_font_size(10)
        cr.select_font_face("monospace")
        t = hex_rgba(p["onSurfaceVariant"])
        cr.set_source_rgba(t.red, t.green, t.blue, 1)
        cr.move_to(16, 14)
        cr.show_text(f"§ 01  {self.current_title}")

    def _draw_grid(self, _area, cr, width, height):
        p = self.theme.palette
        c = hex_rgba(p["outline"], 0.28)
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        cr.set_line_width(1)
        step = 120
        for x in range(step, width, step):
            for y in range(step, height, step):
                cr.move_to(x - 4, y); cr.line_to(x + 4, y)
                cr.move_to(x, y - 4); cr.line_to(x, y + 4)
        cr.stroke()

    def _draw_barcode(self, _area, cr, width, height):
        p = self.theme.palette
        c = hex_rgba(p["onSurfaceVariant"], 0.9)
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        x = 0
        seed = 7
        while x < width:
            seed = (seed * 37 + 11) % 13
            w = 1 + seed % 3
            if seed % 2:
                cr.rectangle(x, 0, w, height - 9)
                cr.fill()
            x += w + 1
        cr.set_font_size(8)
        cr.select_font_face("monospace")
        cr.move_to(0, height - 1)
        cr.show_text(self.current_title[:18])

    # -- data -----------------------------------------------------------
    def _populate(self, select=None):
        if self._populating:
            return
        self._populating = True
        try:
            self._populate_inner(select)
        finally:
            self._populating = False

    def _populate_inner(self, select=None):
        while (row := self.listbox.get_row_at_index(0)) is not None:
            self.listbox.remove(row)
        query = self.search.get_text() if hasattr(self, "search") else ""
        # Trilium pulls live in trilium/ but belong to Trilium mode only.
        self.notes = [n for n in self.vault.search(query)
                      if not str(n.rel).startswith("trilium/")]
        # Folder-tree order: root notes first, then each folder's notes
        # under a folder header, indented by depth. Flat while searching.
        ordered = sorted(self.notes,
                         key=lambda n: (len(Path(n.rel).parts),
                                        str(Path(n.rel).parent).lower(),
                                        n.title.lower()))
        seen_folders = set()
        for note in ordered:
            parts = Path(note.rel).parts[:-1]
            if not query:
                for depth in range(len(parts)):
                    folder = "/".join(parts[:depth + 1])
                    if folder in seen_folders:
                        continue
                    seen_folders.add(folder)
                    collapsed = folder in self._collapsed_folders
                    hrow = Gtk.ListBoxRow(css_classes=["ryo-folder-row"],
                                          selectable=False, activatable=False)
                    hbtn = Gtk.Button(
                        label=f"{'▸' if collapsed else '▾'} {parts[depth]}/",
                        css_classes=["ryo-folder-btn"])
                    hbtn.set_halign(Gtk.Align.START)
                    hbtn.set_margin_start(depth * 14)
                    hbtn.connect("clicked",
                                 lambda *_a, f=folder: self._toggle_folder(f))
                    hbtn.connect("clicked",
                                 lambda *_a, f=folder: self.open_folder_view(f))
                    hrow.set_child(hbtn)
                    self.listbox.append(hrow)
            if not query and any(
                    "/".join(parts[:d + 1]) in self._collapsed_folders
                    for d in range(len(parts))):
                continue
            row = Gtk.ListBoxRow(css_classes=["ryo-note-row"])
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            inner.set_margin_start(len(parts) * 14 if not query else 0)
            inner.append(Gtk.Label(label=f"— {note.title}", xalign=0,
                                   css_classes=["ryo-note-title"]))
            inner.append(Gtk.Label(label=f"   {note.rel}", xalign=0,
                                   css_classes=["ryo-note-sub"]))
            row.set_child(inner)
            row.note = note
            self.listbox.append(row)
            if select is not None and note.path == select:
                self.listbox.select_row(row)
        while (child := self.recent_box.get_first_child()) is not None:
            self.recent_box.remove(child)
        for note in [n for n in self.vault.recent(10)
                     if not str(n.rel).startswith("trilium/")][:3]:
            btn = Gtk.Button(label=f"— {note.title}", css_classes=["flat", "ryo-recent"],
                             halign=Gtk.Align.START)
            btn.connect("clicked", lambda _b, n=note: self.open_note(n))
            self.recent_box.append(btn)
        self._fill_link_box(self.tags_box,
                            [(f"# {tag}  ({len(ns)})", lambda t=tag: self._filter_tag(t))
                             for tag, ns in self.vault.tags().items()],
                            "— no tags yet")
        backs = self.vault.backlinks(self.current_note) if self.current_note else []
        self._fill_link_box(self.backlinks_box,
                            [(f"— {n.title}", lambda n=n: self.open_note(n))
                             for n in backs],
                            "— nothing links here")
        self._fill_vault_box()
        self._fill_trash_box()
        total = len(self.vault.notes())
        self.count_label.set_label(f"{len(self.notes)} · {total}")
        if self.current_note is None:
            self.status.set_label(f"{total} notes · {self.vault.root} · Ctrl+N new")

    def _fill_trash_box(self):
        while (child := self.trash_box.get_first_child()) is not None:
            self.trash_box.remove(child)
        trashed = self.vault.trashed()
        if not trashed:
            self.trash_box.append(Gtk.Label(
                label="— trash empty", xalign=0,
                css_classes=["ryo-note-sub"]))
            return
        self.trash_box.append(Gtk.Label(
            label=f"— {len(trashed)} in trash · ↩ restores", xalign=0,
            css_classes=["ryo-note-sub"]))
        for path in trashed:
            import re as _re
            title = _re.sub(r"^\d+-", "", path.stem).replace("-", " ")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            label = Gtk.Label(label=f"— {title}", xalign=0, hexpand=True,
                              ellipsize=Pango.EllipsizeMode.END,
                              css_classes=["ryo-trash-name"])
            label.set_tooltip_text(path.name)
            row.append(label)
            restore = Gtk.Button(icon_name="edit-undo-symbolic",
                                 css_classes=["flat", "ryo-trash-btn"],
                                 tooltip_text=f"Restore {path.name}")
            restore.connect("clicked",
                            lambda _b, p=path: self._restore_trash(p))
            row.append(restore)
            self.trash_box.append(row)
        clear = Gtk.Button(label="✕ Clear trash",
                           css_classes=["ryo-link-btn", "ryo-trash-clear"],
                           halign=Gtk.Align.START,
                           tooltip_text="Permanently delete everything in trash")
        clear.connect("clicked", lambda *_: self._clear_trash_dialog())
        self.trash_box.append(clear)

    def _restore_trash(self, path):
        try:
            note = self.vault.restore_trash(path)
        except OSError as exc:
            self.status.set_label(f"restore failed: {exc}")
            return
        self._populate(select=note.path)
        self.open_note(note)
        self.status.set_label(f"restored {note.path.name} from trash")

    def _clear_trash_dialog(self):
        count = len(self.vault.trashed())
        if not count:
            return
        dlg = Adw.AlertDialog(
            heading="Clear trash?",
            body=f"Permanently delete {count} item(s) in trash? "
                 "This cannot be undone.")
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("clear", "Clear trash")
        dlg.set_response_appearance("clear", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_default_response("cancel")
        dlg.set_close_response("cancel")
        def on_response(_dlg, response):
            if response != "clear":
                return
            removed = self.vault.clear_trash()
            self._populate()
            self.status.set_label(f"trash cleared · {removed} item(s) deleted")
        dlg.connect("response", on_response)
        dlg.present(self)

    def _show_pane(self, which):
        if which == "editor" and self.current_note is None:
            which = "welcome"
        self._panes.set_visible(which == "editor")
        self.folder_scroll.set_visible(which == "folder")
        self.graph_area.set_visible(which == "graph")
        self.welcome_scroll.set_visible(which == "welcome")
        self.graph_kind_box.set_visible(
            which == "graph" and self.mode == "trilium")
        if which == "graph":
            self.current_title = "GRAPH"
            # Keep the settled layout between visits; _draw_graph
            # pre-settles before first paint so opening never jiggles.
            self._graph_zoom = 1.0
            self._graph_pan = [0.0, 0.0]
            self._graph_selected = None
            self._graph_cache = None
            self._graph_degrees = None
            self._graph_energy = 999
            self._graph_needs_settle = True
            if self._graph_timer is None:
                self._graph_timer = GLib.timeout_add(16, self._graph_tick)  # ~60fps
            self.graph_area.queue_draw()
        elif which == "editor" and self.current_note is not None:
            self.current_title = self.current_note.title.upper()
            self._update_status("opened")
        elif which == "welcome":
            self.current_title = "WELCOME"
            self._build_welcome()
            total = len([n for n in self.vault.notes()
                         if not str(n.rel).startswith("trilium/")])
            self.status.set_label(
                f"{total} notes · {self.vault.root} · Ctrl+N new")
        self._queue_redraw()

    def _build_welcome(self):
        while (c := self.welcome_box.get_first_child()) is not None:
            self.welcome_box.remove(c)
        box = self.welcome_box
        box.append(Gtk.Label(label="力", xalign=0,
                             css_classes=["ryo-welcome-mark"]))
        box.append(Gtk.Label(label="RYONOTES", xalign=0,
                             css_classes=["ryo-welcome-title"]))
        box.append(Gtk.Label(
            label="Notes native to Ryoku — lithic style, system palette,\n"
                  "plain markdown, yours forever.",
            xalign=0, wrap=True, css_classes=["ryo-welcome-sub"]))
        box.append(Gtk.Label(label=f"🗀  {self.vault.root}", xalign=0,
                             css_classes=["ryo-note-sub"]))
        actions = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,
                              max_children_per_line=4, min_children_per_line=1,
                              column_spacing=8, row_spacing=8,
                              halign=Gtk.Align.START)
        for label, fn in (("＋ New note", self.new_note),
                          ("▦ Today's daily", self.open_daily),
                          ("🗀 Open folder…", self._open_vault_dialog),
                          ("◎ Graph", self.toggle_graph)):
            btn = Gtk.Button(label=label, css_classes=["ryo-welcome-btn"])
            btn.set_size_request(190, -1)
            btn.connect("clicked", lambda *_a, f=fn: f())
            actions.append(btn)
        box.append(actions)
        recent = [n for n in self.vault.recent(12)
                  if not str(n.rel).startswith("trilium/")][:5]
        if recent:
            box.append(Gtk.Label(label="§ RECENT 近", xalign=0,
                                 css_classes=["ryo-welcome-section"]))
            for note in recent:
                btn = Gtk.Button(label=f"— {note.title}",
                                 css_classes=["ryo-link-btn", "ryo-folder-note"],
                                 halign=Gtk.Align.START)
                btn.connect("clicked", lambda *_a, n=note: self.open_note(n))
                box.append(btn)
        box.append(Gtk.Label(
            label="Ctrl+N new · Ctrl+D daily · Ctrl+G graph · Ctrl+W close tab\n"
                  "Ctrl+Tab switch tab · Super+Shift+N quick-capture",
            xalign=0, css_classes=["ryo-note-sub"]))
        box.append(Gtk.Label(label="力と美のために", xalign=0,
                             css_classes=["ryo-welcome-jp"]))

    def _fill_vault_box(self):
        if not hasattr(self, "vault_box"):
            return
        while (c := self.vault_box.get_first_child()) is not None:
            self.vault_box.remove(c)
        label = Gtk.Label(label=f"— {self.vault.root}", xalign=0,
                          ellipsize=Pango.EllipsizeMode.START,
                          css_classes=["ryo-note-sub"])
        label.set_tooltip_text(str(self.vault.root))
        self.vault_box.append(label)
        btn = Gtk.Button(label="🗀 Open folder…", css_classes=["ryo-link-btn"],
                         halign=Gtk.Align.START,
                         tooltip_text="Use a different folder as the vault")
        btn.connect("clicked", lambda *_: self._open_vault_dialog())
        self.vault_box.append(btn)
        for raw in self._ui_state.get("recent_vaults", []):
            path = Path(raw)
            if path == self.vault.root or not path.is_dir():
                continue
            btn = Gtk.Button(label=f"↩ {path.name}",
                             css_classes=["ryo-link-btn"],
                             halign=Gtk.Align.START, tooltip_text=str(path))
            btn.connect("clicked", lambda *_a, p=path: self.switch_vault(p))
            self.vault_box.append(btn)

    def _open_vault_dialog(self):
        dialog = Gtk.FileDialog(title="Open folder as vault", modal=True)
        dialog.set_initial_folder(Gio.File.new_for_path(str(self.vault.root)))
        def done(dlg, result):
            try:
                folder = dlg.select_folder_finish(result)
            except GLib.Error:
                return  # cancelled
            if folder is not None and folder.get_path():
                self.switch_vault(Path(folder.get_path()))
        dialog.select_folder(self, None, done)

    def switch_vault(self, path):
        path = Path(path).expanduser()
        if not path.is_dir() or path == self.vault.root:
            return
        self.flush_save()
        recents = [str(self.vault.root)] + [
            r for r in self._ui_state.get("recent_vaults", [])
            if r not in (str(self.vault.root), str(path))]
        self._ui_state["recent_vaults"] = recents[:5]
        self.vault = LocalVault(path)
        self._tabs = []
        self._active_tab = -1
        self.current_note = None
        self._disk_text = None
        if self._note_monitor is not None:
            self._note_monitor.cancel()
            self._note_monitor = None
        self._graph_pos = {}; self._graph_vel = {}
        self._graph_layout_key = None
        self._graph_cache = None
        self.search.set_text("")
        if self.mode != "local":
            self._set_mode("local")
        self.path_label.set_label(f"🗀  {self.vault.root}")
        self._populate()
        self._show_welcome()
        self.status.set_label(f"vault · {self.vault.root}")

    def open_folder_view(self, folder):
        self.flush_save()
        while (c := self.folder_box.get_first_child()) is not None:
            self.folder_box.remove(c)
        title = Gtk.Label(label=f"§ {folder}/", xalign=0,
                          css_classes=["ryo-folder-title"])
        self.folder_box.append(title)
        notes = [n for n in self.vault.notes()
                 if str(n.rel).startswith(folder + "/")
                 and not str(n.rel).startswith("trilium/")]
        subfolders = sorted({str(n.rel).split("/")[len(folder.split("/"))]
                             for n in notes
                             if len(str(n.rel).split("/")) > len(folder.split("/")) + 1})
        for sub in subfolders:
            btn = Gtk.Button(label=f"▸ {sub}/", css_classes=["ryo-link-btn"])
            btn.set_halign(Gtk.Align.START)
            btn.connect("clicked",
                        lambda *_a, f=f"{folder}/{sub}": self.open_folder_view(f))
            self.folder_box.append(btn)
        for note in sorted(notes, key=lambda n: n.title.lower()):
            if len(str(note.rel).split("/")) != len(folder.split("/")) + 1:
                continue
            btn = Gtk.Button(label=f"— {note.title}",
                             css_classes=["ryo-link-btn", "ryo-folder-note"])
            btn.set_halign(Gtk.Align.START)
            btn.connect("clicked", lambda *_a, n=note: self.open_note(n))
            self.folder_box.append(btn)
            preview = " ".join(note.read().split())[:120]
            self.folder_box.append(Gtk.Label(
                label=f"    {preview}", xalign=0, wrap=True,
                css_classes=["ryo-note-sub"]))
        self.current_title = folder.upper()
        self._show_pane("folder")
        self._queue_redraw()

    def toggle_graph(self):
        if self.graph_area.get_visible():
            self._show_pane("editor")
        else:
            self.flush_save()
            self._show_pane("graph")

    def _graph_data(self):
        if getattr(self, "_graph_cache", None) is not None:
            return self._graph_cache
        data = self._graph_data_fresh()
        self._graph_cache = data
        return data

    def _graph_data_fresh(self):
        import re as _re, math
        if self.mode == "trilium":
            if self._trilium_graph is None:
                self._start_trilium_graph_fetch()
                return [], []
            return self._trilium_graph
        else:
            notes = [n for n in self.vault.notes()
                     if not str(n.rel).startswith("trilium/")]
        titles = {n.title.lower(): n for n in notes}
        edges = []
        for n in notes:
            for target in _re.findall(r"\[\[([^\]|]+)", n.read()):
                t = titles.get(target.strip().lower())
                if t is not None and t.path != n.path:
                    edges.append((n.path, t.path))
        return notes, edges

    def _graph_drag_end(self, *_a):
        self._graph_drag = None
        self._graph_panning = None

    def _set_graph_kind(self, kind):
        self._graph_kind = kind
        self._trilium_graph = None
        self._graph_cache = None
        self._graph_pos = {}; self._graph_vel = {}
        self._graph_needs_settle = True
        self._graph_zoom = 1.0; self._graph_pan = [0.0, 0.0]
        self.status.set_label(f"graph · trilium {kind} map")
        self.graph_area.queue_draw()

    def _start_trilium_graph_fetch(self):
        if getattr(self, "_graph_fetching", False):
            return
        self._graph_fetching = True
        self.status.set_label("graph · pulling all Trilium notes…")
        import threading
        def work():
            data = self._fetch_trilium_graph()
            def done():
                self._trilium_graph = data
                self._graph_cache = None
                self._graph_fetching = False
                self._graph_pos = {}; self._graph_vel = {}
                self._graph_needs_settle = True
                self.status.set_label(
                    f"graph · {len(data[0])} notes · {len(data[1])} links")
                self.graph_area.queue_draw()
                return False
            GLib.idle_add(done)
        threading.Thread(target=work, daemon=True).start()

    def _fetch_trilium_graph(self):
        client = self._trilium_client()
        if client is None:
            return [], []
        import re as _re
        from collections import deque
        class GNode:
            pass
        nodes, tree_edges, link_edges = {}, [], []
        queue = deque(["root"])
        seen = set()
        while queue:
            nid = queue.popleft()
            if nid in seen:
                continue
            seen.add(nid)
            try:
                meta = client.note(nid)
            except Exception:  # noqa: BLE001
                continue
            if nid.startswith("_") or meta.get("isDeleted"):
                continue  # hidden/system notes, like Trilium's map
            if nid != "root":
                node = GNode()
                node.path = nid
                node.title = meta.get("title", nid)
                node.meta = meta
                nodes[nid] = node
            for cid in meta.get("childNoteIds", []):
                if nid != "root":
                    tree_edges.append((nid, cid))
                queue.append(cid)
        if self._graph_kind == "link":
            for nid, node in nodes.items():
                try:
                    html = client.content(nid)
                except Exception:  # noqa: BLE001
                    continue
                for target in _re.findall(r"#root/([A-Za-z0-9_]+)", html):
                    if target in nodes and target != nid:
                        link_edges.append((nid, target))
            return list(nodes.values()), link_edges
        return list(nodes.values()), [(a, b) for a, b in tree_edges
                                      if a in nodes and b in nodes]

    def _graph_to_screen(self, x, y):
        w = max(self.graph_area.get_width(), 400)
        h = max(self.graph_area.get_height(), 300)
        return (w / 2 + (x - w / 2) * self._graph_zoom + self._graph_pan[0],
                h / 2 + (y - h / 2) * self._graph_zoom + self._graph_pan[1])

    def _graph_to_world(self, x, y):
        w = max(self.graph_area.get_width(), 400)
        h = max(self.graph_area.get_height(), 300)
        return (w / 2 + (x - w / 2 - self._graph_pan[0]) / self._graph_zoom,
                h / 2 + (y - h / 2 - self._graph_pan[1]) / self._graph_zoom)

    def _graph_scroll(self, _c, _dx, dy):
        factor = 0.9 if dy > 0 else 1.1
        self._graph_zoom = max(0.25, min(4.0, self._graph_zoom * factor))
        self.graph_area.queue_draw()
        return True

    def _graph_tick(self):
        if not self.graph_area.get_visible():
            self._graph_timer = None
            return False
        if getattr(self, "_graph_alpha", 1) > 0.01 or self._graph_drag:
            self._graph_step()
            self.graph_area.queue_draw()
        return True

    def _graph_step(self, width=None, height=None):
        # d3-style alpha cooling: forces fade, layout freezes solid.
        key = (self.mode, self._graph_kind if self.mode == "trilium" else "")
        if getattr(self, "_graph_layout_key", None) != key:
            self._graph_layout_key = key
            self._graph_pos = {}
            self._graph_vel = {}
            self._graph_alpha = 1.0
        self._graph_alpha = getattr(self, "_graph_alpha", 1.0) * 0.90
        if self._graph_drag:
            self._graph_alpha = max(self._graph_alpha, 0.08)
        alpha = self._graph_alpha
        import math
        notes, edges = self._graph_data()
        w = max(width or self.graph_area.get_width(), 400)
        h = max(height or self.graph_area.get_height(), 300)
        cx, cy = w / 2, h / 2
        live = {n.path for n in notes}
        for stale in [k for k in self._graph_pos if k not in live]:
            del self._graph_pos[stale]
            self._graph_vel.pop(stale, None)
        for i, n in enumerate(notes):
            if n.path not in self._graph_pos:
                a = 2 * math.pi * i / max(len(notes), 1)
                r = min(w, h) / 3 if len(notes) < 40 else min(w, h) / 2.4
                self._graph_pos[n.path] = [cx + r * math.cos(a),
                                           cy + r * math.sin(a)]
                self._graph_vel[n.path] = [0.0, 0.0]
        pos, vel = self._graph_pos, self._graph_vel
        cell = 90
        grid = {}
        for n in notes:
            key = (int(pos[n.path][0] // cell), int(pos[n.path][1] // cell))
            grid.setdefault(key, []).append(n)
        energy = 0.0
        for n in notes:
            if self._graph_drag == n.path:
                continue
            fx = (cx - pos[n.path][0]) * 0.006 * alpha
            fy = (cy - pos[n.path][1]) * 0.006 * alpha
            gx, gy = int(pos[n.path][0] // cell), int(pos[n.path][1] // cell)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for m in grid.get((gx + dx, gy + dy), []):
                        if m.path == n.path:
                            continue
                        ddx = pos[n.path][0] - pos[m.path][0]
                        ddy = pos[n.path][1] - pos[m.path][1]
                        d2 = ddx * ddx + ddy * ddy + 40
                        f = min(2600, 90000 / max(len(notes), 1)) / d2 * alpha
                        fx += ddx * f; fy += ddy * f
            vel[n.path][0] = (vel[n.path][0] + fx) * 0.55
            vel[n.path][1] = (vel[n.path][1] + fy) * 0.55
            energy += abs(vel[n.path][0]) + abs(vel[n.path][1])
        self._graph_energy = energy
        for a, b in edges:
            if a not in pos or b not in pos:
                continue
            dx = pos[b][0] - pos[a][0]; dy = pos[b][1] - pos[a][1]
            d = max((dx * dx + dy * dy) ** 0.5, 1)
            f = (d - 130) * 0.004 * alpha
            if self._graph_drag != a:
                vel[a][0] += dx / d * f * d * 0.05
                vel[a][1] += dy / d * f * d * 0.05
            if self._graph_drag != b:
                vel[b][0] -= dx / d * f * d * 0.05
                vel[b][1] -= dy / d * f * d * 0.05
        for n in notes:
            if self._graph_drag == n.path:
                continue
            if abs(vel[n.path][0]) < 0.08:
                vel[n.path][0] = 0
            if abs(vel[n.path][1]) < 0.08:
                vel[n.path][1] = 0
            vel[n.path][0] = max(-3, min(3, vel[n.path][0]))
            vel[n.path][1] = max(-3, min(3, vel[n.path][1]))
            pos[n.path][0] = max(30, min(w - 30, pos[n.path][0] + vel[n.path][0]))
            pos[n.path][1] = max(30, min(h - 30, pos[n.path][1] + vel[n.path][1]))

    def _graph_drag_begin(self, _g, x, y):
        for note, nx, ny in self._graph_nodes:
            if (x - nx) ** 2 + (y - ny) ** 2 < 22 ** 2:
                self._graph_drag = note.path
                self._graph_alpha = max(getattr(self, "_graph_alpha", 0), 0.08)
                wx, wy = self._graph_pos[note.path]
                self._graph_drag_start = (wx, wy)
                return
        self._graph_panning = list(self._graph_pan)

    def _graph_drag_update(self, _g, dx, dy):
        if self._graph_drag is not None:
            wx, wy = self._graph_drag_start
            self._graph_pos[self._graph_drag] = [
                wx + dx / self._graph_zoom, wy + dy / self._graph_zoom]
            self._graph_vel[self._graph_drag] = [0.0, 0.0]
        elif self._graph_panning is not None:
            self._graph_pan = [self._graph_panning[0] + dx,
                               self._graph_panning[1] + dy]
            self.graph_area.queue_draw()

    def _draw_graph(self, _area, cr, width, height):
        notes, edges = self._graph_data()
        if not notes:
            p = self.theme.palette
            c = hex_rgba(p["onSurfaceVariant"], 0.9)
            cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
            cr.select_font_face("monospace"); cr.set_font_size(13)
            msg = "pulling all Trilium notes…" if self.mode == "trilium" else "no notes"
            ext = cr.text_extents(msg)
            cr.move_to(width / 2 - ext.width / 2, height / 2)
            cr.show_text(msg)
            return
        # Keep the layout centered when the pane resizes (e.g. maximize):
        # shift every node by half the size delta.
        prev = getattr(self, "_graph_alloc", None)
        if prev and prev != (width, height) and self._graph_pos:
            dx, dy = (width - prev[0]) / 2, (height - prev[1]) / 2
            for k, (x, y) in self._graph_pos.items():
                self._graph_pos[k] = (x + dx, y + dy)
        self._graph_alloc = (width, height)
        if getattr(self, "_graph_needs_settle", False):
            # Run the simulation to rest before painting a single frame:
            # the graph opens already settled instead of jiggling.
            if self._graph_pos and all(n.path in self._graph_pos for n in notes):
                # Reopening the same graph: keep the exact settled layout.
                self._graph_alpha = 0.0
                self._graph_needs_settle = False
            else:
                self._graph_alpha = 1.0 if not self._graph_pos else max(
                    getattr(self, "_graph_alpha", 0), 0.35)
                for _ in range(140):
                    self._graph_step(width, height)
                    if self._graph_alpha <= 0.012:
                        break
                for v in self._graph_vel.values():
                    v[0] = v[1] = 0.0
                self._graph_alpha = 0.0
                self._graph_needs_settle = False
        return self._paint_graph(cr, width, height, notes, edges)

    def _paint_graph(self, cr, width, height, notes, edges):
        import math
        p = self.theme.palette
        pos = {k: self._graph_to_screen(v[0], v[1])
               for k, v in self._graph_pos.items()}
        self._graph_nodes = [(n, pos[n.path][0], pos[n.path][1])
                             for n in notes if n.path in pos]
        c = hex_rgba(p["outline"], 0.7)
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        cr.set_line_width(1)
        for a, b in edges:
            if a in pos and b in pos:
                cr.move_to(*pos[a]); cr.line_to(*pos[b]); cr.stroke()
        if getattr(self, "_graph_degrees", None) is None:
            deg_map = {}
            for a, b in edges:
                deg_map[a] = deg_map.get(a, 0) + 1
                deg_map[b] = deg_map.get(b, 0) + 1
            self._graph_degrees = deg_map
        for n, x, y in self._graph_nodes:
            deg = self._graph_degrees.get(n.path, 0)
            r = (4 + min(deg, 40) ** 0.5 * 2.2) * self._graph_zoom
            if self._graph_selected == n.path:
                c = hex_rgba(p["primary"], 0.35)
                cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
                cr.arc(x, y, r + 7, 0, 2 * math.pi); cr.fill()
            c = hex_rgba(p["primary"], 1)
            cr.set_source_rgba(c.red, c.green, c.blue, 1)
            cr.arc(x, y, r, 0, 2 * math.pi); cr.fill()
            c = hex_rgba(p["onSurface"], 0.9)
            cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
            cr.select_font_face("monospace"); cr.set_font_size(10)
            if len(notes) > 80 and deg < 8 and self._graph_zoom < 1.6 \
                    and self._graph_selected != n.path:
                continue
            ext = cr.text_extents(n.title[:28])
            cr.move_to(x - ext.width / 2, y + r + 14)
            cr.show_text(n.title[:28])

    def _graph_clicked(self, _g, n_press, x, y):
        for note, nx, ny in self._graph_nodes:
            if (x - nx) ** 2 + (y - ny) ** 2 < 20 ** 2:
                if n_press >= 2:
                    if self.mode == "trilium":
                        self._trilium_select_pull(
                            getattr(note, "meta", {"noteId": note.path,
                                                   "title": note.title}))
                    else:
                        self.open_note(note)
                else:
                    self._graph_selected = note.path
                    self.status.set_label(f"graph · {note.title} · double-click to open")
                    self.graph_area.queue_draw()
                return
        self._graph_selected = None
        self.graph_area.queue_draw()

    def _toggle_folder(self, folder):
        if folder in self._collapsed_folders:
            self._collapsed_folders.discard(folder)
        else:
            self._collapsed_folders.add(folder)
        self._save_ui_state()
        select = self.current_note.path if self.current_note else None
        self._populate(select=select)

    def _on_row(self, _box, row):
        if self._populating or row is None or not hasattr(row, "note"):
            return
        if self.current_note is not None and row.note.path == self.current_note.path:
            return
        self.open_note(row.note)

    def _render_tabs(self):
        if not hasattr(self, "tab_box"):
            return
        while (child := self.tab_box.get_first_child()) is not None:
            self.tab_box.remove(child)
        self.tab_scroll.set_visible(bool(self._tabs))
        for i, tab in enumerate(self._tabs):
            note = Note(tab["path"], self.vault.root)
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2,
                          css_classes=["ryo-tab"] +
                          (["ryo-tab-active"] if i == self._active_tab else []))
            label = Gtk.Label(label=note.title, ellipsize=Pango.EllipsizeMode.END)
            label.set_max_width_chars(22)
            btn = Gtk.Button(css_classes=["flat", "ryo-tab-btn"],
                             tooltip_text=str(note.rel))
            btn.set_child(label)
            btn.connect("clicked", lambda _b, idx=i: self._switch_tab(idx))
            box.append(btn)
            close = Gtk.Button(label="×", css_classes=["flat", "ryo-tab-close"],
                               tooltip_text="Close tab (Ctrl+W)")
            close.connect("clicked", lambda _b, idx=i: self.close_tab(idx))
            box.append(close)
            self.tab_box.append(box)

    def _capture_tab_state(self):
        if not (0 <= self._active_tab < len(self._tabs)):
            return
        if not hasattr(self, "editor"):
            return
        buf = self.editor.get_buffer()
        self._tabs[self._active_tab]["cursor"] = buf.get_property("cursor-position")
        self._tabs[self._active_tab]["scroll"] = \
            self.edit_scroll.get_vadjustment().get_value()

    def _load_tab(self, index):
        tab = self._tabs[index]
        note = Note(tab["path"], self.vault.root)
        self._active_tab = index
        if hasattr(self, "_panes"):
            self._show_pane("editor")
        self.current_note = note
        self.current_title = note.title.upper()
        self.loading = True
        self._disk_text = note.read()
        buf = self.editor.get_buffer()
        buf.set_text(self._disk_text)
        cursor = min(tab.get("cursor", 0), len(self._disk_text))
        buf.place_cursor(buf.get_iter_at_offset(cursor))
        self.loading = False
        self._watch_note(note)
        self.path_label.set_label(f"🗀  {note.path}")
        self._update_status("opened")
        self._populate(select=note.path)
        self.refresh_preview()
        self._render_tabs()
        self._save_ui_state()
        self._queue_redraw()
        scroll = tab.get("scroll", 0.0)
        GLib.idle_add(lambda: self.edit_scroll.get_vadjustment().set_value(scroll))

    def _switch_tab(self, index):
        if index == self._active_tab or not (0 <= index < len(self._tabs)):
            if hasattr(self, "_panes"):
                self._show_pane("editor")
            return
        self._capture_tab_state()
        self.flush_save()
        self._load_tab(index)

    def close_tab(self, index=None):
        if not self._tabs:
            return
        if index is None:
            index = self._active_tab
        if not (0 <= index < len(self._tabs)):
            return
        if index != self._active_tab:
            del self._tabs[index]
            if index < self._active_tab:
                self._active_tab -= 1
            self._render_tabs()
            self._save_ui_state()
            return
        self.flush_save()
        del self._tabs[index]
        self.current_note = None
        if self._tabs:
            self._load_tab(min(index, len(self._tabs) - 1))
        else:
            self._active_tab = -1
            self._show_welcome()

    def cycle_tab(self, step=1):
        if len(self._tabs) < 2:
            return
        self._switch_tab((self._active_tab + step) % len(self._tabs))

    def _show_welcome(self):
        self.current_note = None
        self.current_title = "WELCOME"
        self._disk_text = None
        if self._note_monitor is not None:
            self._note_monitor.cancel()
            self._note_monitor = None
        self.loading = True
        self.editor.get_buffer().set_text("")
        self.loading = False
        self.path_label.set_label(f"🗀  {self.vault.root}")
        self._populate()
        self._render_tabs()
        if hasattr(self, "_panes"):
            self._show_pane("welcome")
        self._save_ui_state()
        self._queue_redraw()

    def _retarget_tab(self, old_path, new_path):
        for tab in self._tabs:
            if tab["path"] == old_path:
                tab["path"] = new_path
        self._render_tabs()
        self._save_ui_state()

    def open_note(self, note):
        if hasattr(self, "_panes"):
            self._show_pane("editor")
        if self.current_note is not None and note.path == self.current_note.path:
            return
        self._capture_tab_state()
        self.flush_save()
        for i, tab in enumerate(self._tabs):
            if tab["path"] == note.path:
                self._load_tab(i)
                return
        self._tabs.append({"path": note.path, "cursor": 0, "scroll": 0.0})
        self._load_tab(len(self._tabs) - 1)

    def _watch_note(self, note):
        if self._note_monitor is not None:
            self._note_monitor.cancel()
        f = Gio.File.new_for_path(str(note.path.parent))
        self._note_monitor = f.monitor_directory(Gio.FileMonitorFlags.NONE, None)
        self._note_monitor.connect("changed", self._on_note_changed)

    def _on_note_changed(self, _mon, file, _other, _event):
        if self.current_note is None:
            return
        if file is not None and file.get_basename() != self.current_note.path.name:
            return
        try:
            disk = self.current_note.read()
        except OSError:
            return
        self._log(f"monitor disk={len(disk)} base={len(self._disk_text or '')}")
        if disk == self._disk_text:
            return
        buf = self.editor.get_buffer()
        current = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        if current == self._disk_text:
            # No unsaved edits: reload so captures appear live.
            self.loading = True
            buf.set_text(disk)
            self.loading = False
            self._disk_text = disk
            self._update_status("updated externally")
            self.refresh_preview()
            self._populate(select=self.current_note.path)
        # else: merge happens in flush_save

    def _on_edit(self, _buf):
        if self.loading:
            return
        self.refresh_preview()
        if self.current_note is None:
            return
        self._update_status("editing…")
        if self.save_timer:
            GLib.source_remove(self.save_timer)
        self.save_timer = GLib.timeout_add(700, self._autosave)

    def _autosave(self):
        self.save_timer = None
        self.flush_save()
        return False

    def _log(self, msg):
        try:
            with open(Path.home() / ".cache" / "ryonotes-main.log", "a") as fh:
                fh.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
        except OSError:
            pass

    def flush_save(self):
        if self.current_note is None:
            return
        buf = self.editor.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        disk = self.current_note.read()
        self._log(f"flush {self.current_note.rel} buf={len(text)} disk={len(disk)} base={len(self._disk_text or '')} buf==base={text == self._disk_text} disk==base={disk == self._disk_text}")
        self._log(f"flush note={self.current_note.rel} buf={len(text)} disk={len(disk)} base={len(self._disk_text or '')} buf==base={text == self._disk_text} disk==base={disk == self._disk_text}")
        if self._disk_text is None and disk != text:
            # Unknown base: disk wins, stash buffer, never clobber.
            stash = Path.home() / ".cache" / f"ryonotes-conflict-{int(time.time())}.md"
            stash.write_text(text, encoding="utf-8")
            self._log(f"guard: unknown base, stashed buffer to {stash}")
            self.loading = True
            buf.set_text(disk)
            self.loading = False
            self._disk_text = disk
            return
        if self._disk_text is not None and text == self._disk_text and disk != text:
            self.loading = True
            buf.set_text(disk)
            self.loading = False
            self._disk_text = disk
            return
        if self._disk_text and disk != self._disk_text and text != disk \
                and text != self._disk_text:
            # Both sides changed (e.g. sync pulled a web edit while this
            # buffer was dirty): disk wins, buffer stashed, never override.
            import difflib as _dl
            base_lines = self._disk_text.splitlines()
            disk_lines = disk.splitlines()
            inserts = []
            for tag, _i1, _i2, j1, j2 in _dl.SequenceMatcher(
                    None, base_lines, disk_lines).get_opcodes():
                if tag == "insert":
                    inserts.extend(disk_lines[j1:j2])
            capture_only = inserts and all(
                ln.strip().startswith("- ") and len(ln) > 8
                and ln[2:4].isdigit() and ln[4] == ":"
                for ln in inserts if ln.strip())
            if not capture_only:
                stash = Path.home() / ".cache" / f"ryonotes-conflict-{int(time.time())}.md"
                stash.write_text(text, encoding="utf-8")
                self._log(f"conflict: disk wins, stashed buffer to {stash}")
                self.loading = True
                buf.set_text(disk)
                self.loading = False
                self._disk_text = disk
                self._update_status("conflict: pulled version kept")
                return
        if self._disk_text and disk != self._disk_text and text != disk:
            # External change (e.g. quick capture) while editing: keep both.
            import difflib
            base_lines = (self._disk_text or "").splitlines()
            disk_lines = disk.splitlines()
            extra = []
            for tag, _i1, _i2, j1, j2 in difflib.SequenceMatcher(
                    None, base_lines, disk_lines).get_opcodes():
                if tag == "insert":  # only pure additions merge in; an edited line is a replace, buffer wins
                    extra.extend(disk_lines[j1:j2])
            extra = [ln for ln in extra if ln.strip() and ln not in text]
            if extra:
                text = text.rstrip() + "\n" + "\n".join(extra) + "\n"
                self.loading = True
                buf.set_text(text)
                self.loading = False
        if text != disk:
            self.current_note.write(text)
            self._maybe_auto_rename(text)
            self._update_status("saved " + time.strftime("%H:%M:%S"))
            if "trilium_id:" in text:
                self._schedule_sync()
        self._disk_text = text

    def _maybe_auto_rename(self, text):
        # H1 is the title: editing it renames the file to match.
        import re as _re
        note = self.current_note
        if note is None or str(note.rel).startswith(("trilium/", "daily/")):
            return
        m = _re.search(r"^# (.+)$", text, _re.M)
        if not m:
            return
        title = m.group(1).strip()
        slug = _re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        if not slug or slug == note.path.stem:
            return
        new_path = note.path.with_name(f"{slug}.md")
        i = 2
        while new_path.exists():
            new_path = note.path.with_name(f"{slug}-{i}.md"); i += 1
        old_title = note.title
        note.path.rename(new_path)
        for other in self.vault.notes():
            if other.path == new_path:
                continue
            t = other.read()
            t2 = _re.sub(r"\[\[" + _re.escape(old_title) + r"(\||\]\])",
                         f"[[{title}" + r"\1", t, flags=_re.I)
            if t2 != t:
                other.write(t2)
        self._retarget_tab(note.path, new_path)
        self.current_note = Note(new_path, self.vault.root)
        self.current_title = title.upper()
        self._disk_text = text
        self._populate(select=new_path)
        self._update_status(f"renamed → {new_path.name}")
        self._log(f"auto-rename {note.rel} -> {new_path.name}")

    def _update_status(self, state):
        buf = self.editor.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        words = len(text.split())
        name = self.current_note.rel if self.current_note else "welcome"
        self.status.set_label(f"{name} · {words} words · {state}")

    # -- vim keys -------------------------------------------------------
    def toggle_vim(self):
        self.vim_enabled = not self.vim_enabled
        self.vim_mode = "insert"
        self._vim_reset_pending()
        self._vim_update_label()
        self._save_ui_state()
        self._update_status("vim on" if self.vim_enabled else "vim off")

    def _vim_reset_pending(self):
        self._vim_count = ""
        self._vim_operator = None
        self._vim_pending_g = False
        self._vim_command = None

    def _vim_update_label(self):
        if not hasattr(self, "vim_label"):
            return
        if not self.vim_enabled:
            text = "VIM OFF"
        elif self._vim_command is not None:
            text = ":" + self._vim_command
        else:
            text = {"insert": "-- INSERT --", "normal": "-- NORMAL --",
                    "visual": "-- VISUAL --",
                    "visual-line": "-- V-LINE --"}[self.vim_mode]
            pending = self._vim_count + (self._vim_operator or "")
            if pending:
                text += f"  {pending}"
        self.vim_label.set_label(text)
        if hasattr(self, "editor"):
            self.editor.set_overwrite(
                self.vim_enabled and self.vim_mode == "normal")

    def _vim_text(self):
        buf = self.editor.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)

    def _vim_cursor(self):
        buf = self.editor.get_buffer()
        return buf.get_iter_at_mark(buf.get_insert()).get_offset()

    def _vim_set_cursor(self, offset, select_from=None):
        buf = self.editor.get_buffer()
        text_len = buf.get_char_count()
        offset = max(0, min(offset, text_len))
        it = buf.get_iter_at_offset(offset)
        if select_from is None:
            buf.place_cursor(it)
        else:
            buf.select_range(it, buf.get_iter_at_offset(
                max(0, min(select_from, text_len))))
        self.editor.scroll_to_mark(buf.get_insert(), 0.1, False, 0, 0)

    def _vim_motion(self, text, pos, key, count):
        import re as _re
        lines = text.split("\n")
        starts, acc = [], 0
        for line in lines:
            starts.append(acc)
            acc += len(line) + 1
        line_no = text[:pos].count("\n")
        col = pos - starts[line_no]
        if key == "h":
            return max(starts[line_no], pos - count)
        if key == "l":
            return min(starts[line_no] + len(lines[line_no]), pos + count)
        if key in ("j", "k"):
            target = max(0, min(len(lines) - 1,
                                line_no + count if key == "j"
                                else line_no - count))
            return starts[target] + min(col, len(lines[target]))
        if key == "0":
            return starts[line_no]
        if key == "^":
            stripped = lines[line_no].lstrip()
            return starts[line_no] + (len(lines[line_no]) - len(stripped))
        if key == "$":
            return starts[line_no] + len(lines[line_no])
        if key == "G":
            target = len(lines) - 1 if count == 1 else min(count - 1, len(lines) - 1)
            return starts[target]
        if key == "gg":
            return starts[min(count - 1, len(lines) - 1)] if count > 1 else 0
        words = [(m.start(), m.end())
                 for m in _re.finditer(r"\w+|[^\w\s]", text)]
        if key == "w":
            nxt = [a for a, _b in words if a > pos]
            return nxt[min(count - 1, len(nxt) - 1)] if nxt else len(text)
        if key == "b":
            prv = [a for a, _b in words if a < pos]
            return prv[max(0, len(prv) - count)] if prv else 0
        if key == "e":
            nxt = [b - 1 for _a, b in words if b - 1 > pos]
            return nxt[min(count - 1, len(nxt) - 1)] if nxt else len(text)
        return pos

    def _vim_apply_operator(self, op, start, end, linewise=False):
        text = self._vim_text()
        if linewise:
            ls = text.rfind("\n", 0, start) + 1
            le = text.find("\n", end)
            le = len(text) if le == -1 else le + 1
            start, end = ls, le
        start, end = min(start, end), max(start, end)
        chunk = text[start:end]
        if op in ("y", "d", "c"):
            self._vim_register = (chunk, linewise)
            clipboard = Gdk.Display.get_default().get_clipboard()
            clipboard.set(chunk)
        if op in ("d", "c"):
            buf = self.editor.get_buffer()
            buf.delete(buf.get_iter_at_offset(start),
                       buf.get_iter_at_offset(end))
            self._vim_set_cursor(start)
            if op == "c":
                self.vim_mode = "insert"
        elif op == "y":
            self._vim_set_cursor(start)
        self._vim_reset_pending()
        self._vim_update_label()

    def _vim_handle(self, key):
        buf = self.editor.get_buffer()
        text = self._vim_text()
        pos = self._vim_cursor()
        if self._vim_command is not None:
            if key == "Escape":
                self._vim_command = None
            elif key == "Return":
                cmd = self._vim_command.strip()
                self._vim_command = None
                if cmd in ("w", "write"):
                    self.flush_save()
                    self._update_status("written")
                elif cmd in ("q", "quit"):
                    self.close_tab()
                elif cmd in ("wq", "x"):
                    self.flush_save()
                    self.close_tab()
            elif key == "BackSpace":
                self._vim_command = self._vim_command[:-1]
            elif len(key) == 1:
                self._vim_command += key
            self._vim_update_label()
            return True
        if key == "Escape":
            if self.vim_mode == "insert":
                self.vim_mode = "normal"
                if pos > 0 and (pos >= len(text) or text[pos - 1] != "\n"):
                    self._vim_set_cursor(pos - 1)
            else:
                self.vim_mode = "normal"
                self._vim_set_cursor(pos)
            self._vim_reset_pending()
            self._vim_update_label()
            return True
        if self.vim_mode == "insert":
            return False
        if key == "ctrl-r":
            if buf.get_can_redo():
                buf.redo()
            return True
        if key.isdigit() and not (key == "0" and not self._vim_count):
            self._vim_count += key
            self._vim_update_label()
            return True
        count = int(self._vim_count) if self._vim_count else 1
        visual = self.vim_mode in ("visual", "visual-line")
        sel = buf.get_selection_bounds()
        anchor = getattr(self, "_vim_anchor", pos)
        # pending g (gg)
        if self._vim_pending_g:
            self._vim_pending_g = False
            if key == "g":
                target = self._vim_motion(text, pos, "gg", count)
                if self._vim_operator:
                    self._vim_apply_operator(self._vim_operator, pos, target,
                                             linewise=True)
                elif visual:
                    self._vim_set_cursor(target, select_from=anchor)
                    self._vim_reset_pending()
                else:
                    self._vim_set_cursor(target)
                    self._vim_reset_pending()
                self._vim_update_label()
                return True
            self._vim_reset_pending()
            self._vim_update_label()
            return True
        if key == "g":
            self._vim_pending_g = True
            self._vim_update_label()
            return True
        if key == ":" and not visual:
            self._vim_command = ""
            self._vim_update_label()
            return True
        # operators
        if key in ("d", "y", "c"):
            if visual:
                start, end = (sel[0].get_offset(), sel[1].get_offset()) if sel else (pos, pos + 1)
                linewise = self.vim_mode == "visual-line"
                self.vim_mode = "normal"
                self._vim_apply_operator(key, start, end, linewise=linewise)
                return True
            if self._vim_operator == key:  # dd / yy / cc
                self._vim_apply_operator(key, pos, pos, linewise=True)
                return True
            self._vim_operator = key
            self._vim_update_label()
            return True
        # motions
        if key in ("h", "j", "k", "l", "w", "b", "e", "0", "^", "$", "G"):
            target = self._vim_motion(text, pos, key, count)
            if self._vim_operator:
                end = target + (1 if key in ("e", "$") and target < len(text) else 0)
                self._vim_apply_operator(self._vim_operator, pos, end,
                                         linewise=key in ("j", "k", "G"))
            elif visual:
                self._vim_set_cursor(target, select_from=anchor)
                self._vim_reset_pending()
                self._vim_update_label()
            else:
                self._vim_set_cursor(target)
                self._vim_reset_pending()
                self._vim_update_label()
            return True
        # single-key actions
        self._vim_reset_pending()
        if key == "i":
            self.vim_mode = "insert"
        elif key == "a":
            self.vim_mode = "insert"
            self._vim_set_cursor(pos + 1)
        elif key == "A":
            self.vim_mode = "insert"
            self._vim_set_cursor(self._vim_motion(text, pos, "$", 1))
        elif key == "I":
            self.vim_mode = "insert"
            self._vim_set_cursor(self._vim_motion(text, pos, "^", 1))
        elif key in ("o", "O"):
            line_end = self._vim_motion(text, pos, "$", 1)
            line_start = self._vim_motion(text, pos, "0", 1)
            if key == "o":
                buf.insert(buf.get_iter_at_offset(line_end), "\n")
                self._vim_set_cursor(line_end + 1)
            else:
                buf.insert(buf.get_iter_at_offset(line_start), "\n")
                self._vim_set_cursor(line_start)
            self.vim_mode = "insert"
        elif key == "v":
            self.vim_mode = "normal" if self.vim_mode == "visual" else "visual"
            if self.vim_mode == "visual":
                self._vim_anchor = pos
                self._vim_set_cursor(pos + 1, select_from=pos)
        elif key == "V":
            self.vim_mode = ("normal" if self.vim_mode == "visual-line"
                             else "visual-line")
            if self.vim_mode == "visual-line":
                ls = self._vim_motion(text, pos, "0", 1)
                le = self._vim_motion(text, pos, "$", 1)
                self._vim_anchor = ls
                self._vim_set_cursor(le, select_from=ls)
        elif key == "x":
            if visual and sel:
                self.vim_mode = "normal"
                self._vim_apply_operator("d", sel[0].get_offset(),
                                         sel[1].get_offset())
                return True
            self._vim_apply_operator("d", pos, min(len(text), pos + count))
            return True
        elif key == "D":
            self._vim_apply_operator("d", pos,
                                     self._vim_motion(text, pos, "$", 1))
            return True
        elif key == "C":
            self._vim_apply_operator("c", pos,
                                     self._vim_motion(text, pos, "$", 1))
            return True
        elif key == "Y":
            self._vim_apply_operator("y", pos, pos, linewise=True)
            return True
        elif key in ("p", "P"):
            chunk, linewise = self._vim_register
            if chunk:
                if linewise:
                    at = (self._vim_motion(text, pos, "$", 1) + 1
                          if key == "p" else self._vim_motion(text, pos, "0", 1))
                    if key == "p" and at > len(text):
                        buf.insert(buf.get_end_iter(), "\n" + chunk.rstrip("\n"))
                    else:
                        buf.insert(buf.get_iter_at_offset(min(at, len(text))), chunk)
                    self._vim_set_cursor(min(at, len(text)))
                else:
                    at = pos + 1 if key == "p" else pos
                    for _ in range(count):
                        buf.insert(buf.get_iter_at_offset(at), chunk)
                    self._vim_set_cursor(at + len(chunk) * count - 1)
        elif key == "u":
            if buf.get_can_undo():
                buf.undo()
        elif key == "/":
            self.search.grab_focus()
        elif key == "Return":
            self._vim_set_cursor(self._vim_motion(text, pos, "j", count))
        self._vim_update_label()
        return True

    def _editor_key(self, _ctrl, keyval, _code, state):
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(state & Gdk.ModifierType.ALT_MASK)
        if ctrl and alt and keyval in (Gdk.KEY_v, Gdk.KEY_V):
            self.toggle_vim()
            return True
        if self.vim_enabled and self.current_note is not None:
            name = Gdk.keyval_name(keyval) or ""
            if name == "Escape":
                return self._vim_handle("Escape")
            if self.vim_mode != "insert":
                if ctrl and name.lower() == "r":
                    return self._vim_handle("ctrl-r")
                if ctrl or alt:
                    return False  # app shortcuts still work
                if len(name) == 1 or name in ("Return", "BackSpace", "Tab",
                                              "space", "dollar", "asciicircum"):
                    ch = {"space": " ", "dollar": "$",
                          "asciicircum": "^"}.get(name, name)
                    return self._vim_handle(ch)
                return False
        # Ctrl+V with an image on the clipboard saves it into assets/;
        # text paste falls through to the editor untouched.
        if (keyval in (Gdk.KEY_v, Gdk.KEY_V)
                and state & Gdk.ModifierType.CONTROL_MASK
                and self.current_note is not None):
            clipboard = Gdk.Display.get_default().get_clipboard()
            formats = clipboard.get_formats()
            if (formats.contain_mime_type("image/png")
                    or formats.contain_gtype(Gdk.Texture)):
                clipboard.read_texture_async(None, self._paste_texture_done)
                return True
        return False

    def _paste_texture_done(self, clipboard, result):
        try:
            texture = clipboard.read_texture_finish(result)
        except GLib.Error:
            texture = None
        if texture is not None:
            self._insert_image_bytes(texture.save_to_png_bytes().get_data(),
                                     ".png")

    def _editor_drop(self, _target, value, _x, _y):
        if self.current_note is None:
            return False
        done = False
        for gfile in value.get_files():
            path = Path(gfile.get_path() or "")
            if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif",
                                       ".webp", ".bmp") and path.is_file():
                self._insert_image_bytes(path.read_bytes(),
                                         path.suffix.lower())
                done = True
        return done

    def _insert_image_bytes(self, data, suffix):
        import os as _os
        assets = self.vault.root / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = assets / f"img-{stamp}{suffix}"
        n = 2
        while path.exists():
            path = assets / f"img-{stamp}-{n}{suffix}"
            n += 1
        path.write_bytes(data)
        rel = _os.path.relpath(path, self.current_note.path.parent)
        buf = self.editor.get_buffer()
        buf.insert_at_cursor(f"![image]({rel})\n")
        self._update_status(f"image → assets/{path.name}")
        self._log(f"image saved {path}")

    def refresh_preview(self):
        if self.view_mode == "edit":
            return
        buf = self.editor.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        render_preview(self.preview.get_buffer(), text, self.theme.palette,
                       base_dir=self.current_note.path.parent
                       if self.current_note else self.vault.root)

    def cycle_view(self):
        self.view_mode = {"edit": "split", "split": "preview",
                          "preview": "edit"}[self.view_mode]
        self.edit_scroll.set_visible(self.view_mode != "preview")
        self.preview_scroll.set_visible(self.view_mode != "edit")
        self.refresh_preview()
        self._update_status(f"view: {self.view_mode}")

    def _fill_link_box(self, box, items, empty_label):
        while (child := box.get_first_child()) is not None:
            box.remove(child)
        if not items:
            box.append(Gtk.Label(label=empty_label, xalign=0,
                                 css_classes=["ryo-note-sub"]))
            return
        for label, fn in items:
            btn = Gtk.Button(label=label, css_classes=["flat", "ryo-recent"],
                             halign=Gtk.Align.START)
            btn.connect("clicked", lambda _b, f=fn: f())
            box.append(btn)

    def _filter_tag(self, tag):
        self.search.set_text(f"#{tag}")

    def open_daily(self):
        self.flush_save()
        note = self.vault.daily()
        self._populate(select=note.path)
        self.open_note(note)
        self.editor.grab_focus()

    def follow_link(self, name):
        self.flush_save()
        note = self.vault.open_or_create(name)
        self._populate(select=note.path)
        self.open_note(note)

    def _preview_clicked(self, gesture, _n, x, y):
        bx, by = self.preview.window_to_buffer_coords(
            Gtk.TextWindowType.WIDGET, int(x), int(y))
        ok, it = self.preview.get_iter_at_location(bx, by)
        if not ok:
            return
        names = [t.get_property("name") or "" for t in it.get_tags()]
        ext = next((n[len("extlink:"):] for n in names
                    if n.startswith("extlink:")), None)
        if ext:
            Gtk.UriLauncher.new(ext).launch(self, None, None)
            return
        if "link" in names:
            start = it.copy()
            while not start.starts_line() and any(
                    t.get_property("name") == "link" for t in start.get_tags()):
                start.backward_char()
            if not any(t.get_property("name") == "link" for t in start.get_tags()):
                start.forward_char()
            end = it.copy()
            while not end.ends_line() and any(
                    t.get_property("name") == "link" for t in end.get_tags()):
                end.forward_char()
            name = self.preview.get_buffer().get_text(start, end, False).strip()
            if name:
                self.follow_link(name)

    # ---- Trilium (phase 3) ----
    def _trilium_client(self):
        url = trilium_mod.load_url()
        token = trilium_mod.load_token(url)
        if not token:
            return None
        return trilium_mod.TriliumClient(url, token)

    def _trilium_refresh(self):
        client = self._trilium_client()
        if client is None:
            self.trilium_status.set_label("— not connected")
            return
        self.trilium_status.set_label("— connecting…")
        import threading
        def work():
            try:
                info = client.app_info()
                kids = client.children("root")
                GLib.idle_add(self._trilium_show, info, kids, None)
            except Exception as e:  # noqa: BLE001
                GLib.idle_add(self._trilium_show, None, None, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _trilium_show(self, info, kids, error):
        while (child := self.trilium_box.get_first_child()) is not None:
            self.trilium_box.remove(child)
        if error:
            self.trilium_status.set_label(f"— {error[:40]}")
            return False
        self.trilium_status.set_label(
            f"— connected · v{info.get('appVersion', '?')}")
        for kid in kids:
            self._trilium_row(self.trilium_box, kid, depth=0)
        return False

    def _trilium_row(self, parent_box, meta, depth):
        if meta.get("type") not in ("text", "code", "book"):
            return
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        row.set_margin_start(depth * 14)
        head = Gtk.Box(spacing=2)
        has_kids = bool(meta.get("childNoteIds"))
        toggle = Gtk.Button(label="▸" if has_kids else "·",
                            css_classes=["ryo-tree-toggle"])
        title = Gtk.Button(label=f"— {meta.get('title', 'untitled')}",
                           css_classes=["ryo-link-btn"])
        title.set_halign(Gtk.Align.START)
        title.connect("clicked", lambda *_a, k=meta: self._trilium_select_pull(k))
        head.append(toggle)
        head.append(title)
        row.append(head)
        kids_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        kids_box.set_visible(False)
        row.append(kids_box)
        state = {"loaded": False}
        def on_toggle(*_a):
            if not has_kids:
                return
            if kids_box.get_visible():
                kids_box.set_visible(False)
                toggle.set_label("▸")
                self._trilium_expanded.discard(meta["noteId"])
                self._save_ui_state()
                return
            kids_box.set_visible(True)
            toggle.set_label("▾")
            self._trilium_expanded.add(meta["noteId"])
            self._save_ui_state()
            if state["loaded"]:
                return
            state["loaded"] = True
            client = self._trilium_client()
            if client is None:
                return
            import threading
            def work():
                try:
                    kids = client.children(meta["noteId"])
                    GLib.idle_add(show_kids, kids)
                except Exception:  # noqa: BLE001
                    state["loaded"] = False
            def show_kids(kids):
                for kid in kids:
                    self._trilium_row(kids_box, kid, depth + 1)
                return False
            threading.Thread(target=work, daemon=True).start()
        toggle.connect("clicked", on_toggle)
        parent_box.append(row)
        if has_kids and meta["noteId"] in self._trilium_expanded:
            on_toggle()  # restore traversal from last session

    def _trilium_select_pull(self, meta):
        self._trilium_selected = (meta["noteId"], meta.get("title", ""))
        self.trilium_status.set_label(
            f"— selected: {meta.get('title', '')}")
        self._trilium_pull(meta)

    def _new_note_dispatch(self):
        if self.mode == "trilium":
            self._trilium_new_note()
        else:
            self.new_note()

    def _new_folder_dispatch(self):
        if self.mode == "trilium":
            # In Trilium a note IS a folder: same create, it can hold children.
            self._trilium_new_note()
        else:
            self.new_folder()

    def _trilium_new_note(self):
        client = self._trilium_client()
        if client is None:
            self.trilium_status.set_label("— not connected")
            return
        parent_id, parent_title = self._trilium_selected or ("root", "root")
        dialog = Adw.Dialog(title="New Trilium note", content_width=380)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16); box.set_margin_bottom(16)
        box.set_margin_start(16); box.set_margin_end(16)
        box.append(Gtk.Label(
            label=f"Created inside: {parent_title} "
                  "(it can hold child notes too)", xalign=0, wrap=True))
        entry = Gtk.Entry(placeholder_text="Note title")
        create = Gtk.Button(label="Create in Trilium",
                            css_classes=["suggested-action"])
        box.append(entry); box.append(create)
        dialog.set_child(box)
        def on_create(*_a):
            title = entry.get_text().strip() or "New note"
            dialog.close()
            import threading
            def work():
                try:
                    created = client.create_note(parent_id, title, "<p></p>")
                    meta = created["note"]
                    GLib.idle_add(self._trilium_created, meta)
                except Exception as e:  # noqa: BLE001
                    GLib.idle_add(lambda: self.trilium_status.set_label(
                        f"— create failed: {str(e)[:40]}"))
            threading.Thread(target=work, daemon=True).start()
        create.connect("clicked", on_create)
        entry.connect("activate", on_create)
        dialog.present(self)
        entry.grab_focus()

    def _trilium_created(self, meta):
        self._trilium_refresh()
        self._trilium_select_pull(meta)
        return False

    def _trilium_pull(self, meta):
        client = self._trilium_client()
        if client is None:
            return
        import threading, re as _re
        def work():
            try:
                html = client.content(meta["noteId"])
                md = trilium_mod.html_to_md(html)
                slug = _re.sub(r"[^a-z0-9]+", "-",
                               meta.get("title", "trilium-note").lower()).strip("-")
                folder = self.vault.root / "trilium"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{slug or 'trilium-note'}.md"
                if path.exists() and f"trilium_id: {meta['noteId']}" in path.read_text(encoding="utf-8", errors="ignore"):
                    # Already pulled: clicking opens the local copy, never
                    # re-downloads over local edits. Sync handles updates.
                    GLib.idle_add(self._trilium_pulled, path)
                    return
                path.write_text(
                    f"---\ntrilium_id: {meta['noteId']}\n---\n\n"
                    f"# {meta.get('title', '')}\n\n{md}", encoding="utf-8")
                GLib.idle_add(self._trilium_pulled, path)
            except Exception as e:  # noqa: BLE001
                GLib.idle_add(
                    lambda: self.trilium_status.set_label(f"— {str(e)[:40]}"))
        threading.Thread(target=work, daemon=True).start()

    def _trilium_pulled(self, path):
        self._populate()
        for note in self.vault.notes():
            if note.path == path:
                self.open_note(note)
                break
        return False

    def _reload_current(self):
        if self.current_note is None:
            return
        disk = self.current_note.read()
        buf = self.editor.get_buffer()
        cur = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        if disk != cur and cur == self._disk_text:
            self.loading = True
            buf.set_text(disk)
            self.loading = False
            self._disk_text = disk
            self.refresh_preview()

    def _trilium_push(self):
        client = self._trilium_client()
        if client is None or self.current_note is None:
            self.trilium_status.set_label("— connect + open a note first")
            return
        self.flush_save()
        note = self.current_note
        text = note.read()
        import threading
        def work():
            try:
                meta, body = trilium_mod.strip_frontmatter(text)
                html = trilium_mod.md_to_html(body)
                tid = meta.get("trilium_id")
                if tid:
                    client.put_content(tid, html)
                    msg = "— pushed ✓"
                else:
                    created = client.create_note(
                        "root", note.title, html)
                    tid = created["note"]["noteId"]
                    note.write(f"---\ntrilium_id: {tid}\n---\n\n" + body)
                    msg = "— created in Trilium ✓"
                GLib.idle_add(self._trilium_after_push, msg, note)
            except Exception as e:  # noqa: BLE001
                GLib.idle_add(lambda: self.trilium_status.set_label(
                    f"— push failed: {str(e)[:40]}"))
        threading.Thread(target=work, daemon=True).start()

    def _trilium_after_push(self, msg, note):
        self.trilium_status.set_label(msg)
        if self.current_note is not None and self.current_note.path == note.path:
            self.open_note(note)
        self._trilium_refresh()
        return False

    def _auto_sync_tick(self):
        # Like the real Trilium client: poll, newest change wins via
        # baseline hashes (local edit pushes, web/client edit pulls).
        self._log(f"auto-sync tick running={self._sync_running}")
        if self._trilium_client() is not None:
            self._trilium_sync(quiet=True)
        return True  # keep polling

    def _schedule_sync(self):
        if self._sync_timer is not None:
            GLib.source_remove(self._sync_timer)
        self._sync_timer = GLib.timeout_add_seconds(
            3, lambda: (self._trilium_sync(quiet=True), False)[1])

    def _trilium_sync(self, quiet=False):
        if self._sync_running:
            return
        client = self._trilium_client()
        if client is None:
            if not quiet:
                self.trilium_status.set_label("— not connected")
            return
        self._sync_running = True
        if not quiet:
            self.trilium_status.set_label("— syncing…")
        import threading, hashlib, json as _json, time as _time
        state_path = Path.home() / ".cache" / "ryonotes-sync.json"
        def work():
            try:
                state = {}
                if state_path.exists():
                    state = _json.loads(state_path.read_text())
                pulled = pushed = conflicts = 0
                folder = self.vault.root / "trilium"
                paths = [q for q in sorted(folder.glob("*.md"))
                         if ".conflict-" not in q.name] if folder.exists() else []
                for path in paths:
                    text = path.read_text(encoding="utf-8")
                    meta, body = trilium_mod.strip_frontmatter(text)
                    tid = meta.get("trilium_id")
                    if not tid:
                        continue
                    local_hash = hashlib.sha256(body.encode()).hexdigest()
                    remote_html = client.content(tid)
                    remote_md = trilium_mod.html_to_md(remote_html)
                    remote_hash = hashlib.sha256(remote_md.encode()).hexdigest()
                    prev = dict(state.get(tid, {}))
                    import re as _re2
                    if _re2.search(r"<li[^>]*>\s*-\s", remote_html):
                        # Bullet text carries a literal dash on the web;
                        # force a cleaned push so it shows as a real bullet.
                        prev["local"] = "dirty-dash"
                    local_changed = prev.get("local") not in (None, local_hash)
                    remote_changed = prev.get("remote") not in (None, remote_hash)
                    self._log(f"sync {path.name} local_changed={local_changed} "
                              f"remote_changed={remote_changed}")
                    if local_changed and remote_changed:
                        stamp = _time.strftime("%Y%m%d-%H%M%S")
                        conflict = path.with_name(
                            f"{path.stem}.conflict-{stamp}.md")
                        conflict.write_text(text, encoding="utf-8")
                        path.write_text(
                            f"---\ntrilium_id: {tid}\n---\n\n{remote_md}",
                            encoding="utf-8")
                        conflicts += 1
                    elif remote_changed:
                        path.write_text(
                            f"---\ntrilium_id: {tid}\n---\n\n{remote_md}",
                            encoding="utf-8")
                        pulled += 1
                    elif local_changed:
                        client.put_content(tid, trilium_mod.md_to_html(body))
                        pushed += 1
                    # refresh hashes after any transfer
                    body_now = trilium_mod.strip_frontmatter(
                        path.read_text(encoding="utf-8"))[1]
                    state[tid] = {
                        "local": hashlib.sha256(body_now.encode()).hexdigest(),
                        "remote": hashlib.sha256(
                            trilium_mod.html_to_md(
                                client.content(tid)).encode()).hexdigest(),
                    }
                state_path.parent.mkdir(parents=True, exist_ok=True)
                state_path.write_text(_json.dumps(state, indent=2))
                msg = (f"— sync ✓ ↓{pulled} ↑{pushed}"
                       + (f" ⚠{conflicts} conflict" if conflicts else ""))
                GLib.idle_add(self._trilium_after_sync, msg, quiet, pulled, pushed, conflicts)
            except Exception as e:  # noqa: BLE001
                self._log(f"sync failed: {e!r}")
                def failed():
                    self._sync_running = False
                    if not quiet:
                        self.trilium_status.set_label(
                            f"— sync failed: {str(e)[:40]}")
                    return False
                GLib.idle_add(failed)
        threading.Thread(target=work, daemon=True).start()

    def _trilium_after_sync(self, msg, quiet=False, pulled=0, pushed=0,
                            conflicts=0):
        self._sync_running = False
        if not quiet or pulled or pushed or conflicts:
            self.trilium_status.set_label(msg)
        if conflicts:
            dlg = Adw.AlertDialog(
                heading="Sync conflict",
                body="Both sides changed. The Trilium (web) version was "
                     "kept; your local version was saved as a "
                     ".conflict-… copy next to the note.")
            dlg.add_response("ok", "OK")
            dlg.present(self)
        if pulled or conflicts:
            self._populate()
            self._reload_current()
        return False

    def _trilium_connect_dialog(self):
        dialog = Adw.Dialog(title="Connect Trilium", content_width=420)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16); box.set_margin_bottom(16)
        box.set_margin_start(16); box.set_margin_end(16)
        box.append(Gtk.Label(
            label="Server URL and ETAPI token (Trilium → Options → ETAPI). "
                  "Token is stored in your keyring.", wrap=True, xalign=0))
        url_entry = Gtk.Entry(text=trilium_mod.load_url())
        token_entry = Gtk.PasswordEntry(placeholder_text="ETAPI token",
                                        show_peek_icon=True)
        status = Gtk.Label(label="", xalign=0, wrap=True)
        save = Gtk.Button(label="Test and save", css_classes=["suggested-action"])
        box.append(url_entry); box.append(token_entry)
        box.append(status); box.append(save)
        dialog.set_child(box)
        def on_save(*_a):
            url = url_entry.get_text().strip().rstrip("/")
            token = token_entry.get_text().strip()
            if not url or not token:
                status.set_label("Both fields needed.")
                return
            status.set_label("Testing…")
            import threading
            def work():
                try:
                    info = trilium_mod.TriliumClient(url, token).app_info()
                    trilium_mod.save_url(url)
                    ok = trilium_mod.store_token(url, token)
                    GLib.idle_add(done, info, ok, None)
                except Exception as e:  # noqa: BLE001
                    GLib.idle_add(done, None, False, str(e))
            def done(info, ok, error):
                if error:
                    status.set_label(f"Failed: {error[:120]}")
                else:
                    status.set_label(
                        f"Connected to Trilium v{info.get('appVersion', '?')}"
                        + ("" if ok else " (keyring store failed)"))
                    self._trilium_refresh()
                    GLib.timeout_add(900, dialog.close)
                return False
            threading.Thread(target=work, daemon=True).start()
        save.connect("clicked", on_save)
        dialog.present(self)

    def _current_folder(self):
        if self.current_note is None:
            return None
        parent = self.current_note.path.parent
        rel = parent.relative_to(self.vault.root)
        return None if str(rel) == "." else rel

    def new_note(self):
        self.flush_save()
        note = self.vault.create("Untitled", folder=self._current_folder())
        self._populate(select=note.path)
        self.open_note(note)
        self.editor.grab_focus()

    def new_folder(self):
        dialog = Adw.Dialog(title="New folder", content_width=360)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16); box.set_margin_bottom(16)
        box.set_margin_start(16); box.set_margin_end(16)
        where = self._current_folder()
        box.append(Gtk.Label(
            label=f"Created inside: {where or 'vault root'}", xalign=0))
        entry = Gtk.Entry(placeholder_text="Folder name")
        create = Gtk.Button(label="Create folder + note",
                            css_classes=["suggested-action"])
        box.append(entry); box.append(create)
        dialog.set_child(box)
        def on_create(*_a):
            import re as _re
            name = _re.sub(r"[^a-z0-9]+", "-",
                           entry.get_text().strip().lower()).strip("-")
            if not name:
                return
            folder = (where / name) if where else Path(name)
            self.flush_save()
            note = self.vault.create("Untitled", folder=folder)
            self._collapsed_folders.discard(str(folder))
            dialog.close()
            self._populate(select=note.path)
            self.open_note(note)
            self.editor.grab_focus()
        create.connect("clicked", on_create)
        entry.connect("activate", on_create)
        dialog.present(self)
        entry.grab_focus()

    def rename_note(self):
        if self.current_note is None:
            return
        old = self.current_note
        dialog = Adw.Dialog(title="Rename note", content_width=380)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(16); box.set_margin_bottom(16)
        box.set_margin_start(16); box.set_margin_end(16)
        entry = Gtk.Entry(text=old.title)
        btn = Gtk.Button(label="Rename", css_classes=["suggested-action"])
        box.append(entry); box.append(btn)
        dialog.set_child(box)
        def on_rename(*_a):
            import re as _re
            title = entry.get_text().strip()
            if not title or title == old.title:
                dialog.close(); return
            self.flush_save()
            slug = _re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "untitled"
            new_path = old.path.with_name(f"{slug}.md")
            i = 2
            while new_path.exists() and new_path != old.path:
                new_path = old.path.with_name(f"{slug}-{i}.md"); i += 1
            text = old.read()
            text = _re.sub(r"^# .*$", f"# {title}", text, count=1,
                           flags=_re.M) if _re.search(r"^# ", text, _re.M) \
                else f"# {title}\n\n{text}"
            old.path.rename(new_path)
            new_path.write_text(text, encoding="utf-8")
            # Rewrite [[wikilinks]] pointing at the old title everywhere.
            for note in self.vault.notes():
                if note.path == new_path:
                    continue
                t = note.read()
                t2 = _re.sub(r"\[\[" + _re.escape(old.title) + r"(\||\]\])",
                             f"[[{title}" + r"\1", t, flags=_re.I)
                if t2 != t:
                    note.write(t2)
            dialog.close()
            self._retarget_tab(old.path, new_path)
            note = Note(new_path, self.vault.root)
            self.current_note = None
            self._populate(select=new_path)
            self.open_note(note)
        btn.connect("clicked", on_rename)
        entry.connect("activate", on_rename)
        dialog.present(self)
        entry.grab_focus()
        entry.select_region(0, -1)

    def delete_note(self):
        if self.current_note is None:
            return
        self.flush_save()
        if self.current_note is None:
            return
        path = self.current_note.path
        self.vault.trash(self.current_note)
        index = next((i for i, t in enumerate(self._tabs)
                      if t["path"] == path), self._active_tab)
        if 0 <= index < len(self._tabs):
            del self._tabs[index]
        self.current_note = None
        if self._tabs:
            self._load_tab(min(max(index, 0), len(self._tabs) - 1))
        else:
            self._active_tab = -1
            self._show_welcome()
        self._populate()

class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        win = self.props.active_window or Window(self)
        win.present()
        for accel, fn in (("<Control>n", win._new_note_dispatch),
                          ("<Control><Shift>n", win._new_folder_dispatch),
                          ("<Control>e", win.cycle_view),
                          ("<Control>Delete", win.delete_note),
                          ("<Control>s", win.flush_save),
                          ("<Control>d", win.open_daily),
                          ("<Control>backslash", win.toggle_sidebar),
                          ("<Control>r", win.rename_note),
                          ("F2", win.rename_note),
                          ("<Control>g", win.toggle_graph),
                          ("<Control>w", win.close_tab),
                          ("<Control>Tab", lambda: win.cycle_tab(1)),
                          ("<Control><Shift>Tab", lambda: win.cycle_tab(-1)),
                          ("<Control>Page_Down", lambda: win.cycle_tab(1)),
                          ("<Control>Page_Up", lambda: win.cycle_tab(-1))):
            action = Gio.SimpleAction.new(accel, None)
            action.connect("activate", lambda *_a, f=fn: f())
            self.add_action(action)
            self.set_accels_for_action(f"app.{accel}", [accel])


def main():
    return App().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
