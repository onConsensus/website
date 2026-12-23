# Checkpoint cadence (#132): review pack

**Status on 23 December 2026: the owner accepted the prose as it stands (question 7). Questions 1 to 6 are open.**
Candidate v1.0 is stale since #314 changed the article's source comment, so `verify --for-release` refuses it until it is
rebuilt. It has no approval and no release section.

## The date

The article's date is 22 December 2026. A release later than 29 December 2026 (UTC) fails the seven-day rule
(`SLIP_DAYS` in `scripts/edition_gate.py`).

Three things stand between this candidate and a release, and none can be automated:

1. The reviews below.
2. The draft still carries its "Experimental research draft" banner, which a published article may not carry. The
   banner and section 06 of the public standards ask for human-written text. This prose was drafted by an AI session and
   accepted without a rewrite, so the owner must decide how the standards apply before release. Removing the banner
   changes the article, so a new package must be archived and the candidate rebuilt.
3. The release path itself is not certified (#127: S1 to S13 and the environment approval tests).

**Recommendation: do not rush the release.** When the prose is accepted, change `date:` in the same edit to a day that
fits the release, then archive and rebuild. Version 1.0 has never been released, so it can be rebuilt in place as v1.0
with the new date. A new minor version is needed only if v1.0 has been released by then.

## What to decide

| # | Question | Evidence | Suggested answer |
| --- | --- | --- | --- |
| 1 | Are H1, H2 and the null-result statement of protocol v1 sound as registered? | `protocol/v1.json`. H1 holds. H2 holds for j = 2 to 9 and fails for j = 1, so the second half of the null statement does not hold; the article says so. | Accept |
| 2 | Are the hand-worked V counts 4, 1 and 3 right, and the bound p − 1 ≤ V ≤ 2p? | Worked below from the RFC's steps. | Accept |
| 3 | Is the narrowest sentence acceptable with two rewordings? | "406 traces" for "406 pairs of start and end sizes", and proof-hash totals in a table for "X_k hash bytes, against Y". No count changes. Recorded as a deviation in `edition.json`. | Accept |
| 4 | Is the break-even table acceptable? | It uses per-period totals. The protocol defines break-even per trace only. The article labels it exploratory, and it is recorded as a deviation. | Accept |
| 5 | Is the alignment statement fair? | Period 16 starts on a multiple in 61 of 344 informative traces, period 15 in 24 of 349, period 17 in 21 of 330. The article says the trace set favours powers of two. | Accept |
| 6 | Is the label on V fair ("one implementation")? | The protocol's limit says V has no independent second count. The recount below is a second count, made after the run by an AI session. The article need not mention it. | Keep the label |
| 7 | Do you accept, rewrite or discard the prose? | `_drafts/experiment-checkpoint-cadence.md` | **Accepted by the owner on 23 December 2026** |

## V by hand, from RFC 9162 section 2.1.4.2

The tree has 7 entries. `fn` and `sn` start at the old and new size minus one. While `fn` is odd, both are halved. Each
node after the first costs two hash calls if `fn` is odd or equal to `sn`, otherwise one. Each node then halves both,
with extra halvings after a two-call node while `fn` is even and not zero.

| Proof | Nodes | Start (`fn`, `sn`) | Calls per node after the first | V | Bound |
| --- | ---: | --- | --- | ---: | --- |
| 3 to 7 | 4 | 2, 6 | 1, 2, 1 | 4 | 3 to 8 |
| 4 to 7 | 1, plus the old root put in front | 0, 1 | 1 | 1 | 0 to 2 |
| 6 to 7 | 3 | 2, 3 | 1, 2 | 3 | 2 to 6 |

RFC text used: Ubuntu's `doc-rfc-experimental` package, version 20230121-1, `rfc9162.txt` with SHA-256
`a0e432ce7580c99fcc8faf0cf3f6191f9ce6b4864f949158e020d4ecb295081f`.

## Checks run on 23 December 2026

- **Recount.** `recount_checkpoint_cadence.py` uses no study code. It reproduces H1 (0 of 7,215 cheaper, 507 equal,
  6,708 dearer; 0, 309 and 4,973 of 5,282 without the sizes already scored), all nine H2 blocks with and without those
  sizes, and the hash, checkpoint and V totals of all 27 policies. The bound on V held for all 3,641 distinct proofs.
- **Replay.** The archived package `9887fa06fefc591c419e6adbd5c549fb65bfda1a` was replayed offline, in a network
  namespace, in 4.2 seconds: result digest equal, 9 of 9 controls. The machine had Python 3.13.18; the receipt has
  3.12.12.
- **Candidate.** `edition_digest` `999fa7cea2ba03ae6484ad444f9ad290f2cddac7720950d9485d19b022ed73ae`, 10,962 planned
  cases, 10,962 completed.

```bash
python3 -I .github/research-desk/owner-reviews/recount_checkpoint_cadence.py
```

```bash
python3 scripts/cold_replay.py methodology/evidence/9887fa06fefc591c419e6adbd5c549fb65bfda1a --study experiment-checkpoint-cadence --offline --netns auto
```

```bash
python3 -I scripts/experiment_edition.py verify methodology/editions/experiment-checkpoint-cadence/v1.0/edition.json --for-release
```

## Comment to post on #132, if you agree

> D4 and D6 review for `experiment-checkpoint-cadence`: H1, H2, the null-result statement, the V counts and bound, the
> narrowest sentence with its two recorded deviations, the alignment statement and the label on V are accepted.
> Reviewed by the owner; no second editor exists.
> Prose: accepted as written / accepted with my edits in (commit).
> Article date: move to (date).
