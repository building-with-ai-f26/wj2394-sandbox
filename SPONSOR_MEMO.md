# Sponsor Memo: Inner Table.

December 8, 2026 | Wenyi Jiang | [Live product](https://innertable.onrender.com/) | [Product Page](https://building-with-ai-f26.github.io/wj2394-sandbox/)

## Executive call: Sunset

I recommend sunset the current standalone restaurant recommendation product. The core workflow works, but evidence of durable demand is still thin: one known independent tester returned twice, and the friend guide advantage has not yet shown repeat adoption. A general AI agent can already search my own Google Maps saves. Inner Table’s more distinctive possibility is helping people discover and search trusted friends’ guides, but that social value remains unproven.

## Usage and evidence

PostHog records one independent tester across two visits on December 1, with 14 plan submissions and one Helpful click. I confirmed the tester completed the workflow without coaching on both visits. Completion was not instrumented on those dates, so the two completions are builder confirmed, not telemetry counts. A separate builder run on December 6 recorded one sample guide click, one plan submission, and one generated shortlist in a single guest session. The exact unique visitor total is unavailable because the PostHog connector could not be queried during this review. These figures come from the contemporaneous [Product Page records](https://building-with-ai-f26.github.io/wj2394-sandbox/#build-5).

Two November 22 setup replays showed people entering Add a place through two different paths. That led to clearer single place and list import choices and a Takeout preview. Private fields stayed masked. The small replay sample does not establish that people will return to search friends’ guides.

## Cost and unit economics

Known cumulative spend through December 6 is approximately $23.41. It includes $23.10 in estimated, pre tax ChatGPT Plus allocation across five weeks, using the approved $4.62 weekly method, and about $0.31 in recorded OpenRouter usage. Separately, I estimate that I used around $200 worth of additional Codex credits during the second half of the semester, starting when I began building Inner Table. Codex supported other work too, so I cannot attribute the full amount to this product, though a significant share went toward the PRD and product builds. This broader credit estimate is not included in the $23.41 known spend subtotal, and exact project level coding agent usage is unavailable. The latest week recorded $0.24 across 22 OpenRouter requests and 94,500 runtime tokens. Render hosting was free. Google Cloud showed $0.00 posted for November 29 through December 5; later or earlier charges are not fully reconciled. Supabase was on its Free plan.

A reliable cost per completed task cannot be calculated. The $0.24 latest week covered both hosted demos, while only one completed builder smoke test has a dedicated completion event. Dividing the weekly total by that test would misstate per task cost. Documented work estimates total at least 7 hours: about 5 hours for Build 1, 42 minutes for Build 2, and 1 hour 18 minutes for Build 5. Build 3 and Build 4 hours remain unreconciled, so this is not total sprint time.

## Failures and recovery

A hosted OpenRouter payment rejection surfaced as a generic 502. The diagnosis added upstream status logging, the payment issue was resolved, and a repeat request returned HTTP 200. On December 6, the page loaded before PostHog and initially missed the first click. The deployed fix queues events until analytics is ready and records completion only after a nonempty shortlist; the full click, submit, and result sequence then appeared in one session. Build 4’s ten case quality check improved from four to eight cases passing every rule, but it did not prove repeat customer demand.

## Next 30 days and learning

Freeze new features and avoid further product spend. Preserve the code, PRD, synthetic examples, quality scorecard, and privacy safe evidence. After the final class review, revoke hosted provider keys, confirm private test data is removed, and disable the public demo if it is no longer needed. Do not add OpenTable, Resy, shopping, or nightlife integrations to this version.

The main lesson is that retrieving and sorting my own saved places is becoming easy to substitute. Trusted friend guides and clear permission controls could make the product meaningfully different, but that needs evidence. Any future restart should first test whether people repeatedly discover and search friends’ guides before investing in more categories or booking.
