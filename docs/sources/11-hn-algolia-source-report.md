# Source: HN Algolia

## Value

- Question domains:
  - 工程师/大佬/面试官如何看待能力成长和真实工作.
  - 真实工作里遇到什么具体问题.
  - 技术/框架的真实痛点和最佳实践.
  - 从一条内容扩展到证据链.
  - 最近值得关注什么.
- Target roles:
  - AI application / Agent engineering.
  - Go backend / distributed systems.
  - Infrastructure, observability, databases, performance, security, and production engineering.
- Expected high-value items:
  - Ask HN and story discussions about production failures, framework limitations, operational tradeoffs, and engineering judgment.
  - Comment threads from maintainers, experienced engineers, or practitioners with concrete caveats.
  - Links to primary sources such as GitHub issues, incident reports, engineering blogs, papers, benchmarks, and standards.
  - Fresh weak-signal discussions around Agent engineering, RAG, eval, workflows, model serving, and infra costs.

## Acquisition

- Recommended mode:
  - API-first through HN Algolia public REST endpoints.
- Auth/session:
  - No auth, cookie, API key, or browser session is required.
- Search endpoint/path:
  - `GET https://hn.algolia.com/api/v1/search`
  - `GET https://hn.algolia.com/api/v1/search_by_date`
  - Query parameters include `query`, `tags`, `numericFilters`, `page`, and `hitsPerPage`.
  - Useful tags include `story`, `comment`, `ask_hn`, `show_hn`, `front_page`, `author_:USERNAME`, and `story_:ID`.
- Detail fetch:
  - `GET https://hn.algolia.com/api/v1/items/:id`.
  - Item detail returns story metadata and nested child comments.
- Comments/media:
  - Comments are first-class HN items and can be fetched by `story_:ID` or nested item detail.
  - No media fetch is needed in the first slice.
- Known blockers:
  - HN threads can be opinionated, anecdotal, sarcastic, or off-topic; extraction needs strong noise filtering.
  - Comment trees can be large and must respect expansion budgets.
  - Some linked URLs may disappear or require separate archiving.
  - Official docs state a single-IP API request limit of 10,000 requests per hour; local scheduler must still set lower source-level limits.

## Reuse

- Official docs:
  - HN Search API documentation.
- Open-source references:
  - Not required for the first slice because the REST API is simple and documented.
- Reuse decision:
  - Keep a local `httpx` connector.
  - Do not add a third-party Hacker News or Algolia client dependency.
  - Treat API response fields as untrusted data and replay fixtures for schema drift.

## Extraction

- Core fields:
  - HN object id.
  - title or story title.
  - external URL and HN item URL.
  - author.
  - created timestamp.
  - points.
  - comment count.
  - tags.
  - story text and comment text.
  - parent/story id when present.
  - child comment ids and nested comment metadata for detail fetch.
- Source_role hints:
  - practitioner.
  - open_source_maintainer only when author identity is verified outside HN.
  - researcher only when the item links to a paper or formal research source.
- Evidence_type hints:
  - engineering_discussion.
  - practitioner_comment.
  - weak_signal.
  - incident_discussion when linked source or thread content supports it.
  - code_repository only after a linked repository is fetched from GitHub.
- Noise patterns:
  - Flamewars, jokes, culture-war tangents, and meta discussions without technical evidence.
  - One-line comments without concrete experience.
  - Vendor promotion without independent technical discussion.
  - Old discussions about fast-moving AI tooling unless they contain durable engineering tradeoffs.

## Scoring Defaults

- Default priority:
  - P2/P3 for story metadata and broad discussions.
  - Comments default to P3 unless they contain concrete production experience, maintainer insight, or expansion links.
- Promotion rules:
  - AI Agent/RAG/eval/tooling thread with concrete failure modes and strong comments => P1/P2.
  - Go/distributed systems/performance/observability thread with practitioner details => P1/P2.
  - High-quality comment linking to GitHub issue, paper, postmortem, or benchmark => expansion candidate.
  - Recent high-signal thread that exposes emerging interview-relevant topics => weak_signal_lead.
- Demotion rules:
  - High noise or low evidence thread => P4/P3.
  - Pure opinion without technical details => P4.
  - Off-domain startup/business/news threads => P4/P3 unless they map to target company/JD evidence.
- Expansion triggers:
  - Fetch item detail for P1/P2 stories.
  - Fetch top comments within comment budget.
  - Expand linked GitHub repositories/issues, papers, engineering blogs, and postmortems.
  - Create same-keyword or same-author searches only within an expansion budget.

## First Slice

- Minimal query:
  - Fixture replay for `/api/v1/search` story results using target-domain keywords.
- Minimal fetch:
  - Mocked HTTP search and item-detail tests only.
  - No live request and no scheduler integration.
- Acceptance criteria:
  - Parser extracts title, canonical URL, snippet text, author, created timestamp, HN id, points, comment count, tags, and linked URL.
  - Detail fetch returns raw JSON for item detail.
  - Comment fetch can flatten top-level nested child comments from an item detail payload.
  - HTTP 401/403/404/429/5xx map to standard connector errors.
  - No cookie, API key, browser session, or new dependency is required.

## References

- HN Search API documentation: https://hn.algolia.com/api
