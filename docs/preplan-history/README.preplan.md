# Job Intel Knowledge Agent

Personal local-first knowledge base for job search, interview preparation, and engineering capability intelligence.

This is not a resume project. It is a private tool for discovering, collecting, filtering, archiving, and synthesizing high-value interview posts, learning paths, engineering writeups, framework issues, papers, code repositories, and related evidence.

## Core Idea

Build a system that continuously answers:

- What do target companies, teams, and roles actually ask in interviews?
- What does a JD imply about real technical requirements and likely interview focus?
- How did similar candidates, interns, new graduates, and successful applicants prepare?
- How do senior engineers, interviewers, open-source maintainers, and engineering teams judge ability and solve real problems?
- What real engineering problems appear in AI Agent systems, Go/backend systems, risk control, performance, safety, and infrastructure?
- Which frameworks, APIs, and tools have real pain points or best practices?
- From one good item, what related papers, repos, issues, authors, comments, and follow-up discussions should be pulled next?
- What is worth reading this week?

## Locked Positioning

- Personal long-term tool first.
- Local-first and privacy-conscious.
- Not initially open-source productized.
- Not tied to any existing resume/project.
- Python-first for v1 because acquisition, extraction, LLM, and knowledge tooling are stronger there.
- Go/Java are target knowledge domains, not required implementation languages.

## Main Documents

- [Locked Question Domains 中文版](docs/00-locked-question-domains.zh-CN.md)
- [Product Definition](docs/01-product-definition.md)
- [Question Domains](docs/02-question-domains.md)
- [Architecture](docs/03-architecture.md)
- [Content Lifecycle](docs/04-content-lifecycle.md)
- [Data Sources and Connectors](docs/sources/01-source-strategy.md)
- [数据源分层策略](docs/sources/02-source-tiers.zh-CN.md)
- [评论抓取策略](docs/sources/03-comment-fetch-policy.zh-CN.md)
- [Scoring and Preference Model](docs/05-scoring-and-preferences.md)
- [Schemas](docs/schemas/01-core-schema.md)
- [Workflows](docs/workflows/01-operating-workflows.md)
- [Roadmap](docs/06-roadmap.md)
- [弱信号线索策略](docs/07-weak-signal-leads.zh-CN.md)
- [知识库消费端与 Obsidian 预留设计](docs/08-knowledge-consumption-and-obsidian.zh-CN.md)
- [技术选型与开发契约](docs/09-technical-selection.zh-CN.md)
- [仓库结构与开发流程](docs/10-repository-structure-and-dev-workflow.zh-CN.md)
- [Codex 集成与偏好学习闭环](docs/11-codex-integration-and-preference-loop.zh-CN.md)
- [开发就绪审计](docs/12-development-readiness-audit.zh-CN.md)
- [P0-Pn 完整实现计划](docs/13-priority-implementation-plan.zh-CN.md)
- [Codex Skills](.codex/skills)

## Suggested v1 Stack

- Runtime: Python.
- Storage: SQLite + file archive.
- Search: SQLite FTS5 first; vector index later.
- Web extraction: trafilatura/readability-style extraction, platform-specific parsers, optional Crawl4AI-style markdown extraction.
- Scheduler: SQLite-backed task table or APScheduler.
- UI: local web UI or CLI/TUI.
- Agent: API-call based LLM orchestration with explicit tools; Codex skills are used for design/research/calibration sessions, not as a required runtime dependency.

## Confirmed Connector Priority

1. Zhihu collections/search.
2. Nowcoder.
3. LeetCode Discuss.
4. GitHub Issues/Discussions/Search.
5. arXiv + Semantic Scholar + Papers with Code.
6. HN Algolia.

## Non-Goals

- No large distributed crawler in v1.
- No platform anti-bot arms race as the main project.
- No per-item manual review.
- No blind 0-100 LLM scoring.
- No hidden dependence on the current live-auction codebase.
