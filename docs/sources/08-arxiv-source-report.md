# Source: arXiv

## Value

- Question domains:
  - 从一条内容扩展到证据链.
  - 技术/框架的真实痛点和最佳实践.
  - 最近值得关注什么.
- Target roles:
  - AI application / Agent engineering.
  - Go backend / distributed systems when papers discuss systems, evaluation, tracing, performance, or data infrastructure.
- Expected high-value items:
  - Agent evaluation, tool-use, RAG, memory, safety, workflow, and observability papers.
  - Systems, databases, distributed systems, and performance papers that can support project deep dives or system design prep.
  - Papers that link to code, benchmarks, datasets, or follow-up GitHub evidence chains.

## Acquisition

- Recommended mode:
  - API-first through the official arXiv API.
- Auth/session:
  - No cookie or API key is required for the first slice.
  - Respect arXiv API rate guidance before any live scheduler use.
- Search endpoint/path:
  - `GET https://export.arxiv.org/api/query`
  - Parameters include `search_query`, `id_list`, `start`, and `max_results`.
- Detail fetch:
  - Use `id_list` for paper metadata detail by arXiv id in a later slice.
  - PDF download and full text extraction are out of scope for the first slice.
- Comments/media:
  - Not applicable.
- Known blockers:
  - Atom XML shape must be parsed robustly.
  - Categories and abstracts are useful but can be broad or noisy.
  - Paper quality cannot be inferred from arXiv metadata alone.

## Reuse

- Official docs:
  - arXiv API user manual.
- Open-source references:
  - Python arxiv clients can be reference implementations, but core v1 can use `httpx` plus standard XML parsing.
- Reuse decision:
  - Keep connector interface independent.
  - Do not add a dependency before fixture replay proves the extraction contract.

## Extraction

- Core fields:
  - arXiv id.
  - title.
  - canonical abstract URL.
  - authors.
  - abstract.
  - published and updated timestamps.
  - primary category and categories.
  - PDF URL when present.
  - DOI when present.
- Source_role hints:
  - researcher.
- Evidence_type hints:
  - paper.
  - benchmark when title/abstract/categories indicate evaluation or benchmark evidence.
  - code_repository only after a linked code source is verified.
- Noise patterns:
  - Generic survey papers without actionable target-domain connection.
  - Papers outside target domains.
  - Metadata-only records with no abstract.

## Scoring Defaults

- Default priority:
  - arXiv metadata starts P2/P3 until connected to GitHub, benchmarks, target-domain pain points, or preparation gaps.
- Promotion rules:
  - Agent eval/RAG/tool-use/safety paper with benchmark or code signal => P1/P2.
  - Paper cited by a high-value GitHub/interview item => evidence-chain expansion candidate.
  - Systems paper tied to database, distributed systems, observability, or production debugging => P1/P2.
- Demotion rules:
  - Off-domain metadata-only records => P4/P3.
  - Old papers without current target relevance stay low unless foundational.
- Expansion triggers:
  - PDF detail extraction.
  - Semantic Scholar citation/context lookup.
  - Papers with Code task/code lookup.
  - GitHub repo search from paper title/authors.

## First Slice

- Minimal query:
  - Fixture replay for an arXiv Atom feed containing target-domain and off-domain papers.
- Minimal fetch:
  - No live request.
  - Normalize fixture feed entries into connector `DiscoveryResult` dataclasses.
- Acceptance criteria:
  - Parser extracts title, canonical URL, abstract snippet, authors, published time, arXiv id, categories, DOI/PDF metadata when present.
  - Malformed or empty entries are skipped explicitly.
  - No network access, cookies, or API keys are required.

## References

- arXiv API user manual: https://info.arxiv.org/help/api/user-manual.html
