"""Live palette from Ryoku's shell colors.json (~/.cache/ryoku/colors.json),
rendered in the Ryofiles/lithic shape language: numbered sections, ruler
ticks, plus-grid, chamfered plates, barcode footer."""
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
    "surfaceContainerHighest": "#2e2e26",
    "outlineVariant": "#414136", "outline": "#8e8d7e",
    "error": "#ffb4ab",
}


def load_palette() -> dict:
    try:
        data = json.loads(COLORS_JSON.read_text())
        return {**FALLBACK, **{k: v for k, v in data.items() if isinstance(v, str)}}
    except Exception:
        return dict(FALLBACK)


def css_for(p: dict) -> bytes:
    return f"""
    .ryo-window {{ background: {p['background']}; color: {p['onSurface']}; }}
    .ryo-topbar {{ background: {p['background']}; padding: 10px 14px;
        border-bottom: 1px solid {p['outlineVariant']}; }}
    .ryo-topbar-sep {{ background: {p['outlineVariant']}; min-width: 1px;
        margin-top: 6px; margin-bottom: 6px; }}
    .ryo-logo {{ font-family: monospace; font-weight: 700; letter-spacing: 3px; }}
    .ryo-logo-mark {{ color: {p['primary']}; font-weight: 700; }}
    .ryo-path {{ background: {p['surfaceContainer']}; color: {p['onSurfaceVariant']};
        border: 1px solid {p['outlineVariant']}; border-radius: 6px;
        padding: 6px 14px; font-family: monospace; font-size: 10pt; }}
    .ryo-tabbar {{ padding: 4px 10px 0 10px; }}
    .ryo-tab {{ background: {p['surfaceContainerLow']};
        border: 1px solid {p['outlineVariant']}; border-bottom: none;
        border-radius: 6px 6px 0 0; padding: 2px 4px 2px 10px; }}
    .ryo-tab-active {{ background: {p['surfaceContainer']};
        border-color: {p['primary']}; color: {p['onSurface']}; }}
    .ryo-tab-btn {{ background: transparent; border: none; box-shadow: none;
        padding: 2px; min-height: 0; min-width: 0; font-size: 10pt;
        color: {p['onSurfaceVariant']}; }}
    .ryo-tab-active .ryo-tab-btn {{ color: {p['onSurface']}; }}
    .ryo-tab-close {{ background: transparent; border: none; box-shadow: none;
        padding: 2px 5px; min-height: 0; min-width: 0;
        color: {p['outline']}; }}
    .ryo-tab-close:hover {{ color: {p['error']}; }}
    .ryo-sidebar {{ background: {p['background']};
        border-right: 1px solid {p['outlineVariant']}; padding: 12px 10px; }}
    .ryo-search {{ background: {p['surfaceContainerLow']};
        border: 1px solid {p['outlineVariant']}; border-radius: 6px;
        color: {p['onSurface']}; font-family: monospace; }}
    .ryo-section {{ font-family: monospace; font-size: 9pt; letter-spacing: 2px;
        color: {p['onSurface']}; margin-top: 18px; }}
    .ryo-section-num {{ color: {p['onSurfaceVariant']}; font-size: 8pt; }}
    .ryo-section-kanji {{ color: {p['onSurfaceVariant']}; }}
    .ryo-rule {{ background: {p['outlineVariant']}; min-height: 1px; }}
    .ryo-note-row {{ border-radius: 4px; margin: 1px 0; padding: 6px 10px;
        color: {p['onSurfaceVariant']}; }}
    .ryo-note-row:hover {{ background: {p['surfaceContainerLow']}; }}
    .ryo-note-row:selected {{ background: {p['surfaceContainerHighest']};
        color: {p['onSurface']}; }}
    .ryo-note-title {{ font-size: 10.5pt; }}
    .ryo-note-sub {{ font-family: monospace; font-size: 8pt;
        color: {p['outline']}; }}
    .ryo-frame {{ border: 1px solid {p['outlineVariant']}; border-radius: 8px;
        margin: 10px; background: {p['background']}; }}
    .ryo-editor {{ background: transparent; color: {p['onSurface']};
        font-family: monospace; font-size: 11.5pt; }}
    .ryo-editor text {{ background: transparent; }}
    .ryo-footer {{ border-top: 1px solid {p['outlineVariant']};
        padding: 6px 14px; font-family: monospace; font-size: 8.5pt;
        color: {p['onSurfaceVariant']}; }}
    .ryo-vim-label {{ background: transparent; border: none; box-shadow: none;
        padding: 0; min-height: 0; font-family: monospace; font-size: 9pt;
        letter-spacing: 1px; color: {p['primary']}; }}
    .ryo-vim-label:hover {{ color: {p['onSurface']}; }}
    .ryo-footer-jp {{ letter-spacing: 2px; }}
    .ryo-recent {{ font-weight: 400; font-size: 10pt; padding: 2px 10px;
        color: {p['onSurfaceVariant']}; }}
    .ryo-accent {{ color: {p['primary']}; }}
    .ryo-link-btn {{ background: transparent; border: none; box-shadow: none;
        padding: 2px 6px; margin: 0; min-height: 0; min-width: 0;
        font-size: 10pt; font-weight: 400; color: {p['onSurfaceVariant']}; }}
    .ryo-link-btn:hover {{ background: {p['surfaceContainerLow']};
        color: {p['onSurface']}; border-radius: 4px; }}
    .ryo-link-btn:active {{ background: {p['surfaceContainerHighest']}; }}
    .ryo-trash-name {{ font-size: 10pt; color: {p['onSurfaceVariant']};
        padding: 2px 0 2px 6px; }}
    .ryo-trash-btn {{ padding: 2px; min-height: 0; min-width: 0;
        color: {p['outline']}; }}
    .ryo-trash-btn:hover {{ color: {p['primary']}; }}
    .ryo-trash-clear {{ color: {p['error']}; }}
    .ryo-tree-toggle {{ background: transparent; border: none;
        box-shadow: none; padding: 2px 2px; margin: 0; min-height: 0;
        min-width: 16px; font-size: 8pt; color: {p['outline']}; }}
    .ryo-folder-row {{ background: transparent; padding: 4px 10px 0 10px; }}
    .ryo-folder {{ font-family: monospace; font-size: 9pt; letter-spacing: 1px;
        color: {p['primary']}; }}
    .ryo-folder-btn {{ background: transparent; border: none; box-shadow: none;
        padding: 1px 4px; margin: 0; min-height: 0; min-width: 0;
        font-family: monospace; font-size: 9pt; letter-spacing: 1px;
        color: {p['primary']}; }}
    .ryo-section-btn {{ background: transparent; border: none;
        box-shadow: none; padding: 0; margin: 0; min-height: 0; }}
    .ryo-section-btn:hover {{ background: {p['surfaceContainerLow']}; }}
    .ryo-path:hover {{ border-color: {p['primary']}; color: {p['onSurface']}; }}
    .ryo-welcome-mark {{ font-size: 44pt; font-weight: 700;
        color: {p['primary']}; }}
    .ryo-welcome-title {{ font-family: monospace; font-size: 30pt;
        font-weight: 700; letter-spacing: 8px; color: {p['onSurface']}; }}
    .ryo-welcome-sub {{ font-size: 12pt; color: {p['onSurfaceVariant']}; }}
    .ryo-welcome-section {{ font-family: monospace; font-size: 10pt;
        letter-spacing: 3px; color: {p['primary']}; margin-top: 18px; }}
    .ryo-welcome-btn {{ background: {p['surfaceContainer']};
        border: 1px solid {p['outlineVariant']}; border-radius: 6px;
        padding: 8px 14px; font-family: monospace; font-size: 10pt;
        color: {p['onSurface']}; }}
    .ryo-welcome-btn:hover {{ border-color: {p['primary']};
        background: {p['surfaceContainerHigh']}; }}
    .ryo-welcome-jp {{ color: {p['outline']}; margin-top: 24px; }}
    .ryo-folder-title {{ font-family: monospace; font-size: 16pt;
        color: {p['primary']}; margin-bottom: 10px; }}
    .ryo-folder-note {{ font-size: 12pt; }}
    .ryo-mode-row {{ margin-bottom: 4px; }}
    .ryo-mode-btn {{ background: transparent; border: 1px solid {p['outlineVariant']};
        box-shadow: none; padding: 4px 10px; min-height: 0;
        font-family: monospace; font-size: 9pt; letter-spacing: 1px;
        color: {p['onSurfaceVariant']}; border-radius: 4px; }}
    .ryo-mode-btn:checked {{ background: {p['surfaceContainerHighest']};
        color: {p['primary']}; border-color: {p['primary']}; }}
    .ryo-mode-btn:hover {{ background: {p['surfaceContainerLow']}; }}
    .ryo-folder-btn:hover {{ background: {p['surfaceContainerLow']};
        border-radius: 4px; }}
    .ryo-tree-toggle:hover {{ color: {p['primary']}; background: transparent; }}
    """.encode()


class ThemeWatcher:
    """Reloads app CSS whenever colors.json changes (wallpaper scheme)."""

    def __init__(self, on_reload=None):
        self.on_reload = on_reload
        self.provider = Gtk.CssProvider()
        from gi.repository import Gdk
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self.provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.reload()
        self._monitor = None
        if COLORS_JSON.parent.exists():
            f = Gio.File.new_for_path(str(COLORS_JSON))
            self._monitor = f.monitor_file(Gio.FileMonitorFlags.NONE, None)
            self._monitor.connect("changed", self._on_changed)

    def reload(self):
        self.palette = load_palette()
        self.provider.load_from_data(css_for(self.palette))
        if self.on_reload:
            self.on_reload()

    def _on_changed(self, *_args):
        GLib.timeout_add(150, lambda: (self.reload(), False)[1])
