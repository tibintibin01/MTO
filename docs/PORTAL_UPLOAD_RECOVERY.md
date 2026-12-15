# Portal upload recovery — v2.1.33

Both the existing SYSTEM task and the administrator's Publish Portal job use the same isolated process and publisher lock. There is no new task, polling service, database repair, or automatic trigger. The original R4 files and their expected SHA-256 are unchanged.

## What staff will see

- **Portal Update Delayed:** Let the next scheduled run check again. Do not repeat Publish, restore a database or pause collection work for this message.
- **Website Publication Recovered and Verified:** The failed attempt was preserved and a new snapshot passed the usual hosted checks. No additional click is needed.
- **Portal Publication Needs Review:** Do not start another upload. Ask the administrator to inspect the protected records locally, including the last verified website timestamp and scheduled task result. A successful backup is independent of publication.

## What can be recovered automatically

A TLS probe of the approved upload host precedes fresh publication. Failure before preparation leaves no new pending ticket. A failure during the actual upload is different: after the signed ticket expires, a subsequent normal run can replace that attempt only if all of the following hold:

1. The approved source, protected root, R4 revision, configuration, original failed report, exact signed ticket, and compressed and expanded snapshot all match. The original report must identify a TLS failure during the direct upload, not a commit error or unknown outcome.
2. The authenticated inspection confirms expiry, **no staging object**, unchanged storage version, and different current bytes from the failed candidate. A missing field, ambiguous storage result or corrupt staged file is not absence.
3. The prior verified snapshot's timestamp, count, checksum and exact expanded hash still match the website. Age alone can be stale for this comparison, never for accepting a new publication.
4. The protected evidence is copied, verified, and rechecked. A persistent stop marker precedes moving either pending file. The publisher obtains a **new** snapshot and ticket bound to the same storage version. No signed PUT is replayed. The website still enforces conditional commit and the publisher requires an acknowledgment and hosted readback.

One failed or interrupted replacement blocks further automatic attempts, including after a reboot. The verify command never requests a fresh upload. Unrelated pending cases use the existing R4 readback path or require review.

## Evidence and rollout

Under the existing protected portal-publication directory, the newest failed check is in `last-publication-block.json`; `last-publication-tls.json` retains the most recent TLS detail, even after later checks. Check timestamps: these are historical diagnostics, not current status. They include only fixed codes and numeric certificate verification codes where available. Do not share archives, raw errors, signed URLs, tickets, or snapshot files.

Preserve `expired-publish-*` archives, original run reports, and any `portal-recovery-in-progress.json`. A remaining marker means the replacement outcome must be reconciled with the hosted snapshot and local evidence. Do not remove it to force another attempt.

Deploy the compatible website inspection changes first. Older inspection responses lack the explicit absence proof and cannot authorize recovery. The supported municipal server transition is **v2.1.30 → v2.1.33**; v2.1.31/32 were not publisher bridge releases. Use the normal separately authorized release workflow, clean tagged source, full backup and financial checks, and the release-specific publisher approval. Do not install over an unresolved attempt. The matching desktop build supplies the new messages. No live fault injection is needed; compare the next scheduled publication time with the previous verified timestamp and confirm a successful task result and hosted readback.

The automated tests use synthetic files and network responses. The additional pinned R4 integration test runs only when that external tool is available alongside the checkout. Passing these tests is not a live deployment or proof of the original cause of an intermittent TLS error.
