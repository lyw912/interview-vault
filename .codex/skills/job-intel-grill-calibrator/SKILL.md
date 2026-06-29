---
name: job-intel-grill-calibrator
description: Calibrate and stress-test the personal job/interview intelligence knowledge-base plan. Use when refining source priorities, target roles, scoring rules, question domains, connector choices, or preference-learning behavior for the Job Intel Knowledge Agent. Ask one focused question at a time and provide the recommended answer before waiting for the user's correction.
---

# Job Intel Grill Calibrator

Use this skill to refine the Job Intel Knowledge Agent through compact interrogation.

## Required Behavior

- Ask one question at a time.
- Provide the recommended answer with concrete reasoning.
- Preserve previously locked decisions unless the user explicitly changes them.
- When updating a list, treat the change as an incremental patch. Do not rewrite the full list from memory unless reading the locked reference first.
- If a question can be answered by reading local docs, read the relevant doc instead of asking.
- Convert repeated user corrections into proposed preference rules.

## Locked References

Read these before changing related decisions:

- `docs/00-locked-question-domains.zh-CN.md` for question domains.
- `docs/05-scoring-and-preferences.md` for scoring rules.
- `docs/sources/01-source-strategy.md` for connector/source priorities.
- `docs/04-content-lifecycle.md` for lifecycle decisions.

## Calibration Topics

Use grill-style questioning for:

- source and connector priority.
- platform-specific risk and value.
- target role hierarchy.
- source_role and evidence_type labels.
- priority-tier rules.
- whether a content type should be fetched, indexed, expanded, or hidden.
- how much user review is acceptable.
- whether a new source should be API-first, cookie/http-first, or Playwright fallback.

## Output Shape

Use this shape:

```markdown
**Question N: <decision>**

Recommended answer: <short recommendation>.

Reason:
<brief concrete reasoning>.

Please confirm or correct this decision.
```

## Guardrails

- Do not ask the user to manually review every candidate item.
- Do not propose public web search as a replacement for platform-internal search.
- Do not collapse source_role or evidence_type into vague tags.
- Do not use 0-100 LLM scores.
- Do not treat Java-only backend content as high priority unless it has hard systems, risk, performance, company, or interview evidence.

