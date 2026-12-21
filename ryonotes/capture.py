"""Quick capture: tiny lithic window, Enter appends a timestamped line to
today's daily note and closes. Bound to Mod+Shift+N in Umbriel user.toml."""
import sys
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, Gio, Gtk

from .theme import ThemeWatcher
from .vault import LocalVault

def _vault() -> Path:
    # Follow the vault chosen in the main window (ui-state), else ~/Notes.
    import json
    try:
        state = json.loads((Path.home() / ".config" / "ryonotes"
                            / "ui-state.json").read_text())
        path = Path(state.get("vault", "")).expanduser()
        if path.is_dir():
            return path
    except Exception:  # noqa: BLE001
        pass
    return Path.home() / "Notes"


class CaptureWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Ryonotes Capture",
                         default_width=560, default_height=120,
                         resizable=False)
        self.add_css_class("ryo-window")
        self.theme = ThemeWatcher()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(14); box.set_margin_bottom(14)
        box.set_margin_start(16); box.set_margin_end(16)
        head = Gtk.Box(spacing=8)
        head.append(Gtk.Label(label="力", css_classes=["ryo-logo-mark"]))
        head.append(Gtk.Label(label="CAPTURE  捕", css_classes=["ryo-logo"]))
        head.append(Gtk.Box(hexpand=True))
        head.append(Gtk.Label(label="→ daily note", css_classes=["ryo-note-sub"]))
        box.append(head)
        self.entry = Gtk.Entry(placeholder_text="Capture a thought…  (Enter saves, Esc cancels)",
                               css_classes=["ryo-search"])
        self.entry.connect("activate", self._save)
        box.append(self.entry)
        self.set_content(box)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._keys)
        self.add_controller(keys)
        self.connect("map", lambda *_: self.entry.grab_focus())

    def _keys(self, _c, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            self.get_application().quit()
            return True
        return False

    def _save(self, *_args):
        text = self.entry.get_text().strip()
        if text:
            vault = LocalVault(_vault())
            note = vault.daily()
            stamp = time.strftime("%H:%M")
            # Append-only: never clobber edits the main window may be making.
            with note.path.open("a", encoding="utf-8") as fh:
                fh.write(f"- {stamp} {text}\n")
            log = Path.home() / ".cache" / "ryonotes-capture.log"
            with log.open("a", encoding="utf-8") as fh:
                fh.write(f"{stamp} saved to {note.path}: {text}\n")
        self.get_application().quit()


class CaptureApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="dev.ryoku.ryonotes.capture",
                         flags=Gio.ApplicationFlags.NON_UNIQUE)

    def do_activate(self):
        CaptureWindow(self).present()


def main():
    return CaptureApp().run(sys.argv[:1])


if __name__ == "__main__":
    raise SystemExit(main())
