# ADR-005: Expansion Budget and Resource Guardrails

## Status

Accepted.

## Context

The product intentionally expands from one useful item into comments, authors, related posts, papers, repositories, issues, PRs, citations, and follow-up searches. Without hard limits, expansion can become unbounded and consume time, API quota, LLM tokens, disk, and attention.

## Decision

Every expansion chain must run under an explicit budget.

Budget dimensions:

- `root_id`: the original item or search that owns the chain.
- `max_depth`: maximum expansion depth.
- `max_fanout_per_node`: maximum child tasks from one item.
- `max_total_tasks`: maximum tasks in the chain.
- `max_tasks_per_source`: source-specific cap.
- `max_wall_clock_seconds`: elapsed time cap.
- `max_llm_calls`
- `max_llm_tokens`
- `max_archive_bytes`
- `max_network_requests`
- `expires_at`

Every generated expansion task must carry:

- `root_id`
- `parent_task_id`
- `depth`
- `expansion_type`
- `budget_id`
- `dedupe_key`
- `priority_tier`
- `reason`

Every stopped or skipped expansion must record a `stop_reason`:

- `budget_exhausted`
- `depth_limit`
- `fanout_limit`
- `dedupe_hit`
- `low_marginal_value`
- `source_disabled`
- `rate_limited`
- `manual_cancelled`
- `policy_blocked`
- `error_threshold`

Expansion rules:

- Expansion tasks are generated only from P0/P1 items or explicit weak-signal leads.
- Weak signals create search tasks, not factual conclusions.
- A chain may be paused/resumed, but never runs without a budget.
- A worker must check budget before creating, leasing, or executing expansion tasks.
- The UI/CLI must expose remaining budget and stop reasons before any automatic expansion mode is enabled.

## Consequences

Positive:

- Prevents infinite crawling and uncontrolled evidence-chain growth.
- Makes resource use auditable.
- Keeps attention focused on high-value evidence rather than hoarding material.
- Enables safe later automation.

Negative:

- Some useful long-tail evidence may be missed until the user increases a budget.
- Budget tuning becomes part of preference calibration.

## Implementation Notes

P0 must include the schema and tests for budget accounting even if the only expansion source is fixture-generated tasks. P1 platform connectors must prove they respect budgets before live scheduling.

References:

- Prefect global concurrency/rate-limit controls.
- Scrapy AutoThrottle and job persistence concepts.
- Google SRE overload/load-shedding guidance.
