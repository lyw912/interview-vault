# ADR-003: Platform-Internal Search Is First-Class

## Status

Accepted.

## Context

High-value interview reports, preparation paths, and engineering discussions often live inside platform search, logged-in forum pages, collections, discussions, and comments. Public web search only sees part of this content and often misses detail.

## Decision

Model platform-internal search as a separate provider family:

- `WebSearchProvider` for Tavily/Brave/Bing/etc.
- `PlatformSearchProvider` for internal platform search.
- `PlatformDetailFetcher` for full content, comments, images, and attachments.
- `PlatformExpansionProvider` for same-author/topic/company/team/tech expansion.

## Consequences

Positive:

- Captures higher-value content.
- Avoids pretending Tavily solves logged-in/forum discovery.
- Allows per-platform quality/risk handling.

Negative:

- More connector complexity.
- Credential/session handling is necessary.
- Some platforms may require manual/login repair workflows.

