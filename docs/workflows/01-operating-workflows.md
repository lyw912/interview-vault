# Operating Workflows

## Cold Start Workflow

1. Define a target profile slice:
   - AI Agent engineering.
   - Go backend / distributed systems.
   - risk/performance/security.
   - hard ecommerce/trading/backend.
2. Generate seed query sets for each question domain.
3. Run public web search for broad discovery.
4. Run platform-internal search for high-value forums.
5. Convert results to candidates.
6. Score candidates with discrete evidence-backed ratings.
7. Ask the user only for calibration questions when uncertainty is high.
8. Fetch details for P0/P1 candidates.
9. Extract knowledge items and expansion tasks.
10. Update query/rule lists from feedback.

## Platform Connector Workflow

1. Load source config and auth mode.
2. Run platform search with rate limit and retry policy.
3. Save raw result payload.
4. Normalize title, URL, author, timestamp, snippet.
5. Deduplicate.
6. Pre-score.
7. Fetch detail only when candidate action permits.
8. Capture raw snapshot.
9. Extract clean document.
10. Report connector errors separately from item quality.

## Grill-Style Calibration Workflow

Use when:

- adding a new platform.
- evaluating noisy search results.
- changing target role priorities.
- reviewing a cluster of ambiguous candidates.
- designing new scoring rules.

Process:

1. Present one high-leverage question at a time.
2. Include the recommended answer.
3. After user correction, update the preference model.
4. Do not ask the user to review every item.
5. Convert repeated corrections into proposed rules.
6. Lock rules only after enough examples or explicit user approval.

Example question:

> For "Java backend interview summary" items, should we hide them by default unless they include system design, target-company evidence, risk/performance/security, or Go-transferable backend depth?

## Evidence-Chain Expansion Workflow

1. Start from a high-value knowledge item.
2. Extract references:
   - links.
   - papers.
   - repos.
   - issues.
   - author names.
   - companies.
   - technologies.
3. Classify expansion types.
4. Generate expansion tasks with priority tiers.
5. Run API-first fetch for papers/GitHub/forum APIs.
6. Use web/platform search only when direct APIs are unavailable.
7. Merge new evidence into the parent chain.
8. Stop expansion when marginal value drops or noise rises.

## Weekly Digest Workflow

1. Collect new P0/P1/P2 items for the week.
2. Group by question domain and target profile.
3. Highlight:
   - must-read items.
   - recurring interview questions.
   - new technical pain points.
   - useful learning routes.
   - new papers/code.
   - noisy sources to demote.
4. Produce source-cited digest.
5. Generate next-week search and reading tasks.

