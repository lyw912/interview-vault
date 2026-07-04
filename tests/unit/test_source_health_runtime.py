from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlmodel import Session, select

from job_intel.connectors.base import ConnectorHealth, ConnectorStatus
from job_intel.db.models import ConnectorError, Source, SourceHealth, SourceHealthStatus
from job_intel.db.session import create_db_engine, init_db
from job_intel.runtime.source_health import (
    health_policy_for,
    record_connector_health,
    should_skip_source,
)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'source-health.db'}")
    init_db(engine)
    return Session(engine)


def test_record_connector_health_persists_success_and_source(tmp_path: Path) -> None:
    checked_at = datetime(2026, 7, 4, 9, 0, tzinfo=UTC)
    with build_session(tmp_path) as session:
        row = record_connector_health(
            session,
            ConnectorHealth(
                source_id="github",
                status=ConnectorStatus.OK,
                checked_at=checked_at,
                message="GitHub search reachable",
            ),
        )

        source = session.get(Source, "github")
        persisted = session.get(SourceHealth, "github")

    assert source is not None
    assert row.status == SourceHealthStatus.HEALTHY
    assert persisted is not None
    assert persisted.last_success_at == checked_at.replace(tzinfo=None)
    assert persisted.consecutive_failures == 0
    assert persisted.last_error_code is None


def test_record_connector_health_maps_captcha_to_blocked_and_manual_review(
    tmp_path: Path,
) -> None:
    now = datetime(2026, 7, 4, 9, 0, tzinfo=UTC)
    with build_session(tmp_path) as session:
        health = ConnectorHealth(
            source_id="leetcode_discuss",
            status=ConnectorStatus.DEGRADED,
            checked_at=now,
            message="blocked_or_captcha: human verification required",
        )
        policy = health_policy_for(health)
        row = record_connector_health(session, health, now=now)
        errors = session.exec(select(ConnectorError)).all()
        skip, reason = should_skip_source(session, source_id="leetcode_discuss", now=now)

    assert policy.action == "manual_review_no_auto_retry"
    assert policy.manual_required is True
    assert row.status == SourceHealthStatus.BLOCKED
    assert row.next_allowed_at == (now + timedelta(hours=12)).replace(tzinfo=None)
    assert len(errors) == 1
    assert errors[0].error_code == "blocked_or_captcha"
    assert skip is True
    assert reason == "blocked"


def test_record_connector_health_rate_limit_sets_retry_window(tmp_path: Path) -> None:
    now = datetime(2026, 7, 4, 9, 0, tzinfo=UTC)
    with build_session(tmp_path) as session:
        row = record_connector_health(
            session,
            ConnectorHealth(
                source_id="hn_algolia",
                status=ConnectorStatus.DEGRADED,
                checked_at=now,
                message="rate_limited: HTTP 429",
            ),
            now=now,
        )
        skip, reason = should_skip_source(
            session,
            source_id="hn_algolia",
            now=now + timedelta(minutes=30),
        )

    assert row.status == SourceHealthStatus.RATE_LIMITED
    assert row.next_allowed_at == (now + timedelta(hours=1)).replace(tzinfo=None)
    assert skip is True
    assert reason == "rate_limited"


def test_record_connector_health_unsupported_disables_source(tmp_path: Path) -> None:
    now = datetime(2026, 7, 4, 9, 0, tzinfo=UTC)
    with build_session(tmp_path) as session:
        health = ConnectorHealth(
            source_id="papers_with_code",
            status=ConnectorStatus.UNAVAILABLE,
            checked_at=now,
            message="unsupported: Papers with Code API redirects to Hugging Face Papers",
        )
        policy = health_policy_for(health)
        row = record_connector_health(session, health, now=now)
        skip, reason = should_skip_source(session, source_id="papers_with_code", now=now)

    assert policy.action == "replace_or_disable_source"
    assert policy.manual_required is True
    assert row.status == SourceHealthStatus.DISABLED
    assert skip is True
    assert reason == "disabled"


def test_success_resets_previous_failures(tmp_path: Path) -> None:
    now = datetime(2026, 7, 4, 9, 0, tzinfo=UTC)
    with build_session(tmp_path) as session:
        record_connector_health(
            session,
            ConnectorHealth(
                source_id="zhihu",
                status=ConnectorStatus.DEGRADED,
                checked_at=now,
                message="auth_required: login",
            ),
            now=now,
        )
        row = record_connector_health(
            session,
            ConnectorHealth(
                source_id="zhihu",
                status=ConnectorStatus.OK,
                checked_at=now + timedelta(minutes=5),
                message="ok",
            ),
            now=now + timedelta(minutes=5),
        )

    assert row.status == SourceHealthStatus.HEALTHY
    assert row.consecutive_failures == 0
    assert row.next_allowed_at is None
