from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class Cache:
    """JSON-file cache, one file per source key.

    Keys may contain forward slashes for nesting, e.g. `repos/canonical__microceph`.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def load(self, key: str) -> dict[str, Any] | None:
        path = self._path(key)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return None

    def save(self, key: str, payload: dict[str, Any]) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        stamped = {"fetched_at": datetime.now(timezone.utc).isoformat(), **payload}
        # Atomic write: tempfile in same dir, then rename.
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent
        )
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(stamped, f, indent=2)
            os.replace(tmp_path, path)
        except Exception:
            Path(tmp_path).unlink(missing_ok=True)
            raise

    def age_seconds(self, key: str) -> float | None:
        payload = self.load(key)
        if payload is None or "fetched_at" not in payload:
            return None
        fetched = datetime.fromisoformat(payload["fetched_at"])
        return (datetime.now(timezone.utc) - fetched).total_seconds()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)
