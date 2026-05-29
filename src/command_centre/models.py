from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, is_dataclass
from typing import Any, TypeVar

T = TypeVar("T")


@dataclass
class SprintTicket:
    key: str
    summary: str
    status: str
    status_category: str
    priority: str
    story_points: float | None
    epic_key: str | None
    url: str


@dataclass
class Epic:
    key: str
    summary: str
    status: str
    children_total: int
    children_done: int
    url: str


@dataclass
class PR:
    number: int
    title: str
    state: str
    is_draft: bool
    author: str
    role: str
    review_decision: str | None
    url: str


@dataclass
class Issue:
    number: int
    title: str
    state: str
    role: str
    url: str


@dataclass
class Repo:
    name: str
    prs: list[PR] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)


def to_dict(obj: Any) -> Any:
    if is_dataclass(obj):
        return {f.name: to_dict(getattr(obj, f.name)) for f in fields(obj)}
    if isinstance(obj, list):
        return [to_dict(x) for x in obj]
    return obj


def from_dict(cls: type[T], data: dict[str, Any]) -> T:
    kwargs: dict[str, Any] = {}
    for f in fields(cls):  # type: ignore[arg-type]
        value = data.get(f.name)
        kwargs[f.name] = _coerce(f.type, value)
    return cls(**kwargs)  # type: ignore[call-arg]


def _coerce(type_annotation: Any, value: Any) -> Any:
    if value is None:
        return None
    if isinstance(type_annotation, str):
        # Forward refs from `from __future__ import annotations` come back as strings.
        if type_annotation.startswith("list[PR]"):
            return [from_dict(PR, x) for x in value]
        if type_annotation.startswith("list[Issue]"):
            return [from_dict(Issue, x) for x in value]
    return value
