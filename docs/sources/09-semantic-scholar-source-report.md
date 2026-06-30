# Source: Semantic Scholar

## Value

- Question domains:
  - 从一条内容扩展到证据链.
  - 技术/框架的真实痛点和最佳实践.
  - 最近值得关注什么.
- Target roles:
  - AI application / Agent engineering.
  - Go backend / distributed systems when papers map to systems, databases, observability, or performance evidence.
- Expected high-value items:
  - Paper metadata connected to citations, influential references, authors, venues, and code/data links.
  - Follow-up papers for arXiv/GitHub/interview evidence chains.
  - Citation context for Agent eval, RAG, tool-use, distributed systems, databases, and observability topics.

## Acquisition

- Recommended mode:
  - API-first through the official Semantic Scholar Academic Graph API.
- Auth/session:
  - API key is optional for the first slice and must come from environment or repo-external secrets if used later.
  - Do not store API keys in the repository.
- Search endpoint/path:
  - Graph paper search endpoint under `https://api.semanticscholar.org/graph/v1/paper/search`.
  - Query parameters include `query`, `limit`, `offset`, and `fields`.
- Detail fetch:
  - Graph paper detail endpoint by paper id in a later slice.
- Comments/media:
  - Not applicable.
- Known blockers:
  - Rate limits are stricter without an API key.
  - Search relevance can be broad; target-domain filtering is still required.
  - Citation/recommendation expansion can grow quickly and must be budgeted.

## Reuse

- Official docs:
  - Semantic Scholar API documentation.
- Open-source references:
  - Existing Python clients can be reference implementations; core v1 can use `httpx`.
- Reuse decision:
  - Keep connector interface independent.
  - Do not add a dependency before fixture replay proves the extraction contract.

## Extraction

- Core fields:
  - Semantic Scholar paper id.
  - title.
  - abstract.
  - authors.
  - year.
  - venue.
  - publication date.
  - citation count and influential citation count.
  - open access PDF URL when present.
  - external ids such as arXiv, DOI, CorpusId.
- Source_role hints:
  - researcher.
- Evidence_type hints:
  - paper.
  - benchmark when title/abstract indicates evaluation or benchmark evidence.
  - code_repository only after a linked code source is verified.
- Noise patterns:
  - Metadata-only records with no title or abstract.
  - Off-domain papers.
  - Broad surveys without target-domain or evidence-chain value.

## Scoring Defaults

- Default priority:
  - Search results start P2/P3 until linked to arXiv, GitHub, code, benchmark, or target-domain evidence.
- Promotion rules:
  - Paper linked to existing high-value source item => P1/P2 evidence-chain candidate.
  - Agent eval/RAG/tool-use paper with citations or open PDF => P1/P2.
  - Systems paper tied to database, distributed systems, observability, or production debugging => P1/P2.
- Demotion rules:
  - Off-domain or metadata-thin paper => P4/P3.
- Expansion triggers:
  - Citation and reference lookup.
  - arXiv id cross-link.
  - Papers with Code task lookup.
  - GitHub repo search by title.

## First Slice

- Minimal query:
  - Fixture replay for a paper search JSON payload.
- Minimal fetch:
  - No live request.
  - Normalize fixture results into connector `DiscoveryResult` dataclasses.
- Acceptance criteria:
  - Parser extracts title, canonical URL, abstract snippet, authors, year/date, paper id, citation counts, external ids, and open PDF metadata.
  - Malformed or empty records are skipped explicitly.
  - No API key is required.

## References

- Semantic Scholar API documentation: https://api.semanticscholar.org/api-docs/
