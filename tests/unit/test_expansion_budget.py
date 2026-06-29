import json
from datetime import datetime, timedelta
from pathlib import Path

from sqlmodel import Session

from job_intel.db.models import (
    ExpansionBudget,
    ExpansionBudgetStatus,
    ExpansionTaskStatus,
    ExpansionType,
    StopReason,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.scheduler.expansion_budget import (
    BudgetDelta,
    check_budget,
    create_expansion_task,
)

NOW = datetime(2026, 6, 30, 2, 30)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'budget.db'}")
    init_db(engine)
    return Session(engine)


def make_budget(**overrides: object) -> ExpansionBudget:
    values = {
        "id": "budget-1",
        "root_id": "root-1",
        "max_depth": 2,
        "max_fanout_per_node": 2,
        "max_total_tasks": 3,
        "max_tasks_per_source_json": json.dumps({"github": 1}),
        "max_wall_clock_seconds": 3600,
        "max_llm_calls": 2,
        "max_llm_tokens": 1000,
        "max_archive_bytes": 4096,
        "max_network_requests": 3,
        "expires_at": NOW + timedelta(hours=1),
    }
    values.update(overrides)
    return ExpansionBudget(**values)


def test_create_expansion_task_consumes_budget(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        budget = make_budget()
        session.add(budget)
        session.commit()

        task = create_expansion_task(
            session,
            budget=budget,
            root_id="root-1",
            parent_item_id="item-1",
            depth=1,
            expansion_type=ExpansionType.REPO_ISSUE,
            reason="P1 maintainer discussion",
            dedupe_key="repo:issue:1",
            target_source_ids=["github"],
            delta=BudgetDelta(tasks=1, network_requests=1, archive_bytes=128),
            now=NOW,
        )
        session.refresh(budget)

    assert task.status == ExpansionTaskStatus.PENDING
    assert task.stop_reason is None
    assert budget.used_tasks == 1
    assert budget.used_network_requests == 1
    assert budget.used_archive_bytes == 128


def test_depth_limit_creates_cancelled_task_with_stop_reason(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        budget = make_budget()
        session.add(budget)
        session.commit()

        task = create_expansion_task(
            session,
            budget=budget,
            root_id="root-1",
            parent_item_id="item-1",
            depth=3,
            expansion_type=ExpansionType.FOLLOWUP,
            reason="too deep",
            dedupe_key="too-deep",
            target_source_ids=["github"],
            now=NOW,
        )
        session.refresh(budget)

    assert task.status == ExpansionTaskStatus.CANCELLED
    assert task.stop_reason == StopReason.DEPTH_LIMIT
    assert budget.used_tasks == 0


def test_fanout_limit_stops_third_child_for_same_parent(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        budget = make_budget(max_tasks_per_source_json="{}")
        session.add(budget)
        session.commit()
        for index in range(2):
            created = create_expansion_task(
                session,
                budget=budget,
                root_id="root-1",
                parent_item_id="item-1",
                depth=1,
                expansion_type=ExpansionType.SAME_TECH,
                reason="fanout",
                dedupe_key=f"fanout-{index}",
                target_source_ids=["hn"],
                now=NOW,
            )
            assert created.status == ExpansionTaskStatus.PENDING

        stopped = create_expansion_task(
            session,
            budget=budget,
            root_id="root-1",
            parent_item_id="item-1",
            depth=1,
            expansion_type=ExpansionType.SAME_TECH,
            reason="fanout",
            dedupe_key="fanout-2",
            target_source_ids=["hn"],
            now=NOW,
        )

    assert stopped.status == ExpansionTaskStatus.CANCELLED
    assert stopped.stop_reason == StopReason.FANOUT_LIMIT


def test_source_cap_stops_after_source_limit(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        budget = make_budget()
        session.add(budget)
        session.commit()

        first = create_expansion_task(
            session,
            budget=budget,
            root_id="root-1",
            parent_item_id="item-1",
            depth=1,
            expansion_type=ExpansionType.REPO_ISSUE,
            reason="github one",
            dedupe_key="github-one",
            target_source_ids=["github"],
            now=NOW,
        )
        second = create_expansion_task(
            session,
            budget=budget,
            root_id="root-1",
            parent_item_id="item-2",
            depth=1,
            expansion_type=ExpansionType.REPO_ISSUE,
            reason="github two",
            dedupe_key="github-two",
            target_source_ids=["github"],
            now=NOW,
        )
        first_status = first.status
        second_status = second.status
        second_stop_reason = second.stop_reason

    assert first_status == ExpansionTaskStatus.PENDING
    assert second_status == ExpansionTaskStatus.CANCELLED
    assert second_stop_reason == StopReason.FANOUT_LIMIT


def test_budget_exhaustion_stops_resource_overrun(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        budget = make_budget(max_tasks_per_source_json="{}")
        session.add(budget)
        session.commit()

        check = check_budget(
            session,
            budget=budget,
            depth=1,
            parent_fanout_count=0,
            target_source_ids=["hn"],
            delta=BudgetDelta(tasks=1, llm_tokens=1200),
            now=NOW,
        )

    assert check.allowed is False
    assert check.stop_reason == StopReason.BUDGET_EXHAUSTED


def test_duplicate_expansion_task_records_dedupe_stop_reason(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        budget = make_budget(max_tasks_per_source_json="{}")
        session.add(budget)
        session.commit()

        first = create_expansion_task(
            session,
            budget=budget,
            root_id="root-1",
            parent_item_id="item-1",
            depth=1,
            expansion_type=ExpansionType.SAME_AUTHOR,
            reason="same author",
            dedupe_key="same-author",
            target_source_ids=["zhihu"],
            now=NOW,
        )
        duplicate = create_expansion_task(
            session,
            budget=budget,
            root_id="root-1",
            parent_item_id="item-1",
            depth=1,
            expansion_type=ExpansionType.SAME_AUTHOR,
            reason="same author again",
            dedupe_key="same-author",
            target_source_ids=["zhihu"],
            now=NOW,
        )

    assert duplicate.id == first.id
    assert duplicate.stop_reason == StopReason.DEDUPE_HIT


def test_expired_budget_is_marked_expired(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        budget = make_budget(expires_at=NOW - timedelta(seconds=1))
        session.add(budget)
        session.commit()

        check = check_budget(
            session,
            budget=budget,
            depth=1,
            parent_fanout_count=0,
            target_source_ids=[],
            now=NOW,
        )
        session.refresh(budget)

    assert check.allowed is False
    assert check.stop_reason == StopReason.BUDGET_EXHAUSTED
    assert budget.status == ExpansionBudgetStatus.EXPIRED
