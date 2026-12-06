---
title: "Which Broken Pumps Make It Into the Dataset?"
subtitle: "Two maintenance depots keep their records locally. Their shared model still inherits two different rules for sending a pump to inspection."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2021-12-01"
section: governance
tags: ["machine-learning","data-governance","federated-learning"]
excerpt: "1 December 2021 retrospective. A pump-maintenance federation discovers that a completed repair label answers a narrower question than fleet-wide failure prevalence."
slug: 2021-12-01-datasheet-for-a-federation-of-depots
---

> **Archive retrospective for 1 December 2021.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A regional water board wants to train a model that suggests which pumps to inspect. Two depots can train locally and share model updates. Each depot has a column named “seal failure.” Before the first round, a mechanic asks a question the training code cannot answer. What had to happen to a pump before anyone entered a value in that column?

On 1 December 2021, Timnit Gebru and six coauthors posted the eighth version of *Datasheets for Datasets*, also published in the December issue of *Communications of the ACM*. The proposal had first circulated in 2018. The 2021 paper offers questions for data creators about how a collection came into being, what it contains, how people might use it and who will maintain it. The authors illustrate their approach with a movie-review dataset. Where the historical record did not establish an answer, they identified the gap. That is a practical precedent for the water board, whose records were created to repair pumps.[^datasheets][^journal]

## A worked inspection ledger

Assume that each of 1,000 pumps appears once in an invented annual ledger. An inspection determines whether the specified seal defect is present at the reference date. For this exercise, assume inspected labels are accurate, and take the true status of every uninspected pump as unknown. North inspects on a calendar cycle with some missed visits. South gives priority to pumps that operators have reported as noisy. Both depots can calculate the following counts without transferring an individual pump record.

| Depot | Pumps in scope | Inspected | With confirmed defect | Confirmed defect among inspected |
| --- | ---: | ---: | ---: | ---: |
| North | 600 | 300 | 120 | 40% |
| South | 400 | 50 | 40 | 80% |
| Combined | 1,000 | 350 | 160 | 45.7% |

The observed 45.7% is 160 divided by 350. The board knows the condition of those 350 pumps. For the full fleet it has 160 known defects, 190 known clear inspections and 650 unknowns. The smallest possible number of defects is 160. The largest is 810 if every uninspected pump has the defect. The range, 16% to 81%, counts logically possible outcomes in this particular ledger. Estimating a narrower fleet rate needs additional evidence about how pumps entered inspection.

The distinction affects a real choice in the example. A manager might assign more inspectors to South because 80% of its inspections find a defect. Another might assign them to North because it reports three times as many defects. The first compares yields from different selection procedures. The second compares absolute counts with unequal fleet sizes and coverage. Neither calculation tells the board how many additional defects the next inspector would find. That decision needs information on the pumps waiting in each depot’s queue.

## What each depot can document

The data steward at North can describe how the maintenance calendar is set, how a missed visit appears, and whether retired pumps remain on the list. South can record who is able to report a noise, whether a report is required for entry, and what happens to a report when no crew is available. Those answers change the meaning of an empty cell. Coding it as a negative would turn a scheduling decision into an assertion that the pump passed inspection.

A shared datasheet can point to two local versions and describe which fields have common definitions. Its unit of analysis is currently a pump observed once. If a new software release produces one row per visit, ten visits to a troublesome pump could give it ten times the influence of a rarely visited pump. Recording the new unit and the first date it applies would let an analyst decide whether earlier and later figures can be compared. Local custody gives the board a way to run training without pooling files. It also gives each depot custody of evidence the central analyst needs to interpret the result.[^datasheets]

## A test that could change the decision

The 2021 WILDS benchmark provides a concrete research parallel. Its authors evaluated machine learning under naturally occurring changes across settings, including wildlife images from different camera traps. That comparison makes location part of the evaluation design. It gives no estimate of defects in this fictional fleet.[^wilds]

The water board could fund random reference inspections drawn from the pumps that each depot would otherwise skip. It would record the sampling frame, selections, completed visits and unresolved visits, then compare the reference labels with its model’s priorities. If a depot changes its referral rule during the trial, its steward would date the change and flag the affected records. A useful first product of the datasheet is a better instruction to the model team. The available labels support analysis of previous inspections. A policy for dispatching the next crew needs evidence from pumps the previous policy left unseen.

[^datasheets]: Timnit Gebru et al., [Datasheets for Datasets, version 8](https://arxiv.org/abs/1803.09010v8), posted 1 December 2021, §§3.1–3.7 and the appendix on the movie-review polarity dataset.
[^journal]: Gebru et al., [Datasheets for Datasets](https://www.microsoft.com/en-us/research/publication/datasheets-for-datasets/), *Communications of the ACM* 64(12), December 2021, pp. 86–92.
[^wilds]: Pang Wei Koh et al., [WILDS: A Benchmark of in-the-Wild Distribution Shifts](https://proceedings.mlr.press/v139/koh21a.html), International Conference on Machine Learning, July 2021, dataset descriptions and evaluation across domains.
