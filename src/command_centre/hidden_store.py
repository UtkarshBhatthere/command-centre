from __future__ import annotations

import os
import tempfile
from pathlib import Path

from ruamel.yaml import YAML

HIDDEN_PATH = Path.home() / ".config" / "command-centre" / "hidden.yaml"


def _yaml() -> YAML:
    y = YAML()
    y.preserve_quotes = True
    return y


class HiddenStore:
    """Persistent set of hidden item identity strings.

    Stored as YAML `{hidden: [...]}` at ``path`` (sorted on write for
    determinism). Missing file → empty set. Writes are atomic
    (tempfile + os.replace) and create the parent dir if needed.
    """

    def __init__(self, path: Path = HIDDEN_PATH) -> None:
        self.path = path
        self._ids: set[str] = set()
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._ids = set()
            return
        raw = _yaml().load(self.path.read_text())
        if not isinstance(raw, dict):
            self._ids = set()
            return
        hidden = raw.get("hidden") or []
        self._ids = {str(i) for i in hidden}

    def add(self, id: str) -> None:
        self._ids.add(id)
        self._save()

    def remove(self, id: str) -> None:
        self._ids.discard(id)
        self._save()

    def all(self) -> set[str]:
        return set(self._ids)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"hidden": sorted(self._ids)}
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".{self.path.stem}.", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(fd, "w") as f:
                _yaml().dump(payload, f)
            os.replace(tmp_path, self.path)
        except Exception:
            Path(tmp_path).unlink(missing_ok=True)
            raise
