# Validator return (#130): review pack

**Status on 23 December 2026: prepared, not reviewed.** Candidate v1.0 is rebuilt from the package of 23 December and
passes `verify --for-release`. It has no approval and no release section.

The article is dated 7 December 2026, so a release now fails the seven-day rule. When you accept the prose, set `date:`
in the same edit. Then a new package is archived and v1.0 is rebuilt in place. It has never been released.

## What to decide

| # | Question | Evidence | Suggested answer |
| --- | --- | --- | --- |
| 1 | Work one oracle row (R1 to R6) by hand | Below | Do one yourself; the table is there to compare with |
| 2 | Are H0 to H4, the refuters and the null wording sound as registered? | `protocol/v1.json`. All five hold. H4 rests on the held-out run [47952445659](https://github.com/onConsensus/website/actions/runs/47952445659): 1,088 cases, 848 complete, 240 censored at tick 24 as planned | Accept |
| 3 | Is it right that the returning validator is E? | Protocol, `narrowest_claim`: "outgoing validator E" | Confirm |
| 4 | Is the threshold explanation right? | Article: six deliveries after E returns, each delayed by d, so the exit is applied 6d ticks later and r\*(d) = 24 − 6d. `check_validator_return_hops.py` re-creates 324 runs: all digests equal, and the chain holds in all 270 late returns | Accept |
| 5 | Do you accept, rewrite or discard the prose? | `_drafts/experiment-validator-return.md` | Yours alone |

Already decided: the reworded narrowest sentence, accepted on 8 December (recorded in #237 and in the edition).

## The oracle rows

A decision needs 3 of the outgoing voters ABCDE **and** 3 of the incoming voters ABCFG. D is always offline.

| Row | In maintenance | E | Active | Of ABCDE | Of ABCFG | Both majorities |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | A | gone, tick 10 | B C F G | 2 | 4 | no |
| R2 | A | back at 5, tick 5 | B C E F G | 3 | 4 | yes |
| R3 | A | back at 5, tick 4 | B C F G | 2 | 4 | no |
| R4 | F | gone, tick 10 | A B C G | 3 | 4 | yes |
| R5 | C | stays | A B E F G | 3 | 4 | yes |
| R6 | B | back at 0, tick 1 | A C E F G | 3 | 4 | yes |

## Checks run on 23 December 2026

- **Candidate.** `edition_digest` `bc95de6b0bd798e6178586a4dadcb82e05b55ecf9d1642570d1150459ff1b26b`, source
  `87e00906064774f09e5a214115edaca8cda8682f`. It now pins the threshold figure. Its runs are the archiving run, the grid
  rehearsal and the held-out confirmation.
- **Replay.** The package replayed offline in a network namespace in 8.1 seconds: result digest equal, 10 of 10
  controls. The machine had Go 1.24.7; the receipt has 1.27.4.
- **Assembly.** A dry-run assembled and verified five files.
- **Not run:** the full replay of all 1,632 trace digests, which the plan gives to the methods review (#128).

```bash
python3 scripts/cold_replay.py methodology/evidence/87e00906064774f09e5a214115edaca8cda8682f --study experiment-validator-return --offline --netns auto
```

## Comment to post on #130, if you agree

> Reviewed by the owner; no second editor exists. I worked oracle row R_ by hand and got the same result. I reviewed H0
> to H4, the refuters and the narrowest sentence of protocol v1. The returning validator is E.
