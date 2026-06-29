# Job Intel Docs Index

This directory is the authoritative development and product source for the repository.

Do not read `preplan-job-intel-knowledge-agent/` for future development decisions. Its content has been migrated here, including historical planning records under `docs/preplan-history/`.

## Reading Order

1. `00-locked-question-domains.zh-CN.md`
2. `01-product-definition.md`
3. `03-architecture.md`
4. `04-content-lifecycle.md`
5. `05-scoring-and-preferences.md`
6. `sources/01-source-strategy.md`
7. `sources/02-source-tiers.zh-CN.md`
8. `09-technical-selection.zh-CN.md`
9. `10-repository-structure-and-dev-workflow.zh-CN.md`
10. `11-codex-integration-and-preference-loop.zh-CN.md`
11. `13-priority-implementation-plan.zh-CN.md`
12. `14-development-contract.zh-CN.md`
13. `15-environment-and-setup.zh-CN.md`
14. `16-planning-and-context-governance.zh-CN.md`
15. `17-operational-failure-model.zh-CN.md`
16. `18-preparation-outcome-metrics.zh-CN.md`
17. `19-slice-execution-workflow.zh-CN.md`

## Main Documents

- Locked question domains: `00-locked-question-domains.zh-CN.md`
- Product definition: `01-product-definition.md`
- Question domains: `02-question-domains.md`
- Architecture: `03-architecture.md`
- Content lifecycle: `04-content-lifecycle.md`
- Scoring and preferences: `05-scoring-and-preferences.md`
- Roadmap: `06-roadmap.md`
- Weak signal leads: `07-weak-signal-leads.zh-CN.md`
- Knowledge consumption and Obsidian: `08-knowledge-consumption-and-obsidian.zh-CN.md`
- Technical selection: `09-technical-selection.zh-CN.md`
- Repository structure and workflow: `10-repository-structure-and-dev-workflow.zh-CN.md`
- Codex integration: `11-codex-integration-and-preference-loop.zh-CN.md`
- Readiness audit: `12-development-readiness-audit.zh-CN.md`
- Priority implementation plan: `13-priority-implementation-plan.zh-CN.md`
- Development contract: `14-development-contract.zh-CN.md`
- Environment setup: `15-environment-and-setup.zh-CN.md`
- Planning/context governance: `16-planning-and-context-governance.zh-CN.md`
- Operational failure model: `17-operational-failure-model.zh-CN.md`
- Preparation outcome metrics: `18-preparation-outcome-metrics.zh-CN.md`
- Slice execution workflow: `19-slice-execution-workflow.zh-CN.md`
- External references: `references.md`

## Subdirectories

- `decisions/`: accepted ADRs.
- `schemas/`: conceptual schemas and controlled vocabularies.
- `sources/`: connector/source priority and acquisition policy.
- `workflows/`: operating workflows.
- `preplan-history/`: migrated historical planning files from the preplan folder.
- `.planning/<date>-<slug>/` at repository root: task-scoped working memory, not stable docs.

## Change Policy

Use incremental patches. If a locked decision changes, add or update an ADR and mention which existing docs are superseded. Do not silently rewrite locked docs or copy old preplan files back into active docs.

Do not use root `task_plan.md`, `findings.md`, or `progress.md` as permanent project memory. Keep task plans under `.planning/` and promote only stable conclusions into `docs/`.
