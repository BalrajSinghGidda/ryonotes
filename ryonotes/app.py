"""Ryonotes phase 0: lithic window wearing the Ryoku palette, live recolor,
sidebar from a local markdown vault, plain editor. See PLAN.md."""
import sys
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk

from .theme import ThemeWatcher
from .vault import LocalVault

APP_ID = "dev.ryoku.ryonotes"
DEFAULT_VAULT = Path.home() / "Notes"
SAMPLE = """# Welcome to Ryonotes

Phase 0 proof of concept: this window is wearing your desktop's palette
and will recolor itself when your wallpaper scheme changes.

- Sidebar lists markdown notes from ~/Notes
- Editor is plain for now; preview, search and autosave are phase 1
- Trilium sync is phase 3

Drop some .md files in ~/Notes and restart to see them here.
"""


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Ryonotes",
                         default_width=1040, default_height=680)
        self.theme = ThemeWatcher()
        self.vault = LocalVault(DEFAULT_VAULT)

        split = Adw.NavigationSplitView()
        split.set_sidebar(self._sidebar())
        split.set_content(self._content())
        self.set_content(split)
        self._populate()

    def _sidebar(self):
        page = Adw.NavigationPage(title="Notes")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.add_css_class("ryonotes-sidebar")
        header = Adw.HeaderBar()
        header.set_title_widget(Gtk.Label(label="Ryonotes",
                                          css_classes=["ryonotes-title"]))
        new_btn = Gtk.Button(icon_name="list-add-symbolic",
                             tooltip_text="New note (phase 1)")
        header.pack_end(new_btn)
        box.append(header)
        self.search = Gtk.SearchEntry(placeholder_text="Search notes…")
        self.search.set_margin_start(10); self.search.set_margin_end(10)
        self.search.set_margin_top(8); self.search.set_margin_bottom(8)
        box.append(self.search)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class("navigation-sidebar")
        self.listbox.connect("row-selected", self._on_row)
        scroller = Gtk.ScrolledWindow(vexpand=True, child=self.listbox)
        box.append(scroller)
        page.set_child(box)
        return page

    def _content(self):
        page = Adw.NavigationPage(title="Editor")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        header = Adw.HeaderBar()
        self.title_label = Gtk.Label(label="Welcome", css_classes=["ryonotes-title"])
        header.set_title_widget(self.title_label)
        box.append(header)
        self.editor = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                   left_margin=28, right_margin=28,
                                   top_margin=22, bottom_margin=22)
        self.editor.add_css_class("ryonotes-editor")
        self.editor.get_buffer().set_text(SAMPLE)
        box.append(Gtk.ScrolledWindow(vexpand=True, child=self.editor))
        self.status = Gtk.Label(label=f"Vault: {DEFAULT_VAULT} · phase 0",
                                xalign=0, css_classes=["ryonotes-statusbar"])
        box.append(self.status)
        page.set_child(box)
        return page

    def _populate(self):
        self.notes = self.vault.notes()
        if not self.notes:
            row = Gtk.ListBoxRow(css_classes=["ryonotes-note-row"])
            lbl = Gtk.Label(label="No notes yet — add .md files to ~/Notes",
                            xalign=0, wrap=True)
            row.set_child(lbl)
            self.listbox.append(row)
            return
        for note in self.notes:
            row = Gtk.ListBoxRow(css_classes=["ryonotes-note-row"])
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            inner.append(Gtk.Label(label=note.title, xalign=0,
                                   css_classes=["ryonotes-title"]))
            inner.append(Gtk.Label(label=str(note.rel), xalign=0,
                                   css_classes=["ryonotes-subtitle"]))
            row.set_child(inner)
            row.note = note
            self.listbox.append(row)

    def _on_row(self, _box, row):
        if row is None or not hasattr(row, "note"):
            return
        note = row.note
        self.title_label.set_label(note.title)
        self.editor.get_buffer().set_text(note.read())
        self.status.set_label(f"{note.path} · phase 0 (read-only preview)")


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        win = self.props.active_window or Window(self)
        win.present()


def main():
    return App().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
