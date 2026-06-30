import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from sqlmodel import Session, col, select

from job_intel.db.models import (
    ExpansionBudget,
    ExpansionBudgetStatus,
    ExpansionTask,
    ExpansionTaskStatus,
    ExpansionType,
    PriorityTier,
    StopReason,
    utc_now,
)


@dataclass(frozen=True)
class BudgetDelta:
    tasks: int = 0
    llm_calls: int = 0
    llm_tokens: int = 0
    archive_bytes: int = 0
    network_requests: int = 0


@dataclass(frozen=True)
class BudgetCheck:
    allowed: bool
    stop_reason: StopReason | None = None


def _source_caps(budget: ExpansionBudget) -> dict[str, int]:
    parsed = json.loads(budget.max_tasks_per_source_json or "{}")
    if not isinstance(parsed, dict):
        return {}
    return {str(key): int(value) for key, value in parsed.items()}


def _source_task_count(session: Session, *, budget_id: str, source_id: str) -> int:
    pattern = f'%"{source_id}"%'
    return len(
        session.exec(
            select(ExpansionTask).where(
                ExpansionTask.budget_id == budget_id,
                col(ExpansionTask.target_source_ids_json).like(pattern),
            )
        ).all()
    )


def check_budget(
    session: Session,
    *,
    budget: ExpansionBudget,
    depth: int,
    parent_fanout_count: int,
    target_source_ids: list[str],
    delta: BudgetDelta | None = None,
    now: datetime | None = None,
) -> BudgetCheck:
    checked_at = now or utc_now()
    requested = delta or BudgetDelta(tasks=1)

    if budget.status != ExpansionBudgetStatus.ACTIVE:
        return BudgetCheck(allowed=False, stop_reason=StopReason.BUDGET_EXHAUSTED)
    if _as_utc_aware(budget.expires_at) <= _as_utc_aware(checked_at):
        budget.status = ExpansionBudgetStatus.EXPIRED
        session.add(budget)
        session.commit()
        return BudgetCheck(allowed=False, stop_reason=StopReason.BUDGET_EXHAUSTED)
    if depth > budget.max_depth:
        return BudgetCheck(allowed=False, stop_reason=StopReason.DEPTH_LIMIT)
    if parent_fanout_count >= budget.max_fanout_per_node:
        return BudgetCheck(allowed=False, stop_reason=StopReason.FANOUT_LIMIT)
    if budget.used_tasks + requested.tasks > budget.max_total_tasks:
        return BudgetCheck(allowed=False, stop_reason=StopReason.BUDGET_EXHAUSTED)
    if budget.used_llm_calls + requested.llm_calls > budget.max_llm_calls:
        return BudgetCheck(allowed=False, stop_reason=StopReason.BUDGET_EXHAUSTED)
    if budget.used_llm_tokens + requested.llm_tokens > budget.max_llm_tokens:
        return BudgetCheck(allowed=False, stop_reason=StopReason.BUDGET_EXHAUSTED)
    if budget.used_archive_bytes + requested.archive_bytes > budget.max_archive_bytes:
        return BudgetCheck(allowed=False, stop_reason=StopReason.BUDGET_EXHAUSTED)
    if budget.used_network_requests + requested.network_requests > budget.max_network_requests:
        return BudgetCheck(allowed=False, stop_reason=StopReason.BUDGET_EXHAUSTED)

    caps = _source_caps(budget)
    for source_id in target_source_ids:
        source_cap = caps.get(source_id)
        if source_cap is None:
            continue
        if _source_task_count(session, budget_id=budget.id, source_id=source_id) >= source_cap:
            return BudgetCheck(allowed=False, stop_reason=StopReason.FANOUT_LIMIT)

    return BudgetCheck(allowed=True)


def consume_budget(
    session: Session,
    *,
    budget: ExpansionBudget,
    delta: BudgetDelta,
) -> ExpansionBudget:
    budget.used_tasks += delta.tasks
    budget.used_llm_calls += delta.llm_calls
    budget.used_llm_tokens += delta.llm_tokens
    budget.used_archive_bytes += delta.archive_bytes
    budget.used_network_requests += delta.network_requests
    if budget.used_tasks >= budget.max_total_tasks:
        budget.status = ExpansionBudgetStatus.EXHAUSTED
    session.add(budget)
    session.commit()
    session.refresh(budget)
    return budget


def create_expansion_task(
    session: Session,
    *,
    budget: ExpansionBudget,
    root_id: str,
    parent_item_id: str,
    depth: int,
    expansion_type: ExpansionType,
    reason: str,
    dedupe_key: str,
    target_source_ids: list[str],
    parent_task_id: str | None = None,
    query_text: str | None = None,
    priority_tier: PriorityTier = PriorityTier.P2,
    delta: BudgetDelta | None = None,
    now: datetime | None = None,
) -> ExpansionTask:
    existing = session.exec(
        select(ExpansionTask).where(ExpansionTask.dedupe_key == dedupe_key)
    ).one_or_none()
    if existing is not None:
        existing.stop_reason = StopReason.DEDUPE_HIT
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing

    parent_fanout_count = len(
        session.exec(
            select(ExpansionTask).where(
                ExpansionTask.budget_id == budget.id,
                ExpansionTask.parent_item_id == parent_item_id,
            )
        ).all()
    )
    requested = delta or BudgetDelta(tasks=1)
    budget_check = check_budget(
        session,
        budget=budget,
        depth=depth,
        parent_fanout_count=parent_fanout_count,
        target_source_ids=target_source_ids,
        delta=requested,
        now=now,
    )
    stop_reason = budget_check.stop_reason
    status = ExpansionTaskStatus.PENDING if budget_check.allowed else ExpansionTaskStatus.CANCELLED
    task = ExpansionTask(
        id=uuid4().hex,
        root_id=root_id,
        parent_item_id=parent_item_id,
        parent_task_id=parent_task_id,
        budget_id=budget.id,
        depth=depth,
        expansion_type=expansion_type,
        query_text=query_text,
        target_source_ids_json=json.dumps(target_source_ids),
        priority_tier=priority_tier,
        status=status,
        reason=reason,
        dedupe_key=dedupe_key,
        stop_reason=stop_reason,
    )
    session.add(task)
    if budget_check.allowed:
        consume_budget(session, budget=budget, delta=requested)
    else:
        session.commit()
    session.refresh(task)
    return task


def _as_utc_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def create_stopped_expansion_task(
    session: Session,
    *,
    budget: ExpansionBudget,
    root_id: str,
    parent_item_id: str,
    depth: int,
    expansion_type: ExpansionType,
    reason: str,
    dedupe_key: str,
    target_source_ids: list[str],
    stop_reason: StopReason,
    parent_task_id: str | None = None,
    query_text: str | None = None,
    priority_tier: PriorityTier = PriorityTier.P3,
) -> ExpansionTask:
    existing = session.exec(
        select(ExpansionTask).where(ExpansionTask.dedupe_key == dedupe_key)
    ).one_or_none()
    if existing is not None:
        existing.stop_reason = StopReason.DEDUPE_HIT
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing

    task = ExpansionTask(
        id=uuid4().hex,
        root_id=root_id,
        parent_item_id=parent_item_id,
        parent_task_id=parent_task_id,
        budget_id=budget.id,
        depth=depth,
        expansion_type=expansion_type,
        query_text=query_text,
        target_source_ids_json=json.dumps(target_source_ids),
        priority_tier=priority_tier,
        status=ExpansionTaskStatus.CANCELLED,
        reason=reason,
        dedupe_key=dedupe_key,
        stop_reason=stop_reason,
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    return task
