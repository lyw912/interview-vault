# Source: Cnblogs

## Value

- Question domains:
  - 工程师/大佬/面试官如何看待能力成长和真实工作.
  - 真实工作里遇到什么具体问题.
  - 技术/框架的真实痛点和最佳实践.
  - 从一条内容扩展到证据链.
- Target roles:
  - Go backend / distributed systems.
  - AI application / Agent engineering when articles contain implementation detail rather than reposted news.
  - Infrastructure, databases, performance, observability, security, and production debugging.
- Expected high-value items:
  - Chinese long-form engineering notes with concrete debugging steps, failure modes, benchmarks, or source-code analysis.
  - Framework pain points and production workarounds around Go, databases, cache, MQ, Kubernetes, observability, and AI application infrastructure.
  - Posts that link to GitHub issues, source code, standards, papers, postmortems, or reproducible examples.

## Acquisition

- Recommended mode:
  - API-first through Cnblogs OpenAPI where endpoint health and access are verified.
  - RSS can be a fallback for blog-specific subscriptions or front-page feed snapshots.
  - HTTP article fetch can be a later detail extractor; Playwright is not first-line.
- Auth/session:
  - First slice uses fixture replay only.
  - If OpenAPI requires a Bearer token in a later live run, the token must come from environment or repo-external secrets.
  - Do not store tokens, cookies, account passwords, or browser storage state in the repository.
- Search endpoint/path:
  - OpenAPI references commonly use a search-like `ZzkDocuments` endpoint with query, page index, and page size parameters.
  - Treat endpoint names and fields as a fixture contract until live endpoint health is explicitly verified.
- Detail fetch:
  - OpenAPI article detail or public article URL fetch can be added in a later slice.
  - First slice only supports mocked JSON detail fetch by post id.
- Comments/media:
  - Comments are not first-slice input.
  - Images and attachments are not first-slice input.
- Known blockers:
  - Search/API behavior may require auth or may have changed.
  - Blog content has high variance: original deep technical posts coexist with reposts, training content, shallow tutorials, and SEO aggregation.
  - Old Chinese technical posts may be useful for fundamentals but weak for fast-moving AI Agent topics.
  - HTML layout and code-block extraction need fixture-backed review before scheduler use.

## Reuse

- Official docs:
  - Cnblogs OpenAPI help page.
  - Cnblogs RSS feeds for fallback subscriptions.
- Open-source references:
  - Not required for the first slice.
- Reuse decision:
  - Keep a local `httpx` connector with optional Bearer token support.
  - Do not add a third-party Cnblogs client dependency.
  - Keep platform connector isolated behind the common connector dataclasses.

## Extraction

- Core fields:
  - Cnblogs post id.
  - title.
  - summary or content preview.
  - canonical post URL.
  - author or blogger name.
  - blog app/name.
  - published date.
  - view count.
  - comment count.
  - category/tags when present.
  - source API path and raw payload.
- Source_role hints:
  - practitioner.
  - open_source_maintainer only when author identity is verified outside Cnblogs.
  - trainer/content_marketer when post structure indicates training promotion.
- Evidence_type hints:
  - engineering_blog.
  - framework_pain_point.
  - production_debugging.
  - source_code_analysis.
  - repost only when source attribution suggests copied content.
- Noise patterns:
  - Training ads and course funnels.
  - Copy-paste tutorials without original troubleshooting.
  - SEO keyword aggregation.
  - Pure install notes with no failure mode, tradeoff, benchmark, or source analysis.
  - Outdated AI tooling content unless it contains durable engineering lessons.

## Scoring Defaults

- Default priority:
  - P2/P3 for metadata and broad technical posts.
  - P3/P4 for shallow tutorials and repost-like content.
- Promotion rules:
  - Production debugging, incident-style analysis, benchmark, or source-code deep dive => P1/P2.
  - Go/runtime/distributed systems/database/cache/MQ/observability post with concrete evidence => P1/P2.
  - AI Agent/RAG/eval implementation post with code, metrics, or failure analysis => P1/P2.
  - Post linking to GitHub issues, papers, docs, or postmortems => expansion candidate.
- Demotion rules:
  - High noise risk, training promotion, or repost without original evidence => P4.
  - Off-domain Java/.NET/front-end content without system/performance/company relevance => P4/P3.
  - Old fast-moving tooling notes without durable lesson => P4/P3.
- Expansion triggers:
  - Fetch full article for P1/P2 candidates.
  - Expand linked GitHub, official docs, papers, or postmortems.
  - Same-author expansion only after repeated high-value posts.

## First Slice

- Minimal query:
  - Fixture replay for an OpenAPI `ZzkDocuments`-like JSON payload.
- Minimal fetch:
  - Mocked HTTP search and detail tests only.
  - No live request and no scheduler integration.
- Acceptance criteria:
  - Parser extracts title, canonical URL, summary snippet, author, blog name, post id, published date, view/comment counts, and tags/categories when present.
  - Malformed records are skipped explicitly.
  - Detail fetch returns raw JSON for article detail.
  - HTTP 401/403/404/429/5xx map to standard connector errors.
  - No cookie, browser session, stored token, or new dependency is required.

## References

- Cnblogs OpenAPI help: https://openapi.cnblogs.com/help
