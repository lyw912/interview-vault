# Source: GitHub Issues, Discussions, and Search

## Value

- Question domains:
  - Real engineering pain points and best practices.
  - AI Agent framework limitations, workarounds, maintainer judgments, and release/PR evidence.
  - Go/backend/infrastructure production tradeoffs.
  - Evidence-chain expansion from articles and interview topics into repos, issues, PRs, and docs.
- Target roles:
  - AI application / Agent engineering.
  - Go backend / distributed systems.
  - Risk control / performance / infrastructure.
- Expected high-value items:
  - Maintainer issue comments explaining limitations or accepted fixes.
  - Bug reports with reproduction, workaround, linked PR/release, and production symptoms.
  - Discussions comparing patterns or deployment tradeoffs.
  - Issues/PRs in LangChain, LangGraph, LlamaIndex, OpenAI SDK/examples, CrewAI, AutoGPT, Go runtime/backend infra repos.

## Acquisition

- Recommended mode:
  - API-first.
  - REST search for issues/PRs.
  - REST issues/comments and PR/release endpoints for detail enrichment.
  - GraphQL for Discussions where REST coverage is insufficient.
- Auth/session:
  - Prefer unauthenticated fixture replay and low-volume public API calls first.
  - GitHub token is optional but recommended for rate limits.
  - Do not store tokens in the repository.
  - Token values must come from environment variables or repo-external secrets.
- Search endpoint/path:
  - REST: `GET https://api.github.com/search/issues`.
  - REST issue detail/comments: repository issue endpoints.
  - GraphQL: `search` and repository discussions where needed.
- Detail fetch:
  - Required for maintainer comments, linked PRs, labels, reactions, and timeline context.
- Comments/media:
  - Comments are first-class evidence when they include maintainer replies, workarounds, root cause, reproduction, or version information.
  - Fetch comments for P0/P1 or high-expansion issues.
- Known blockers:
  - API rate limits.
  - Search query limits.
  - GraphQL schema and token scopes for Discussions.
  - Repository rename/archive/deletion.

## Reuse

- Official docs:
  - GitHub REST API search/issues/comments docs.
  - GitHub GraphQL API docs for Discussions.
- Open-source references:
  - Octokit clients can be reference implementations, but core v1 can use `httpx`.
- Reuse decision:
  - Keep our connector interface independent.
  - Use official API semantics and fixture replay.
  - Do not add Octokit unless repeated API ergonomics justify it.

## Extraction

- Core fields:
  - repository full name.
  - issue/PR/discussion id and number.
  - title.
  - canonical URL.
  - author login.
  - state.
  - labels.
  - snippet/body excerpt.
  - created/updated/closed time.
  - comment count.
  - reactions when available.
  - raw payload archive path.
- Source_role hints:
  - maintainer.
  - contributor.
  - user_reporter.
  - open_source_maintainer.
  - framework_user.
- Evidence_type hints:
  - framework_pain_point.
  - maintainer_comment.
  - workaround.
  - bug_reproduction.
  - release_note.
  - pr_link.
  - production_symptom.
  - benchmark.
- Noise patterns:
  - "how do I start" support questions without evidence.
  - stale issues with no reproduction or maintainer signal.
  - dependency installation problems unrelated to target domains.
  - duplicate issues with no additional evidence.
  - bot-only threads.

## Scoring Defaults

- Default priority:
  - Maintainer or linked-PR issue with target-domain pain point starts P1/P0 depending on work value.
  - User-only issue with reproduction starts P2/P1 depending on relevance.
  - Generic support issue starts P3/P4.
- Promotion rules:
  - Maintainer accepted bug/limitation + workaround/release/PR => P0/P1.
  - AI Agent framework issue involving eval, memory, tool calling, retrieval, tracing, or safety => promote.
  - Go/runtime/backend infra issue with production symptoms, benchmark, or root cause => promote.
  - Issue cited by a high-value article/interview item => evidence-chain expansion.
- Demotion rules:
  - No reproduction and no maintainer reply => P3/P4.
  - Install/environment-only issue unrelated to target prep => P4.
  - Bot-only stale issue => P4.
- Expansion triggers:
  - Linked PR/release note.
  - Mentioned repo/package/version.
  - Maintainer comment with workaround or design rationale.
  - Repeated issue pattern across repos.

## First Slice

- Minimal query:
  - Fixture replay for GitHub REST issue-search and GraphQL discussion-like payloads.
- Minimal fetch:
  - No live fetch in the first slice.
  - Normalize fixture payload into connector `DiscoveryResult` dataclasses.
- Acceptance criteria:
  - Fixture parser extracts title, canonical URL, author, snippet, timestamp, platform id, repo, labels, state, comment count, and raw metadata.
  - Unsupported/low-information records are skipped explicitly.
  - No network access and no token are required.

## Live Healthcheck

- Command:
  - `job-intel healthcheck-github`
- Secret/config sources:
  - `JOB_INTEL_GITHUB_TOKEN`.
  - repo-external `github.token` under `JOB_INTEL_SECRETS_DIR`.
- Behavior:
  - Without token config, reports `degraded` and does not attempt live search.
  - With config, performs a low-limit REST issue search for connector readiness.
  - Maps auth, rate limit, timeout, server, and schema failures into explicit connector health messages.
- Boundary:
  - Healthcheck proves only current token/search reachability.
  - It does not persist tokens, private repo content, or raw snapshots.

## Detail Fetch API Contract

- Supported refs:
  - `issue:<owner>/<repo>#<number>`.
  - `discussion:<owner>/<repo>#<number>`.
  - Canonical GitHub issue/discussion URLs when platform id is absent.
- REST issue detail:
  - Fetches `GET /repos/{owner}/{repo}/issues/{issue_number}`.
  - Fetches `GET /repos/{owner}/{repo}/issues/{issue_number}/comments`.
  - Returns one `FetchedSnapshot` with `{"issue": ..., "comments": [...]}`.
- GraphQL discussion detail:
  - Fetches repository `discussion(number: ...)` plus first comments.
  - Returns one `FetchedSnapshot` with `{"discussion": ..., "comments": [...]}`.
- Error handling:
  - Unparseable refs raise `unsupported`.
  - 404 raises `not_found`.
  - non-object detail payloads and non-array REST comments raise `schema_changed`.
  - timeout/server/rate-limit/auth failures keep explicit connector errors.
- Boundary:
  - Unit tests use mocked HTTP and fixtures only.
  - Live detail tests require external token configuration and are not part of this slice.

## Detail Extraction Fixture Contract

- Inputs:
  - Archived REST issue detail plus comments.
  - Archived GraphQL discussion detail plus comments.
  - No live request is required for extraction replay.
- Output fields:
  - item type: issue or discussion.
  - title.
  - canonical URL.
  - repository.
  - number.
  - author.
  - clean text.
  - maintainer comments.
  - workaround snippets.
  - linked PR refs.
  - evidence type hints.
- Current extraction rules:
  - Treat `MEMBER`, `OWNER`, and `COLLABORATOR` comments as maintainer comments unless they are bot/stale-only comments.
  - Detect `Workaround:` snippets.
  - Detect `PR #123` references.
  - Detect release-like version mentions such as `v0.2.1`.
  - Mark production symptoms when text mentions production, latency, trace, metrics, dashboard, or debugging.
- Non-goals:
  - No timeline crawling yet.
  - No PR/release detail fetch yet.
  - No semantic cross-repo clustering yet.

## Evidence Chain Expansion Contract

- Inputs:
  - Fixture-backed `GitHubDetailExtraction`.
  - Existing `expansion_budget`.
  - Root id, parent item id, and evidence prefix.
- Expansion rules:
  - Linked `PR #123` creates a GitHub repo PR search task.
  - Release-like refs such as `v0.2.1` create a follow-up verification task.
  - Production symptoms create a neighboring repo issue search task.
  - Details without maintainer, PR, release, workaround, or production evidence create a cancelled task with `stop_reason = low_marginal_value`.
- Guardrails:
  - Every generated task goes through expansion budget checks.
  - Duplicate dedupe keys record `stop_reason = dedupe_hit`.
  - No live GitHub request is made by expansion generation itself.
  - No token, cookie, session, or private content is persisted.

## Archived Detail To Extracted Document Contract

- Inputs:
  - Successful connector `FetchedSnapshot` with raw issue/discussion detail payload.
  - Existing candidate id.
  - Local `data_dir`.
- Archive outputs:
  - Raw detail JSON under `data/archive/json/`.
  - Clean text under `data/archive/raw/` as `text/plain`.
  - Structured extraction JSON under `data/archive/json/`.
- Database outputs:
  - `fetched_snapshot` with `fetch_mode = api`, `status = success`, and `raw_json_path`.
  - `extracted_document` with title, author, source roles, evidence types, clean text path, structured JSON path, linked PR refs, extracted entities, maintainer comment summary, and confidence.
- Guardrails:
  - Failed connector snapshots are rejected.
  - Raw payload must contain issue or discussion detail.
  - Repeated imports for the same candidate and URL update the same snapshot/document ids.
  - SQLite and archive files remain source of truth; no Markdown projection is created in this slice.

## Knowledge Item Projection Contract

- Inputs:
  - Existing GitHub `extracted_document`.
  - Local structured extraction JSON path.
- Outputs:
  - One `knowledge_item` per GitHub extracted document.
  - `framework_pain_point` for ordinary GitHub pain-point documents.
  - `evidence_chain` when linked PR or release evidence is present.
  - Question domains include framework pain points, evidence-chain expansion, and production problems when supported by evidence types.
  - Target domains use canonical technical facets such as `ai_agent`, `tool_calling`, `tracing`, and `production_debugging` when text supports those labels. GitHub source identity remains source/evidence metadata, not a target domain.
- Guardrails:
  - Missing structured extraction files fail explicitly.
  - Claims and evidence refs are derived from archived extracted document data.
  - The projection is idempotent and updates the same knowledge item id for the same document.
  - This slice does not create Obsidian Markdown; Obsidian remains a separate projection.

## Offline Detail Import CLI

- Command:
  - `job-intel import-github-detail-json --json-path <path> --url <github-url> --candidate-id <id>`
- Behavior:
  - Reads an archived GitHub issue/discussion detail JSON object.
  - Requires an existing candidate id.
  - Creates/updates raw snapshot archive, extracted document, and knowledge item rows.
  - Prints snapshot, document, and knowledge item ids.
- Boundary:
  - No live GitHub request is made.
  - Live detail fetch from URL remains a separate slice because it requires repo-external token config for reliable testing.

## Live Detail Fetch CLI

- Command:
  - `job-intel fetch-github-detail --url <github-url> --candidate-id <id> [--platform-item-id <id>]`
- Required external config:
  - `JOB_INTEL_GITHUB_TOKEN`, or
  - `JOB_INTEL_SECRETS_DIR/github.token`.
- Behavior:
  - Refuses to run without external token config.
  - Fetches GitHub detail through the API connector.
  - Archives raw payload, extracts document data, and creates/updates a knowledge item.
  - Prints snapshot, document, and knowledge item ids.
- Test boundary:
  - Unit tests use mocked HTTP only.
  - No live GitHub request is part of the automated test suite.

## References

- GitHub REST Search API: https://docs.github.com/en/rest/search/search
- GitHub REST Issues API: https://docs.github.com/en/rest/issues/issues
- GitHub REST Issue comments API: https://docs.github.com/en/rest/issues/comments
- GitHub GraphQL API: https://docs.github.com/en/graphql
