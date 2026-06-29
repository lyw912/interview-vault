# Product Definition

## Purpose

Create a personal intelligence system for job search and interview preparation. The system should discover and organize real evidence from forums, interview reports, engineering blogs, GitHub issues, discussions, papers, code repositories, JD pages, and user-provided bookmarks.

The system should help the user decide what to read, what to learn, what to ignore, and what to investigate next.

## User Profile

Primary target roles:

1. AI Agent / AI application engineer.
2. Go backend / distributed systems engineer.
3. Backend roles in risk control, performance, security, infrastructure, or technically hard product systems.
4. Ecommerce/trading/general backend when the content contains meaningful engineering depth.
5. Pure Java backend is hidden by default and only considered when the content has high system, performance, risk, or interview value.

Target company types:

- Large technology companies.
- Specialized high-growth companies.
- Strong startups with credible technical direction.
- AI Agent and AI application teams across domains.
- Backend, infra, risk, security, and performance-heavy teams.

## Product Principles

### Evidence First

Prefer content with concrete evidence:

- First-hand interview experience.
- Interviewer explanations.
- Engineering writeups.
- GitHub issues and maintainer comments.
- Official JD and technical blogs.
- Papers, benchmarks, repos, PRs, commits, and release notes.

LLM-generated summaries are allowed only as an organization layer over source evidence.

### Platform-Internal Search Matters

Public web search and Tavily are useful for cold start, but many high-value posts live behind platform search, logged-in pages, topic feeds, forum categories, or discussion indexes. Platform-internal search must be a first-class subsystem.

### Calibration Beats Manual Review

The user should not review every item. Instead, the system should ask compact grill-style questions when the preference model is uncertain or when a new source/category needs calibration. Corrections become durable rules.

### Local First

The v1 system should run locally, store content locally, and keep cookies/secrets local. It should work without a remote backend.

## Core Outputs

- Searchable local knowledge base.
- Candidate queue with priority tiers.
- Evidence-backed summaries.
- Interview question maps.
- JD-to-skill translation.
- Learning path evidence aggregation.
- Engineering problem and solution library.
- Paper-code-issue evidence chains.
- Weekly digest and reading queue.

