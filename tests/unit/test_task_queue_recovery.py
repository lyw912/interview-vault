from datetime import datetime, timedelta
from pathlib import Path

from sqlmodel import Session, select

from job_intel.db.models import Task, TaskAttempt, TaskAttemptStatus, TaskStatus, TaskType
from job_intel.db.session import create_db_engine, init_db
from job_intel.scheduler.queue import (
    complete_task,
    enqueue_task,
    fail_task,
    heartbeat_task,
    lease_next_task,
    mark_task_running,
)

NOW = datetime(2026, 6, 30, 1, 30)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'queue.db'}")
    init_db(engine)
    return Session(engine)


def test_enqueue_task_dedupes_by_idempotency_key(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        first = enqueue_task(
            session,
            task_id="task-1",
            task_type=TaskType.SCORE,
            idempotency_key="score:candidate-1",
            now=NOW,
        )
        second = enqueue_task(
            session,
            task_id="task-duplicate",
            task_type=TaskType.SCORE,
            idempotency_key="score:candidate-1",
            now=NOW,
        )

        tasks = session.exec(select(Task)).all()

    assert first.id == "task-1"
    assert second.id == "task-1"
    assert len(tasks) == 1


def test_lease_next_task_uses_priority_and_sets_lease_fields(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        enqueue_task(
            session,
            task_id="low-priority",
            task_type=TaskType.SCORE,
            idempotency_key="score:low",
            priority=100,
            now=NOW,
        )
        enqueue_task(
            session,
            task_id="high-priority",
            task_type=TaskType.EXTRACT,
            idempotency_key="extract:high",
            priority=10,
            now=NOW,
        )

        leased = lease_next_task(
            session,
            worker_id="worker-a",
            lease_seconds=120,
            now=NOW + timedelta(seconds=1),
        )

    assert leased is not None
    assert leased.id == "high-priority"
    assert leased.status == TaskStatus.LEASED
    assert leased.lease_owner == "worker-a"
    assert leased.attempt_count == 1
    assert leased.heartbeat_at == NOW + timedelta(seconds=1)
    assert leased.lease_expires_at == NOW + timedelta(seconds=121)


def test_expired_lease_is_recovered_and_released(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        enqueue_task(
            session,
            task_id="expired",
            task_type=TaskType.FETCH_DETAIL,
            idempotency_key="fetch:expired",
            now=NOW,
        )
        first_lease = lease_next_task(session, worker_id="worker-a", now=NOW)
        assert first_lease is not None

        recovered = lease_next_task(
            session,
            worker_id="worker-b",
            now=NOW + timedelta(seconds=301),
        )

    assert recovered is not None
    assert recovered.id == "expired"
    assert recovered.lease_owner == "worker-b"
    assert recovered.status == TaskStatus.LEASED
    assert recovered.attempt_count == 2


def test_heartbeat_extends_lease_for_current_owner(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        enqueue_task(
            session,
            task_id="heartbeat",
            task_type=TaskType.EXTRACT,
            idempotency_key="extract:heartbeat",
            now=NOW,
        )
        leased = lease_next_task(session, worker_id="worker-a", now=NOW)
        assert leased is not None
        running = mark_task_running(
            session,
            task_id="heartbeat",
            worker_id="worker-a",
            now=NOW + timedelta(seconds=5),
        )

        heartbeat_ok = heartbeat_task(
            session,
            task_id="heartbeat",
            worker_id="worker-a",
            lease_seconds=600,
            now=NOW + timedelta(seconds=10),
        )
        heartbeat_denied = heartbeat_task(
            session,
            task_id="heartbeat",
            worker_id="worker-b",
            now=NOW + timedelta(seconds=20),
        )
        task = session.get(Task, "heartbeat")

    assert running is not None
    assert heartbeat_ok is True
    assert heartbeat_denied is False
    assert task is not None
    assert task.status == TaskStatus.RUNNING
    assert task.heartbeat_at == NOW + timedelta(seconds=10)
    assert task.lease_expires_at == NOW + timedelta(seconds=610)


def test_complete_task_records_attempt_and_clears_lease(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        enqueue_task(
            session,
            task_id="complete",
            task_type=TaskType.EXPORT_OBSIDIAN,
            idempotency_key="export:item-1",
            now=NOW,
        )
        leased = lease_next_task(session, worker_id="worker-a", now=NOW)
        assert leased is not None

        attempt = complete_task(
            session,
            task_id="complete",
            worker_id="worker-a",
            output_refs=["data/exports/obsidian/item-1.md"],
            now=NOW + timedelta(seconds=30),
        )
        task = session.get(Task, "complete")
        attempts = session.exec(select(TaskAttempt)).all()

    assert attempt is not None
    assert task is not None
    assert task.status == TaskStatus.SUCCEEDED
    assert task.lease_owner is None
    assert task.lease_expires_at is None
    assert len(attempts) == 1
    assert attempts[0].status == TaskAttemptStatus.SUCCEEDED
    assert attempts[0].output_refs_json == '["data/exports/obsidian/item-1.md"]'


def test_fail_task_retries_then_dead_letters_at_max_attempts(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        enqueue_task(
            session,
            task_id="retry",
            task_type=TaskType.FETCH_DETAIL,
            idempotency_key="fetch:retry",
            max_attempts=2,
            now=NOW,
        )
        first_lease = lease_next_task(session, worker_id="worker-a", now=NOW)
        assert first_lease is not None

        first_attempt = fail_task(
            session,
            task_id="retry",
            worker_id="worker-a",
            error_code="network_timeout",
            error_message="request timed out",
            base_backoff_seconds=30,
            jitter_seconds=0,
            now=NOW + timedelta(seconds=10),
        )
        task_after_first_failure = session.get(Task, "retry")
        assert task_after_first_failure is not None
        status_after_first_failure = task_after_first_failure.status
        next_retry_after_first_failure = task_after_first_failure.next_retry_at

        not_ready = lease_next_task(
            session,
            worker_id="worker-b",
            now=NOW + timedelta(seconds=20),
        )
        second_lease = lease_next_task(
            session,
            worker_id="worker-b",
            now=NOW + timedelta(seconds=40),
        )
        assert second_lease is not None

        second_attempt = fail_task(
            session,
            task_id="retry",
            worker_id="worker-b",
            error_code="network_timeout",
            error_message="request timed out again",
            base_backoff_seconds=30,
            jitter_seconds=0,
            now=NOW + timedelta(seconds=45),
        )
        final_task = session.get(Task, "retry")
        attempts = session.exec(select(TaskAttempt)).all()

    assert first_attempt is not None
    assert second_attempt is not None
    assert not_ready is None
    assert status_after_first_failure == TaskStatus.FAILED
    assert next_retry_after_first_failure == NOW + timedelta(seconds=40)
    assert final_task is not None
    assert final_task.status == TaskStatus.DEAD_LETTER
    assert final_task.next_retry_at is None
    assert len(attempts) == 2
