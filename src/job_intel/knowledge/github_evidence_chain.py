from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session

from job_intel.db.models import (
    ExpansionBudget,
    ExpansionTask,
    ExpansionType,
    PriorityTier,
    StopReason,
)
from job_intel.extraction.github_detail import GitHubDetailExtraction
from job_intel.scheduler.expansion_budget import (
    BudgetDelta,
    create_expansion_task,
    create_stopped_expansion_task,
)

GITHUB_SOURCE_ID = "github"


@dataclass(frozen=True)
class GitHubEvidenceExpansionOutcome:
    tasks: list[ExpansionTask]

    @property
    def pending_tasks(self) -> list[ExpansionTask]:
        return [task for task in self.tasks if task.stop_reason is None]


def create_github_evidence_chain_expansions(
    session: Session,
    *,
    detail: GitHubDetailExtraction,
    budget: ExpansionBudget,
    root_id: str,
    parent_item_id: str,
    evidence_prefix: str,
    depth: int = 1,
    parent_task_id: str | None = None,
    now: datetime | None = None,
) -> GitHubEvidenceExpansionOutcome:
    if not _has_evidence_chain_value(detail):
        stopped = create_stopped_expansion_task(
            session,
            budget=budget,
            root_id=root_id,
            parent_item_id=parent_item_id,
            parent_task_id=parent_task_id,
            depth=depth,
            expansion_type=ExpansionType.FOLLOWUP,
            reason=(
                "GitHub detail has no maintainer, PR, release, workaround, "
                "or production evidence"
            ),
            dedupe_key=f"github:{evidence_prefix}:low-marginal-value",
            target_source_ids=[GITHUB_SOURCE_ID],
            stop_reason=StopReason.LOW_MARGINAL_VALUE,
            priority_tier=PriorityTier.P4,
        )
        return GitHubEvidenceExpansionOutcome(tasks=[stopped])

    tasks: list[ExpansionTask] = []
    if detail.repository:
        for pr_ref in detail.linked_prs:
            pr_number = pr_ref.lstrip("#")
            tasks.append(
                create_expansion_task(
                    session,
                    budget=budget,
                    root_id=root_id,
                    parent_item_id=parent_item_id,
                    parent_task_id=parent_task_id,
                    depth=depth,
                    expansion_type=ExpansionType.REPO_ISSUE,
                    reason=(
                        f"Fetch linked GitHub PR {pr_ref} for evidence chain "
                        f"from {detail.title}"
                    ),
                    dedupe_key=f"github:{detail.repository}:pr:{pr_number}",
                    target_source_ids=[GITHUB_SOURCE_ID],
                    query_text=f"repo:{detail.repository} is:pr {pr_number}",
                    priority_tier=PriorityTier.P1,
                    delta=BudgetDelta(tasks=1, network_requests=1),
                    now=now,
                )
            )

    for release_ref in _release_refs(detail):
        query = _release_query(detail, release_ref)
        tasks.append(
            create_expansion_task(
                session,
                budget=budget,
                root_id=root_id,
                parent_item_id=parent_item_id,
                parent_task_id=parent_task_id,
                depth=depth,
                expansion_type=ExpansionType.FOLLOWUP,
                reason=f"Verify release evidence {release_ref} mentioned by GitHub maintainers",
                dedupe_key=f"github:{detail.repository or 'unknown'}:release:{release_ref.lower()}",
                target_source_ids=[GITHUB_SOURCE_ID],
                query_text=query,
                priority_tier=PriorityTier.P2,
                delta=BudgetDelta(tasks=1, network_requests=1),
                now=now,
            )
        )

    if "production_symptom" in detail.evidence_types and detail.repository:
        topic = _production_topic(detail)
        tasks.append(
            create_expansion_task(
                session,
                budget=budget,
                root_id=root_id,
                parent_item_id=parent_item_id,
                parent_task_id=parent_task_id,
                depth=depth,
                expansion_type=ExpansionType.REPO_ISSUE,
                reason=f"Find neighboring production issue evidence for {topic}",
                dedupe_key=f"github:{detail.repository}:production-neighbor:{_slug(topic)}",
                target_source_ids=[GITHUB_SOURCE_ID],
                query_text=f"repo:{detail.repository} {topic}",
                priority_tier=PriorityTier.P2,
                delta=BudgetDelta(tasks=1, network_requests=1),
                now=now,
            )
        )

    return GitHubEvidenceExpansionOutcome(tasks=tasks)


def _has_evidence_chain_value(detail: GitHubDetailExtraction) -> bool:
    return any(
        (
            detail.maintainer_comments,
            detail.workarounds,
            detail.linked_prs,
            _release_refs(detail),
            "production_symptom" in detail.evidence_types,
        )
    )


def _release_refs(detail: GitHubDetailExtraction) -> list[str]:
    refs: list[str] = []
    tokens = detail.clean_text.split() + " ".join(detail.maintainer_comments).split()
    for token in tokens:
        clean_token = token.lower().strip(".,;:)")
        version = clean_token.lstrip("v")
        if (
            clean_token.startswith("v")
            and version.count(".") in {1, 2}
            and all(part.isdigit() for part in version.split("."))
            and clean_token not in refs
        ):
            refs.append(clean_token)
    return refs


def _release_query(detail: GitHubDetailExtraction, release_ref: str) -> str:
    clean_ref = release_ref.strip(".,;:)")
    if detail.repository:
        return f"repo:{detail.repository} {clean_ref}"
    return clean_ref


def _production_topic(detail: GitHubDetailExtraction) -> str:
    lowered = detail.clean_text.lower()
    if "trace" in lowered:
        return "trace debugging production"
    if "latency" in lowered:
        return "latency production"
    if "metrics" in lowered:
        return "metrics dashboard production"
    return "production debugging"


def _slug(value: str) -> str:
    return "-".join(value.lower().split())
