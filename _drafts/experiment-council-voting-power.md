---
title: "When Luxembourg Could Cast the Deciding Vote"
subtitle: "Replaying the founding EEC Council’s two voting rules shows how a single member-count condition changed who could carry a motion."
author: guillaume-lauzier
slug: experiment-council-voting-power
date: 2026-12-06 00:00:00 +0000
section: governance
tags: [governance, experiments]
excerpt: "Out of <span data-result='council-voting-power:coalitions-excerpt'>64 possible coalitions</span>, just <span data-result='council-voting-power:changed'>one</span> changed verdict when the Council also required <span data-result='council-voting-power:minimum'>four countries</span> to vote yes. That difference gave Luxembourg a decisive vote in <span data-result='council-voting-power:lu-pivotal'>12 of 720 possible orders</span>."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Suppose Germany, France and Italy agree. In the founding European Economic Community, each held four votes in the Council. Together they reached twelve, the threshold for a qualified majority. Could the clerk record the decision as adopted? Under the original treaty, the answer depended on which provision had brought the motion before the Council. In one procedure the three countries had carried it. In the other they still needed a fourth country. Luxembourg, with one vote, could supply it.[^treaty]

The two rules differ on precisely one combination of supporters. We encoded both procedures, enumerated all <span data-result="council-voting-power:groups">64 possible groups</span> of supporters and replayed all <span data-result="council-voting-power:orders">720 orders</span> in which the six members could join them. The Council’s voting weights stayed fixed throughout. Only the requirement for a fourth member changed.

## The one coalition an implementation can miss

Article 148(2) of the 1957 treaty assigned four votes each to Germany, France and Italy, two each to Belgium and the Netherlands, and one to Luxembourg. For a qualified-majority act that the treaty required the Council to adopt on a Commission proposal, twelve votes sufficed. For the other qualified-majority cases, the same twelve votes had to come from at least four members. The experiment covers those two procedures in the six-state Council. Separate provisions governed simple majorities and unanimity.[^treaty]

A weight-only implementation approved <span data-result="council-voting-power:weight-only-wins">14 of the 64 coalitions</span>. Adding the member requirement approved <span data-result="council-voting-power:minimum-wins">13</span>. The sole difference was Germany, France and Italy voting yes with every other member outside the coalition. Each smaller country could provide the fourth yes. All the other coalitions already winning under the first rule had at least four members.

That single change increased the number of *minimal winning coalitions* from <span data-result="council-voting-power:minimal-before">four</span> to <span data-result="council-voting-power:minimal-after">six</span>. A winning coalition is minimal if removing any one supporter defeats it. Under the weight-only rule, the three four-vote members formed one minimal coalition. With the fourth-member requirement, the trio stopped qualifying and each of its three possible four-country extensions became minimal. Three other minimal coalitions qualified under both rules. An engineer storing only the smallest sufficient approval sets would need to delete one record and add three.

## Two ways to count a decisive vote

Take Luxembourg out of the tally. The other five states all carried even weights, so they could never total eleven. Adding Luxembourg’s one vote could never carry an otherwise losing group across the threshold of twelve. Under the second rule, the trio of four-vote countries had already reached twelve and was one country short. Of the <span data-result="council-voting-power:other-configurations">32 possible ways</span> the other five states could divide into supporters and everyone else, this was the only one in which adding Luxembourg reversed the outcome. Alexander Mayer reported this distinction in 2018. Our experiment independently reproduces his two columns for each rule and exports the exact supporting coalitions.[^mayer]

The **absolute Banzhaf measure** counts the groups for which a named member changes the verdict and divides by 32. It treats every subset of the other five as equally likely, as would independent fair yes-or-no choices. The **Shapley–Shubik index** gives equal weight to all 720 orders of the six members. In each order the pivotal member is the first whose addition makes the proposal pass. These are two different sampling assumptions for a rule designer to inspect.[^shapley][^mayer]

| Member, individually | Decisive groups out of 32, weight only | Decisive groups out of 32, with four-member minimum | Pivotal orders out of 720, weight only | Pivotal orders out of 720, with four-member minimum |
| --- | ---: | ---: | ---: | ---: |
| Germany, France or Italy | 10 | 9 | 168 | 156 |
| Belgium or the Netherlands | 6 | 7 | 108 | 120 |
| Luxembourg | 0 | 1 | 0 | 12 |
{: data-result-table="council-voting-power:power"}

There are exactly <span data-result="council-voting-power:lu-orders">twelve orders</span> in which Luxembourg supplied the decisive fourth vote. Germany, France and Italy can occupy the first three positions in six orders. With Luxembourg fourth, Belgium and the Netherlands can finish in either order. The same calculation gives twelve newly pivotal orders each to Belgium and the Netherlands. Across the two procedures, the identity of the pivotal member changed in **<span data-result="council-voting-power:changed-pivots">36 of 720</span>** paired orders. One example runs France, Italy, Germany, Luxembourg, Belgium, Netherlands. Germany carried the motion at step three under the first procedure. Luxembourg carried it at step four under the second.

A data field labelled simply “voting power” would obscure an important denominator. For Luxembourg under the second procedure, the absolute swing rate is **<span data-result="council-voting-power:lu-absolute">1/32</span>**. Dividing its one swing by the **<span data-result="council-voting-power:all-swings">42 swings</span> of all six countries** yields the *normalized* Banzhaf share, **<span data-result="council-voting-power:lu-normalized">1/42</span>**. Dividing its twelve pivotal orders by 720 yields the Shapley–Shubik share, **<span data-result="council-voting-power:lu-shapley">1/60</span>**. Each figure answers a different question. Historical bargaining, party alignments and the frequency with which governments initiated particular procedures require evidence beyond the treaty and these hypothetical orders.

## A regression fixture for a governance engine

A policy registry that stores only the weights and the threshold loses an input needed to decide actual cases. Store the applicable procedure and its version with the motion. Count the distinct affirmative institutions as well as their weight. The following three inputs exercise both conditions.

| Affirmative members | Weight | Members | Commission-proposal procedure | Other qualified-majority procedure |
| --- | ---: | ---: | --- | --- |
| Germany, France, Italy | 12 | 3 | Pass | Fail |
| Germany, France, Italy, Luxembourg | 13 | 4 | Pass | Pass |
| Germany, Belgium, Netherlands, Luxembourg | 9 | 4 | Fail | Fail |
{: data-result-table="council-voting-power:fixtures"}

Checking only unanimous support or a majority of small states would miss the one coalition where selecting the wrong procedure changes the verdict. The archived result gives developers all 64 cases as JSON, every member’s decisive predecessor groups, and the counts for each pair of pivotal members across the two procedures. Two checks compare the calculations with Mayer’s published values to five decimal places. Another derives each member’s order count directly from the sizes of its decisive groups, providing a cross-check on the permutation loop.

## Reproduce the experiment

From the repository root, run the command below with Python 3. The study uses the standard library and public treaty weights. The [executable method](../methodology/experiment-council-voting-power/experiment.py) and [full result](../methodology/experiment-council-voting-power/result.json) identify both rules by name so their fixtures can be reused in another implementation.

```sh
python3 scripts/run_experiments.py --study experiment-council-voting-power
```

[^treaty]: Treaty establishing the European Economic Community, signed 25 March 1957, Article 148. [Original French text on EUR-Lex](https://eur-lex.europa.eu/legal-content/FR/TXT/PDF/?uri=CELEX%3A11957E%2FTXT#page=126) and [English text, Article 148](https://ab.gov.tr/files/ardb/evt/1_avrupa_birligi/1_3_antlasmalar/1_3_1_kurucu_antlasmalar/1957_treaty_establishing_eec.pdf#page=55).
[^mayer]: Alexander Mayer, *Luxembourg in the Early Days of the EEC: Null Player or Not?*, *Games* 9 (2018), especially sections 3–4 and table 1. The paper also considers Benelux cooperation. [Paper](https://doi.org/10.3390/g9020029)
[^shapley]: L. S. Shapley and Martin Shubik, *A Method for Evaluating the Distribution of Power in a Committee System*, *American Political Science Review* 48 (1954), pp. 787–792. [Paper](https://doi.org/10.2307/1951053)
