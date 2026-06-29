# Question Domains

Each item can belong to multiple question domains. These domains guide search, extraction, scoring, retrieval, and report generation.

## 1. What Interviews Actually Ask

- Company, team, role, round, and interviewer profile.
- Frequent questions, rare questions, follow-up chains, and question variants.
- Distribution across fundamentals, project deep dive, system design, coding, scenario questions, and open-ended questions.
- Team technical preferences, such as Go runtime, RAG eval, risk-control pipelines, Redis/Kafka, database transactions, and distributed systems.
- Depth classification:
  - Memorization level.
  - Application level.
  - Source-code level.
  - Production-experience level.
  - Research/innovation level.

## 2. What a JD Really Means

- Explicit skills, hidden skills, business complexity, and technical-stack profile.
- Mapping from JD text to likely interview topics.
- Which requirements are likely to be deeply tested and which are likely keyword padding.
- Possible company/team business direction, technical risk, and preparation priority.
- Search keywords and learning materials derived from the JD.

## 3. How Candidates, Interns, and New Graduates Prepare and Reflect

Focus on comparable paths and preparation evidence:

- Interview preparation timeline.
- Learning material choices.
- LeetCode/coding strategy.
- Fundamentals and "bagu" preparation strategy.
- Project preparation and storytelling.
- Application, written test, interview, offer, and rejection review.
- Success and failure reasons.
- Experiences from interns, new graduates, already-hired candidates, and early-career engineers at strong companies.
- How people with different backgrounds fill gaps, such as non-CS, AI transition, weak Go/backend background, or weak project experience.
- Internship conversion, spring/autumn recruitment, and social-hire transition routes.

## 4. How Engineers, Experts, and Interviewers Judge Growth and Real Work

Focus on high-quality judgment:

- Senior engineer learning paths, capability models, and technical judgment.
- Interviewer evaluation criteria, rejection reasons, and bonus points.
- Latest work achievements and technical direction shared by experts or engineering teams.
- Problems, decisions, and solutions from ordinary engineers in real work.
- Open-source maintainers explaining framework design, limitations, and issues.
- Company technical blogs, architecture evolution, incident reviews, engineering practices, and team culture.
- Long-term judgment about what a role actually requires.

## 5. Real Problems Encountered in Work

This is the production problem library:

- AI Agent engineering failures:
  - RAG quality.
  - Tool-call failures.
  - Workflow orchestration.
  - Evaluation.
  - Memory.
  - Cost.
  - Latency.
  - Observability.
  - Security.
- Go/backend performance:
  - goroutine leaks.
  - GC and memory.
  - lock contention.
  - network I/O.
  - runtime behavior.
  - pprof.
- Distributed systems:
  - consistency.
  - caching.
  - message queues.
  - databases.
  - rate limiting.
  - degradation.
  - capacity.
  - correctness.
- Risk control and security:
  - anti-abuse.
  - rule engines.
  - real-time features.
  - device fingerprinting.
  - adversarial behavior.
  - audit.
  - false positives.
- Ecommerce and trading:
  - inventory.
  - orders.
  - payment.
  - fulfillment.
  - idempotency.
  - compensation.
  - accounting consistency.
- Operations:
  - data quality.
  - monitoring.
  - alerting.
  - canary.
  - rollback.
  - online troubleshooting.

## 6. Real Pain Points and Best Practices of Technologies and Frameworks

- Bugs, limitations, workarounds, and best practices from GitHub Issues/Discussions, forums, and community Q&A.
- AI Agent stack:
  - LangChain.
  - LangGraph.
  - LlamaIndex.
  - CrewAI.
  - AutoGPT.
  - OpenAI API.
  - vector databases.
  - embeddings.
  - reranking.
  - agent evaluation.
- Go ecosystem:
  - Gin/Echo.
  - gRPC.
  - Kafka clients.
  - Redis clients.
  - GORM/sqlc.
  - OpenTelemetry.
  - pprof.
- Infrastructure:
  - Postgres.
  - Redis.
  - Kafka.
  - NATS.
  - ClickHouse.
  - Kubernetes.
  - Prometheus.
  - Jaeger.
- Track whether an issue is unresolved, solved, workaround-only, design limitation, version-specific, or best practice.
- Identify which pain points can become interview questions, learning materials, or project-deep-dive material.

## 7. Evidence-Chain Expansion

From one good item, generate structured expansion tasks:

- Original citations and linked references.
- High-value comments and replies.
- Other posts by the same author.
- Papers, PDFs, standards, benchmarks, whitepapers.
- GitHub repositories, issues, PRs, commits, release notes.
- Other interview reports for the same company, team, role, round, or interviewer style.
- Chinese and English discussions of the same issue.
- Supporting and opposing viewpoints.
- Follow-up updates, rebuttals, postmortems, and talks.
- From paper to code, from code to issue, from issue to best practice, from best practice to interview topic.
- Secondary searches by author, keyword, company, tech stack, error pattern, paper citation chain, and related framework.

## 8. What Deserves Attention Recently

- Daily/weekly new interview reports.
- JD trend changes.
- New AI Agent engineering practices.
- New papers and code.
- Items for deep reading, skimming, blacklist, or validation.
- Weekly preparation recommendations with source citations.
- Newly emerging frequent questions, technical trends, or company direction changes.

