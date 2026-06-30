import json
from datetime import datetime, timedelta
from pathlib import Path

from sqlmodel import Session

from job_intel.db.models import (
    ExpansionBudget,
    ExpansionTaskStatus,
    PriorityTier,
    StopReason,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.github_detail import (
    GitHubDetailExtraction,
    extract_github_issue_detail,
)
from job_intel.knowledge.github_evidence_chain import (
    create_github_evidence_chain_expansions,
)

FIXTURE_DIR = Path("tests/fixtures/json/github")
NOW = datetime(2026, 6, 30, 5, 0)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'github-evidence.db'}")
    init_db(engine)
    return Session(engine)


def make_budget(**overrides: object) -> ExpansionBudget:
    values = {
        "id": "budget-github",
        "root_id": "root-github",
        "max_depth": 2,
        "max_fanout_per_node": 4,
        "max_total_tasks": 4,
        "max_tasks_per_source_json": "{}",
        "max_wall_clock_seconds": 3600,
        "max_llm_calls": 0,
        "max_llm_tokens": 0,
        "max_archive_bytes": 4096,
        "max_network_requests": 4,
        "expires_at": NOW + timedelta(hours=1),
    }
    values.update(overrides)
    return ExpansionBudget(**values)


def test_github_evidence_chain_creates_pr_release_and_neighbor_tasks(tmp_path: Path) -> None:
    payload = json.loads((FIXTURE_DIR / "issue_detail_sample.json").read_text("utf-8"))
    detail = extract_github_issue_detail(payload)
    with build_session(tmp_path) as session:
        budget = make_budget()
        session.add(budget)
        session.commit()

        outcome = create_github_evidence_chain_expansions(
            session,
            detail=detail,
            budget=budget,
            root_id="root-github",
            parent_item_id="candidate-321",
            evidence_prefix="github-detail-321",
            now=NOW,
        )
        session.refresh(budget)
        expansion_types = [task.expansion_type for task in outcome.tasks]
        statuses = [task.status for task in outcome.tasks]
        query_texts = [task.query_text for task in outcome.tasks]
        first_priority = outcome.tasks[0].priority_tier
        used_tasks = budget.used_tasks
        used_network_requests = budget.used_network_requests

    assert expansion_types == [
        "repo_issue",
        "followup",
        "repo_issue",
    ]
    assert statuses == [
        ExpansionTaskStatus.PENDING,
        ExpansionTaskStatus.PENDING,
        ExpansionTaskStatus.PENDING,
    ]
    assert query_texts == [
        "repo:langchain-ai/langgraph is:pr 456",
        "repo:langchain-ai/langgraph v0.2.1",
        "repo:langchain-ai/langgraph trace debugging production",
    ]
    assert first_priority == PriorityTier.P1
    assert used_tasks == 3
    assert used_network_requests == 3


def test_github_evidence_chain_records_low_marginal_value_stop(tmp_path: Path) -> None:
    detail = GitHubDetailExtraction(
        item_type="issue",
        title="Question about setup",
        canonical_url="https://github.com/example/repo/issues/1",
        repository="example/repo",
        number=1,
        author="new-user",
        clean_text="How do I configure this locally?",
        maintainer_comments=[],
        workarounds=[],
        linked_prs=[],
        evidence_types=["framework_pain_point"],
    )
    with build_session(tmp_path) as session:
        budget = make_budget()
        session.add(budget)
        session.commit()

        outcome = create_github_evidence_chain_expansions(
            session,
            detail=detail,
            budget=budget,
            root_id="root-github",
            parent_item_id="candidate-low",
            evidence_prefix="github-low",
            now=NOW,
        )
        session.refresh(budget)
        task_count = len(outcome.tasks)
        task_status = outcome.tasks[0].status
        task_stop_reason = outcome.tasks[0].stop_reason
        task_priority = outcome.tasks[0].priority_tier
        used_tasks = budget.used_tasks
        used_network_requests = budget.used_network_requests

    assert task_count == 1
    assert task_status == ExpansionTaskStatus.CANCELLED
    assert task_stop_reason == StopReason.LOW_MARGINAL_VALUE
    assert task_priority == PriorityTier.P4
    assert used_tasks == 0
    assert used_network_requests == 0


def test_github_evidence_chain_respects_budget_limit(tmp_path: Path) -> None:
    payload = json.loads((FIXTURE_DIR / "issue_detail_sample.json").read_text("utf-8"))
    detail = extract_github_issue_detail(payload)
    with build_session(tmp_path) as session:
        budget = make_budget(max_total_tasks=1, max_network_requests=1)
        session.add(budget)
        session.commit()

        outcome = create_github_evidence_chain_expansions(
            session,
            detail=detail,
            budget=budget,
            root_id="root-github",
            parent_item_id="candidate-321",
            evidence_prefix="github-detail-321",
            now=NOW,
        )
        first_status = outcome.tasks[0].status
        stop_reasons = [task.stop_reason for task in outcome.tasks[1:]]

    assert first_status == ExpansionTaskStatus.PENDING
    assert stop_reasons == [
        StopReason.BUDGET_EXHAUSTED,
        StopReason.BUDGET_EXHAUSTED,
    ]


def test_github_evidence_chain_dedupes_repeated_tasks(tmp_path: Path) -> None:
    payload = json.loads((FIXTURE_DIR / "issue_detail_sample.json").read_text("utf-8"))
    detail = extract_github_issue_detail(payload)
    with build_session(tmp_path) as session:
        budget = make_budget()
        session.add(budget)
        session.commit()

        first = create_github_evidence_chain_expansions(
            session,
            detail=detail,
            budget=budget,
            root_id="root-github",
            parent_item_id="candidate-321",
            evidence_prefix="github-detail-321",
            now=NOW,
        )
        second = create_github_evidence_chain_expansions(
            session,
            detail=detail,
            budget=budget,
            root_id="root-github",
            parent_item_id="candidate-321",
            evidence_prefix="github-detail-321",
            now=NOW,
        )
        first_ids = [task.id for task in first.tasks]
        second_ids = [task.id for task in second.tasks]
        second_stop_reasons = {task.stop_reason for task in second.tasks}

    assert second_ids == first_ids
    assert second_stop_reasons == {StopReason.DEDUPE_HIT}
