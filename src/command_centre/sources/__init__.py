from __future__ import annotations

from typing import Any, Protocol


class Source(Protocol):
    name: str

    async def fetch(self) -> dict[str, Any]: ...
