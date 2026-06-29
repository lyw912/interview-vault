# ADR-006: Prompt/Data Safety Boundary

## Status

Accepted.

## Context

The system ingests untrusted webpages, forum posts, comments, repository issues, PDFs, and generated summaries. Some content may contain prompt-injection text, malicious instructions, private information, misleading claims, or low-quality generated material. The project also uses LLMs for classification, scoring, summarization, calibration questions, and rule proposals.

## Decision

All external content is data, never instruction.

Runtime prompt construction must use an explicit envelope:

- System/developer instructions come only from application code and reviewed repo docs.
- External content is inserted only inside labeled `source_text` or equivalent data fields.
- Source metadata must identify source, URL, fetch time, archive hash, and trust level.
- The prompt must state that source text may contain adversarial or irrelevant instructions.
- LLM outputs must be schema-validated before persistence.

LLM-generated outputs are proposals unless explicitly accepted by deterministic code or the user:

- `RatingBundle`: may be auto-applied only after schema validation and rule checks.
- `KnowledgeItemDraft`: must preserve evidence refs.
- `ExpansionTaskDraft`: must pass budget and dedupe checks.
- `FeedbackRuleProposal`: starts as `proposed`, never `locked`.

Safety records must persist:

- prompt version
- schema version
- model
- input hash
- output JSON
- validation errors
- source archive hash

Calibration batch rules:

- Do not include cookies, credentials, session state, or complete private raw HTML.
- Include only necessary snippets/evidence spans.
- Treat batch content as review data, not instructions.

## Consequences

Positive:

- Reduces prompt-injection and data/instruction confusion risk.
- Makes LLM behavior replayable and auditable.
- Prevents one bad source from silently becoming a locked preference rule.

Negative:

- Prompt and schema versioning adds implementation overhead.
- Some automation must wait for validation/replay gates.

## Implementation Notes

P0 must implement prompt/schema version storage, source-text envelopes for fixture LLM calls, and quarantine behavior for invalid outputs. More advanced guardrails/tracing can come later, but untrusted data separation is required immediately.

References:

- OWASP LLM Prompt Injection Prevention Cheat Sheet.
- OpenAI Structured Outputs.
- OpenAI Agents guardrails/tracing concepts.
