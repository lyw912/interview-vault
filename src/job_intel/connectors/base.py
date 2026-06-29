from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol


class ConnectorCapability(StrEnum):
    SEARCH = "search"
    FETCH_DETAIL = "fetch_detail"
    FETCH_COMMENTS = "fetch_comments"
    NORMALIZE = "normalize"


class ConnectorStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class SearchQuery:
    query_text: str
    source_id: str
    limit: int = 20


@dataclass(frozen=True)
class SourceRef:
    source_id: str
    canonical_url: str
    platform_item_id: str | None = None


@dataclass(frozen=True)
class DiscoveryResult:
    source_id: str
    title: str
    canonical_url: str
    snippet: str = ""
    author: str | None = None
    published_at: datetime | None = None
    raw_payload: dict[str, Any] | None = None


@dataclass(frozen=True)
class FetchedSnapshot:
    source_ref: SourceRef
    fetch_mode: str
    status: str
    raw_payload: bytes | str | dict[str, Any] | None = None
    error: str | None = None


@dataclass(frozen=True)
class CommentPolicy:
    top_n: int = 20
    include_author_replies: bool = True
    include_keyword_hits: bool = True


@dataclass(frozen=True)
class CommentSnapshot:
    source_ref: SourceRef
    comments: list[dict[str, Any]]
    partial: bool = False


@dataclass(frozen=True)
class NormalizedSourceItem:
    source_ref: SourceRef
    title: str
    text: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class ConnectorHealth:
    source_id: str
    status: ConnectorStatus
    checked_at: datetime
    message: str = ""


class Connector(Protocol):
    source_id: str
    capabilities: set[ConnectorCapability]

    def search(self, query: SearchQuery) -> list[DiscoveryResult]: ...

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot: ...

    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot: ...

    def normalize(self, raw: Any) -> NormalizedSourceItem: ...

    def healthcheck(self) -> ConnectorHealth: ...
