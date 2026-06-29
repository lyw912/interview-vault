# Scoring and Preference Model

## Principle

Do not ask an LLM to assign unstable 0-100 scores. Use discrete levels, explicit reasons, evidence spans, confidence, and deterministic rule-derived priority tiers.

## Rating Levels

Use the same level vocabulary across dimensions:

| Level | Meaning |
|---|---|
| none | No meaningful signal. |
| low | Weak signal; keep only if other dimensions are strong. |
| medium | Useful but not urgent. |
| high | Strong value; worth extraction or reading. |
| critical | Rare/high-impact item; should be prioritized. |

Internally map levels to numbers only for sorting. Do not expose fine-grained 80/81 style scores as meaningful judgments.

## Required Judgment Shape

Each dimension judgment should contain:

- `level`: one of `none`, `low`, `medium`, `high`, `critical`.
- `reason`: concise explanation.
- `evidence_spans`: source excerpts or references supporting the judgment.
- `confidence`: `low`, `medium`, or `high`.
- `review_state`: `auto`, `user_corrected`, or `rule_locked`.

## Core Dimensions

### relevance

Fit to the current target profile:

- AI Agent / AI application engineering.
- Go backend / distributed systems.
- Risk control / performance / security / infrastructure.
- Ecommerce/trading/general backend with real engineering depth.

### evidence_quality

Source reliability:

- first-hand interview report.
- interviewer statement.
- official JD.
- engineering postmortem.
- maintainer comment.
- GitHub issue/PR/release note.
- paper/benchmark.
- second-hand repost.
- marketing/training content.

### interview_value

Can it reveal interview questions, follow-up chains, depth, team style, or likely test points?

### learning_value

Can it show what to learn, how others prepared, which material was useful, or where skill gaps are?

### work_value

Does it contain real engineering problems, judgments, tradeoffs, and solutions?

### technical_depth

Does it go beyond shallow tips into mechanisms, constraints, source-level behavior, production tradeoffs, evaluation, or operations?

### freshness

How current the content must be:

- AI Agent, JD, and interview reports decay quickly.
- Go/runtime/distributed fundamentals decay more slowly.
- Old content can still be high value if it is foundational or historically influential.

### expansion_value

Does it deserve secondary search:

- strong author.
- cited paper.
- mentioned repo.
- detailed comments.
- company/team/role cluster.
- unresolved issue.
- useful comparison point.

### noise_risk

Risk patterns:

- training-ad content.
- title bait.
- emotional venting without information.
- copy-paste aggregation.
- outdated advice.
- unverifiable second-hand claims.
- low-density content.

## Priority Tier

Derive priority tier from dimensions and rules:

| Tier | Meaning |
|---|---|
| P0 | Must read; fetch full content, archive, summarize, expand. |
| P1 | High value; fetch full content and add to reading queue. |
| P2 | Useful; extract summary and index. |
| P3 | Keep lightweight metadata only. |
| P4 | Noise, blacklist, or do not expand. |

## Rule Examples

- `critical interview_value` + `high evidence_quality` => at least P1.
- `high expansion_value` + `high technical_depth` => create expansion tasks.
- `high noise_risk` + no first-hand evidence => P4 unless user whitelists source/author.
- Pure Java backend content => hidden unless relevance is raised by system/performance/risk/company evidence.
- AI Agent production issue with maintainer discussion => P0/P1 depending on freshness and evidence spans.

## P0 Implemented Deterministic Rules

The first P0 implementation keeps only a small deterministic subset of the examples above:

- high `noise_risk` without high `evidence_quality` => P4 / skip.
- critical `interview_value` with high `evidence_quality` => P1 / fetch.
- high `expansion_value` with high `technical_depth` => create expansion task; P0 only when relevance, evidence, and work value are also high.
- high `relevance` with high learning or work value => P1 / fetch.
- medium useful signal => P2 / archive only.

## Preference Feedback

User feedback should become durable preference rules:

- promote/demote source.
- promote/demote author.
- promote/demote keyword pattern.
- promote/demote question domain.
- mark a content type as noise.
- lock a rule after repeated corrections.

Feedback should record:

- original item.
- original judgment.
- user correction.
- inferred rule candidate.
- whether the rule is active.
- examples supporting the rule.
