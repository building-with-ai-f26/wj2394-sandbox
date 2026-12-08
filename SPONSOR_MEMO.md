# Sponsor Memo: Inner Table.

December 8, 2026 | Wenyi Jiang | [Live product](https://innertable.onrender.com/) | [Product Page](https://building-with-ai-f26.github.io/wj2394-sandbox/)

## Executive call: Sunset

I recommend sunset the current standalone restaurant recommendation product. The core workflow works, but evidence of durable demand is still thin: one known independent tester returned twice, and the friend guide advantage has not yet shown repeat adoption. A general AI agent can already search my own Google Maps saves. Inner Table’s more distinctive possibility is helping people discover and search trusted friends’ guides, but that social value remains unproven.

## Usage and evidence

PostHog records one independent tester across two visits on December 1, with 14 plan submissions and one Helpful click. I confirmed the tester completed the workflow without coaching on both visits. Completion was not instrumented on those dates, so the two completions are builder confirmed, not telemetry counts. A separate builder run on December 6 recorded one sample guide click, one plan submission, and one generated shortlist in a single guest session. The exact unique visitor total is unavailable because the PostHog connector could not be queried during this review. These figures come from the contemporaneous [Product Page records](https://building-with-ai-f26.github.io/wj2394-sandbox/#build-5).

Two November 22 setup replays showed people entering Add a place through two different paths. That led to clearer single place and list import choices and a Takeout preview. Private fields stayed masked. The small replay sample does not establish that people will return to search friends’ guides.

## Cost and unit economics

Known cumulative spend through December 6 is approximately $23.41: $23.10 in estimated, pre tax ChatGPT Plus allocation across five weeks, using the approved $4.62 weekly method, plus about $0.31 in recorded OpenRouter runtime usage. The latest week recorded $0.24 across 22 OpenRouter requests and 94,500 runtime tokens. A full build token total is unavailable. Separately, I estimate around $200 worth of additional Codex credits were used during the second half of the semester, starting when I began building Inner Table. Codex also supported other work, though a significant share went toward this product’s PRD and builds. The amount attributable to Inner Table is unknown and excluded from the $23.41 subtotal.

Current monthly hosting is $0 on Render Free and Supabase Free. Google Cloud showed $0.00 posted for November 29 through December 5 only; this is not a full month reconciliation, and later or earlier charges may post. Free tier limits or increased API use could create costs if the product stayed online.

A reliable cost per completed task cannot be calculated. The $0.24 latest week covered both hosted demos, while only one completed builder smoke test has a dedicated completion event. Dividing the weekly total by that test would misstate per task cost. Documented work estimates total at least 7 hours: about 5 hours for Build 1, 42 minutes for Build 2, and 1 hour 18 minutes for Build 5. Build 3 and Build 4 hours remain unreconciled, so this is not total sprint time.

## Failures and recovery

A hosted OpenRouter payment rejection surfaced as a generic 502. The diagnosis added upstream status logging, the payment issue was resolved, and a repeat request returned HTTP 200. On December 6, the page loaded before PostHog and initially missed the first click. The deployed fix queues events until analytics is ready and records completion only after a nonempty shortlist; the full click, submit, and result sequence then appeared in one session. Build 4’s ten case quality check improved from four to eight cases passing every rule, but it did not prove repeat customer demand.

## Next steps and learning

Sunset the current standalone product and make no further product investment. Over the next 30 days, preserve the code, PRD, synthetic examples, quality scorecard, and privacy safe evidence, then revoke hosted provider keys, remove private test data, and disable the public demo and any unneeded services after the final class review. The operational risk is leaving a hosted demo without an owner or monitoring. Security risks include lingering provider credentials and private test data; the hosted friend access denial rehearsal also remains unverified. Cost risks include API use through a shared key, delayed Google charges, and free tier limits that could require paid service. The existing OpenRouter key has a $5 credit cap.

The main lesson is that retrieving and sorting my own saved places is becoming easy to substitute. Trusted friend guides and clear permission controls could make the product meaningfully different, but that needs evidence. Any future restart should first verify hosted access controls, set usage monitoring and spending limits, and test whether people repeatedly discover and search friends’ guides before adding more categories or booking.
