from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from job_intel.db.models import Task, TaskAttempt, TaskAttemptStatus, TaskStatus, TaskType


def utc_now() -> datetime:
    return datetime.now(UTC)


def _json_list(values: list[str] | None) -> str:
    if not values:
        return "[]"
    escaped = [value.replace("\\", "\\\\").replace('"', '\\"') for value in values]
    return "[" + ",".join(f'"{value}"' for value in escaped) + "]"


def _retry_delay_seconds(
    attempt_count: int,
    *,
    base_seconds: int,
    max_seconds: int,
    jitter_seconds: int,
    jitter_key: str,
) -> int:
    exponent = attempt_count - 1
    if exponent < 0:
        exponent = 0
    raw_backoff = base_seconds * (2**exponent)
    backoff = raw_backoff if raw_backoff < max_seconds else max_seconds
    if jitter_seconds <= 0:
        return backoff

    digest: bytes = sha256(jitter_key.encode("utf-8")).digest()
    jitter = int(int.from_bytes(digest[:2], "big") % (jitter_seconds + 1))
    retry_delay = backoff + jitter
    return retry_delay if retry_delay < max_seconds else max_seconds


def enqueue_task(
    session: Session,
    *,
    task_id: str,
    task_type: TaskType,
    idempotency_key: str,
    payload_json: str = "{}",
    payload_json_path: str | None = None,
    priority: int = 100,
    source_id: str | None = None,
    root_id: str | None = None,
    parent_task_id: str | None = None,
    budget_id: str | None = None,
    available_at: datetime | None = None,
    max_attempts: int = 3,
    now: datetime | None = None,
) -> Task:
    existing = session.exec(
        select(Task).where(Task.idempotency_key == idempotency_key)
    ).one_or_none()
    if existing is not None:
        return existing

    created_at = now or utc_now()
    task = Task(
        id=task_id,
        task_type=task_type,
        payload_json=payload_json,
        payload_json_path=payload_json_path,
        status=TaskStatus.PENDING,
        priority=priority,
        idempotency_key=idempotency_key,
        source_id=source_id,
        root_id=root_id,
        parent_task_id=parent_task_id,
        budget_id=budget_id,
        created_at=created_at,
        available_at=available_at or created_at,
        max_attempts=max_attempts,
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def recover_expired_leases(session: Session, *, now: datetime | None = None) -> int:
    recovered_at = now or utc_now()
    expired_tasks = session.exec(
        select(Task).where(
            col(Task.status).in_([TaskStatus.LEASED, TaskStatus.RUNNING]),
            col(Task.lease_expires_at) <= recovered_at,
        )
    ).all()

    for task in expired_tasks:
        task.status = TaskStatus.PENDING
        task.lease_owner = None
        task.lease_expires_at = None
        task.heartbeat_at = None
        task.available_at = recovered_at

    session.commit()
    return len(expired_tasks)


def lease_next_task(
    session: Session,
    *,
    worker_id: str,
    lease_seconds: int = 300,
    now: datetime | None = None,
) -> Task | None:
    leased_at = now or utc_now()
    recover_expired_leases(session, now=leased_at)

    task = session.exec(
        select(Task)
        .where(
            or_(
                and_(
                    col(Task.status) == TaskStatus.PENDING,
                    col(Task.available_at) <= leased_at,
                    col(Task.attempt_count) < col(Task.max_attempts),
                ),
                and_(
                    col(Task.status) == TaskStatus.FAILED,
                    col(Task.next_retry_at) <= leased_at,
                    col(Task.attempt_count) < col(Task.max_attempts),
                ),
            )
        )
        .order_by(col(Task.priority), col(Task.available_at), col(Task.created_at))
        .limit(1)
    ).one_or_none()

    if task is None:
        return None

    task.status = TaskStatus.LEASED
    task.lease_owner = worker_id
    task.lease_expires_at = leased_at + timedelta(seconds=lease_seconds)
    task.heartbeat_at = leased_at
    task.attempt_count += 1
    task.last_error_code = None
    task.last_error_message = None
    task.next_retry_at = None
    if task.started_at is None:
        task.started_at = leased_at

    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def mark_task_running(
    session: Session,
    *,
    task_id: str,
    worker_id: str,
    now: datetime | None = None,
) -> Task | None:
    running_at = now or utc_now()
    task = session.get(Task, task_id)
    if task is None or task.lease_owner != worker_id or task.status != TaskStatus.LEASED:
        return None

    task.status = TaskStatus.RUNNING
    task.heartbeat_at = running_at
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def heartbeat_task(
    session: Session,
    *,
    task_id: str,
    worker_id: str,
    lease_seconds: int = 300,
    now: datetime | None = None,
) -> bool:
    heartbeat_at = now or utc_now()
    task = session.get(Task, task_id)
    if task is None or task.lease_owner != worker_id:
        return False
    if task.status not in {TaskStatus.LEASED, TaskStatus.RUNNING}:
        return False

    task.heartbeat_at = heartbeat_at
    task.lease_expires_at = heartbeat_at + timedelta(seconds=lease_seconds)
    session.add(task)
    session.commit()
    return True


def complete_task(
    session: Session,
    *,
    task_id: str,
    worker_id: str,
    output_refs: list[str] | None = None,
    now: datetime | None = None,
) -> TaskAttempt | None:
    finished_at = now or utc_now()
    task = session.get(Task, task_id)
    if task is None or task.lease_owner != worker_id:
        return None
    if task.status not in {TaskStatus.LEASED, TaskStatus.RUNNING}:
        return None

    task.status = TaskStatus.SUCCEEDED
    task.finished_at = finished_at
    task.lease_owner = None
    task.lease_expires_at = None
    task.heartbeat_at = None

    attempt = TaskAttempt(
        id=uuid4().hex,
        task_id=task.id,
        attempt_number=task.attempt_count,
        worker_id=worker_id,
        started_at=task.started_at or finished_at,
        finished_at=finished_at,
        status=TaskAttemptStatus.SUCCEEDED,
        output_refs_json=_json_list(output_refs),
    )
    session.add(task)
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return attempt


def fail_task(
    session: Session,
    *,
    task_id: str,
    worker_id: str,
    error_code: str,
    error_message: str,
    retryable: bool = True,
    base_backoff_seconds: int = 60,
    max_backoff_seconds: int = 3600,
    jitter_seconds: int = 5,
    now: datetime | None = None,
) -> TaskAttempt | None:
    failed_at = now or utc_now()
    task = session.get(Task, task_id)
    if task is None or task.lease_owner != worker_id:
        return None
    if task.status not in {TaskStatus.LEASED, TaskStatus.RUNNING}:
        return None

    should_retry = retryable and task.attempt_count < task.max_attempts
    task.status = TaskStatus.FAILED if should_retry else TaskStatus.DEAD_LETTER
    task.finished_at = failed_at if not should_retry else None
    task.lease_owner = None
    task.lease_expires_at = None
    task.heartbeat_at = None
    task.last_error_code = error_code
    task.last_error_message = error_message
    if should_retry:
        retry_delay = _retry_delay_seconds(
            task.attempt_count,
            base_seconds=base_backoff_seconds,
            max_seconds=max_backoff_seconds,
            jitter_seconds=jitter_seconds,
            jitter_key=task.id,
        )
        task.next_retry_at = failed_at + timedelta(seconds=retry_delay)
    else:
        task.next_retry_at = None

    attempt = TaskAttempt(
        id=uuid4().hex,
        task_id=task.id,
        attempt_number=task.attempt_count,
        worker_id=worker_id,
        started_at=task.started_at or failed_at,
        finished_at=failed_at,
        status=TaskAttemptStatus.FAILED,
        error_code=error_code,
        error_message=error_message,
    )
    session.add(task)
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return attempt
