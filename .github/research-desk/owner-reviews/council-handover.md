# Council handover (#126): review pack

**Status on 23 December 2026: prepared, not reviewed.** This edition is a rehearsal and is never published, in any
repository. Its article stays unchanged byte for byte until the rehearsal ends.

## Case C by hand

A joint decision needs 3 of the outgoing voters ABCDE and 3 of the incoming voters ABCFG. C and D are not available.

| Policy | Active | Of ABCDE | Of ABCFG | Joint majority |
| --- | --- | --- | --- | --- |
| Retire E at once | A B F G | A, B: 2 | A, B, F, G: 4 | no |
| Keep E | A B E F G | A, B, E: 3 | A, B, F, G: 4 | yes |

Work it yourself first; the table is there to compare with.

## What to decide

| # | Question | Where |
| --- | --- | --- |
| 1 | Case C | Above |
| 2 | The narrowest claim and the acceptance fields | `methodology/experiment-council-handover/protocol/v1.json` |
| 3 | The rules `verify` applies and the fields it derives | `scripts/experiment_edition.py` |
| 4 | The wording of the research pull request template | `.github/PULL_REQUEST_TEMPLATE/research.md` |
| 5 | The skip rule for unregistered studies | `scripts/test_experiment_rendering.py` |

## Checks run on 23 December 2026

- All six registered protocols have one commit in the history of `main`: none has changed since registration.
- `verify --for-release` passes for council handover and checkpoint cadence. It passes for validator return after its
  rebuild. It refuses the penguin candidate, which is stale.
- `index --check`: up to date.

## Comment to post on #126, if you agree

> Reviewed by the owner; no second editor exists. I worked case C by hand and got the same result. I reviewed the
> narrowest claim and acceptance fields of the council-handover protocol, the verify rules, the template wording and
> the skip rule.
