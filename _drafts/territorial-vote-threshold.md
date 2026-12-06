---
title: "How Many Yes Votes Make the District Map Irrelevant?"
subtitle: "In a thirteen-member federation, nine supporters can still lose a referendum. The tenth changes what a tally can certify."
author: guillaume-lauzier
slug: territorial-vote-threshold
date: 2026-12-07 00:00:00 +0300
section: governance
tags: [governance, research, experiments]
excerpt: "In a thirteen-member federation, nine supporters can still lose a referendum. The tenth changes what a tally can certify."
---

> Research draft for Guillaume Lauzier, prepared with AI assistance. A human-written edition and independent review are required under the [editorial standards](https://onconsensus.com/standards/#ai) before publication.

A clerk has counted nine yes ballots and four no ballots. The district subtotals are late. Can the clerk announce passage? Suppose the federation has three districts of sizes three, three and seven. Passage requires a majority of people and a majority of districts, each district deciding by its own majority. The clerk must wait. If all seven members of the largest district voted yes and each smaller district supplied one supporter, the measure lost two districts. Move one supporter from the largest district to a smaller one, exchanging places with a no voter, and the same national tally passes.

The [Swiss government’s explanation of the double majority](https://www.ch.ch/en/votes-and-elections/votes/popular-majority-and-majority-of-the-cantons/) gives a real reason to keep two tallies. The federation here is fictional. Its districts have equal votes, every member casts one binary ballot, and odd district sizes eliminate ties. Those choices let us ask an exact question about information. At what point does the popular total alone determine the verdict?

## Find the largest losing coalition

To lose the district vote, supporters must fall short in at least two districts. The cheapest pair to lose consists of the two small ones. Two no ballots in each suffice. With only three no ballots left in the entire federation, no pair of districts can both vote no. Ten yes ballots therefore guarantee passage, and the allocation of nine above proves the boundary is sharp. Seven, eight and nine are the ambiguous totals. Six or fewer already fail the popular test.

There is a second question inside that ambiguous range. How many different groups of named voters produce the losing verdict? Enumerate the subsets of thirteen people at each fixed total.

| Yes ballots | Distinct supporter sets | Sets failing the district test |
|---:|---:|---:|
| 7 | 1,716 | 442 |
| 8 | 1,287 | 69 |
| 9 | 715 | 9 |
| 10 | 286 | 0 |

At nine, there is exactly one losing pattern of district *counts*, namely (1, 1, 7). There are nine losing sets of *people*, because either small district can supply any of three supporters independently. At seven, the pattern (1, 1, 5) alone contributes 189 sets. Choose one of three in each small district and five of seven in the large one. Giving every district pattern equal weight would answer a different question from giving every supporter set equal weight. Neither weighting describes actual voter behavior without further evidence.

## A boundary a tally service can explain

For any odd number of equally weighted districts of odd sizes, list the number of no ballots needed to defeat a proposal in each district. Sort those costs and add the cheapest majority of them. That sum is the smallest opposition coalition capable of defeating the district test. Necessity follows because every losing district consumes its own disjoint ballots. Sufficiency follows by placing exactly the required ballots in the cheapest districts. Subtract the sum from the electorate size to obtain the largest yes total compatible with territorial defeat. The popular test must still be applied separately.

A tally service can expose three states while district detail is pending. It can report popular defeat, a verdict dependent on district returns, or passage guaranteed under the declared rules. For the middle state, show two feasible allocations with opposite verdicts. For the last, show the minimum opposition needed and the opposition actually counted. This reasoning assumes complete national returns and fixed district membership. Abstentions, unequal district weights and unresolved ballots require a fresh boundary calculation. The table measures combinatorial possibilities and supplies no election forecast.

## Reproduce the count

The [enumeration and cross-check](https://github.com/onConsensus/website/blob/263c2ba466b19b835a7de47ab59b982f9b5f7e29/scripts/experiment-tools/test_territorial_vote_threshold.py) use the Python standard library. From the repository root in a Codespace, run `python3 -m unittest discover -s scripts/experiment-tools -p test_territorial_vote_threshold.py`. The test checks the underlying counts. An editor should compare the displayed table against the fixture before release. This is an exploratory worked example.
