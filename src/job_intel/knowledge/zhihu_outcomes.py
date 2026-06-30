import json
from dataclasses import dataclass

from sqlmodel import Session, col, select

from job_intel.classification.technical_domains import classify_technical_domains
from job_intel.db.models import (
    Candidate,
    Confidence,
    DiscoveryResult,
    Level,
    PriorityTier,
    ReviewState,
)
from job_intel.knowledge.prep import (
    PrepOutcomeBundle,
    create_minimal_prep_outcome,
    create_target_profile,
)
from job_intel.scoring.rating import (
    Judgment,
    PriorityDecision,
    RatingBundle,
    derive_priority,
    rating_bundle_to_json,
)

DEFAULT_ZHIHU_TARGET_PROFILE_ID = "profile-ai-agent-go-backend"


@dataclass(frozen=True)
class ZhihuCandidateOutcome:
    candidate: Candidate
    discovery_result: DiscoveryResult
    rating_bundle: RatingBundle
    priority_decision: PriorityDecision
    prep_outcome: PrepOutcomeBundle | None = None


@dataclass(frozen=True)
class ZhihuSignal:
    source_roles: list[str]
    evidence_types: list[str]
    question_domains: list[str]
    target_domains: list[str]
    gap_title: str | None = None
    task_title: str | None = None
    expected_output: str | None = None
    question_topic: str | None = None
    root_question: str | None = None


def evaluate_zhihu_candidates(session: Session) -> list[ZhihuCandidateOutcome]:
    candidates = session.exec(
        select(Candidate)
        .join(DiscoveryResult)
        .where(DiscoveryResult.source_id == "zhihu")
        .order_by(col(Candidate.created_at))
    ).all()
    return [
        evaluate_zhihu_candidate(session, candidate_id=candidate.id) for candidate in candidates
    ]


def evaluate_zhihu_candidate(session: Session, *, candidate_id: str) -> ZhihuCandidateOutcome:
    candidate = session.get(Candidate, candidate_id)
    if candidate is None:
        msg = f"candidate not found: {candidate_id}"
        raise ValueError(msg)
    discovery = session.get(DiscoveryResult, candidate.discovery_result_id)
    if discovery is None:
        msg = f"discovery result not found: {candidate.discovery_result_id}"
        raise ValueError(msg)
    if discovery.source_id != "zhihu":
        msg = f"candidate is not from zhihu: {candidate_id}"
        raise ValueError(msg)

    signal = classify_zhihu_discovery(discovery)
    rating = build_zhihu_rating_bundle(discovery, signal)
    decision = derive_priority(rating)

    candidate.rating_json = rating_bundle_to_json(rating)
    candidate.priority_tier = decision.priority_tier
    candidate.next_action = decision.next_action
    candidate.source_role_json = _json_dump(signal.source_roles)
    candidate.evidence_type_json = _json_dump(signal.evidence_types)
    candidate.question_domains_json = _json_dump(signal.question_domains)
    candidate.target_domains_json = _json_dump(signal.target_domains)
    session.add(candidate)
    session.commit()
    session.refresh(candidate)

    prep_outcome = None
    if decision.priority_tier in {PriorityTier.P0, PriorityTier.P1} and signal.gap_title:
        profile = create_target_profile(
            session,
            profile_id=DEFAULT_ZHIHU_TARGET_PROFILE_ID,
            name="AI Agent / Go backend interview prep",
            target_roles=["AI application engineer", "Go backend engineer"],
            target_companies=["ByteDance", "TikTok Shop"],
            target_domains=[
                "ai_agent",
                "go_backend",
                "distributed_systems",
                "risk_control",
                "performance",
            ],
            priority_question_domains=[
                "面试到底问什么",
                "候选人如何准备和复盘",
                "真实工作里遇到什么具体问题",
            ],
        )
        evidence_ref = f"{discovery.id}#snippet"
        prep_outcome = create_minimal_prep_outcome(
            session,
            target_profile=profile,
            source_item_id=candidate.id,
            evidence_ref=evidence_ref,
            gap_title=signal.gap_title,
            task_title=signal.task_title or f"Read and summarize {discovery.title}",
            expected_output=signal.expected_output
            or "A short note with interview signals, preparation gaps, and follow-up questions.",
            question_topic=signal.question_topic,
            root_question=signal.root_question,
        )

    return ZhihuCandidateOutcome(
        candidate=candidate,
        discovery_result=discovery,
        rating_bundle=rating,
        priority_decision=decision,
        prep_outcome=prep_outcome,
    )


def classify_zhihu_discovery(discovery: DiscoveryResult) -> ZhihuSignal:
    text = f"{discovery.title} {discovery.snippet}".lower()
    source_roles = ["engineer"]
    evidence_types = ["technical_judgment"]
    question_domains = ["真实工作里遇到什么具体问题"]
    target_domains = ["go_backend", "distributed_systems"]
    gap_title: str | None = None
    task_title: str | None = None
    expected_output: str | None = None
    question_topic: str | None = None
    root_question: str | None = None

    if _contains_any(text, ["训练营", "付费", "扫码", "社群", "限时优惠", "保证 offer"]):
        return ZhihuSignal(
            source_roles=["training_marketer"],
            evidence_types=["marketing_content"],
            question_domains=[],
            target_domains=[],
        )

    if _contains_any(text, ["面试", "复盘", "追问", "问什么"]):
        source_roles = ["candidate"]
        evidence_types = ["first_hand_interview", "successful_interview_review"]
        question_domains = ["面试到底问什么", "候选人如何准备和复盘"]
        gap_title = f"Extract interview signals from {discovery.title}"
        task_title = f"Summarize interview questions from {discovery.title}"
        expected_output = "Question list, follow-up chain, tested skill, and prep action."
        question_topic = _topic_from_text(text)
        root_question = _root_question_for_topic(question_topic)

    if _contains_any(text, ["agent", "rag", "工具调用", "eval", "评测"]):
        target_domains = classify_technical_domains(
            text,
            existing=["ai_agent", "agent_eval", "tool_calling"],
        )
        question_domains = list(dict.fromkeys([*question_domains, "真实工作里遇到什么具体问题"]))
        gap_title = gap_title or "AI Agent evaluation and tool-calling failure modes"
        task_title = task_title or "Summarize AI Agent evaluation failure modes"
        expected_output = expected_output or (
            "A note covering failure modes, metrics, debugging signals, and interview questions."
        )
        question_topic = question_topic or "AI Agent evaluation"
        root_question = root_question or "How do you evaluate an Agent workflow in production?"

    if _contains_any(text, ["go", "runtime", "gc", "pprof", "项目深挖"]):
        source_roles = ["engineer"]
        evidence_types = ["architecture_article", "technical_judgment"]
        question_domains = ["真实工作里遇到什么具体问题", "面试到底问什么"]
        target_domains = classify_technical_domains(
            text,
            existing=["go_backend", "performance", "production_debugging"],
        )
        gap_title = "Go runtime, profiling, and project deep-dive evidence"
        task_title = f"Build a Go performance deep-dive note from {discovery.title}"
        expected_output = "Runtime/GC/pprof mechanisms, diagnosis steps, and interview follow-ups."
        question_topic = "Go runtime and performance"
        root_question = "How do you diagnose Go runtime or performance issues?"

    return ZhihuSignal(
        source_roles=source_roles,
        evidence_types=evidence_types,
        question_domains=question_domains,
        target_domains=classify_technical_domains(text, existing=target_domains),
        gap_title=gap_title,
        task_title=task_title,
        expected_output=expected_output,
        question_topic=question_topic,
        root_question=root_question,
    )


def build_zhihu_rating_bundle(
    discovery: DiscoveryResult,
    signal: ZhihuSignal | None = None,
) -> RatingBundle:
    resolved_signal = signal or classify_zhihu_discovery(discovery)
    text = f"{discovery.title} {discovery.snippet}"
    evidence = [text.strip() or discovery.canonical_url]

    if "marketing_content" in resolved_signal.evidence_types:
        return RatingBundle(
            relevance=_judgment(Level.LOW, "marketing-like Zhihu item", evidence, Confidence.HIGH),
            evidence_quality=_judgment(Level.LOW, "promotional content", evidence, Confidence.HIGH),
            interview_value=_judgment(Level.LOW, "no concrete interview evidence", evidence),
            learning_value=_judgment(Level.LOW, "generic material claim", evidence),
            work_value=_judgment(Level.NONE, "no real engineering evidence", evidence),
            technical_depth=_judgment(Level.NONE, "no technical mechanism", evidence),
            freshness=_judgment(Level.MEDIUM, "freshness unknown", evidence, Confidence.LOW),
            expansion_value=_judgment(Level.NONE, "do not expand marketing content", evidence),
            noise_risk=_judgment(Level.HIGH, "training ad or paid community pattern", evidence),
        )

    relevance = Level.HIGH if resolved_signal.target_domains else Level.MEDIUM
    high_evidence_types = {
        "first_hand_interview",
        "architecture_article",
        "technical_judgment",
    }
    evidence_quality = (
        Level.HIGH
        if high_evidence_types & set(resolved_signal.evidence_types)
        else Level.MEDIUM
    )
    interview_value = (
        Level.CRITICAL if "first_hand_interview" in resolved_signal.evidence_types else Level.MEDIUM
    )
    learning_value = Level.HIGH if "candidate" in resolved_signal.source_roles else Level.MEDIUM
    work_value = (
        Level.HIGH
        if set(resolved_signal.target_domains)
        & {"ai_agent", "go_backend", "performance", "production_debugging"}
        else Level.MEDIUM
    )
    technical_depth = (
        Level.HIGH
        if set(resolved_signal.target_domains)
        & {"ai_agent", "go_backend", "performance", "production_debugging"}
        else Level.MEDIUM
    )
    expansion_value = Level.HIGH if work_value == Level.HIGH else Level.MEDIUM

    return RatingBundle(
        relevance=_judgment(relevance, "matches target role/domain", evidence),
        evidence_quality=_judgment(
            evidence_quality,
            "source role and content shape are useful",
            evidence,
        ),
        interview_value=_judgment(interview_value, "contains interview/prep signals", evidence),
        learning_value=_judgment(learning_value, "can produce preparation tasks", evidence),
        work_value=_judgment(work_value, "connects to engineering practice", evidence),
        technical_depth=_judgment(technical_depth, "mentions concrete technical topics", evidence),
        freshness=_judgment(Level.MEDIUM, "timestamp may be useful but not decisive", evidence),
        expansion_value=_judgment(expansion_value, "can expand by topic/company/author", evidence),
        noise_risk=_judgment(Level.LOW, "no strong marketing or copy-paste pattern", evidence),
    )


def _judgment(
    level: Level,
    reason: str,
    evidence: list[str],
    confidence: Confidence = Confidence.MEDIUM,
) -> Judgment:
    return Judgment(
        level=level,
        reason=reason,
        evidence_spans=evidence,
        confidence=confidence,
        review_state=ReviewState.AUTO,
    )


def _contains_any(text: str, needles: list[str]) -> bool:
    return any(needle.lower() in text for needle in needles)


def _topic_from_text(text: str) -> str:
    if _contains_any(text, ["agent", "rag", "eval", "工具调用"]):
        return "AI Agent evaluation"
    if _contains_any(text, ["go", "runtime", "gc", "pprof"]):
        return "Go runtime and performance"
    return "Interview deep dive"


def _root_question_for_topic(topic: str) -> str:
    if topic == "AI Agent evaluation":
        return "How do you evaluate an Agent workflow in production?"
    if topic == "Go runtime and performance":
        return "How do you diagnose Go runtime or performance issues?"
    return "What follow-up questions reveal real project depth?"


def _json_dump(values: list[str]) -> str:
    return json.dumps(values, ensure_ascii=False)
