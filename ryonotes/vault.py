"""Local markdown vault: a folder of .md files."""
import re
import time
from pathlib import Path


class Note:
    def __init__(self, path: Path, root: Path):
        self.path = path
        self.rel = path.relative_to(root)
        self.title = path.stem.replace("-", " ").replace("_", " ").title()

    @property
    def mtime(self) -> float:
        try:
            return self.path.stat().st_mtime
        except OSError:
            return 0.0

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8", errors="replace")

    def write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".md.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self.path)


class LocalVault:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def notes(self) -> list[Note]:
        return [Note(p, self.root) for p in sorted(self.root.rglob("*.md"))
                if ".git" not in p.parts and ".trash" not in p.parts]

    def recent(self, limit: int = 3) -> list[Note]:
        return sorted(self.notes(), key=lambda n: n.mtime, reverse=True)[:limit]

    def create(self, title: str = "Untitled", folder=None) -> Note:
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "untitled"
        base = self.root / folder if folder else self.root
        base.mkdir(parents=True, exist_ok=True)
        path = base / f"{slug}.md"
        i = 2
        while path.exists():
            path = base / f"{slug}-{i}.md"
            i += 1
        path.write_text(f"# {title}\n\n", encoding="utf-8")
        return Note(path, self.root)

    def trash(self, note: Note) -> Path:
        trash_dir = self.root / ".trash"
        trash_dir.mkdir(exist_ok=True)
        dest = trash_dir / f"{int(time.time())}-{note.path.name}"
        note.path.replace(dest)
        return dest

    def trashed(self) -> list[Path]:
        trash_dir = self.root / ".trash"
        if not trash_dir.is_dir():
            return []
        return sorted((p for p in trash_dir.iterdir() if p.is_file()),
                      key=lambda p: p.stat().st_mtime, reverse=True)

    def restore_trash(self, path: Path) -> Note:
        name = re.sub(r"^\d+-", "", path.name)
        dest = self.root / name
        stem, suffix = dest.stem, dest.suffix
        i = 2
        while dest.exists():
            dest = self.root / f"{stem}-{i}{suffix}"
            i += 1
        path.replace(dest)
        return Note(dest, self.root)

    def clear_trash(self) -> int:
        count = 0
        for path in self.trashed():
            path.unlink()
            count += 1
        return count

    def search(self, query: str) -> list[Note]:
        q = query.strip().lower()
        if not q:
            return self.notes()
        hits = []
        for note in self.notes():
            if q in note.title.lower() or q in str(note.rel).lower():
                hits.append(note)
                continue
            try:
                if q in note.read().lower():
                    hits.append(note)
            except OSError:
                pass
        return hits

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
TAG = re.compile(r"(?<![\w#(/])#([A-Za-z][\w/-]*)")


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# Phase 2 additions (methods attached to LocalVault)
def _find(self, name: str):
    target = _norm(name)
    for note in self.notes():
        if _norm(note.title) == target or _norm(note.path.stem) == target:
            return note
    return None


def _open_or_create(self, name: str) -> Note:
    return self.find(name) or self.create(name.strip().title())


def _backlinks(self, note: Note) -> list[Note]:
    names = {_norm(note.title), _norm(note.path.stem)}
    out = []
    for other in self.notes():
        if other.path == note.path:
            continue
        try:
            links = WIKILINK.findall(other.read())
        except OSError:
            continue
        if any(_norm(link) in names for link in links):
            out.append(other)
    return out


def _tags(self) -> dict[str, list[Note]]:
    tags: dict[str, list[Note]] = {}
    for note in self.notes():
        try:
            text = note.read()
        except OSError:
            continue
        found = {t.lower() for t in TAG.findall(text)}
        m = re.match(r"^---\n(.*?)\n---", text, re.S)
        if m:
            for line in m.group(1).splitlines():
                if line.strip().startswith("tags:"):
                    raw = line.split(":", 1)[1].strip().strip("[]")
                    found |= {t.strip().strip("'\"").lower()
                              for t in raw.split(",") if t.strip()}
        for tag in found:
            tags.setdefault(tag, []).append(note)
    return dict(sorted(tags.items()))


def _daily(self) -> Note:
    import datetime
    today = datetime.date.today()
    path = self.root / "daily" / f"{today.isoformat()}.md"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"# {today.strftime('%A, %d %B %Y')}\n\n"
            "## Today\n\n- \n\n## Notes\n\n", encoding="utf-8")
    return Note(path, self.root)


LocalVault.find = _find
LocalVault.open_or_create = _open_or_create
LocalVault.backlinks = _backlinks
LocalVault.tags = _tags
LocalVault.daily = _daily
