from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlmodel import Session

from job_intel.connectors.base import ConnectorHealth, ConnectorStatus
from job_intel.db.models import (
    AuthMode,
    ConnectorError,
    ConnectorErrorCode,
    Level,
    Source,
    SourceHealth,
    SourceHealthStatus,
    SourceType,
)


@dataclass(frozen=True)
class SourceDefinition:
    source_id: str
    name: str
    source_type: SourceType
    connector: str
    auth_mode: AuthMode
    default_priority: Level = Level.MEDIUM
    risk_level: Level = Level.MEDIUM
    notes: str = ""


@dataclass(frozen=True)
class HealthPolicy:
    status: SourceHealthStatus
    error_code: ConnectorErrorCode | None
    next_allowed_after: timedelta | None
    action: str
    manual_required: bool = False


SOURCE_DEFINITIONS: Mapping[str, SourceDefinition] = {
    "zhihu": SourceDefinition(
        source_id="zhihu",
        name="Zhihu",
        source_type=SourceType.PLATFORM,
        connector="zhihu",
        auth_mode=AuthMode.HEADER,
        risk_level=Level.HIGH,
        notes="Cookie/header source; stop on captcha or login expiry.",
    ),
    "nowcoder": SourceDefinition(
        source_id="nowcoder",
        name="Nowcoder",
        source_type=SourceType.PLATFORM,
        connector="nowcoder",
        auth_mode=AuthMode.HEADER,
        risk_level=Level.HIGH,
        notes="Cookie/header source; stop on captcha or login expiry.",
    ),
    "leetcode_discuss": SourceDefinition(
        source_id="leetcode_discuss",
        name="LeetCode Discuss",
        source_type=SourceType.FORUM,
        connector="leetcode_discuss",
        auth_mode=AuthMode.HEADER,
        risk_level=Level.HIGH,
        notes="Cookie/header source; prefer manual browser header refresh.",
    ),
    "github": SourceDefinition(
        source_id="github",
        name="GitHub",
        source_type=SourceType.GITHUB,
        connector="github",
        auth_mode=AuthMode.API_KEY,
        risk_level=Level.LOW,
        notes="Official API-backed source; observe API rate limits.",
    ),
    "cnblogs": SourceDefinition(
        source_id="cnblogs",
        name="Cnblogs",
        source_type=SourceType.BLOG,
        connector="cnblogs",
        auth_mode=AuthMode.API_KEY,
        risk_level=Level.MEDIUM,
        notes="API-backed source when token is available.",
    ),
    "arxiv": SourceDefinition(
        source_id="arxiv",
        name="arXiv",
        source_type=SourceType.PAPER,
        connector="arxiv",
        auth_mode=AuthMode.NONE,
        risk_level=Level.LOW,
        notes="Public API source; low request rate.",
    ),
    "semantic_scholar": SourceDefinition(
        source_id="semantic_scholar",
        name="Semantic Scholar",
        source_type=SourceType.PAPER,
        connector="semantic_scholar",
        auth_mode=AuthMode.API_KEY,
        risk_level=Level.LOW,
        notes="Public API with optional API key; observe API rate limits.",
    ),
    "papers_with_code": SourceDefinition(
        source_id="papers_with_code",
        name="Papers with Code",
        source_type=SourceType.PAPER,
        connector="papers_with_code",
        auth_mode=AuthMode.NONE,
        risk_level=Level.LOW,
        notes="Public API source; low request rate.",
    ),
    "hn_algolia": SourceDefinition(
        source_id="hn_algolia",
        name="HN Algolia",
        source_type=SourceType.FORUM,
        connector="hn_algolia",
        auth_mode=AuthMode.NONE,
        risk_level=Level.LOW,
        notes="Public Algolia API source; observe API rate limits.",
    ),
}


def ensure_source(session: Session, source_id: str) -> Source:
    source = session.get(Source, source_id)
    if source is not None:
        return source
    definition = SOURCE_DEFINITIONS.get(source_id)
    if definition is None:
        definition = SourceDefinition(
            source_id=source_id,
            name=source_id,
            source_type=SourceType.PLATFORM,
            connector=source_id,
            auth_mode=AuthMode.NONE,
            notes="Auto-created by connector health persistence.",
        )
    source = Source(
        id=definition.source_id,
        name=definition.name,
        type=definition.source_type,
        connector=definition.connector,
        auth_mode=definition.auth_mode,
        default_priority=definition.default_priority,
        risk_level=definition.risk_level,
        notes=definition.notes,
    )
    session.add(source)
    return source


def health_policy_for(health: ConnectorHealth) -> HealthPolicy:
    error_code = infer_connector_error_code(health)
    if health.status == ConnectorStatus.OK:
        return HealthPolicy(
            status=SourceHealthStatus.HEALTHY,
            error_code=None,
            next_allowed_after=None,
            action="none",
        )
    if error_code in {ConnectorErrorCode.AUTH_REQUIRED, ConnectorErrorCode.COOKIE_EXPIRED}:
        return HealthPolicy(
            status=SourceHealthStatus.AUTH_REQUIRED,
            error_code=error_code,
            next_allowed_after=None,
            action="refresh_external_headers",
            manual_required=True,
        )
    if error_code == ConnectorErrorCode.RATE_LIMITED:
        return HealthPolicy(
            status=SourceHealthStatus.RATE_LIMITED,
            error_code=error_code,
            next_allowed_after=timedelta(hours=1),
            action="backoff",
        )
    if error_code == ConnectorErrorCode.BLOCKED_OR_CAPTCHA:
        return HealthPolicy(
            status=SourceHealthStatus.BLOCKED,
            error_code=error_code,
            next_allowed_after=timedelta(hours=12),
            action="manual_review_no_auto_retry",
            manual_required=True,
        )
    if error_code == ConnectorErrorCode.POLICY_BLOCKED:
        return HealthPolicy(
            status=SourceHealthStatus.DISABLED,
            error_code=error_code,
            next_allowed_after=None,
            action="policy_review",
            manual_required=True,
        )
    if error_code in {ConnectorErrorCode.SCHEMA_CHANGED, ConnectorErrorCode.PARSE_EMPTY}:
        return HealthPolicy(
            status=SourceHealthStatus.DEGRADED,
            error_code=error_code,
            next_allowed_after=None,
            action="connector_review_fixture_update",
            manual_required=True,
        )
    if error_code == ConnectorErrorCode.UNSUPPORTED:
        return HealthPolicy(
            status=SourceHealthStatus.DISABLED,
            error_code=error_code,
            next_allowed_after=None,
            action="replace_or_disable_source",
            manual_required=True,
        )
    if error_code == ConnectorErrorCode.NETWORK_TIMEOUT:
        return HealthPolicy(
            status=SourceHealthStatus.DEGRADED,
            error_code=error_code,
            next_allowed_after=timedelta(minutes=15),
            action="check_network_then_retry",
        )
    return HealthPolicy(
        status=SourceHealthStatus.DEGRADED,
        error_code=error_code,
        next_allowed_after=timedelta(minutes=15),
        action="retry_later",
    )


def infer_connector_error_code(health: ConnectorHealth) -> ConnectorErrorCode | None:
    if health.status == ConnectorStatus.OK:
        return None
    lowered = health.message.lower()
    ordered_checks: tuple[tuple[ConnectorErrorCode, tuple[str, ...]], ...] = (
        (
            ConnectorErrorCode.BLOCKED_OR_CAPTCHA,
            (
                "blocked_or_captcha",
                "captcha",
                "verification",
                "verify you are human",
                "human verification",
                "blocked",
                "风控",
                "验证码",
                "滑块",
                "真人",
                "人机",
                "安全验证",
            ),
        ),
        (ConnectorErrorCode.COOKIE_EXPIRED, ("cookie_expired", "cookie expired")),
        (
            ConnectorErrorCode.RATE_LIMITED,
            ("rate_limited", "rate limit", "too many requests", "http 429", " 429"),
        ),
        (
            ConnectorErrorCode.AUTH_REQUIRED,
            (
                "auth_required",
                "requires external cookie",
                "requires external token",
                "requires external header",
                "requires external",
                "please login",
                "sign in",
                "register",
                "登录",
                "注册",
            ),
        ),
        (ConnectorErrorCode.NETWORK_TIMEOUT, ("network_timeout", "timed out", "timeout")),
        (ConnectorErrorCode.SCHEMA_CHANGED, ("schema_changed", "schema", "payload")),
        (ConnectorErrorCode.PARSE_EMPTY, ("parse_empty", "missing core fields")),
        (ConnectorErrorCode.NOT_FOUND, ("not_found", "not found", "http 404")),
        (ConnectorErrorCode.PARTIAL_CONTENT, ("partial_content", "partial content")),
        (ConnectorErrorCode.UNSUPPORTED, ("unsupported",)),
        (ConnectorErrorCode.POLICY_BLOCKED, ("policy_blocked",)),
        (ConnectorErrorCode.SERVER_ERROR, ("server_error", "server error", "http 5")),
    )
    for error_code, needles in ordered_checks:
        if any(needle in lowered for needle in needles):
            return error_code
    if health.status == ConnectorStatus.UNAVAILABLE:
        return ConnectorErrorCode.SERVER_ERROR
    return None


def record_connector_health(
    session: Session,
    health: ConnectorHealth,
    *,
    now: datetime | None = None,
) -> SourceHealth:
    ensure_source(session, health.source_id)
    current_time = _storage_datetime(now or datetime.now(UTC))
    checked_at = _storage_datetime(health.checked_at)
    policy = health_policy_for(health)
    existing = session.get(SourceHealth, health.source_id)
    if existing is None:
        existing = SourceHealth(
            id=health.source_id,
            source_id=health.source_id,
            status=policy.status,
        )
        session.add(existing)
    existing.status = policy.status
    existing.checked_at = checked_at
    existing.last_error_code = policy.error_code.value if policy.error_code is not None else None
    existing.last_error_message = _safe_message(health.message) if policy.error_code else None
    if policy.status == SourceHealthStatus.HEALTHY:
        existing.last_success_at = checked_at
        existing.consecutive_failures = 0
        existing.next_allowed_at = None
    else:
        existing.consecutive_failures += 1
        existing.next_allowed_at = (
            current_time + policy.next_allowed_after
            if policy.next_allowed_after is not None
            else None
        )
        if policy.error_code is not None:
            session.add(
                ConnectorError(
                    id=f"connector-error-{uuid4().hex}",
                    source_id=health.source_id,
                    error_code=policy.error_code,
                    message=_safe_message(health.message),
                )
            )
    session.commit()
    session.refresh(existing)
    return existing


def should_skip_source(
    session: Session,
    *,
    source_id: str,
    now: datetime | None = None,
) -> tuple[bool, str | None]:
    health = session.get(SourceHealth, source_id)
    if health is None:
        return False, None
    current_time = _storage_datetime(now or datetime.now(UTC))
    if health.status in {
        SourceHealthStatus.AUTH_REQUIRED,
        SourceHealthStatus.BLOCKED,
        SourceHealthStatus.DISABLED,
    }:
        return True, health.status.value
    if (
        health.next_allowed_at is not None
        and _storage_datetime(health.next_allowed_at) > current_time
    ):
        return True, health.status.value
    return False, None


def _storage_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _safe_message(message: str, *, max_chars: int = 500) -> str:
    compact = " ".join(message.split())
    if len(compact) <= max_chars:
        return compact
    return f"{compact[:max_chars]}...<truncated>"
