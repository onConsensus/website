---
title: "Can Four Replicas Agree on a Bad Model Update?"
subtitle: "Five bus depots send honest forecasts. Krum chooses a one-minute correction, and a Byzantine fault-tolerant service can agree on it while the airport forecast stays eight minutes off."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: research
tags: [distributed-learning, byzantine-fault-tolerance, consensus]
excerpt: "Five bus depots send honest forecasts. Krum chooses a one-minute correction, and a Byzantine fault-tolerant service can agree on it while the airport forecast stays eight minutes off."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

Five bus depots help train a model that predicts how long a vehicle will wait before its next departure. Every depot reports its calculation honestly. Four computers running the training service agree on the resulting update, record it, and reproduce the new model exactly. A dispatcher at the depot that serves the airport has a question. Why does its forecast remain eight minutes too long?

A *Byzantine fault* means a participant may behave arbitrarily. Researchers use this model both to study learning from distributed data and to keep replicated services consistent. The depot example brings the two uses together. The training service chooses which numbers should influence a prediction. Its replicas decide which instruction occupies a particular position in their shared history. To investigate the airport forecast, a reviewer needs to know what each decision establishes.[^krum][^pbft]

## Five honest reports, one adjustable parameter

Consider a single adjustable offset in the forecasting model. At offset zero, the five depots overpredict their waits by 0, 1, 2, 4 and 9 minutes. The last value comes from the airport depot. These are invented values for one training round. Each depot has one representative observation and carries equal weight. Define its loss as half the squared prediction error. The derivative of that loss with respect to an additive offset is the prediction error itself. The five residuals are therefore also the five local gradients.

The mean gradient is 16/5, or 3.2. A step of size one subtracts that amount from every prediction. For this particular quadratic objective, the step reaches its exact minimum. The airport forecast still runs 5.8 minutes long, but the residuals across the depots now sum to zero. Applying another common offset would increase the average loss. This gives us a reference answer that can be checked without fitting a full neural network.

Now use *Krum*, the aggregation rule introduced by Peva Blanchard and colleagues. Configure it for five workers and a fault budget of one. Krum scores each report by summing its squared distances to its two nearest *other* reports. It selects the report with the smallest score. In a model with many parameters, each report would be a whole gradient vector and the distances would be squared Euclidean distances. Krum returns one submitted vector intact.[^krum]

| Report in minutes | Two nearest other reports | Score |
| ---: | --- | ---: |
| 0 | 1 and 2 | 5 |
| 1 | 0 and 2 | 2 |
| 2 | 1 and either 0 or 4 | 5 |
| 4 | 2 and 1 | 13 |
| 9 | 4 and 2 | 74 |

The winning report is 1. Subtracting one minute leaves the airport prediction eight minutes too long. The average half-squared loss falls from 10.2 to 7.5. The mean-gradient step would have brought it to 5.08. Both updates improve the starting model. The difference of 2.42 measures the cost of the Krum choice on this particular objective and round. A high Krum score tells us that the airport observation is far from its neighbors. Establishing why would require evidence from the depot.

## What the research actually measures

Krum uses the nearest *n − f − 2* other vectors, for *n* workers and fault budget *f*. Its resilience result requires *n > 2f + 2*. Five workers clear that numerical condition for one fault. The result also assumes that honest gradients are independent samples from a common distribution and that their dispersion is sufficiently small relative to the underlying gradient. Under those conditions the expected selected direction aligns positively with the true gradient, with additional moment bounds. The theorem makes a claim about an expectation. It does not rank a particular depot’s honesty or promise to recover the exact average in every round.[^krum]

A deep-learning experiment by Dong Yin and colleagues illustrates what a different aggregation rule can achieve. They divided 60,000 MNIST training examples randomly and evenly among workers. In their ten-worker convolutional neural network experiment, mean aggregation achieved 94.3% test accuracy with no faulty worker. Under the paper’s one-fault condition, the mean achieved 77.3%, the coordinate-wise median 87.4% and the coordinate-wise trimmed mean 90.7%. The last two rules sort values separately for each model coordinate. A trimmed mean averages the central values after removing observations from both ends. Its output can combine coordinates from several different workers.[^yin]

That 13.4-percentage-point gain for the trimmed mean over the ordinary mean belongs to the reported fault condition, model and data partition. For the bus system the important follow-up would be accuracy on held-out observations at each depot. Randomly assigning digit images to computers and assigning an entire airport route to one depot create different kinds of variation. Karimireddy, He and Jaggi examine this issue directly. Their work studies heterogeneous workers and analyzes grouping workers and averaging within groups before applying a robust rule.[^heterogeneity]

## What four replicas can establish

Suppose the five workers send authenticated, round-labelled reports to a service replicated on four computers. A client proposes one training command containing the model version, the rule and the five reports. Correct replicas execute an agreed deterministic calculation, including its numerical representation and tie-breaking rule. Authentication associates a report with a depot’s key. It supplies no measurement of the quality of that depot’s timetable data.

In Castro and Liskov’s Practical Byzantine Fault Tolerance protocol, four replicas can tolerate one Byzantine replica. In the normal path, local commitment requires a prepared request and three matching commits from distinct replicas for its view, sequence number and digest. Any two sets of three among four overlap in at least two replicas. With at most one faulty, one or more members of that overlap are correct. The protocol’s preparation and view-change rules carry the ordering guarantee through a change of primary. Workers and replicas are separate populations here, each with its own fault assumptions.[^pbft]

The four replicas could therefore commit the Krum command and obtain exactly the eight-minute airport error in the example. Replacing Krum with the mean in a newly agreed command would give a different, equally reproducible outcome. To explain the first outcome to the airport dispatcher, the log can identify the round, the inputs and the rule that selected one minute. To decide whether to change that rule, the agency still needs forecasts scored against subsequent departures, with the airport results visible alongside the other four.

[^krum]: Peva Blanchard, El Mahdi El Mhamdi, Rachid Guerraoui and Julien Stainer, [*Machine Learning with Adversaries: Byzantine Tolerant Gradient Descent*](https://papers.neurips.cc/paper_files/paper/2017/file/f4b9ec30ad9f68f89b29639786cb62ef-Paper.pdf), NeurIPS 2017, §§3–4, Definition 1 and Proposition 1. The depot data and loss calculations are original illustrations.
[^pbft]: Miguel Castro and Barbara Liskov, [*Practical Byzantine Fault Tolerance*, §4, The Algorithm](https://www.usenix.org/legacy/publications/library/proceedings/osdi99/full_papers/castro/castro_html/node4.html), OSDI 1999, especially the local commit predicate in §4.2 and the view-change protocol in §4.4.
[^yin]: Dong Yin, Yudong Chen, Kannan Ramchandran and Peter Bartlett, [*Byzantine-Robust Distributed Learning: Towards Optimal Statistical Rates*](https://proceedings.mlr.press/v80/yin18a/yin18a.pdf), ICML 2018, §§2, 4 and 7, especially Table 3. The reported CNN results are the authors’ measurements.
[^heterogeneity]: Sai Praneeth Karimireddy, Lie He and Martin Jaggi, [*Byzantine-Robust Learning on Heterogeneous Datasets via Bucketing*](https://openreview.net/forum?id=jXKKDEi5vJt), ICLR 2022, §§2–4.
