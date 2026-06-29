# Preplan Migration Manifest

All active preplan knowledge was migrated into root-level development locations on 2026-06-29.

## Active Docs Copied To `docs/`

- `docs/00-locked-question-domains.zh-CN.md`
- `docs/01-product-definition.md`
- `docs/02-question-domains.md`
- `docs/03-architecture.md`
- `docs/04-content-lifecycle.md`
- `docs/05-scoring-and-preferences.md`
- `docs/06-roadmap.md`
- `docs/07-weak-signal-leads.zh-CN.md`
- `docs/08-knowledge-consumption-and-obsidian.zh-CN.md`
- `docs/09-technical-selection.zh-CN.md`
- `docs/10-repository-structure-and-dev-workflow.zh-CN.md`
- `docs/11-codex-integration-and-preference-loop.zh-CN.md`
- `docs/12-development-readiness-audit.zh-CN.md`
- `docs/13-priority-implementation-plan.zh-CN.md`
- `docs/decisions/ADR-001-local-first-hybrid-connectors.md`
- `docs/decisions/ADR-002-discrete-evidence-scoring.md`
- `docs/decisions/ADR-003-platform-internal-search-first-class.md`
- `docs/schemas/01-core-schema.md`
- `docs/sources/01-source-strategy.md`
- `docs/sources/02-source-tiers.zh-CN.md`
- `docs/sources/03-comment-fetch-policy.zh-CN.md`
- `docs/workflows/01-operating-workflows.md`

## Historical Files Archived Here

- `README.preplan.md`
- `AGENTS.preplan.md`
- `task_plan.preplan.md`
- `findings.preplan.md`
- `progress.preplan.md`

## Skills Migrated

- `preplan-job-intel-knowledge-agent/.codex/skills/job-intel-grill-calibrator` -> `.codex/skills/job-intel-grill-calibrator`
- `preplan-job-intel-knowledge-agent/.codex/skills/job-intel-source-researcher` -> `.codex/skills/job-intel-source-researcher`

## Future Rule

Use root `docs/` and root `.codex/skills/` only. The preplan folder is historical input and should not be consulted during normal development.
