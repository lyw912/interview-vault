# Job Intel Knowledge Agent Plan

## Goal

Create a complete planning/documentation package for a personal, local-first job/interview intelligence knowledge base. The package must stay independent from existing resume/project work and must not implement production code yet.

## Status

| Phase | Status | Notes |
|---|---|---|
| 1. Scope and positioning | complete | Personal long-term tool, not a resume project. |
| 2. Architecture and lifecycle | complete | Hybrid connector architecture; local-first Python/SQLite. |
| 3. Data source strategy | complete | Platform-internal search is first-class; web search is supplemental. |
| 4. Scoring and preference model | complete | Discrete evidence-backed ratings, not 0-100 model scores. |
| 5. Codex skills | complete | Added local skills for grill-style calibration and research planning. |
| 6. Review | complete | Docs checked for coverage and consistency. |
| 7. Development readiness audit | complete | Added tech selection, repo structure, Codex preference loop, and readiness checklist. |

## Locked Decisions

- Target user: personal use by the owner, not an open-source product and not a portfolio project.
- Implementation direction: Python local-first system, with SQLite and file archive as the first version.
- Search strategy: hybrid connector architecture with platform-internal search as a first-class capability.
- Search providers: Tavily or other public web APIs are useful for broad discovery, but cannot replace platform-internal search.
- Platform credentials: prefer cookie/header/session-based local connectors; use Playwright only as a fallback for JS/login repair.
- User review: use short grill-style calibration loops for seed quality and preference learning, not manual review of every item.
- Scoring: use discrete levels with evidence spans, reasons, confidence, and rule-derived priority tiers.
- Content lifecycle: Discovery Result -> Candidate -> Fetched Snapshot -> Extracted Document -> Knowledge Item -> Expansion Task -> Feedback Rule.
- Codex integration: runtime does not depend on Codex; Codex participates through calibration batch/decision files and repo-local skills.
- P0 development slice: prove local archive, fixture import, scoring, calibration, feedback rule, and Obsidian sample export before real logged-in connectors.

## Non-Goals

- No production crawler implementation in this preplan.
- No distributed crawling or microservice deployment in v1.
- No attempt to bypass access controls, captchas, paywalls, or platform restrictions.
- No direct dependency on this repository's live-auction implementation or resume materials.
