# ADR-002: Discrete Evidence-Backed Scoring

## Status

Accepted.

## Context

LLM-generated 0-100 scores are unstable and hard to compare. A difference between 80 and 81 has no clear meaning, and scores can drift across sessions.

## Decision

Use discrete levels with evidence:

- none.
- low.
- medium.
- high.
- critical.

Each dimension stores reason, evidence spans, confidence, and review state. A deterministic rule layer derives `priority_tier` from the dimension judgments.

## Consequences

Positive:

- More explainable.
- Easier to calibrate.
- Better for replay and rule tuning.
- Avoids fake precision.

Negative:

- Requires more structured extraction.
- Sorting needs a deterministic mapping layer.

