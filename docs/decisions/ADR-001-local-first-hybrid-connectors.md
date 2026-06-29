# ADR-001: Local-First Hybrid Connector Architecture

## Status

Accepted.

## Context

The project is a personal long-term tool for job/interview intelligence. Valuable data comes from both public web sources and platform-internal/logged-in sources. A generic crawler would fail on many platforms; a single forked crawler project would constrain the knowledge workflow.

## Decision

Use a local-first Python system with a hybrid connector architecture:

- Core system owns scheduling, candidate scoring, archive, extraction, knowledge model, search, and preference learning.
- Platform-specific connectors own search/fetch/details/comments/auth/rate-limit behavior.
- External open-source crawler projects can be reused as workers or references, but not as the main architecture.
- Platform-internal search is separate from public web search.

## Consequences

Positive:

- Easier to add/remove platform connectors.
- Better failure isolation when one platform changes.
- Keeps the knowledge model stable.
- Works for personal local credentials.

Negative:

- Requires per-platform connector work.
- Requires source-specific testing and maintenance.
- Cannot promise full automation for every platform.

