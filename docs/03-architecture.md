# Architecture

## v1 Shape

Use a local-first monolith with clear module boundaries:

```text
                         +----------------------+
                         |  Local UI / CLI      |
                         +----------+-----------+
                                    |
                                    v
+----------------+       +----------+-----------+       +------------------+
| Search/Source  | ----> | Task Scheduler       | ----> | Connector Worker |
| Config         |       | SQLite-backed queue  |       | per platform     |
+----------------+       +----------+-----------+       +--------+---------+
                                    |                            |
                                    v                            v
                         +----------+-----------+       +--------+---------+
                         | Candidate Scorer    |       | Snapshot Archive |
                         +----------+-----------+       +--------+---------+
                                    |                            |
                                    v                            v
                         +----------+-----------+       +--------+---------+
                         | Extractor/Normalizer| <---- | Raw HTML/JSON/PDF|
                         +----------+-----------+       +------------------+
                                    |
                                    v
                         +----------+-----------+
                         | Knowledge Builder   |
                         +----------+-----------+
                                    |
                                    v
          +-------------------------+--------------------------+
          | SQLite FTS / Metadata / Vector Index / File Store |
          +-------------------------+--------------------------+
                                    |
                                    v
                         +----------+-----------+
                         | Reports and Agent   |
                         | Expansion Tasks     |
                         +----------------------+
```

## Core Modules

### Source Registry

Defines available platforms, credentials, search modes, limits, parser capabilities, and source reliability.

### Search Providers

Two separate families:

- Public web search providers:
  - Tavily.
  - Brave/SerpAPI/Bing/Google CSE later.
  - General web discovery.
- Platform-internal search providers:
  - Nowcoder internal search.
  - LeetCode Discuss search.
  - Zhihu search/collections.
  - 1Point3Acres forum search.
  - GitHub issue/discussion search.
  - Discourse forum search.
  - HN Algolia.
  - Reddit API/search.

### Connector Workers

Each platform connector owns:

- search.
- fetch detail.
- fetch comments/replies.
- extract author/time/tags.
- capture raw snapshot.
- detect login/cookie expiration.
- rate limiting.
- platform-specific errors.

Connectors should expose a common interface but remain platform-specific internally.

### Snapshot Archive

Stores raw source evidence:

- HTML.
- JSON.
- markdown.
- PDFs.
- images.
- screenshots only when necessary.
- metadata.

Archive path should be content-addressed or source/id based.

### Extractor and Normalizer

Converts raw snapshots into clean structured documents:

- title.
- author.
- publish time.
- body sections.
- comments.
- code blocks.
- tables.
- image references and alt/caption text.
- external links.
- mentioned companies, roles, technologies, papers, repos.

### Scorer and Preference Engine

Applies:

- deterministic rules.
- source reliability.
- user preference profile.
- LLM structured judgment with evidence spans.
- user corrections.

### Knowledge Builder

Creates normalized knowledge items:

- interview question maps.
- JD-to-skill mappings.
- preparation evidence.
- engineering problems.
- framework pain points.
- paper-code evidence chains.
- weekly digest entries.

### Agent and Calibration Loop

The agent should:

- ask targeted questions when preference uncertainty is high.
- propose search query updates.
- explain why items are prioritized.
- generate expansion tasks.
- summarize evidence with citations.

It should not silently invent learning paths without source evidence.

### Operational Control Plane

Long-running work must pass through a local control plane:

- SQLite task queue with lease, heartbeat, retry, idempotency, and dead-letter states.
- Expansion budgets for depth, fanout, task count, LLM/token/network/archive use, and stop reasons.
- Source health and connector error taxonomy.
- LLM run records with prompt version, schema version, input hash, output JSON, and validation state.
- Safety events for prompt injection, private content, schema validation failures, and unsafe rule proposals.

This control plane is required before real platform connectors are scheduled.

### Preparation Outcome Layer

The system should measure preparation value, not only collected content volume.

Core preparation objects:

- target profile.
- preparation gaps.
- preparation tasks.
- interview question maps.
- project deep-dive assets.
- review cards.

P0 defines the schema and sample outputs. Full dashboards, spaced review, and coaching workflows are later phases.

## Runtime Boundary

Codex can help during design, review, and manual calibration sessions. The standalone runtime should call LLM APIs directly and should not depend on a live Codex session.

## Credential Boundary

- Store cookies/headers locally.
- Do not hardcode credentials in source files.
- Prefer OS keychain or encrypted local secrets file later.
- Use Playwright only when HTTP/cookie paths cannot fetch required content or when login/session repair is needed.
