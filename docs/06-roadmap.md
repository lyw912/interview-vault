# Roadmap

## Phase 0: Pre-Implementation Validation

Deliverables:

- Task queue and worker recovery contract.
- Expansion budget and stop-reason contract.
- Prompt/data safety contract.
- Preparation outcome metrics draft.
- Source registry draft.
- Query taxonomy.
- Sample search result imports.
- Manual fixture set from 20-50 URLs.
- Rating rubric tested on fixtures.
- First preference rules.
- Calibration batch/decision file protocol tested with Codex.

Exit criteria:

- The system can stop and explain a bounded expansion chain.
- The system can recover a leased task after worker interruption.
- The system can explain why a result is P0/P1/P4.
- The system can explain which target profile, prep gap, or prep task a useful result supports.
- The user agrees with most ratings after a small calibration loop.
- The platform list is narrowed to realistic first connectors.

## Phase 1: Local Archive and Candidate Queue

Build:

- SQLite schema.
- SQLite task queue with lease/retry/idempotency/dead-letter.
- Expansion budget accounting.
- LLM run records and schema validation quarantine.
- file archive layout.
- public web search provider abstraction.
- manual URL import.
- candidate table and basic dedupe.
- rating bundle storage.
- target profile, prep gap, prep task, and interview question map minimal storage.
- calibration session import/export.

Sources:

- Tavily or equivalent web search.
- manual URL imports.
- browser bookmark imports.
- Zhihu bookmark/export/manual imports if available.
- Optional API-stable smoke sources such as HN Algolia or GitHub search can be used only to test infrastructure, not to override the confirmed connector priority.

## Phase 2: First Platform Connectors

Build connectors in this order, unless validation changes priorities:

1. Zhihu collections/search.
2. Nowcoder.
3. LeetCode Discuss.
4. GitHub Issues/Discussions/Search.
5. arXiv + Semantic Scholar + Papers with Code.
6. HN Algolia.
7. 1Point3Acres.

Use cookie/http where needed; add Playwright only for login repair or hard JS pages.

## Phase 3: Extraction and Knowledge Builder

Build:

- HTML/text extractor.
- comment extractor.
- entity extraction.
- question-domain classifier.
- source_role/evidence_type classifier.
- knowledge item generation.
- source-cited summaries.
- weak-signal lead extraction for low-evidence but high-expansion directions.

## Phase 4: Preference Learning and Calibration UI

Build:

- candidate review batch view.
- one-question-at-a-time calibration mode.
- rule proposal and activation.
- source/author/keyword promotion/demotion.
- replayable scoring runs.

## Phase 5: Evidence-Chain Expansion

Build:

- enforced expansion budgets.
- link extraction.
- paper fetch.
- paper-code search.
- GitHub issue/repo expansion.
- same-author and same-topic searches.
Expansion budget controls must already exist before this phase; Phase 5 expands the number of expansion types.

## Phase 6: Digest and Retrieval

Build:

- SQLite FTS search.
- vector retrieval if needed.
- weekly digest.
- target-profile query assistant.
- "what should I learn next" report grounded in collected evidence.
- preparation gap report.
- question map coverage report.
- review backlog report.

## Phase 7: Obsidian Projection

Build only after the core knowledge pipeline is stable:

- Markdown export with frontmatter.
- stable source_id to note mapping.
- wikilink generation.
- index notes.
- Dataview query pages.
- stale-note/update handling.
- optional Local REST API or MCP integration.

## Phase 8: Preparation Coach UI

Build only after enough evidence and metrics exist:

- prep task dashboard.
- review card queue.
- mock question session.
- project deep-dive asset review.
- weekly preparation outcome report.
