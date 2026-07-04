# Source: Papers with Code

## Value

- Question domains:
  - 从一条内容扩展到证据链.
  - 技术/框架的真实痛点和最佳实践.
  - 最近值得关注什么.
- Target roles:
  - AI application / Agent engineering.
  - Go backend / distributed systems only when a paper/code link supports systems, evaluation, infrastructure, or production-debugging evidence.
- Expected high-value items:
  - Paper-to-repository links for agent frameworks, RAG, eval, tool-use, workflow, safety, and observability papers.
  - Task, method, dataset, benchmark, and result metadata that can connect a paper to reusable interview/project-deep-dive evidence.
  - Repository links that can continue the evidence chain into GitHub issues, PRs, releases, and operational caveats.

## Acquisition

- Recommended mode:
  - API-first only if a stable Papers with Code API endpoint is verified for the current run.
  - Fixture-first for the first slice.
- Auth/session:
  - No cookie or token is required for fixture replay.
  - Historical write APIs used tokens; do not store API tokens in the repository.
- Search endpoint/path:
  - Historical client references `GET /api/v1/papers/` with `q`, `arxiv_id`, `title`, `abstract`, `ordering`, `page`, and `items_per_page`.
  - The historical docs URL currently redirects/serves Hugging Face Trending Papers content, so live endpoint health must be checked before scheduler use.
- Detail fetch:
  - Historical client references `GET /api/v1/papers/{paper_id}/`.
  - Paper expansion paths include `/papers/{paper_id}/repositories/`, `/tasks/`, `/methods/`, `/datasets/`, and `/results/`.
- Comments/media:
  - Not applicable.
- Known blockers:
  - The old API documentation endpoint is not currently a reliable API docs page.
  - Papers with Code data may have migrated or changed ownership/hosting behavior.
  - 2026-07-04 live check: `https://paperswithcode.com/api/v1/papers/` returns HTTP 302 to `https://huggingface.co/papers/trending`, which serves HTML rather than the historical Papers with Code JSON API.
  - Repository links must be verified before treating them as `code_repository` evidence.
  - API shape and availability must be monitored as `schema_changed`, `not_found`, or `server_error`; do not silently fall back to scraping or Hugging Face Trending Papers.
  - Current implementation maps this redirect to `unsupported` so scheduling can disable the source until a Hugging Face Papers replacement source is designed.

## Reuse

- Official/historical docs:
  - Papers with Code API client repository.
  - Papers with Code client ReadTheDocs.
- Open-source references:
  - `paperswithcode/paperswithcode-client` for historical endpoint names and response shapes.
- Reuse decision:
  - Do not add the Python client dependency in the first slice.
  - Keep a local `httpx` connector with fixture-backed normalization and explicit error mapping.
  - Treat the historical client as a schema reference, not proof of current live availability.

## Extraction

- Core fields:
  - Papers with Code paper id.
  - title.
  - abstract.
  - canonical paper URL.
  - arXiv id and paper URL when present.
  - authors.
  - published date.
  - tasks, methods, datasets, results, and repositories when present.
  - repository URL, owner/name, framework, and star count when present.
- Source_role hints:
  - researcher.
  - open_source_maintainer only after a linked repository/issue is fetched from GitHub.
- Evidence_type hints:
  - paper.
  - code_repository when linked repositories are present and verified.
  - benchmark when task/result/dataset fields indicate evaluation evidence.
- Noise patterns:
  - Paper records with no title or abstract.
  - Repository links without canonical URLs.
  - Broad ML papers outside target domains.
  - Benchmark-only metadata without target-domain connection.

## Scoring Defaults

- Default priority:
  - P2/P3 metadata until connected to arXiv, Semantic Scholar, GitHub repositories, benchmarks, or target preparation gaps.
- Promotion rules:
  - Agent eval/RAG/tool-use paper with verified repository or benchmark metadata => P1/P2.
  - Repository link to a maintained agent/framework project with issues or releases => evidence-chain expansion candidate.
  - Systems/performance paper with repository and production-relevant benchmarks => P1/P2.
- Demotion rules:
  - Off-domain paper/code metadata => P3/P4.
  - Missing title/abstract or malformed schema => skip and record `parse_empty`/`schema_changed`.
- Expansion triggers:
  - GitHub repository fetch by canonical repository URL.
  - arXiv lookup by arXiv id.
  - Semantic Scholar lookup by title/arXiv id.
  - Task/benchmark lookup only within an expansion budget.

## First Slice

- Minimal query:
  - Fixture replay for a historical `/api/v1/papers/`-like JSON payload.
- Minimal fetch:
  - Mocked HTTP search/detail tests only.
  - No live request and no scheduler integration.
- Acceptance criteria:
  - Parser extracts title, URL, abstract snippet, authors, paper id, arXiv metadata, repository/task/method/dataset/result metadata when present.
  - Malformed records are skipped explicitly.
  - HTTP 401/403/404/429/5xx map to standard connector errors.
  - No API key, cookie, browser session, or new dependency is required.

## References

- Papers with Code API client repository: https://github.com/paperswithcode/paperswithcode-client
- Papers with Code client documentation: https://paperswithcode-client.readthedocs.io/en/latest/
