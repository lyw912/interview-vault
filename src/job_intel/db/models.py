from datetime import UTC, datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(UTC)


class PriorityTier(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class CandidateNextAction(StrEnum):
    SKIP = "skip"
    FETCH = "fetch"
    FETCH_COMMENTS = "fetch_comments"
    ARCHIVE_ONLY = "archive_only"
    EXPAND = "expand"
    ASK_USER = "ask_user"


class Source(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str
    type: str
    connector: str
    auth_mode: str = "none"
    default_priority: str = "medium"
    risk_level: str = "medium"
    notes: str = ""


class DiscoveryResult(SQLModel, table=True):
    id: str = Field(primary_key=True)
    source_id: str = Field(index=True, foreign_key="source.id")
    query_id: str | None = Field(default=None, index=True)
    platform_item_id: str | None = Field(default=None, index=True)
    canonical_url: str = Field(index=True)
    title: str
    snippet: str = ""
    author: str | None = None
    published_at: datetime | None = None
    discovered_at: datetime = Field(default_factory=utc_now)
    original_rank: int | None = None
    raw_payload_path: str | None = None


class Candidate(SQLModel, table=True):
    id: str = Field(primary_key=True)
    discovery_result_id: str = Field(index=True, foreign_key="discoveryresult.id")
    dedupe_key: str = Field(index=True)
    priority_tier: PriorityTier = Field(default=PriorityTier.P3, index=True)
    next_action: CandidateNextAction = Field(default=CandidateNextAction.SKIP, index=True)
    rating_json: str = "{}"
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
