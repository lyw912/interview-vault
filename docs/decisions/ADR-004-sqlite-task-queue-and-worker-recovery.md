# ADR-004: SQLite Task Queue and Worker Recovery

## Status

Accepted.

## Context

The project needs local-first scheduling for discovery, fetch, extraction, scoring, expansion, calibration import, and export work. A simple `pending/running/succeeded/failed/cancelled` task table is not enough for long-running local workflows because the process can be interrupted, connectors can hang, and retries can duplicate work.

## Decision

Use a SQLite-backed durable task queue for v1, with explicit recovery semantics.

Each task must store at least:

- `id`
- `task_type`
- `payload_json`
- `status`: `pending | leased | running | succeeded | failed | cancelled | dead_letter`
- `priority`
- `idempotency_key`
- `source_id`
- `root_id`
- `parent_task_id`
- `created_at`
- `available_at`
- `started_at`
- `finished_at`
- `lease_owner`
- `lease_expires_at`
- `heartbeat_at`
- `attempt_count`
- `max_attempts`
- `last_error_code`
- `last_error_message`
- `next_retry_at`

Workers must:

- Atomically lease available tasks.
- Refresh heartbeat while running.
- Treat expired leases as recoverable.
- Retry only idempotent task handlers.
- Use exponential backoff with jitter.
- Move poison tasks to `dead_letter`.
- Respect source-level and global concurrency limits.
- Persist task outputs before marking tasks `succeeded`.

SQLite runtime policy:

- Enable WAL mode.
- Set a nonzero busy timeout.
- Keep transactions short.
- Do not hold database transactions during network calls or LLM calls.
- Use DB rows as durable state and file paths/hashes for large archived content.

## Consequences

Positive:

- Local-only deployment stays simple.
- Interrupted workers can resume safely.
- Duplicate fetch/score/export work is reduced through idempotency keys.
- Connector failures become observable and replayable.

Negative:

- More schema and worker complexity in P0.
- Task handlers must be written idempotently.
- SQLite is still not a distributed queue; this is a personal local-first design, not a multi-node crawler platform.

## Implementation Notes

P0 must implement the minimal task model even if only manual import and fixture replay use it at first. Real platform connectors should not be added before task leasing, retry, dead-letter, and source concurrency are testable.

References:

- AWS Builders Library: timeouts, retries, backoff, jitter, idempotency.
- Google SRE: cascading failure and overload controls.
- SQLite WAL documentation.
- Temporal/Celery guidance on idempotent retryable work.
