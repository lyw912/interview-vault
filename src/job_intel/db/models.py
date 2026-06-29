from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(UTC)


def content_sha256(content: bytes) -> str:
    return sha256(content).hexdigest()


class Level(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReviewState(StrEnum):
    AUTO = "auto"
    USER_CORRECTED = "user_corrected"
    RULE_LOCKED = "rule_locked"


class PriorityTier(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class SourceType(StrEnum):
    WEB_SEARCH = "web_search"
    PLATFORM = "platform"
    API = "api"
    FORUM = "forum"
    GITHUB = "github"
    PAPER = "paper"
    JD = "jd"
    BLOG = "blog"


class AuthMode(StrEnum):
    NONE = "none"
    API_KEY = "api_key"
    COOKIE = "cookie"
    HEADER = "header"
    OAUTH = "oauth"
    BROWSER_SESSION = "browser_session"


class QueryType(StrEnum):
    WEB = "web"
    PLATFORM_INTERNAL = "platform_internal"
    API = "api"
    EXPANSION = "expansion"


class GeneratedBy(StrEnum):
    USER = "user"
    RULE = "rule"
    AGENT = "agent"
    EXPANSION = "expansion"


class CandidateNextAction(StrEnum):
    SKIP = "skip"
    FETCH = "fetch"
    FETCH_COMMENTS = "fetch_comments"
    ARCHIVE_ONLY = "archive_only"
    EXPAND = "expand"
    ASK_USER = "ask_user"


class TaskType(StrEnum):
    SEARCH = "search"
    FETCH_DETAIL = "fetch_detail"
    FETCH_COMMENTS = "fetch_comments"
    EXTRACT = "extract"
    SCORE = "score"
    GENERATE_EXPANSION = "generate_expansion"
    IMPORT_CALIBRATION_DECISION = "import_calibration_decision"
    EXPORT_OBSIDIAN = "export_obsidian"
    MAINTENANCE = "maintenance"


class TaskStatus(StrEnum):
    PENDING = "pending"
    LEASED = "leased"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    DEAD_LETTER = "dead_letter"


class TaskAttemptStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"


class ExpansionBudgetStatus(StrEnum):
    ACTIVE = "active"
    EXHAUSTED = "exhausted"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class ExpansionType(StrEnum):
    SAME_AUTHOR = "same_author"
    SAME_COMPANY = "same_company"
    SAME_TEAM = "same_team"
    SAME_ROLE = "same_role"
    SAME_TECH = "same_tech"
    CITATION = "citation"
    PAPER_CODE = "paper_code"
    REPO_ISSUE = "repo_issue"
    COMMENT_LINK = "comment_link"
    REBUTTAL = "rebuttal"
    FOLLOWUP = "followup"


class ExpansionTaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StopReason(StrEnum):
    BUDGET_EXHAUSTED = "budget_exhausted"
    DEPTH_LIMIT = "depth_limit"
    FANOUT_LIMIT = "fanout_limit"
    DEDUPE_HIT = "dedupe_hit"
    LOW_MARGINAL_VALUE = "low_marginal_value"
    SOURCE_DISABLED = "source_disabled"
    RATE_LIMITED = "rate_limited"
    MANUAL_CANCELLED = "manual_cancelled"
    POLICY_BLOCKED = "policy_blocked"
    ERROR_THRESHOLD = "error_threshold"


class SourceHealthStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DISABLED = "disabled"
    AUTH_REQUIRED = "auth_required"
    RATE_LIMITED = "rate_limited"
    BLOCKED = "blocked"


class ConnectorErrorCode(StrEnum):
    AUTH_REQUIRED = "auth_required"
    COOKIE_EXPIRED = "cookie_expired"
    RATE_LIMITED = "rate_limited"
    BLOCKED_OR_CAPTCHA = "blocked_or_captcha"
    NOT_FOUND = "not_found"
    SERVER_ERROR = "server_error"
    NETWORK_TIMEOUT = "network_timeout"
    PARSE_EMPTY = "parse_empty"
    SCHEMA_CHANGED = "schema_changed"
    PARTIAL_CONTENT = "partial_content"
    UNSUPPORTED = "unsupported"
    POLICY_BLOCKED = "policy_blocked"


class FetchMode(StrEnum):
    API = "api"
    HTTP_COOKIE = "http_cookie"
    HTTP_PUBLIC = "http_public"
    PLAYWRIGHT = "playwright"
    MANUAL_IMPORT = "manual_import"


class SnapshotStatus(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class ArchiveRecordStatus(StrEnum):
    PRESENT = "present"
    ARCHIVE_MISSING = "archive_missing"


class ExtractionConfidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class KnowledgeItemType(StrEnum):
    INTERVIEW_QUESTION = "interview_question"
    JD_MAPPING = "jd_mapping"
    PREP_PATH = "prep_path"
    CAPABILITY_JUDGMENT = "capability_judgment"
    WORK_PROBLEM = "work_problem"
    FRAMEWORK_PAIN_POINT = "framework_pain_point"
    EVIDENCE_CHAIN = "evidence_chain"
    DIGEST_ENTRY = "digest_entry"


class LlmRunPurpose(StrEnum):
    RATING = "rating"
    EXTRACTION = "extraction"
    SUMMARY = "summary"
    EXPANSION = "expansion"
    CALIBRATION_QUESTION = "calibration_question"
    RULE_PROPOSAL = "rule_proposal"


class ValidationStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    QUARANTINED = "quarantined"


class SafetyEventType(StrEnum):
    PROMPT_INJECTION_SUSPECTED = "prompt_injection_suspected"
    PRIVATE_CONTENT_DETECTED = "private_content_detected"
    SCHEMA_VALIDATION_FAILED = "schema_validation_failed"
    UNSAFE_RULE_PROPOSAL = "unsafe_rule_proposal"
    CREDENTIAL_LEAK_ATTEMPT = "credential_leak_attempt"


class SafetyAction(StrEnum):
    IGNORED = "ignored"
    QUARANTINED = "quarantined"
    REDACTED = "redacted"
    BLOCKED = "blocked"
    USER_REVIEW_REQUIRED = "user_review_required"


class FeedbackRuleType(StrEnum):
    PROMOTE = "promote"
    DEMOTE = "demote"
    BLACKLIST = "blacklist"
    WHITELIST = "whitelist"
    REQUIRE_EVIDENCE = "require_evidence"
    CREATE_EXPANSION = "create_expansion"
    HIDE = "hide"


class FeedbackRuleScope(StrEnum):
    SOURCE = "source"
    AUTHOR = "author"
    KEYWORD = "keyword"
    DOMAIN = "domain"
    EVIDENCE_TYPE = "evidence_type"
    SOURCE_ROLE = "source_role"
    PLATFORM_PATTERN = "platform_pattern"


class FeedbackRuleStatus(StrEnum):
    PROPOSED = "proposed"
    ACTIVE = "active"
    DISABLED = "disabled"
    LOCKED = "locked"


class CalibrationSessionStatus(StrEnum):
    PROPOSED = "proposed"
    IN_REVIEW = "in_review"
    IMPORTED = "imported"
    CANCELLED = "cancelled"


class PreferenceEventType(StrEnum):
    PROMOTE = "promote"
    DEMOTE = "demote"
    RECLASSIFY = "reclassify"
    CREATE_RULE = "create_rule"
    REJECT_RULE = "reject_rule"
    CREATE_WEAK_SIGNAL = "create_weak_signal"
    DISABLE_SOURCE = "disable_source"


class PrepGapType(StrEnum):
    KNOWLEDGE = "knowledge"
    CODING = "coding"
    SYSTEM_DESIGN = "system_design"
    PROJECT_DEEP_DIVE = "project_deep_dive"
    BEHAVIOR = "behavior"
    DOMAIN = "domain"
    TOOLING = "tooling"


class PrepGapStatus(StrEnum):
    OPEN = "open"
    PLANNED = "planned"
    PRACTICING = "practicing"
    REVIEWED = "reviewed"
    CLOSED = "closed"
    DEFERRED = "deferred"


class PrepTaskType(StrEnum):
    READ = "read"
    SUMMARIZE = "summarize"
    IMPLEMENT = "implement"
    PRACTICE_QUESTION = "practice_question"
    MOCK_INTERVIEW = "mock_interview"
    PROJECT_STORY = "project_story"
    REVIEW = "review"
    VERIFY = "verify"


class PrepTaskStatus(StrEnum):
    PENDING = "pending"
    DOING = "doing"
    DONE = "done"
    SKIPPED = "skipped"


class InterviewDepthLevel(StrEnum):
    MEMORIZATION = "memorization"
    APPLICATION = "application"
    SOURCE_CODE = "source_code"
    PRODUCTION = "production"
    RESEARCH = "research"


class ReviewStateSimple(StrEnum):
    DRAFT = "draft"
    REVIEWED = "reviewed"
    PRACTICED = "practiced"


class ReviewDifficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class ReviewResult(StrEnum):
    FORGOT = "forgot"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


class ObsidianExportStatus(StrEnum):
    PENDING = "pending"
    EXPORTED = "exported"
    STALE = "stale"
    FAILED = "failed"
    DISABLED = "disabled"


class Source(SQLModel, table=True):
    __tablename__ = "source"

    id: str = Field(primary_key=True)
    name: str
    type: SourceType
    connector: str
    auth_mode: AuthMode = Field(default=AuthMode.NONE)
    default_priority: Level = Field(default=Level.MEDIUM)
    risk_level: Level = Field(default=Level.MEDIUM)
    notes: str = ""


class Query(SQLModel, table=True):
    __tablename__ = "query"

    id: str = Field(primary_key=True)
    source_id: str = Field(index=True, foreign_key="source.id")
    provider: str
    query_text: str
    query_type: QueryType
    target_profile_tags_json: str = "[]"
    created_at: datetime = Field(default_factory=utc_now)
    generated_by: GeneratedBy = Field(default=GeneratedBy.USER)
    parent_item_id: str | None = Field(default=None, index=True)


class Task(SQLModel, table=True):
    __tablename__ = "task"

    id: str = Field(primary_key=True)
    task_type: TaskType = Field(index=True)
    payload_json_path: str | None = None
    payload_json: str = "{}"
    status: TaskStatus = Field(default=TaskStatus.PENDING, index=True)
    priority: int = Field(default=100, index=True)
    idempotency_key: str = Field(index=True, unique=True)
    source_id: str | None = Field(default=None, index=True, foreign_key="source.id")
    root_id: str | None = Field(default=None, index=True)
    parent_task_id: str | None = Field(default=None, index=True, foreign_key="task.id")
    budget_id: str | None = Field(default=None, index=True, foreign_key="expansion_budget.id")
    created_at: datetime = Field(default_factory=utc_now)
    available_at: datetime = Field(default_factory=utc_now, index=True)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    lease_owner: str | None = Field(default=None, index=True)
    lease_expires_at: datetime | None = Field(default=None, index=True)
    heartbeat_at: datetime | None = None
    attempt_count: int = 0
    max_attempts: int = 3
    last_error_code: str | None = Field(default=None, index=True)
    last_error_message: str | None = None
    next_retry_at: datetime | None = Field(default=None, index=True)


class TaskAttempt(SQLModel, table=True):
    __tablename__ = "task_attempt"

    id: str = Field(primary_key=True)
    task_id: str = Field(index=True, foreign_key="task.id")
    attempt_number: int
    worker_id: str = Field(index=True)
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    status: TaskAttemptStatus
    error_code: str | None = Field(default=None, index=True)
    error_message: str | None = None
    output_refs_json: str = "[]"


class ExpansionBudget(SQLModel, table=True):
    __tablename__ = "expansion_budget"

    id: str = Field(primary_key=True)
    root_id: str = Field(index=True)
    max_depth: int
    max_fanout_per_node: int
    max_total_tasks: int
    max_tasks_per_source_json: str = "{}"
    max_wall_clock_seconds: int
    max_llm_calls: int
    max_llm_tokens: int
    max_archive_bytes: int
    max_network_requests: int
    used_tasks: int = 0
    used_llm_calls: int = 0
    used_llm_tokens: int = 0
    used_archive_bytes: int = 0
    used_network_requests: int = 0
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime
    status: ExpansionBudgetStatus = Field(default=ExpansionBudgetStatus.ACTIVE, index=True)


class DiscoveryResult(SQLModel, table=True):
    __tablename__ = "discovery_result"

    id: str = Field(primary_key=True)
    source_id: str = Field(index=True, foreign_key="source.id")
    query_id: str | None = Field(default=None, index=True, foreign_key="query.id")
    platform_item_id: str | None = Field(default=None, index=True)
    canonical_url: str = Field(index=True)
    title: str
    snippet: str = ""
    author: str | None = Field(default=None, index=True)
    published_at: datetime | None = None
    discovered_at: datetime = Field(default_factory=utc_now)
    original_rank: int | None = None
    raw_payload_path: str | None = None


class Candidate(SQLModel, table=True):
    __tablename__ = "candidate"

    id: str = Field(primary_key=True)
    discovery_result_id: str = Field(index=True, foreign_key="discovery_result.id")
    dedupe_key: str = Field(index=True, unique=True)
    source_role_json: str = "[]"
    evidence_type_json: str = "[]"
    question_domains_json: str = "[]"
    target_domains_json: str = "[]"
    priority_tier: PriorityTier = Field(default=PriorityTier.P3, index=True)
    next_action: CandidateNextAction = Field(default=CandidateNextAction.SKIP, index=True)
    rating_json: str = "{}"
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class FetchedSnapshot(SQLModel, table=True):
    __tablename__ = "fetched_snapshot"

    id: str = Field(primary_key=True)
    candidate_id: str = Field(index=True, foreign_key="candidate.id")
    fetch_mode: FetchMode
    fetched_at: datetime = Field(default_factory=utc_now)
    status: SnapshotStatus = Field(index=True)
    raw_html_path: str | None = None
    raw_json_path: str | None = None
    markdown_path: str | None = None
    pdf_paths_json: str = "[]"
    image_paths_json: str = "[]"
    error: str | None = None


class ArchiveRecord(SQLModel, table=True):
    __tablename__ = "archive_record"

    id: str = Field(primary_key=True)
    content_hash: str = Field(index=True, unique=True)
    relative_path: str = Field(index=True, unique=True)
    media_type: str
    size_bytes: int
    status: ArchiveRecordStatus = Field(default=ArchiveRecordStatus.PRESENT, index=True)
    created_at: datetime = Field(default_factory=utc_now)
    missing_checked_at: datetime | None = None


class ExtractedDocument(SQLModel, table=True):
    __tablename__ = "extracted_document"

    id: str = Field(primary_key=True)
    snapshot_id: str = Field(index=True, foreign_key="fetched_snapshot.id")
    title: str
    author: str | None = Field(default=None, index=True)
    source_role_json: str = "[]"
    evidence_type_json: str = "[]"
    clean_text_path: str
    structured_json_path: str
    outbound_links_json: str = "[]"
    entities_json: str = "[]"
    comments_summary: str | None = None
    extraction_confidence: ExtractionConfidence = Field(default=ExtractionConfidence.MEDIUM)


class KnowledgeItem(SQLModel, table=True):
    __tablename__ = "knowledge_item"

    id: str = Field(primary_key=True)
    document_id: str = Field(index=True, foreign_key="extracted_document.id")
    item_type: KnowledgeItemType = Field(index=True)
    question_domains_json: str = "[]"
    target_domains_json: str = "[]"
    title: str
    summary: str
    claims_json: str = "[]"
    evidence_refs_json: str = "[]"
    priority_tier: PriorityTier = Field(default=PriorityTier.P3, index=True)
    created_at: datetime = Field(default_factory=utc_now)


class ExpansionTask(SQLModel, table=True):
    __tablename__ = "expansion_task"

    id: str = Field(primary_key=True)
    root_id: str = Field(index=True)
    parent_item_id: str = Field(index=True)
    parent_task_id: str | None = Field(default=None, index=True, foreign_key="task.id")
    budget_id: str = Field(index=True, foreign_key="expansion_budget.id")
    depth: int
    expansion_type: ExpansionType = Field(index=True)
    query_text: str | None = None
    target_source_ids_json: str = "[]"
    priority_tier: PriorityTier = Field(default=PriorityTier.P2, index=True)
    status: ExpansionTaskStatus = Field(default=ExpansionTaskStatus.PENDING, index=True)
    reason: str
    dedupe_key: str = Field(index=True, unique=True)
    stop_reason: StopReason | None = Field(default=None, index=True)


class SourceHealth(SQLModel, table=True):
    __tablename__ = "source_health"

    id: str = Field(primary_key=True)
    source_id: str = Field(index=True, foreign_key="source.id")
    status: SourceHealthStatus = Field(index=True)
    checked_at: datetime = Field(default_factory=utc_now)
    last_success_at: datetime | None = None
    last_error_code: str | None = Field(default=None, index=True)
    last_error_message: str | None = None
    consecutive_failures: int = 0
    next_allowed_at: datetime | None = Field(default=None, index=True)


class ConnectorError(SQLModel, table=True):
    __tablename__ = "connector_error"

    id: str = Field(primary_key=True)
    source_id: str = Field(index=True, foreign_key="source.id")
    task_id: str | None = Field(default=None, index=True, foreign_key="task.id")
    error_code: ConnectorErrorCode = Field(index=True)
    message: str
    raw_snapshot_path: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class WeakSignalLead(SQLModel, table=True):
    __tablename__ = "weak_signal_lead"

    id: str = Field(primary_key=True)
    source_item_id: str = Field(index=True)
    lead_title: str
    mentioned_topic: str
    why_potentially_valuable: str
    missing_information_json: str = "[]"
    evidence_quality: Level = Field(default=Level.LOW)
    expansion_value: Level = Field(default=Level.HIGH)
    confidence: Confidence = Field(default=Confidence.LOW)
    next_search_tasks_json: str = "[]"
    status: str = Field(default="open", index=True)
    created_at: datetime = Field(default_factory=utc_now)


class ObsidianProjection(SQLModel, table=True):
    __tablename__ = "obsidian_projection"

    id: str = Field(primary_key=True)
    knowledge_item_id: str = Field(index=True, foreign_key="knowledge_item.id")
    vault_path: str
    note_title: str
    note_path: str = Field(index=True)
    source_hash: str
    exported_hash: str
    export_status: ObsidianExportStatus = Field(default=ObsidianExportStatus.PENDING, index=True)
    last_exported_at: datetime | None = None
    error: str | None = None


class FeedbackRule(SQLModel, table=True):
    __tablename__ = "feedback_rule"

    id: str = Field(primary_key=True)
    rule_type: FeedbackRuleType = Field(index=True)
    scope: FeedbackRuleScope = Field(index=True)
    condition: str
    action: str
    confidence: Confidence = Field(default=Confidence.LOW)
    status: FeedbackRuleStatus = Field(default=FeedbackRuleStatus.PROPOSED, index=True)
    examples_json: str = "[]"
    created_from_feedback_id: str | None = Field(default=None, index=True)
    min_supporting_examples: int = 2
    activated_at: datetime | None = None
    locked_at: datetime | None = None
    disabled_at: datetime | None = None


class LlmRun(SQLModel, table=True):
    __tablename__ = "llm_run"

    id: str = Field(primary_key=True)
    purpose: LlmRunPurpose = Field(index=True)
    prompt_version: str
    schema_version: str
    model: str
    input_hash: str = Field(index=True)
    source_archive_hashes_json: str = "[]"
    output_json_path: str
    validation_status: ValidationStatus = Field(index=True)
    validation_errors_json: str = "[]"
    created_at: datetime = Field(default_factory=utc_now)


class SafetyEvent(SQLModel, table=True):
    __tablename__ = "safety_event"

    id: str = Field(primary_key=True)
    event_type: SafetyEventType = Field(index=True)
    source_id: str | None = Field(default=None, index=True, foreign_key="source.id")
    item_id: str | None = Field(default=None, index=True)
    task_id: str | None = Field(default=None, index=True, foreign_key="task.id")
    severity: Level = Field(index=True)
    description: str
    action_taken: SafetyAction = Field(index=True)
    created_at: datetime = Field(default_factory=utc_now)


class CalibrationSession(SQLModel, table=True):
    __tablename__ = "calibration_session"

    id: str = Field(primary_key=True)
    topic: str
    reason: str
    batch_path: str
    decision_path: str | None = None
    status: CalibrationSessionStatus = Field(default=CalibrationSessionStatus.PROPOSED, index=True)
    created_at: datetime = Field(default_factory=utc_now)
    imported_at: datetime | None = None


class PreferenceEvent(SQLModel, table=True):
    __tablename__ = "preference_event"

    id: str = Field(primary_key=True)
    calibration_session_id: str | None = Field(
        default=None,
        index=True,
        foreign_key="calibration_session.id",
    )
    item_id: str | None = Field(default=None, index=True)
    event_type: PreferenceEventType = Field(index=True)
    before_json: str = "{}"
    after_json: str = "{}"
    user_reason: str
    created_at: datetime = Field(default_factory=utc_now)


class TargetProfile(SQLModel, table=True):
    __tablename__ = "target_profile"

    id: str = Field(primary_key=True)
    name: str
    target_roles_json: str = "[]"
    target_companies_json: str = "[]"
    target_domains_json: str = "[]"
    priority_question_domains_json: str = "[]"
    excluded_domains_json: str = "[]"
    active: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=utc_now)


class PrepGap(SQLModel, table=True):
    __tablename__ = "prep_gap"

    id: str = Field(primary_key=True)
    target_profile_id: str = Field(index=True, foreign_key="target_profile.id")
    gap_type: PrepGapType = Field(index=True)
    title: str
    evidence_refs_json: str = "[]"
    severity: Level = Field(index=True)
    confidence: Confidence
    status: PrepGapStatus = Field(default=PrepGapStatus.OPEN, index=True)


class PrepTask(SQLModel, table=True):
    __tablename__ = "prep_task"

    id: str = Field(primary_key=True)
    gap_id: str | None = Field(default=None, index=True, foreign_key="prep_gap.id")
    source_item_id: str | None = Field(default=None, index=True)
    task_type: PrepTaskType = Field(index=True)
    title: str
    expected_output: str
    priority_tier: PriorityTier = Field(default=PriorityTier.P2, index=True)
    status: PrepTaskStatus = Field(default=PrepTaskStatus.PENDING, index=True)
    created_at: datetime = Field(default_factory=utc_now)


class InterviewQuestionMap(SQLModel, table=True):
    __tablename__ = "interview_question_map"

    id: str = Field(primary_key=True)
    company: str | None = Field(default=None, index=True)
    role: str | None = Field(default=None, index=True)
    topic: str = Field(index=True)
    root_question: str
    followups_json: str = "[]"
    depth_level: InterviewDepthLevel = Field(index=True)
    evidence_refs_json: str = "[]"
    related_prep_tasks_json: str = "[]"


class ProjectDeepDiveAsset(SQLModel, table=True):
    __tablename__ = "project_deep_dive_asset"

    id: str = Field(primary_key=True)
    topic: str = Field(index=True)
    claim: str
    example_story: str
    tradeoffs_json: str = "[]"
    failure_modes_json: str = "[]"
    evidence_refs_json: str = "[]"
    review_state: ReviewStateSimple = Field(default=ReviewStateSimple.DRAFT, index=True)


class ReviewCard(SQLModel, table=True):
    __tablename__ = "review_card"

    id: str = Field(primary_key=True)
    source_item_id: str | None = Field(default=None, index=True)
    prompt: str
    answer: str
    evidence_refs_json: str = "[]"
    difficulty: ReviewDifficulty = Field(default=ReviewDifficulty.MEDIUM, index=True)
    next_review_at: datetime | None = Field(default=None, index=True)
    review_count: int = 0
    last_result: ReviewResult | None = Field(default=None, index=True)
