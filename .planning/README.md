# Planning Workspace

This directory stores task-scoped working memory. It is not the source of truth for product or architecture decisions.

## When To Create A Task Plan

Create a task directory only for complex work:

- 5+ expected tool calls.
- Multi-file edits.
- Research, migration, architecture, or audit work.
- Long-running work that may need recovery.
- User explicitly asks for planning or tracking.

Do not create planning files for small single-step tasks.

## Directory Shape

```text
.planning/
  2026-06-29-repository-preparation/
    task_plan.md
    findings.md
    progress.md
    summary.md
  archive/
```

## Lifecycle

1. During a complex task, write `task_plan.md`, `findings.md`, and `progress.md`.
2. At task completion, write a compact `summary.md`.
3. Promote stable decisions to `docs/` or `docs/decisions/`.
4. Archive or delete old raw planning files once their stable conclusions are promoted.

## Recovery Rule

Do not scan all planning folders. Read a task planning folder only when the user explicitly resumes that task or when the current task is a direct continuation.
