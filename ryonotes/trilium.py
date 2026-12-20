"""Trilium ETAPI client + token storage (libsecret keyring)."""
import json
import re
import urllib.request
import urllib.error
from html.parser import HTMLParser
from pathlib import Path

import gi
gi.require_version("Secret", "1")
from gi.repository import Secret

CONFIG = Path.home() / ".config" / "ryonotes" / "config.json"
_SCHEMA = Secret.Schema.new(
    "dev.ryoku.ryonotes.trilium", Secret.SchemaFlags.NONE,
    {"url": Secret.SchemaAttributeType.STRING})


def load_url() -> str:
    try:
        return json.loads(CONFIG.read_text()).get("trilium_url", "http://127.0.0.1:8080")
    except (OSError, ValueError):
        return "http://127.0.0.1:8080"


def save_url(url: str):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    try:
        data = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        pass
    data["trilium_url"] = url
    CONFIG.write_text(json.dumps(data, indent=2))


def store_token(url: str, token: str) -> bool:
    return Secret.password_store_sync(
        _SCHEMA, {"url": url}, Secret.COLLECTION_DEFAULT,
        f"Ryonotes Trilium token ({url})", token, None)


def load_token(url: str):
    return Secret.password_lookup_sync(_SCHEMA, {"url": url}, None)


class TriliumError(Exception):
    pass


class TriliumClient:
    def __init__(self, url: str, token: str):
        self.url = url.rstrip("/")
        self.token = token

    def _req(self, method, path, body=None, raw=False):
        data = None
        headers = {"Authorization": self.token}
        if body is not None:
            if raw:
                data = body.encode("utf-8")
                headers["Content-Type"] = "text/plain; charset=utf-8"
            else:
                data = json.dumps(body).encode("utf-8")
                headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url + path, data=data,
                                     headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            raise TriliumError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}")
        except OSError as e:
            raise TriliumError(f"cannot reach {self.url}: {e}")
        return payload if raw else json.loads(payload or "{}")

    def app_info(self):
        return self._req("GET", "/etapi/app-info")

    def note(self, note_id):
        return self._req("GET", f"/etapi/notes/{note_id}")

    def children(self, note_id="root"):
        note = self.note(note_id)
        return [self.note(cid) for cid in note.get("childNoteIds", [])]

    def content(self, note_id) -> str:
        return self._req("GET", f"/etapi/notes/{note_id}/content", raw=True)

    def create_note(self, parent_id, title, content, note_type="text"):
        return self._req("POST", "/etapi/create-note", {
            "parentNoteId": parent_id, "title": title,
            "type": note_type, "content": content})

    def put_content(self, note_id, content):
        return self._req("PUT", f"/etapi/notes/{note_id}/content",
                         body=content, raw=True)


class _HtmlToMd(HTMLParser):
    """Good-enough Trilium HTML -> markdown for text notes."""
    BLOCKS = {"p", "div", "h1", "h2", "h3", "h4", "li", "blockquote", "pre"}

    def __init__(self):
        super().__init__()
        self.out = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)
        if tag in ("h1", "h2", "h3", "h4"):
            self.out.append("\n" + "#" * int(tag[1]) + " ")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("strong", "b"):
            self.out.append("**")
        elif tag in ("em", "i"):
            self.out.append("*")
        elif tag == "code" and "pre" not in self.stack[:-1]:
            self.out.append("`")
        elif tag == "pre":
            self.out.append("\n```\n")
        elif tag == "br":
            self.out.append("\n")
        elif tag == "a":
            href = dict(attrs).get("href", "")
            self._href = href
            self._link_start = len(self.out)
            self.out.append("[")

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        if tag in ("strong", "b"):
            self.out.append("**")
        elif tag in ("em", "i"):
            self.out.append("*")
        elif tag == "code" and "pre" not in self.stack:
            self.out.append("`")
        elif tag == "pre":
            self.out.append("\n```\n")
        elif tag == "a":
            href = getattr(self, "_href", "")
            if href.startswith("#root/"):
                # Trilium internal link -> wikilink [[Title]]
                title = "".join(self.out[self._link_start + 1:])
                del self.out[self._link_start:]
                self.out.append(f"[[{title.strip()}]]")
            else:
                self.out.append(f"]({href})")
        elif tag in self.BLOCKS:
            self.out.append("\n")

    def handle_data(self, data):
        self.out.append(data)


def html_to_md(html: str) -> str:
    parser = _HtmlToMd()
    parser.feed(html or "")
    text = "".join(parser.out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"
