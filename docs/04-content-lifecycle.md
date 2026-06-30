# Content Lifecycle

## 1. Discovery Result

Raw result from search/API/platform feed.

Typical fields:

- source.
- query.
- title.
- snippet.
- url.
- platform id.
- author.
- publish/update time.
- platform tags.
- rank in original result.
- raw result payload.

Do not fetch all discovery results in detail.

## 2. Candidate

Deduplicated and preliminarily classified result.

Candidate actions:

- normalize URL and platform id.
- detect duplicate or near-duplicate.
- infer question domains.
- infer target role relevance.
- assign initial discrete rating.
- decide whether to fetch details.

## 3. Fetched Snapshot

Raw detailed acquisition result.

May include:

- HTML or JSON.
- rendered markdown.
- comments/replies.
- images.
- PDFs.
- linked attachments.
- source-specific metadata.

Store the raw snapshot before extraction so parsing bugs can be fixed later.

## 4. Extracted Document

Cleaned, source-preserving document:

- canonical title.
- clean body.
- structured sections.
- comments and reply hierarchy.
- code blocks.
- tables.
- image references.
- outbound links.
- entity mentions.
- evidence spans.

## 5. Knowledge Item

Structured reusable knowledge:

- interview question and follow-up chain.
- JD-to-skill mapping.
- candidate preparation/reflection path.
- engineer/interviewer capability judgment.
- real work problem and solution.
- framework pain point or best practice.
- paper-code-issue chain.
- digest item.

A single extracted document can produce many knowledge items.

## 6. Expansion Task

Generated only from high-value or high-expansion items.

Examples:

- Search same author.
- Search same company/team/role.
- Search same technical issue in English.
- Fetch mentioned GitHub issue.
- Find paper code.
- Fetch citations.
- Search related JD.
- Follow high-value comment link.

## 7. Feedback Rule

User correction or agent-discovered stable rule.

Examples:

- Promote "LangGraph production issue" content.
- Demote "Java八股整理" unless tied to target company or hard backend topic.
- Blacklist training-ad spam patterns.
- Treat a specific author as high-signal.
- Require comments for certain platforms before knowledge extraction.

## Gating Principle

Not every discovery result becomes a candidate worth fetching.
Not every fetched snapshot becomes a knowledge item.
Not every knowledge item triggers expansion.

## Candidate Ranking Gate

Before fetching details, discovery results should be ranked with deterministic, source-agnostic signals:

- freshness: default first-pass window is content published since `2025-01-01`; current-year and recent recruiting-season material is preferred.
- engagement: comments/replies are the strongest lightweight signal, followed by votes/points/stars, favorites/bookmarks, and views.
- relevance hints: interview/preparation terms, target companies, AI Agent/RAG, Go/backend, risk, distributed systems, performance, and infrastructure terms.
- source rank: keep the platform's original search rank as a tie-breaker, not as the only priority signal.
- noise: training ads, paid course funnels, low-density resource dumps, and generic setup content are demoted before detail fetch.

The ranking score is an internal sorting key only. It must not be presented as a 0-100 quality score and must keep human-readable reasons for why a candidate moved up or down.
