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

    def create(self, title: str = "Untitled") -> Note:
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "untitled"
        path = self.root / f"{slug}.md"
        i = 2
        while path.exists():
            path = self.root / f"{slug}-{i}.md"
            i += 1
        path.write_text(f"# {title}\n\n", encoding="utf-8")
        return Note(path, self.root)

    def trash(self, note: Note) -> Path:
        trash_dir = self.root / ".trash"
        trash_dir.mkdir(exist_ok=True)
        dest = trash_dir / f"{int(time.time())}-{note.path.name}"
        note.path.replace(dest)
        return dest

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
