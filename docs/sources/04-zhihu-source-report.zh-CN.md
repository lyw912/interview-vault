# Source: Zhihu

## Value

- Question domains:
  - 面试到底问什么。
  - 求职者/实习生/校招生是怎么准备和复盘的。
  - 工程师/大佬/面试官如何看待能力成长和真实工作。
  - 技术/框架的真实痛点和最佳实践。
  - 从一条内容扩展到证据链。
- Target roles:
  - AI application / Agent engineering.
  - Go backend / distributed systems.
  - Risk control / performance / infrastructure.
- Expected high-value items:
  - 收藏夹中用户已保存的高信号答案、文章、问题。
  - 中文长文面试复盘、学习路径、项目深挖经验。
  - 面试官或资深工程师对能力模型、技术深度的判断。
  - 评论区中的作者补充、反驳、同岗位/同团队信息。

## Acquisition

- Recommended mode:
  - P1 first slice: fixture replay and manual batch import.
  - Live path: HTTP + cookie/header for platform-internal search/detail.
  - Playwright only for login/session repair, JS-rendered diagnostics, or obtaining browser-authenticated request context.
- Auth/session:
  - Do not store cookies or Playwright storage state in the repository.
  - Cookie/header values must come from repo-external secrets, for example `%USERPROFILE%\.job-intel\secrets\`.
  - Unofficial API references require copying the browser request `Cookie` header, not `document.cookie`, because some values are HttpOnly.
- Search endpoint/path:
  - Publicly observed path: `https://www.zhihu.com/api/v4/search_v3?...`.
  - Treat this endpoint as unstable and protected by anti-abuse controls.
- Detail fetch:
  - Answer/question/article/member v4 JSON endpoints are available in unofficial API references, but field shape and auth requirements may change.
- Comments/media:
  - Comments can be represented as `comment_supplement` evidence.
  - Fetch top/high-signal comments only for P0/P1 or explicitly useful weak signals.
- Known blockers:
  - Search can return abnormal-request blocking such as error code `40362`.
  - Login, cookies, request signatures, and anti-bot behavior are unstable.
  - Do not bypass captcha or access controls.

## Reuse

- Official docs:
  - No stable official public Zhihu API for this use case was found.
- Open-source references:
  - MediaCrawler supports Zhihu keyword search, specified content, comments, creator pages, login-state cache, and proxy modes.
  - zhihuapi-py documents unofficial v4 endpoints and cookie requirements.
- Reuse decision:
  - Use MediaCrawler as a reference/external-worker candidate, not as core runtime dependency in this repo.
  - Keep our connector interface and fixture replay independent.

## Extraction

- Core fields:
  - platform item id.
  - item type: answer, article, question, pin, collection item.
  - title/question title/article title.
  - canonical URL.
  - author name and url token when available.
  - excerpt/snippet.
  - voteup/upvote count.
  - comment count.
  - created/updated time.
  - raw payload archive path.
- Source_role hints:
  - candidate / intern / new_grad for firsthand prep and interview content.
  - interviewer / senior_engineer / engineer for capability judgment.
  - open_source_maintainer for framework limitation discussions.
  - training_marketer for course ads and sales funnels.
- Evidence_type hints:
  - first_hand_interview.
  - successful_interview_review.
  - failed_interview_review.
  - learning_path.
  - technical_judgment.
  - architecture_article.
  - comment_supplement.
  - marketing_content.
- Noise patterns:
  - Training ads and paid community funnels.
  - Generic Java 八股整理 without target-company or hard-systems evidence.
  - Emotional job-choice posts without concrete interview/prep/work evidence.
  - Copy-paste aggregation and low-density listicles.

## Scoring Defaults

- Default priority:
  - Discovery results start P3/P2 until evidence and source role are clear.
- Promotion rules:
  - Firsthand interview report with company/role/round/question details.
  - Prep path from similar background with concrete timeline/materials/outcome.
  - Senior/interviewer capability judgment tied to target domains.
  - AI Agent / Go backend / risk-control production issue with concrete evidence.
- Demotion rules:
  - High noise risk and no first-hand evidence => P4.
  - Marketing/training content => P4 unless manually whitelisted.
  - Pure Java backend content stays hidden unless tied to systems/performance/risk/company evidence.
- Expansion triggers:
  - Same author if the item is P0/P1 and author has repeated high-signal posts.
  - Same company/team/role keywords from interview reports.
  - Links to GitHub issues, papers, code, benchmarks, official docs.
  - High-value comment with new evidence or rebuttal.

## First Slice

- Minimal query:
  - Fixture replay for a `search_v3`-like JSON payload containing answer/article/question results.
- Minimal fetch:
  - No live fetch in the first slice.
  - Normalize fixture payload into connector `DiscoveryResult` dataclasses.
- Acceptance criteria:
  - Fixture parser extracts title, canonical URL, author, snippet, published time, platform id, and raw payload.
  - Unsupported/unknown result types are skipped explicitly.
  - No network access and no cookies are required.

## Manual Batch Import

- Offline command:
  - `job-intel import-zhihu-search-json --json-path <path> --query "<query>"`
- Input:
  - A browser/exported `search_v3`-like JSON object.
  - The export file must not contain cookies, passwords, storage state, or other session secrets.
- Behavior:
  - Normalize answer/article/question results through the Zhihu fixture parser.
  - Create/update `source`, `query`, `discovery_result`, `candidate`, and archive JSON records.
  - Deduplicate candidates by canonical URL.
  - Store raw normalized payload in the local archive, not in Obsidian projection files.
- Non-goals:
  - No live fetch.
  - No captcha/login bypass.
  - No committed session state.

## Live Healthcheck

- Command:
  - `job-intel healthcheck-zhihu`
- Secret/config sources:
  - `JOB_INTEL_ZHIHU_COOKIE`.
  - `JOB_INTEL_ZHIHU_USER_AGENT`.
  - repo-external `zhihu.headers` or `zhihu.cookie` under `JOB_INTEL_SECRETS_DIR`.
- Behavior:
  - Without cookie/header config, reports `degraded` and does not attempt live search.
  - With config, performs a low-limit platform search for connector readiness.
  - Maps `40362`, auth, rate limit, timeout, server, and schema failures into explicit connector health messages.
- Boundary:
  - Healthcheck proves only current session/search reachability.
  - It does not bypass captcha, solve login, or persist browser/session state.

## Detail Fetch Contract

- Supported refs:
  - `answer:<id>` platform item ids.
  - `article:<id>` platform item ids.
  - `question:<id>` platform item ids.
- Fetch mode:
  - Unofficial v4-style JSON detail endpoints through the existing cookie/header-capable client.
  - Returns raw detail JSON in a connector `FetchedSnapshot` with `fetch_mode = api`.
- Error handling:
  - Missing or unsupported platform ids raise `unsupported`.
  - 401/403 raises `auth_required`.
  - 404 raises `not_found`.
  - 429 raises `rate_limited`.
  - 5xx raises `server_error`.
  - Zhihu abnormal-request code `40362` raises `blocked_or_captcha`.
  - non-object JSON raises `schema_changed`.
- Boundary:
  - Unit tests use mocked HTTP and local JSON fixtures only.
  - No live Zhihu detail request, comments crawling, Playwright session, or captcha bypass is part of this slice.

## Candidate Rating and Prep Outcomes

- Command:
  - `job-intel evaluate-zhihu-candidates`
- Inputs:
  - Existing `candidate` rows whose discovery result source is `zhihu`.
  - Offline imports are enough; no live fetch or LLM call is required.
- Behavior:
  - Applies deterministic `RatingBundle` judgments with evidence spans.
  - Updates `candidate.priority_tier`, `next_action`, `rating_json`, source-role hints, evidence-type hints, question domains, and target domains.
  - Creates `target_profile`, `prep_gap`, `prep_task`, and interview question maps for P0/P1 examples.
  - Keeps marketing/training-like content as P4/skip and does not create prep outcomes.
- Current fixture examples:
  - AI Agent interview/prep item => P1/fetch and interview question map.
  - Go runtime/GC/pprof project deep-dive item => P0/expand and prep task.
  - Training/paid-community item => P4/skip.

## References

- MediaCrawler repository: https://github.com/NanmiCoder/MediaCrawler
- MediaCrawler Zhihu 40362 issue: https://github.com/NanmiCoder/MediaCrawler/issues/435
- Unofficial zhihuapi-py docs: https://syaning.github.io/zhihuapi-py/
- Historical Zhihu API notes: https://yifei.me/note/460
