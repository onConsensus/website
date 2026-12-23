# Apportionment ties (#131): review pack

**Status on 23 December 2026: the sweep has never run.** The study has a registered protocol, a merged implementation
and one recomputed cell. H1 has no verdict yet.

## The go-ahead

The comment "go ahead" of 8 December is not enough: the check looks for a line that starts with "Sweep go-ahead", the
full protocol digest and the full freeze commit. **You must type it yourself on github.com**, and not edit it later. A
comment posted by an app or an AI session is refused.

> Sweep go-ahead: dispatch apportionment-ties/sweep once, on main.
> Protocol v1 digest: b2461321c9cd6d690e3e2d6c2d05516955a5c7bae36916b5e0548f9cee9e86f3
> Freeze commit: 1d108080add71b881bf31a81ebd932fcf1a38a20

Post it without the quote marks at the start of the lines. Both values were recomputed on 23 December from `main` at
`ed67943`. The commit changes if `experiment.py`, `oracle.py`, `cases.py` or `protocol/` changes, so nothing may touch
them before the run.

The run happens once. A second dispatch may only replace blocks lost to a timeout or a lost runner. The results are
reported whatever they show.

## Review before the go-ahead

These reviews are owed. Do them first, because a mistake found after the run costs a new protocol version.

| # | Question | Where | Suggested answer |
| --- | --- | --- | --- |
| 1 | Do the three rule orders match their definitions? | `oracle.py`, `priority()`: larger weights first, or smaller first; equal weights in label order | Accept |
| 2 | Does the oracle use the textbook definitions? | `oracle.py`, `hamilton_set` and `jefferson_set`, against `estimand` in the protocol | Read it yourself |
| 3 | Are H1, the null wording and the narrowest sentence sound? | `protocol/v1.json` | Accept |
| 4 | Do the four fixtures hold by hand? | Below | Work them yourself; the table is there to compare with |
| 5 | Is #242 right? | [#242](https://github.com/onConsensus/website/pull/242) | Read it yourself |

## The fixtures by hand

Hamilton: each group gets the whole part of `weight × seats ÷ total`. The seats left over go to the largest fractions.

| Weights | Seats | Quotas | Whole parts | Left over | Result |
| --- | ---: | --- | --- | ---: | --- |
| 6, 6, 2 | 10 | 4.29, 4.29, 1.43 | 4, 4, 1 | 1 | 4, 4, 2 |
| 6, 6, 2 | 11 | 4.71, 4.71, 1.57 | 4, 4, 1 | 2 | 5, 5, 1: the third group loses a seat |
| 2, 6, 22 | 7 | 0.47, 1.40, 5.13 | 0, 1, 5 | 1 | 1, 1, 5 |
| 2, 6, 22 | 8 | 0.53, 1.60, 5.87 | 0, 1, 5 | 2 | 0, 2, 6: the first group loses its seat |
| 1, 4, 25 | 10 | 0.33, 1.33, 8.33 | 0, 1, 8 | 1 | A tie of all three groups: 3 possible results |

Jefferson, weights 1, 1, 28 and 15 seats: the third group's 15th seat is worth 28 ÷ 15 = 1.87, still more than 1 ÷ 1.
So it takes all 15. Its quota is 14, so this breaks the upper quota.

## After the run

An AI session can then collect the run, check it against the 122 planned blocks, regenerate `result.json`, bind the
claims, and draft the article and edition for your review.
