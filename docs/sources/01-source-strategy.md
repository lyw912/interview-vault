# Data Source and Connector Strategy

## Priority Model

Plan sources by value path, not by platform list. A platform is useful only if it contributes to one or more question domains.

## Confirmed Connector Priority

First implementation/design priority:

1. Zhihu collections/search.
2. Nowcoder.
3. LeetCode Discuss.
4. GitHub Issues/Discussions/Search.
5. arXiv + Semantic Scholar + Papers with Code.
6. HN Algolia.

Rationale:

- Start with Chinese material and the user's existing Zhihu preference signal.
- Move from Chinese preparation/interview sources to LeetCode Discuss for interview-question breadth.
- Add GitHub after the interview/preparation pipeline is proven, because it supports real engineering pain points and AI Agent framework issues.
- Add paper/code expansion after GitHub because the evidence chain depends on repo/issue linking.
- Add HN later as a stable but more foreign-context engineering discussion source.

For the full source-tier policy, see [02-source-tiers.zh-CN.md](02-source-tiers.zh-CN.md).

For comment acquisition rules, see [03-comment-fetch-policy.zh-CN.md](03-comment-fetch-policy.zh-CN.md).

## Source Groups

### Interview and Preparation Sources

High priority:

- Nowcoder: Chinese interview reports, written tests, company-specific experiences, preparation discussions.
- LeetCode Discuss: company-tagged interview experiences, coding patterns, system design discussion.
- 1Point3Acres: overseas interview reports and preparation paths.
- Zhihu: collections, answers, articles, interview topics, long-form career and technical discussions.

Medium priority:

- V2EX: job, career, backend, Go, AI discussions.
- Juejin/CSDN/blogs: only if quality filters are strong.
- Stack Overflow: mostly technical pain points; interview-specific content is lower priority.

### Real Engineering and Framework Sources

High priority:

- GitHub Issues/Discussions for target frameworks and infrastructure.
- Hacker News Ask HN and technical discussions.
- Reddit:
  - r/ExperiencedDevs.
  - r/golang.
  - r/LocalLLaMA.
  - r/MachineLearning.
  - AI Agent related subreddits when quality is acceptable.
- Discourse forums:
  - OpenAI Community.
  - LangChain forum.
  - Hugging Face forum.
  - framework-specific communities.

### AI Agent Sources

High priority:

- LangChain/LangGraph GitHub issues and discussions.
- LlamaIndex GitHub issues and discussions.
- CrewAI and AutoGPT issues/discussions.
- OpenAI Community forum.
- Hugging Face forum.
- Papers with Code.
- arXiv and Semantic Scholar.

### Company and JD Sources

Use for JD interpretation and target skill extraction:

- Company career pages.
- Official JD pages.
- Company technical blogs.
- Engineering team blogs.
- Public talks and conference posts.

Do not over-prioritize company gossip/job-choice content in v1.

## Explicitly Deprioritized

- Maimai: useful for company/team intelligence, but not central to interview questions, learning paths, or engineering capability.
- Blind: useful for Silicon Valley company/team discussion, but v1 should not treat it as core unless overseas job targeting becomes important.
- Pure Java backend sources: hidden by default unless tied to hard systems, performance, risk, or target-company interview evidence.

## Connector Modes

### API-First

Use when available:

- GitHub REST/GraphQL.
- HN Algolia.
- Stack Exchange API.
- Reddit API/PRAW.
- arXiv.
- Semantic Scholar.
- Papers with Code.
- Discourse JSON/API endpoints.

### HTTP + Cookie/Header

Use for platform-internal logged-in search and detail fetch when stable enough:

- Nowcoder.
- Zhihu.
- 1Point3Acres.
- LeetCode pages/GraphQL when applicable.
- Some forums and content platforms.

### Playwright Fallback

Use only for:

- login/session repair.
- pages that require JS rendering.
- diagnosing anti-bot or cookie issues.
- occasional snapshot capture.

Do not make Playwright the default for all pages.

### External Worker Reuse

Use high-star or proven projects as reference/external workers when they already solve platform-specific signatures or login flows. Keep the core system independent.

Candidate example:

- MediaCrawler for Chinese social/content platforms. Treat it as a worker/reference, not the main project.

## Source Quality Notes

For each source maintain:

- expected value.
- platform risk.
- login requirement.
- connector mode.
- rate limit.
- parser maturity.
- noise patterns.
- default priority.
- expansion policy.
