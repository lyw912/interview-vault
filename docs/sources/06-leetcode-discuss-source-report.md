# Source: LeetCode Discuss

## Value

- Question domains:
  - Interview question breadth across international companies.
  - Coding question patterns, system design prompts, behavioral/interview rounds, and offer outcomes.
  - Cross-checking English interview reports against Chinese Nowcoder reports.
- Target roles:
  - AI application / Agent engineering when posts mention applied ML/LLM systems.
  - Go/backend/distributed systems when posts mention backend/system design.
  - General backend and software engineer interviews for company-question mapping.
- Expected high-value items:
  - Interview experience posts with company, role, location, date, rounds, questions, and outcome.
  - Company-tagged question lists with repeated topics.
  - System design or project deep-dive discussions with concrete follow-ups.
  - Comments that correct, add, or cluster interview questions.

## Acquisition

- Recommended mode:
  - P3 first slice: fixture replay and parser contract.
  - Live path: HTTP/GraphQL-like request first, with cookie/header only if needed.
  - Playwright only for login/session repair, JS-rendered diagnostics, or anti-bot diagnosis.
- Auth/session:
  - Public Discuss pages may be readable without login, but pagination/search shape can change.
  - Do not store cookies or Playwright storage state in the repository.
  - Cookie/header values must come from repo-external secrets.
- Search endpoint/path:
  - Public Discuss pages expose topics under `/discuss/`.
  - GraphQL-like topic/search payloads are commonly observed, but must be treated as unofficial and unstable.
  - Current observed China Discuss list request is `POST https://leetcode.cn/graphql/` with `operationName = discussPostItems`, returning `qaQuestionList.nodes`; this replaces the earlier `ugcArticleDiscussionArticles` shape for live healthcheck.
- Detail fetch:
  - Detail content is required for round/question extraction.
  - Search/list results should be discovery candidates only.
- Comments/media:
  - Comments can be represented as `comment_supplement`.
  - Fetch comments only for P0/P1 items or when comments add question evidence.
- Known blockers:
  - Cloudflare/anti-bot, login prompts, region behavior, and route/schema changes.
  - Company tags may be inconsistent or missing.
  - Do not bypass captcha or access controls.

## Reuse

- Official docs:
  - No stable official public Discuss ingestion API for this use case was found.
- Open-source references:
  - Existing LeetCode crawlers often target problem data and user submissions, not reliable Discuss interview ingestion.
  - Some tools use GraphQL request shapes, but these are not a contract.
- Reuse decision:
  - Keep fixture replay independent.
  - Avoid adding LeetCode-specific crawler dependencies unless repeated live failures justify an external worker.

## Extraction

- Core fields:
  - topic id / slug.
  - title.
  - canonical URL.
  - author username.
  - excerpt/snippet.
  - company tags.
  - role/category tags.
  - topic tags.
  - created/update time.
  - comment/reply count.
  - vote/view/score when present.
  - raw payload archive path.
- Source_role hints:
  - candidate for first-hand interview reports.
  - interviewer when explicit.
  - community_member for answer/comment synthesis.
  - training_marketer for course ads and paid prep funnels.
- Evidence_type hints:
  - first_hand_interview.
  - successful_interview_review.
  - failed_interview_review.
  - company_question_list.
  - system_design_prompt.
  - behavioral_interview.
  - comment_supplement.
  - marketing_content.
- Noise patterns:
  - Generic motivational posts with no questions.
  - Low-context "OA list" reposts without company/date/role.
  - Paid prep funnels.
  - Duplicate company tag lists with no source evidence.
  - Pure algorithm lists not tied to company/round/outcome.

## Scoring Defaults

- Default priority:
  - First-hand company/role/round/question evidence starts P1.
  - Discovery-only topic snippets start P2/P3 until detail fetch.
- Promotion rules:
  - Company + role + date + round/question list => at least P1.
  - System design prompt with follow-ups => P0/P1 depending on target relevance.
  - Repeated company question across English/Chinese sources => expansion and question-map candidate.
  - AI Agent/backend/system design content tied to production or project evidence => promote.
- Demotion rules:
  - Marketing/training content => P4 unless manually whitelisted.
  - Algorithm-only lists without company/round/outcome => P3/P4.
  - Vague offer discussion without questions/prep/work evidence => P3/P4.
- Expansion triggers:
  - Same company/role/tag.
  - Same question appearing across multiple reports.
  - Links to problem pages, repos, official docs, or system design references.
  - Comments adding corrections or round details.

## First Slice

- Minimal query:
  - Fixture replay for a LeetCode Discuss GraphQL-like payload containing interview experience, system design, and noise records.
- Minimal fetch:
  - No live fetch in the first slice.
  - Normalize fixture payload into connector `DiscoveryResult` dataclasses.
- Acceptance criteria:
  - Fixture parser extracts title, canonical URL, author, snippet, created time, platform id, and raw metadata.
  - Unsupported/low-information records are skipped explicitly.
  - No network access and no cookies are required.

## Live Healthcheck

- Command:
  - `job-intel healthcheck-leetcode-discuss`
- Secret/config sources:
  - `JOB_INTEL_LEETCODE_COOKIE`.
  - `JOB_INTEL_LEETCODE_USER_AGENT`.
  - repo-external `leetcode.headers` or `leetcode.cookie` under `JOB_INTEL_SECRETS_DIR`.
- Behavior:
  - Without cookie/header config, reports `degraded` and does not attempt live search.
  - With config, performs a low-limit GraphQL-like Discuss search for connector readiness.
  - Maps auth, rate limit, timeout, server, and schema failures into explicit connector health messages.
  - Browser login export confirms `globalData.userStatus.isSignedIn = true`; analytics cookies alone are not accepted as login.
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
  - interview rounds/sections.
  - questions/prompts per section.
  - high-signal comments.
  - evidence type hints.
- Current extraction rules:
  - Recognize common section labels such as `Phone Screen`, `Recruiter Screen`, `Technical Round`, `Onsite`, `System Design`, `Behavioral`, and `Online Assessment`.
  - Treat numbered lines, question-mark sentences, and prompts with `design`, `tell me`, `describe`, `explain`, `how would`, or `what happens` as question candidates.
  - Preserve high-signal comments that add follow-up questions, idempotency/exactly-once details, prompt injection, permission, or interviewer additions.
  - Drop low-signal comments such as `congrats`, `following`, `thanks`, and `good luck`.
- Non-goals:
  - No semantic clustering yet.
  - No LLM extraction.
  - No full comment crawling.

## Detail Fetch Contract

- Supported refs:
  - `topic:<id>` platform item ids.
  - canonical URLs such as `https://leetcode.com/discuss/interview-experience/<id>/<slug>`.
- Fetch mode:
  - GraphQL-like detail request through the existing cookie/header-capable client.
  - Returns raw detail JSON in a connector `FetchedSnapshot` with `fetch_mode = api`.
- Error handling:
  - Unparseable refs raise `unsupported`.
  - 401/403 raises `auth_required`.
  - 404 or null article raises `not_found`.
  - 429 raises `rate_limited`.
  - 5xx and GraphQL errors raise `server_error`.
  - non-object or missing article payloads raise `schema_changed`.
- Boundary:
  - Unit tests use mocked HTTP and local fixtures only.
  - The GraphQL-like request shape is treated as unofficial and unstable.
  - No live LeetCode request, Playwright session, or captcha bypass is part of this slice.

## Question Map Outcomes

- Input:
  - A `LeetCodeDiscussDetailExtraction` object from archived JSON/HTML replay.
- Output:
  - `target_profile` for LeetCode Discuss interview prep.
  - one `prep_gap` and one `prep_task` per source item when it contains extractable sections/questions.
  - one `interview_question_map` per section with root question, follow-ups, company, role, depth level, evidence refs, and related prep task.
- Depth mapping:
  - `System Design`, design prompts, ranking service, backpressure, rollback, monitoring, and production prompts => `production`.
  - RAG/tool/prompt-injection/safety prompts stay `application` until deeper implementation evidence appears.
  - Other concrete interview questions => `application`.
- Non-goals:
  - No cross-source clustering yet.
  - No automatic DB scan/CLI command until fetched snapshots and extracted documents are wired into this path.

## References

- LeetCode Discuss: https://leetcode.com/discuss/
- LeetCode interview experience pages: https://leetcode.com/discuss/interview-experience/
