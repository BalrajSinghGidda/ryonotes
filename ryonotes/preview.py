"""Minimal markdown -> Gtk.TextBuffer renderer (headings, bold, italic,
code, lists, quotes, links, wikilinks). No external dependencies."""
import re
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gtk, Pango

_IMAGE_CACHE = {}


def _image_paintable(path: Path):
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        return None
    if key not in _IMAGE_CACHE:
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                str(path), 640, 640, True)
            _IMAGE_CACHE.clear()
            _IMAGE_CACHE[key] = Gdk.Texture.new_for_pixbuf(pixbuf)
        except Exception:  # noqa: BLE001
            return None
    return _IMAGE_CACHE[key]

INLINE = re.compile(
    r"(!\[[^\]]*?\]\([^)]+?\)|\*\*.+?\*\*|__.+?__|\*[^*]+?\*|_[^_]+?_|`[^`]+?`"
    r"|\[\[[^\]]+?\]\]|\[[^\]]+?\]\([^)]+?\))")


def _tags(buf: Gtk.TextBuffer, palette: dict):
    table = buf.get_tag_table()
    defs = {
        "h1": dict(scale=1.7, weight=Pango.Weight.BOLD,
                   foreground=palette["primary"], pixels_above_lines=10,
                   pixels_below_lines=6),
        "h2": dict(scale=1.4, weight=Pango.Weight.BOLD, pixels_above_lines=8,
                   pixels_below_lines=4),
        "h3": dict(scale=1.2, weight=Pango.Weight.BOLD, pixels_above_lines=6),
        "bold": dict(weight=Pango.Weight.BOLD),
        "italic": dict(style=Pango.Style.ITALIC),
        "code": dict(family="monospace", background=palette["surfaceContainer"],
                     foreground=palette["primary"]),
        "codeblock": dict(family="monospace",
                          background=palette["surfaceContainerLow"],
                          left_margin=18, right_margin=18),
        "quote": dict(style=Pango.Style.ITALIC, left_margin=24,
                      foreground=palette["onSurfaceVariant"]),
        "link": dict(foreground=palette["primary"],
                     underline=Pango.Underline.SINGLE),
        "dim": dict(foreground=palette["outline"]),
    }
    for name, props in defs.items():
        if table.lookup(name) is None:
            buf.create_tag(name, **props)
        else:
            tag = table.lookup(name)
            for k, v in props.items():
                tag.set_property(k.replace("_", "-"), v)


def _extlink_tag(buf, url, palette):
    """External-link tag: same look as wikilinks, but the tag name carries
    the URL so the click handler can open it instead of following a note."""
    name = f"extlink:{url}"
    tag = buf.get_tag_table().lookup(name)
    if tag is None:
        tag = buf.create_tag(name, foreground=palette["primary"],
                             underline=Pango.Underline.SINGLE)
    else:
        tag.set_property("foreground", palette["primary"])
    return tag


def _inline(buf, text, palette, base_dir=None):
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            buf.insert(buf.get_end_iter(), text[pos:m.start()])
        tok = m.group(0)
        if tok.startswith("!["):
            alt = tok[2:tok.index("]")]
            src = tok[tok.index("(") + 1:-1].strip()
            paintable = None
            if base_dir is not None and not src.startswith(("http://", "https://")):
                paintable = _image_paintable((Path(base_dir) / src).resolve())
            if paintable is not None:
                buf.insert_paintable(buf.get_end_iter(), paintable)
            else:
                buf.insert_with_tags_by_name(
                    buf.get_end_iter(), f"[image: {alt or src}]", "dim")
        elif tok.startswith("**") or tok.startswith("__"):
            buf.insert_with_tags_by_name(buf.get_end_iter(), tok[2:-2], "bold")
        elif tok.startswith("`"):
            buf.insert_with_tags_by_name(buf.get_end_iter(), tok[1:-1], "code")
        elif tok.startswith("[["):
            buf.insert_with_tags_by_name(buf.get_end_iter(), tok[2:-2], "link")
        elif tok.startswith("["):
            label = tok[1:tok.index("]")]
            parts = tok[tok.index("(") + 1:-1].strip().split()
            url = parts[0].strip("<>") if parts else ""
            if url.startswith(("http://", "https://", "mailto:")):
                buf.insert_with_tags(buf.get_end_iter(), label,
                                     _extlink_tag(buf, url, palette))
            else:
                buf.insert_with_tags_by_name(buf.get_end_iter(), label, "link")
        else:
            buf.insert_with_tags_by_name(buf.get_end_iter(), tok[1:-1], "italic")
        pos = m.end()
    if pos < len(text):
        buf.insert(buf.get_end_iter(), text[pos:])


def render(buf: Gtk.TextBuffer, markdown: str, palette: dict, base_dir=None):
    _tags(buf, palette)
    buf.set_text("")
    in_code = False
    for line in markdown.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            buf.insert_with_tags_by_name(buf.get_end_iter(), line + "\n", "codeblock")
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            buf.insert_with_tags_by_name(
                buf.get_end_iter(), m.group(2) + "\n", f"h{len(m.group(1))}")
            continue
        if line.startswith("> "):
            buf.insert_with_tags_by_name(buf.get_end_iter(), line[2:] + "\n", "quote")
            continue
        m = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        if m:
            buf.insert(buf.get_end_iter(), "  " * (len(m.group(1)) // 2) + "— ")
            _inline(buf, m.group(2), palette, base_dir)
            buf.insert(buf.get_end_iter(), "\n")
            continue
        m = re.match(r"^\s*\d+[.)]\s+(.*)$", line)
        if m:
            buf.insert(buf.get_end_iter(), "· ")
            _inline(buf, m.group(1), palette)
            buf.insert(buf.get_end_iter(), "\n")
            continue
        if re.match(r"^\s*(-{3,}|\*{3,})\s*$", line):
            buf.insert_with_tags_by_name(buf.get_end_iter(), "─" * 32 + "\n", "dim")
            continue
        _inline(buf, line, palette, base_dir)
        buf.insert(buf.get_end_iter(), "\n")
