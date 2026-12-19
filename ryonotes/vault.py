"""Local markdown vault: a folder of .md files. Phase 1 grows this into
the full Vault interface; Trilium (ETAPI) becomes a second backend later."""
from pathlib import Path


class Note:
    def __init__(self, path: Path, root: Path):
        self.path = path
        self.rel = path.relative_to(root)
        self.title = path.stem.replace("-", " ").replace("_", " ").title()

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8", errors="replace")


class LocalVault:
    def __init__(self, root: Path):
        self.root = root

    def notes(self) -> list[Note]:
        if not self.root.exists():
            return []
        return [Note(p, self.root) for p in sorted(self.root.rglob("*.md"))
                if ".git" not in p.parts]
