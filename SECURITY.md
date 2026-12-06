# Security review

Reviewed December 6, 2026. This record describes the public Render demo and the tracked security configuration. It does not include private account data or secret values.

## Two-account access test

The Build 4 browser rehearsal was completed Tuesday, December 1, 2026, using two real Inner Table. account sessions. The follower requested access, the owner approved, the follower searched the approved guide, and revocation cleared the friend guide on refresh. Hidden places were excluded from the shared view. The recorded result was a successful UI rehearsal with simulated provider responses; it does not establish live provider behavior or a hosted access-denial result.

The rollback-only Supabase suite covers pending, approved, and revoked relationships, hidden-place filtering, and self-approval protection. Its fictional test records are rolled back.

![Privacy-masked PostHog session replay of the Inner Table prototype](docs/assets/build-4-two-account-test.png)

The image shows a recorded prototype session with page text masked. It does not visibly show both account sessions or the access outcome; those test details are builder-reported.

## Key search

On December 6, a key-pattern search checked the tracked runtime and configuration files `server.py`, `planner.py`, `accounts.py`, `daily_limits.py`, `analytics_config.py`, `docs/analytics.js`, `.github/workflows/pages.yml`, `.env.example`, and `.gitignore`. It found no literal Google, GitHub, AWS, or JWT-shaped credentials. The only OpenRouter-style match was the placeholder in `.env.example`. This was a current-file scan, not a complete Git history or provider-dashboard audit.

The repository ignores `.env`, other `.env.*` files except `.env.example`, `.local/`, and the generated browser analytics configuration. Provider keys are read from server environment variables. The PostHog browser project token is public SDK configuration, not an admin credential.

## Backups and recovery

Build 4 local checks covered exporting and restoring a guide backup with test data. This is a user-managed device backup, not an automatic cloud backup. Render restarts clear in-memory sessions, temporary Google details, request counters, and the temporary usage ledger. Account guides persist in Supabase. A hosted database backup restore was not part of this review.

## Spend cap and request limits

The builder selected a separate demo OpenRouter key with a $2 credit cap. This is a provider-side limit and is not enforced by the application. The current cap was not independently checked in the OpenRouter dashboard during this review. Do not raise it without the builder's approval.

The hosted app limits requests to 60 per visitor IP and 300 across the demo per New York calendar day. The last 10 requests per visitor and 30 overall are reserved for chat and account actions. The verified owner bypasses the app allowance; provider quotas still apply. Google Places is configured for at most 40 requests per session. The shared counter uses a signing secret stored in Render and Supabase Vault. If Supabase cannot confirm a quota request, the app fails closed.

## Independent agent review

A read-only course review on December 6 checked this document against repository evidence and course build milestones. It found the security claims appropriately scoped, including the distinction between the local two-account rehearsal and hosted denial evidence. It identified the missing screenshot attachment at review time. The redacted replay was added afterward, but it does not independently show the two-account access outcome. This was a documentation review, not an independent security audit or penetration test.
