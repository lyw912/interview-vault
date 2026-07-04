# Source: Nowcoder

## Value

- Question domains:
  - 面试到底问什么。
  - 题目、追问链路、轮次和公司/岗位差异。
  - 求职者/实习生/校招生如何准备和复盘。
  - 笔试、测评、项目深挖、八股与系统设计高频模式。
- Target roles:
  - AI application / Agent engineering.
  - Go backend / distributed systems.
  - Risk control / performance / infrastructure.
  - TikTok Shop / ByteDance-like backend roles.
- Expected high-value items:
  - 一手面经，包含公司、岗位、轮次、题目和追问。
  - 带时间线、准备材料、结果反馈的复盘。
  - 评论区补充的题目、部门信息、追问和反驳。
  - 可聚类成 interview_question_map 的重复高频问题。

## Acquisition

- Recommended mode:
  - P2 first slice: fixture replay and parser contract.
  - Live path: HTTP + cookie/header for search/list/detail pages when stable.
  - Playwright only for login/session repair, JS-rendered diagnostics, or anti-bot diagnosis.
- Auth/session:
  - Do not store cookies or Playwright storage state in the repository.
  - Cookie/header values must come from repo-external secrets.
  - Some pages are publicly readable, but pagination/search and detail shape should be treated as unstable.
- Search endpoint/path:
  - Public pages expose interview-experience lists and discussion detail URLs.
  - No stable official public API for scraping public 面经 content was found.
  - Official Nowcoder API material is oriented toward enterprise recruiting/assessment integrations, not public discussion content ingestion.
  - Current observed PC search request for live healthcheck is `POST https://gw-c.nowcoder.com/api/sparta/pc/search` with JSON body fields `type`, `query`, `page`, `order`, and `tag`; treat this as an unstable private web endpoint and keep fixture replay as the contract.
- Detail fetch:
  - Detail pages are required for full interview questions and round structure.
  - Search/list results should be treated as discovery candidates only.
- Comments/media:
  - Comments can be represented as `comment_supplement` evidence.
  - Fetch only top/high-signal comments for P0/P1 items or where comments add new question evidence.
- Known blockers:
  - Anti-bot, login prompts, route changes, and JS-rendered fields may appear.
  - Search/list payload shape may change without notice.
  - Do not bypass captcha or access controls.

## Reuse

- Official docs:
  - No stable official public content API for Nowcoder 面经 ingestion was found.
- Open-source references:
  - Public crawler examples tend to rely on HTML parsing, cookies, Selenium/Playwright-like browser automation, or brittle endpoint assumptions.
- Reuse decision:
  - Keep the core connector interface and fixture replay independent.
  - Use external crawler references only to validate page shapes and failure modes.
  - Do not add a browser dependency before HTTP fixture replay and detail extraction contracts are in place.

## Extraction

- Core fields:
  - platform item id / discussion id.
  - title.
  - canonical URL.
  - author name.
  - excerpt/snippet.
  - company.
  - role/job category.
  - interview round/stage when present.
  - publish/update time.
  - reply/comment count.
  - view/like/heat count when present.
  - raw payload archive path.
- Source_role hints:
  - candidate / intern / new_grad for first-hand interview and prep reports.
  - interviewer when explicit.
  - training_marketer for course ads, paid groups, and template reposts.
- Evidence_type hints:
  - first_hand_interview.
  - successful_interview_review.
  - failed_interview_review.
  - written_test.
  - project_deep_dive.
  - interview_question_chain.
  - comment_supplement.
  - marketing_content.
- Noise patterns:
  - Training ads and paid community funnels.
  - Copy-paste 八股 lists without company/round/evidence.
  - Vague “许愿/求捞/泡池” posts without concrete questions.
  - Duplicated content reposted across tags.
  - Non-target pure Java-only content unless tied to systems/performance/risk/company evidence.

## Scoring Defaults

- Default priority:
  - First-hand company/role/round/question evidence starts at P1.
  - Discovery-only list snippets without enough detail start P2/P3 until detail fetch.
- Promotion rules:
  - Concrete company + role + round + question list => at least P1.
  - Follow-up chains or project deep-dive evidence => P0/P1 depending on target relevance.
  - ByteDance/TikTok Shop-like backend, risk, performance, distributed systems, Go, or AI Agent content => promote.
  - Repeated question across multiple reports => expansion/interview_question_map candidate.
- Demotion rules:
  - Marketing/training content => P4 unless manually whitelisted.
  - Vague status-only job process posts => P4/P3.
  - Low-density generic 八股 without target evidence => P4/P3.
- Expansion triggers:
  - Same company/team/role.
  - Same author with multiple high-signal reports.
  - Same round/topic repeated across reports.
  - Comments adding new questions or correction.

## First Slice

- Minimal query:
  - Fixture replay for a Nowcoder-like discussion list/search payload containing first-hand interview, project deep-dive, and noise records.
- Minimal fetch:
  - No live fetch in the first slice.
  - Normalize fixture payload into connector `DiscoveryResult` dataclasses.
- Acceptance criteria:
  - Fixture parser extracts title, canonical URL, author, snippet, publish time, platform id, and raw metadata.
  - Unsupported/low-information records are skipped explicitly.
  - No network access and no cookies are required.

## Live Healthcheck

- Command:
  - `job-intel healthcheck-nowcoder`
- Secret/config sources:
  - `JOB_INTEL_NOWCODER_COOKIE`.
  - `JOB_INTEL_NOWCODER_USER_AGENT`.
  - repo-external `nowcoder.headers` or `nowcoder.cookie` under `JOB_INTEL_SECRETS_DIR`.
- Behavior:
  - Without cookie/header config, reports `degraded` and does not attempt live search.
  - With config, performs a low-limit platform search for connector readiness.
  - Maps auth, rate limit, captcha/block, timeout, server, and schema failures into explicit connector health messages.
  - Browser login export for Nowcoder confirms login through `profile/user-info-v2` before capturing `/api/sparta/pc/search`, because visitor cookies can exist before the user is actually authenticated.
- Boundary:
  - Healthcheck proves only current session/search reachability.
  - It does not bypass captcha, solve login, or persist browser/session state.

## Detail Extraction Fixture Contract

- Inputs:
  - Archived detail JSON or archived HTML.
  - No live request is required for extraction replay.
- Output fields:
  - title.
  - canonical URL.
  - author.
  - company.
  - role.
  - clean text.
  - interview rounds.
  - questions/prompts per round.
  - high-signal comments.
  - evidence type hints.
- Current extraction rules:
  - Recognize common round labels such as `一面`, `二面`, `技术面`, `项目深挖`, `笔试`, and `反问`.
  - Treat numbered lines, question-mark sentences, and project prompts with `怎么/如何/什么/讲一次/设计` as question candidates.
  - Preserve high-signal comments that add follow-up questions, team hints, pprof/limit/degradation/security details, or interviewer additions.
  - Drop low-signal comments such as `许愿`, `蹲`, `求捞`, `cy`, and `插眼`.
- Non-goals:
  - No semantic clustering yet.
  - No LLM extraction.
  - No full comment crawling.

## Detail Fetch Contract

- Supported refs:
  - `discuss:<id>` platform item ids.
  - canonical URLs such as `https://www.nowcoder.com/discuss/<id>`.
- Fetch mode:
  - HTTP detail page fetch through the existing cookie/header-capable client.
  - Returns raw HTML in a connector `FetchedSnapshot` with `fetch_mode = http_cookie`.
- Error handling:
  - Unparseable refs raise `unsupported`.
  - 401/403 raises `auth_required`.
  - 404 raises `not_found`.
  - 429 raises `rate_limited`.
  - 5xx raises `server_error`.
  - captcha/login/block text raises `blocked_or_captcha`.
  - empty HTML raises `parse_empty`.
- Boundary:
  - Unit tests use mocked HTTP and local HTML fixtures only.
  - No live Nowcoder detail request is part of automated tests.
  - No Playwright or captcha bypass is used in this slice.

## Question Map Outcomes

- Input:
  - A `NowcoderDetailExtraction` object from archived JSON/HTML replay.
- Output:
  - `target_profile` for Nowcoder interview prep.
  - one `prep_gap` and one `prep_task` per source item when it contains extractable rounds/questions.
  - one `interview_question_map` per round with root question, follow-ups, company, role, depth level, evidence refs, and related prep task.
- Depth mapping:
  - `项目深挖`, online rollback, pprof, backlog, rate limit, degradation, and similar production prompts => `production`.
  - Go GC/GMP/source/runtime prompts => `source_code`.
  - Other concrete interview questions => `application`.
- Non-goals:
  - No cross-report clustering yet.
  - No automatic DB scan/CLI command until fetched snapshots and extracted documents are wired into this path.

## References

- Nowcoder public discussion/experience pages: https://www.nowcoder.com/discuss/experience
- Nowcoder public discussion pages: https://www.nowcoder.com/discuss/
