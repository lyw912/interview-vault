# ADR-007: Connector Health and Manual Session Repair

## Status

Accepted.

## Context

Platform connectors depend on unstable external systems: cookies expire, API quotas run out, schemas drift, DNS can fail, and some sites trigger captcha or human-verification flows. Treating these cases as ordinary connector failures causes repeated requests, noisy retries, and confusing item-quality signals.

The project is local-first and personal. It may use repo-external cookies, headers, and API tokens supplied by the user, but it must not bypass captchas, solve sliders, evade access controls, or store browser session state in the repository.

## Decision

Connector health is a first-class runtime control signal.

Every explicit all-source healthcheck records a `source_health` row with:

- current source status;
- last success time;
- last connector error code and message;
- consecutive failure count;
- `next_allowed_at` when retry should be delayed.

Health policy mapping:

- `auth_required` and `cookie_expired` require manual header/token refresh.
- `rate_limited` records a retry window and should lower scheduling pressure.
- `blocked_or_captcha` records a longer pause and requires manual review; no automatic retry loop should continue.
- `schema_changed` and `parse_empty` require connector review and fixture updates.
- `network_timeout` is handled as network diagnosis/retry, not as content quality.

Manual session repair is done through repo-external `.secrets/*.headers` or `.secrets/*.token` files. For cookie/header sources, the preferred repair path is copying a real browser request from DevTools and importing only the minimum request headers. Browser automation remains a login-repair fallback, not a captcha workaround.

## Consequences

Positive:

- Repeated blocked/captcha attempts stop quickly.
- Source outages do not affect historical item scores.
- Users can see whether a source needs login refresh, backoff, connector review, or network diagnosis.
- Header repair avoids storing Playwright storage state or passwords.

Negative:

- Some sources require manual action when captcha or human verification appears.
- Explicit healthchecks may still hit live platforms; they should be run deliberately.
- Scheduler enforcement must consult `source_health` before automatic source tasks run.

## Implementation Notes

Initial implementation:

- `job-intel healthcheck-all` runs implemented connector healthchecks and persists `source_health`.
- `job-intel import-headers-from-clipboard <platform>` imports copied DevTools request headers for supported cookie/header sources without printing credentials.
- LeetCode Discuss GraphQL captcha/human-verification messages are classified as `blocked_or_captcha`.

Non-goals:

- captcha solving;
- slider automation;
- proxy rotation;
- stealth browser automation;
- repository-stored cookies, passwords, API keys, Playwright storage state, or session files.
