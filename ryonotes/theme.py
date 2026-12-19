"""Live palette from Ryoku's shell colors.json (~/.cache/ryoku/colors.json).

The GTK4/libadwaita theme already follows matugen; this watcher covers the
app's own lithic surfaces so they recolor with the wallpaper scheme too.
"""
import json
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk

COLORS_JSON = Path.home() / ".cache" / "ryoku" / "colors.json"

FALLBACK = {
    "background": "#0b0b07", "surface": "#0b0b07", "onSurface": "#e4e2d5",
    "onSurfaceVariant": "#c7c5b4", "primary": "#c5c976", "onPrimary": "#262800",
    "primaryContainer": "#3d4000", "surfaceContainer": "#181812",
    "surfaceContainerLow": "#14140e", "surfaceContainerHigh": "#23231c",
    "outlineVariant": "#414136", "outline": "#8e8d7e",
}


def load_palette() -> dict:
    try:
        data = json.loads(COLORS_JSON.read_text())
        return {**FALLBACK, **{k: v for k, v in data.items() if isinstance(v, str)}}
    except Exception:
        return dict(FALLBACK)


def css_for(p: dict) -> bytes:
    return f"""
    .ryonotes-sidebar {{ background: {p['surfaceContainerLow']}; }}
    .ryonotes-editor {{ background: {p['background']}; color: {p['onSurface']};
        font-family: monospace; font-size: 12pt; }}
    .ryonotes-editor text {{ background: {p['background']}; }}
    .ryonotes-note-row {{ border-radius: 10px; margin: 2px 8px; padding: 8px 10px; }}
    .ryonotes-note-row:selected {{ background: {p['primaryContainer']};
        color: {p['onSurface']}; }}
    .ryonotes-title {{ font-weight: 700; }}
    .ryonotes-subtitle {{ color: {p['onSurfaceVariant']}; font-size: 9pt; }}
    .ryonotes-accent {{ color: {p['primary']}; }}
    .ryonotes-statusbar {{ background: {p['surfaceContainer']};
        color: {p['onSurfaceVariant']}; padding: 4px 12px; font-size: 9pt;
        border-top: 1px solid {p['outlineVariant']}; }}
    """.encode()


class ThemeWatcher:
    """Reloads app CSS whenever colors.json changes (wallpaper scheme)."""

    def __init__(self):
        self.provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            __import__("gi.repository.Gdk", fromlist=["Gdk"]).Display.get_default(),
            self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.reload()
        self._monitor = None
        if COLORS_JSON.parent.exists():
            f = Gio.File.new_for_path(str(COLORS_JSON))
            self._monitor = f.monitor_file(Gio.FileMonitorFlags.NONE, None)
            self._monitor.connect("changed", self._on_changed)

    def reload(self):
        self.palette = load_palette()
        self.provider.load_from_data(css_for(self.palette))

    def _on_changed(self, *_args):
        # matugen writes atomically-ish; small delay avoids partial reads.
        GLib.timeout_add(150, lambda: (self.reload(), False)[1])
