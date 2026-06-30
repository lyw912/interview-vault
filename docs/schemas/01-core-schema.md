# Core Schema Draft

This is a conceptual schema for v1. It can be implemented in SQLite tables plus archived files.

## source

```yaml
source:
  id: string
  name: string
  type: web_search | platform | api | forum | github | paper | jd | blog
  connector: string
  auth_mode: none | api_key | cookie | header | oauth | browser_session
  default_priority: low | medium | high
  risk_level: low | medium | high
  notes: string
```

## query

```yaml
query:
  id: string
  source_id: string
  provider: string
  query_text: string
  query_type: web | platform_internal | api | expansion
  target_profile_tags: [string]
  created_at: datetime
  generated_by: user | rule | agent | expansion
  parent_item_id: string?
```

## task

```yaml
task:
  id: string
  task_type: search | fetch_detail | fetch_comments | extract | score | generate_expansion | import_calibration_decision | export_obsidian | maintenance
  payload_json_path: string?
  payload_json: object?
  status: pending | leased | running | succeeded | failed | cancelled | dead_letter
  priority: integer
  idempotency_key: string
  source_id: string?
  root_id: string?
  parent_task_id: string?
  budget_id: string?
  created_at: datetime
  available_at: datetime
  started_at: datetime?
  finished_at: datetime?
  lease_owner: string?
  lease_expires_at: datetime?
  heartbeat_at: datetime?
  attempt_count: integer
  max_attempts: integer
  last_error_code: string?
  last_error_message: string?
  next_retry_at: datetime?
```

## task_attempt

```yaml
task_attempt:
  id: string
  task_id: string
  attempt_number: integer
  worker_id: string
  started_at: datetime
  finished_at: datetime?
  status: succeeded | failed | timed_out | cancelled
  error_code: string?
  error_message: string?
  output_refs: [string]
```

## expansion_budget

```yaml
expansion_budget:
  id: string
  root_id: string
  max_depth: integer
  max_fanout_per_node: integer
  max_total_tasks: integer
  max_tasks_per_source: object
  max_wall_clock_seconds: integer
  max_llm_calls: integer
  max_llm_tokens: integer
  max_archive_bytes: integer
  max_network_requests: integer
  used_tasks: integer
  used_llm_calls: integer
  used_llm_tokens: integer
  used_archive_bytes: integer
  used_network_requests: integer
  created_at: datetime
  expires_at: datetime
  status: active | exhausted | cancelled | expired
```

## discovery_result

```yaml
discovery_result:
  id: string
  source_id: string
  query_id: string
  platform_item_id: string?
  canonical_url: string
  title: string
  snippet: string
  author: string?
  published_at: datetime?
  discovered_at: datetime
  original_rank: integer?
  raw_payload_path: string?
```

## candidate

```yaml
candidate:
  id: string
  discovery_result_id: string
  dedupe_key: string
  source_role: [string]
  evidence_type: [string]
  question_domains: [string]
  target_domains: [string]
  rating: rating_bundle
  priority_tier: P0 | P1 | P2 | P3 | P4
  next_action: skip | fetch | fetch_comments | archive_only | expand | ask_user
  created_at: datetime
  updated_at: datetime
```

## rating_bundle

```yaml
rating_bundle:
  relevance:
    level: none | low | medium | high | critical
    reason: string
    evidence_spans: [string]
    confidence: low | medium | high
    review_state: auto | user_corrected | rule_locked
  evidence_quality: { ...same shape... }
  interview_value: { ...same shape... }
  learning_value: { ...same shape... }
  work_value: { ...same shape... }
  technical_depth: { ...same shape... }
  freshness: { ...same shape... }
  expansion_value: { ...same shape... }
  noise_risk: { ...same shape... }
```

## fetched_snapshot

```yaml
fetched_snapshot:
  id: string
  candidate_id: string
  fetch_mode: api | http_cookie | http_public | playwright | manual_import
  fetched_at: datetime
  status: success | partial | failed
  raw_html_path: string?
  raw_json_path: string?
  markdown_path: string?
  pdf_paths: [string]
  image_paths: [string]
  error: string?
```

## archive_record

```yaml
archive_record:
  id: string
  content_hash: string
  relative_path: string
  media_type: string
  size_bytes: integer
  status: present | archive_missing
  created_at: datetime
  missing_checked_at: datetime?
```

## extracted_document

```yaml
extracted_document:
  id: string
  snapshot_id: string
  title: string
  author: string?
  source_role: [string]
  evidence_type: [string]
  clean_text_path: string
  structured_json_path: string
  outbound_links: [link]
  entities: [entity]
  comments_summary: string?
  extraction_confidence: low | medium | high
```

## knowledge_item

```yaml
knowledge_item:
  id: string
  document_id: string
  item_type: interview_question | jd_mapping | prep_path | capability_judgment | work_problem | framework_pain_point | evidence_chain | digest_entry
  question_domains: [string]
  target_domains: [string]
  title: string
  summary: string
  claims: [claim]
  evidence_refs: [evidence_ref]
  priority_tier: P0 | P1 | P2 | P3 | P4
  created_at: datetime
```

## expansion_task

```yaml
expansion_task:
  id: string
  root_id: string
  parent_item_id: string
  parent_task_id: string?
  budget_id: string
  depth: integer
  expansion_type: same_author | same_company | same_team | same_role | same_tech | citation | paper_code | repo_issue | comment_link | rebuttal | followup
  query_text: string?
  target_source_ids: [string]
  priority_tier: P0 | P1 | P2 | P3
  status: pending | running | done | failed | cancelled
  reason: string
  dedupe_key: string
  stop_reason: budget_exhausted | depth_limit | fanout_limit | dedupe_hit | low_marginal_value | source_disabled | rate_limited | manual_cancelled | policy_blocked | error_threshold | null
```

## source_health

```yaml
source_health:
  id: string
  source_id: string
  status: healthy | degraded | disabled | auth_required | rate_limited | blocked
  checked_at: datetime
  last_success_at: datetime?
  last_error_code: string?
  last_error_message: string?
  consecutive_failures: integer
  next_allowed_at: datetime?
```

## connector_error

```yaml
connector_error:
  id: string
  source_id: string
  task_id: string?
  error_code: auth_required | cookie_expired | rate_limited | blocked_or_captcha | not_found | server_error | network_timeout | parse_empty | schema_changed | partial_content | unsupported | policy_blocked
  message: string
  raw_snapshot_path: string?
  created_at: datetime
```

## weak_signal_lead

```yaml
weak_signal_lead:
  id: string
  source_item_id: string
  lead_title: string
  mentioned_topic: string
  why_potentially_valuable: string
  missing_information: [string]
  evidence_quality: low | medium
  expansion_value: high | critical
  confidence: low
  next_search_tasks: [string]
  status: open | investigating | validated | rejected | merged
  created_at: datetime
```

## obsidian_projection

```yaml
obsidian_projection:
  id: string
  knowledge_item_id: string
  vault_path: string
  note_title: string
  note_path: string
  source_hash: string
  exported_hash: string
  export_status: pending | exported | stale | failed | disabled
  last_exported_at: datetime?
  error: string?
```

## feedback_rule

```yaml
feedback_rule:
  id: string
  rule_type: promote | demote | blacklist | whitelist | require_evidence | create_expansion | hide
  scope: source | author | keyword | domain | evidence_type | source_role | platform_pattern
  condition: string
  action: string
  confidence: low | medium | high
  status: proposed | active | disabled | locked
  examples: [string]
  created_from_feedback_id: string?
  min_supporting_examples: integer
  activated_at: datetime?
  locked_at: datetime?
  disabled_at: datetime?
```

## llm_run

```yaml
llm_run:
  id: string
  purpose: rating | extraction | summary | expansion | calibration_question | rule_proposal
  prompt_version: string
  schema_version: string
  model: string
  input_hash: string
  source_archive_hashes: [string]
  output_json_path: string
  validation_status: valid | invalid | quarantined
  validation_errors: [string]
  created_at: datetime
```

## safety_event

```yaml
safety_event:
  id: string
  event_type: prompt_injection_suspected | private_content_detected | schema_validation_failed | unsafe_rule_proposal | credential_leak_attempt
  source_id: string?
  item_id: string?
  task_id: string?
  severity: low | medium | high | critical
  description: string
  action_taken: ignored | quarantined | redacted | blocked | user_review_required
  created_at: datetime
```

## calibration_session

```yaml
calibration_session:
  id: string
  topic: string
  reason: string
  batch_path: string
  decision_path: string?
  status: proposed | in_review | imported | cancelled
  created_at: datetime
  imported_at: datetime?
```

## preference_event

```yaml
preference_event:
  id: string
  calibration_session_id: string?
  item_id: string?
  event_type: promote | demote | reclassify | create_rule | reject_rule | create_weak_signal | disable_source
  before: object
  after: object
  user_reason: string
  created_at: datetime
```

## target_profile

```yaml
target_profile:
  id: string
  name: string
  target_roles: [string]
  target_companies: [string]
  target_domains: [string]
  priority_question_domains: [string]
  excluded_domains: [string]
  active: boolean
  created_at: datetime
```

## prep_gap

```yaml
prep_gap:
  id: string
  target_profile_id: string
  gap_type: knowledge | coding | system_design | project_deep_dive | behavior | domain | tooling
  title: string
  evidence_refs: [string]
  severity: low | medium | high | critical
  confidence: low | medium | high
  status: open | planned | practicing | reviewed | closed | deferred
```

## prep_task

```yaml
prep_task:
  id: string
  gap_id: string?
  source_item_id: string?
  task_type: read | summarize | implement | practice_question | mock_interview | project_story | review | verify
  title: string
  expected_output: string
  priority_tier: P0 | P1 | P2 | P3
  status: pending | doing | done | skipped
  created_at: datetime
```

## interview_question_map

```yaml
interview_question_map:
  id: string
  company: string?
  role: string?
  topic: string
  root_question: string
  followups: [string]
  depth_level: memorization | application | source_code | production | research
  evidence_refs: [string]
  related_prep_tasks: [string]
```

## project_deep_dive_asset

```yaml
project_deep_dive_asset:
  id: string
  topic: string
  claim: string
  example_story: string
  tradeoffs: [string]
  failure_modes: [string]
  evidence_refs: [string]
  review_state: draft | reviewed | practiced
```

## review_card

```yaml
review_card:
  id: string
  source_item_id: string?
  prompt: string
  answer: string
  evidence_refs: [string]
  difficulty: easy | medium | hard
  next_review_at: datetime?
  review_count: integer
  last_result: forgot | hard | good | easy
```

## Controlled Vocabularies

### source_role

- candidate.
- intern.
- new_grad.
- hired_newcomer.
- interviewer.
- senior_engineer.
- engineer.
- open_source_maintainer.
- researcher.
- company_official.
- training_marketer.
- unknown.

### evidence_type

- first_hand_interview.
- failed_interview_review.
- successful_interview_review.
- learning_path.
- technical_judgment.
- work_review.
- incident_review.
- architecture_article.
- open_source_issue.
- paper.
- code_repository.
- jd.
- comment_supplement.
- second_hand_repost.
- marketing_content.

### target_domain

Use `target_domains` as technical/preparation facets, not as a replacement for high-level `question_domains`.
Keep values controlled and reasonably fine-grained so search expansion, filtering, and review can distinguish topics such as databases, Redis, message queues, and distributed systems.
Projection code for every source must store canonical values from this vocabulary in JSON fields. Source-specific search words, Chinese/English aliases, platform labels, and display names should map into these values through shared classification code or an equivalent explicit mapping; do not store free-form labels such as `backend`, `system design`, `interview questions`, `AI Agent`, or `Go backend` as target domains.
When adding a new source projection, add fixture-backed assertions for the target domains it produces. Add new vocabulary values only as incremental schema patches after checking that existing values cannot represent the topic.

- ai_agent.
- agent_eval.
- rag.
- tool_calling.
- workflow_orchestration.
- memory.
- prompt_injection.
- safety.
- go_backend.
- go_runtime.
- performance.
- pprof.
- distributed_systems.
- consistency.
- availability.
- cache.
- database.
- transaction.
- redis.
- message_queue.
- kafka.
- rate_limiting.
- degradation.
- idempotency.
- observability.
- tracing.
- metrics.
- production_debugging.
- risk_control.
- security.
- ecommerce.
- payment.
- inventory.

Allowed display labels can be derived at UI/export time. Store canonical snake_case values in DB JSON fields.
