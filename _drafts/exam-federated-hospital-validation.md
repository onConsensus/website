---
title: "What Does a New Hospital Add to a Federated Model’s Test?"
subtitle: "The EXAM collaboration trained across twenty institutions. Its independent hospital evaluations show why a model needs evidence beyond an overall ranking score."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["federated-learning", "model-evaluation", "case-study"]
excerpt: "The EXAM collaboration trained across twenty institutions. Its independent hospital evaluations show why a model needs evidence beyond an overall ranking score."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A hospital joins a research collaboration because its patient records cannot simply be copied into another institution's database. It can train a shared model locally, send updates and receive a new model. The remaining question is what that model will do when it reaches a hospital whose data contributed to none of those updates.

The EXAM study offers a concrete place to investigate that question. Published in 2021, it involved 20 institutions that prepared **16,148 cases across training, validation and testing**. The model combined chest X-rays with clinical measurements to predict oxygen-treatment outcomes at 24 and 72 hours. Its training used 200 federated rounds, with one local epoch per round and aggregation weighted by local training iterations. Three additional hospitals evaluated the resulting model without retraining it. These were Cooley Dickinson, Martha's Vineyard and Nantucket Cottage hospitals in Massachusetts.[^exam]

A reviewer can ask about two distinct journeys. One is the journey of an update from a contributing hospital to the coordinator. The other is the journey of a completed model into an unfamiliar patient population. Each needs a record of what entered the system and what was measured afterward.

## What crosses the institutional boundary

The Clara Train architecture used for this style of collaboration has a coordinator that distributes a model, receives locally computed updates and combines them for the next round. Its cross-site validation workflow can also send several candidate models to a client, which evaluates them on local data and returns the resulting metrics. This allows a comparison matrix to be assembled while the source records remain at their institutions.[^clara]

Picture a two-hospital research trial. Hospital A supplies 900 eligible observations and Hospital B supplies 100. If both use the same batch size and work schedule, a weighting rule proportional to training work might give A approximately nine times B's contribution. An equal-site average would give them equal influence. Neither choice follows merely from the decision to keep data local. The research objective must specify whether it values an average patient record, an average participating institution or some explicitly chosen target population.

The same choice returns in evaluation. Suppose A's held-out discrimination score is 0.95 and B's is 0.65. Their equal-site average is 0.80. Weighting those two scores nine to one gives 0.92. Both calculations summarize the stipulated site scores accurately. They answer different questions about how to weight institutions. A pooled score would require evaluating comparisons across the combined observations, so it cannot generally be recovered by averaging site scores. A report that records the averaging rule lets the next hospital decide which summary speaks to its situation.

## The third hospital changes the test

If a site participates in training, its held-out patients can still provide valuable evidence. Yet the learning process has already encountered data collected by that institution. A hospital excluded from model fitting and model selection asks a further question about transport to a new setting. Data extraction, imaging equipment, missing-value patterns and local treatment routines can all be reasons to examine site-specific results. A prospective evaluation would additionally observe what happens as new patients arrive after the model is frozen.

At Cooley Dickinson, the EXAM authors reported **0.950 sensitivity and 0.882 specificity** for mechanical ventilation or death at 24 hours. The result belongs to that endpoint, operating point and cohort. The study treated oxygen therapy actually delivered as its outcome label, which makes the local practice behind that label relevant to interpretation. The paper describes further clinical validation and deployment as future work.[^exam]

A hospital reviewing the result could start by pinning the target event and the time origin. “Within 24 hours of emergency presentation” needs a reproducible timestamp. “Required treatment” needs a rule explaining how the record establishes the outcome. A transfer to another hospital could leave part of the window unobserved. If the evaluation silently treats that record as an absence of the event, it has changed the question. These are examples of decisions to document in a new evaluation, rather than findings about EXAM's individual records.

## A high rank can survive a changed decision

A receiver operating characteristic curve traces sensitivity against false positive rate as a score threshold varies. With no tied scores, its area, or AUC, can be calculated as the proportion of positive-negative pairs in which the positive case receives the higher score. The metric asks about ranking across thresholds. Reporting guidance such as TRIPOD+AI calls for assessing discrimination, calibration and clinical utility, along with the population and procedures used for the evaluation.[^tripod]

Consider six invented test records. “Event” is a binary outcome chosen for this numerical example. It represents no actual patient cohort. A revised scoring program returns exactly half the original score.

| Record | Event | Original score | Halved score |
| --- | --- | ---: | ---: |
| A | Yes | 0.90 | 0.45 |
| B | Yes | 0.80 | 0.40 |
| C | Yes | 0.70 | 0.35 |
| D | No | 0.60 | 0.30 |
| E | No | 0.40 | 0.20 |
| F | No | 0.20 | 0.10 |

There are nine positive-negative pairs. The positive case ranks higher in all nine under either score, giving both an AUC of 1. At an unchanged rule of “flag scores at least 0.50,” the original program flags all three positives and one negative. The revised program flags nothing. Its ranking is preserved while sensitivity at that particular threshold falls from one to zero. Reducing the threshold to 0.25 restores the original decisions exactly.

The example exposes why the score's meaning and the decision rule must travel with the model. It also leaves probability calibration open. A score of 0.80 could be a useful ranking value without implying that eight out of ten comparable records experience the event. Checking that claim requires observed frequencies in a suitable evaluation population. A hospital deciding what to do with a score would also need to assess the consequences of the action associated with its threshold.

## What remaining local actually protects

Keeping records on site reduces the need to transfer the original clinical files. The updates themselves can nevertheless carry information about the observations used to compute them. Zhu, Liu and Han demonstrated reconstruction from gradients in specified experimental settings. That result motivates examining the actual messages, recipients and release policy of a federated implementation. It provides no measurement of leakage from the EXAM collaboration.[^leakage]

For a new collaboration, an investigator could record which party can inspect individual updates, which party receives only an aggregate, and which checkpoints are released. Each is a possible observation point. A formal privacy claim would additionally require a defined protected unit, an explicit mechanism and accounting across repeated releases.[^accounting] Transport encryption protects a message on its network path. The authorized recipient's access to its contents remains part of the design.

The EXAM case makes the scope of an assessment concrete. A shared model can be developed across institutions, then sent into a hospital that took no part in fitting it. The receiving team needs the model version, extraction rules, endpoint definition and evaluation cohort to assess that transfer. A ranking statistic gains operational meaning when it arrives with the threshold, its observed errors and the consequences of the action the hospital proposes to attach to it.

[^exam]: Ittai Dayan et al., [*Federated learning for predicting clinical outcomes in patients with COVID-19*](https://www.nature.com/articles/s41591-021-01506-3), Nature Medicine 27, 1735–1743, 2021. See Methods, “Data collection” and “FL details,” plus “Validation at independent sites,” Table 2 and the Discussion. The cohort of 16,148 includes training, validation and testing. The published study is retrospective.
[^clara]: NVIDIA, [*Federated learning background and architecture*, Clara Train 3.1](https://docs.nvidia.com/clara/clara-train-archive/3.1/federated-learning/fl_background_and_arch.html), especially “How does federated learning work” and “Cross Site Validation.” The two-hospital weighting example is original and independent of the reported EXAM cohort.
[^tripod]: Gary S. Collins et al., [*TRIPOD+AI statement: updated guidance for reporting clinical prediction models that use regression or machine learning methods*](https://www.bmj.com/content/385/bmj-2023-078378), BMJ 385, e078378, 2024. The six-record table is an original arithmetic illustration.
[^leakage]: Ligeng Zhu, Zhijian Liu and Song Han, [*Deep Leakage from Gradients*](https://papers.nips.cc/paper_files/paper/2019/hash/60a6c4002cc7b29142def8871531281a-Abstract.html), NeurIPS 2019. The experiments establish leakage under their stated access and model assumptions.

[^accounting]: Mark Bun and Thomas Steinke, [*Concentrated Differential Privacy: Simplifications, Extensions, and Lower Bounds*](https://arxiv.org/abs/1605.02065), TCC 2016, definitions and composition properties. This reference supplies the formal privacy-accounting concept used in the discussion.
