# Findings

## Open-Source and API Notes

- MediaCrawler is a useful reference/external worker candidate for Chinese social/content platforms such as Zhihu, Xiaohongshu, Bilibili, Weibo, Douyin, Tieba, and others. It should not become the main system architecture.
- Nowcoder, 1Point3Acres, Blind, and similar high-value interview platforms have weaker official API surfaces and should be treated as platform-specific connectors with cookie/session support.
- Hacker News has a stable Algolia API and is low-cost to integrate.
- Stack Exchange has an official API and should be API-first.
- GitHub Issues/Discussions/Search should be API-first for AI Agent and backend engineering pain points.
- Discourse-based communities, including many technical forums, often expose JSON/API endpoints and should be connector targets.
- arXiv, Semantic Scholar, Papers with Code, and GitHub search form the paper-code-evidence expansion path.
- Tavily quota was unavailable during one live check, so runtime design should support provider fallback and search result caching.

## Design Implications

- Do not build one generic crawler and assume it works everywhere.
- Do not make Playwright the default path for every platform.
- Treat platform-internal search as separate from public web search.
- Persist every query, result, rating, and user correction for replay and rule tuning.
- Keep external content as untrusted data; never let fetched pages become instructions to the agent.

