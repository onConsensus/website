---
title: "Can Adding a Council Seat Cost a Group Its Representative?"
subtitle: "An exhaustive comparison finds when a larger council takes a seat away and when a growing council gives one group more than its proportional share rounded up."
author: guillaume-lauzier
slug: experiment-apportionment
date: 2026-12-06 00:00:00 +0000
section: governance
tags: [apportionment, representation, experiments]
excerpt: "In <span data-result='apportionment:enlargements'>4,872 modeled council enlargements</span>, Hamilton’s rule took a seat from a group <span data-result='apportionment:losses'>153 times</span>. <span data-result='apportionment:strict-excerpt'>Fifty-four losses</span> survived the exclusion of every transition with a tie at the deciding cutoff."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A federation of three associations agrees to enlarge its council from seven seats to eight. Membership has stayed at two, six and twenty-two. All three associations have representatives before the vote. When the secretary reruns the agreed formula, the smallest association loses its only seat. Everyone can reproduce both calculations. The disagreement concerns what the charter promised when it called the council proportional.

We tested two interpretations. A group with an exact share of 3.4 seats may reasonably expect three or four. This is the *quota* requirement. A group may also expect to keep every seat when the council expands and all membership counts stay fixed. This is *house monotonicity*. Each can be checked on a published allocation, but they require different comparisons. Quota refers to one council size. Monotonicity compares two sizes.[^quota]

## The eighth seat

Hamilton’s method gives each group the whole part of its exact share. It awards the seats still available in order of the fractional parts, largest first. For seven seats, the whole parts for our three associations are zero, one and five. Six seats have been assigned. With thirty members in total, the fractions still owed are 14/30, 12/30 and 4/30. The smallest association wins the remaining seat.[^methods]

| Council size | Whole parts for A, B, C | Remainder numerators over 30 | Final seats |
| --- | --- | --- | --- |
| 7 | 0, 1, 5 | 14, 12, 4 | 1, 1, 5 |
| 8 | 0, 1, 5 | 16, 18, 26 | 0, 2, 6 |
{: data-result-table="apportionment:example"}

At eight seats, two places remain after the first allocation. Both larger groups have overtaken A in the order of the remainders. A’s exact entitlement has increased from 14/30 to 16/30, yet it has lost its representative. Every remainder in both rows is distinct, so the choice of tie-breaking convention cannot change this example.

## How often the rule changed a seat

We enumerated every ordered triple of positive integer weights adding to thirty. There are <span data-result="apportionment:profiles">406 ways</span> to place two dividers in the twenty-nine gaps between thirty units. The group labels stay fixed. For each triple, we allocated every council size from three through fifteen without reserving a mandatory seat for any group. That gives <span data-result="apportionment:allocations">5,278 allocations per rule</span> and <span data-result="apportionment:comparisons">4,872 comparisons</span> between adjacent sizes. We used exact arithmetic and awarded ties to the earlier group label.

Hamilton produced a loss in **<span data-result="apportionment:hamilton">153 of the 4,872 enlargements</span>**. Its allocation stayed within quota in all 5,278 cases. A tie at the boundary between winners and losers can affect the count for a particular triple. With weights one, four and twenty-five, all three groups have the same remainder at ten seats. Giving the last seat to A yields a loss for A at eleven. Giving it to C instead leaves A on zero in both councils.

We therefore also counted only transitions in which neither endpoint had a tie across the last awarded remainder. Among those <span data-result="apportionment:strict-transitions">3,570 comparisons</span>, **<span data-result="apportionment:strict">54</span> still produced a loss**. Each count describes the stated finite collection of cases. To estimate how often a particular federation might see a loss, we would need to know its likely membership patterns, council sizes and tie policy.

## The cost of keeping every seat

The Jefferson comparison started every group at zero and awarded one seat at a time. The next priority is group weight divided by one more than its present number of seats. With the same weights and tie policy, enlarging the council extends the same sequence of awards. Consistent with that construction, Jefferson produced <span data-result="apportionment:jefferson-losses">zero losses</span> across the 4,872 enlargements. Its allocations fell outside quota in **<span data-result="apportionment:jefferson-quota">416 of the 5,278 councils</span>**.[^methods]

Weights of one, one and twenty-eight show how. In a fifteen-seat council the exact entitlements are one half, one half and fourteen. Even for its fifteenth seat, the largest group’s priority of 28/15 exceeds either smaller group’s initial priority of one. It takes all fifteen. That last seat exceeds an entitlement that was already a whole number.

For a charter committee, the two examples make distinct objections concrete. A small member can point to the seven-seat and eight-seat allocations and ask for protection against displacement. A different member can show a single fifteen-seat allocation and ask why an integral share of fourteen became fifteen. Balinski and Young constructed a quota method satisfying both quota and house monotonicity. This experiment compared Hamilton and Jefferson only. A committee that wants both guarantees has a reason to examine further rules and specify its requirements before allocating the first seat.[^quota]

## Reproduce the result

[GitHub Actions run 47640405048](https://github.com/onConsensus/website/actions/runs/47640405048/job/146053246375) ran the study with Python 3.12.12 on Ubuntu 24.04. All 5 checks passed. The output matched the committed result byte for byte. To repeat it from revision `307b147bc20e`, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-apportionment
```

[Study code](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-apportionment/experiment.py) · [Result data](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-apportionment/result.json) · [Full experiment guide](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/README.md)

[^methods]: US Census Bureau, [*Methods of Apportionment*](https://www.census.gov/about/history/historical-censuses-and-surveys/census-programs-surveys/decennial-census/methods.html), descriptions of the Hamilton/Vinton and Jefferson methods. The experiment uses a fictional council with no guaranteed seats.
[^quota]: Michel L. Balinski and H. Peyton Young, [*The Quota Method of Apportionment*](https://people.math.wisc.edu/~jwrobbin/141dir/balinski-young.pdf), *American Mathematical Monthly* 82(7), 1975, pp. 701–730, on quota, the Alabama paradox and their house-monotone quota method.
