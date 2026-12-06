---
title: "What Repeated Test Scores Teach the Model Builder"
subtitle: "A sound-classification project examines selection bias, Thresholdout and the Ladder, then separates theoretical risks from the evidence in real benchmark studies."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: [machine-learning, adaptive-analysis, research-methods]
excerpt: "A checked selection example and two holdout mechanisms show how repeated scores influence model development, and why benchmark failures need careful diagnosis."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A research group develops a classifier for two kinds of recorded sounds. It keeps test labels behind an evaluation service, but receives a score after every submission. The group changes preprocessing, features and model settings in response. By the twentieth submission, the labels remain hidden while information about them has influenced the development process.

The question is what the eventual score estimates. A hash can establish which model artifact was evaluated. It cannot establish that choosing that artifact was independent of the evaluation data. Cawley and Talbot examine this distinction: optimizing a noisy model-selection criterion can itself overfit, and reporting the same criterion as final performance introduces selection bias.[^selection]

This article uses invented calculations and proposed evaluation rules. It reports no new model training, dataset collection or experimental benchmark result.

## First separate selection from adaptive invention

Consider an intentionally simple experiment with 100 labeled examples. Each candidate makes independent fair-coin predictions for every example; candidates also use independent randomness. All have true accuracy 50% on future independent examples. Their test scores nevertheless vary.

For one candidate, let X count correct predictions. Under these assumptions:

$$
\begin{aligned}
X&\sim\operatorname{Binomial}(100,0.5),\\
p&=\Pr[X\ge60]\approx0.02844.
\end{aligned}
$$

For m independent candidates, the probability that at least one reaches 60% is:

$$
q_m = 1-(1-p)^m.
$$

| Candidates examined | Chance of seeing at least 60 correct answers |
| ---: | ---: |
| 1 | 2.84% |
| 10 | 25.07% |
| 50 | 76.37% |
| 100 | 94.42% |

These values come from summing the exact binomial tail and applying the independence assumption. They are not estimated from a training run. Choosing the best of fifty gives a substantial chance of displaying 60% accuracy even though the selected predictor still has 50% accuracy on future independent examples.

The example chooses among a fixed collection. Adaptive development goes further: a previous score can determine which candidate is created next. Real classifiers also share features and make correlated errors, so the table is not a formula for fifty neural-network submissions. If all candidates made identical predictions, testing fifty would give the same probability as testing one. The dependence structure matters.

For the sound project, the relevant history therefore includes unsuccessful submissions and the decisions they prompted. A final score without that history leaves the reviewer unable to distinguish a prespecified evaluation from the winning result of an extended search.

## Give a reusable holdout a controlled interface

Dwork and colleagues' Thresholdout accepts bounded statistical queries, such as an indicator of whether a classifier predicts correctly. It compares the query's training-set and holdout-set means through a noisy threshold. When they are sufficiently close, it returns the training mean. When the gap crosses the noisy threshold, it returns a noisy holdout mean and spends one unit of an overfitting budget; exhausted budgets stop further answers.[^thresholdout]

Here is an invented internal trace to make the distinction tangible. Suppose the effective threshold for these two queries happens to be 0.055, and the noisy correction in the second query is +0.004:

| Query | Training mean | Hidden holdout mean | Released response |
| --- | ---: | ---: | ---: |
| Candidate A | 0.800 | 0.790 | 0.800 |
| Candidate B | 0.910 | 0.700 | 0.704 |

The first gap is 0.010, so the response uses the training mean. The second gap is 0.210, so the response uses the perturbed holdout mean and reduces the budget. Only the response column would be released. Publishing the hidden means for debugging would create an additional disclosure channel outside this mechanism.

The numbers illustrate branches, not a recommended parameter configuration. Thresholdout's guarantees require independent holdout observations sampled from the same target distribution, bounded queries and calibrated noise, sample size and query budget. Its analysis uses differential privacy to constrain dependence on individual holdout observations. Adding arbitrary noise to arbitrary scores does not inherit the theorem.[^thresholdout]

For the project, a useful implementation requirement follows: the service must own the accounting state. A researcher cannot reset the counter by creating another account or submitting through a colleague. The same underlying holdout remains the same evidence, even when the interface calls the next request a new project.

## A leaderboard can answer a narrower question

The Ladder, introduced by Blum and Hardt, estimates the best population loss achieved so far. Its basic mechanism releases a new rounded score only when empirical loss improves over the previous released value by more than a chosen step. Otherwise it repeats the old response. This is a different interface from reporting each submitted model's loss.[^ladder]

For an illustrative step of 0.02, rounding to the nearest multiple of that step produces:

| Submission | Hidden empirical loss | Released leaderboard value |
| --- | ---: | ---: |
| First | 0.240 | 0.24 |
| Second | 0.231 | 0.24 |
| Third | 0.217 | 0.22 |
| Fourth | 0.209 | 0.22 |

The third loss is below 0.24 − 0.02, so the board changes. The fourth is not below 0.22 − 0.02. Repeating 0.22 does not assert that the fourth model's measured loss equals 0.22. It preserves the mechanism's restricted feedback.

The step above demonstrates the update rule; it supplies no accuracy guarantee for an unspecified sample size or number of submissions. A deployment needs the paper's applicable parameter analysis. Fine-grained diagnostics, subgroup scores and reviewer messages would also need to be included in the information-release design.[^ladder]

## Check whether the feared failure happened

A mechanism can demonstrate that adaptive misuse is possible without establishing that it dominates ordinary research. Roelofs and colleagues studied 120 Kaggle classification competitions. Public and private scores generally tracked each other, with small effects among leading submissions and important outliers involving small test sets or splits that did not support the assumed comparison. Their evidence did not support widespread, substantial adaptive overfitting in those competitions.[^meta]

That result does not certify every leaderboard. Its scope is the competitions, data and metrics examined; limitations included missing individual prediction results for some metrics. It does show why a rank change alone is weak diagnosis: closely matched models can reorder when scores move only slightly.[^meta]

Recht and colleagues provide another caution. Their reconstructed CIFAR-10 and ImageNet test sets produced lower accuracies, yet models that improved on the original sets generally improved on the new ones as well. They argued that the drops were more consistent with sensitivity to the new samples' difficulty than with adaptive overfitting.[^imagenet]

For the sound project, a drop on newly collected recordings therefore triggers several investigations: changes in collection conditions, labeling rules, population composition, duplication and the model-selection history. Calling every drop “test-set overfitting” would merge distinct explanations with different remedies.

## Make evaluation an accountable process

The proposed project workflow assigns a data custodian responsibility for the final evaluation set and a separate development team responsibility for model selection. Before final scoring, the team records the intended population, inclusion rules, metric, preprocessing, model artifact and acceptance decision. The custodian also records which earlier evaluation channels the team could access.

Suppose the custodian cuts each original recording into ten short clips. A set of 1,000 clips then comes from only 100 recordings. An uncertainty calculation that treats every clip's error as independent needs a separate justification. The project's proposed split therefore keeps clips from one recording together and records their common origin. Restricting score feedback cannot repair a mistaken sampling model; the evidence has to support both the evaluation mechanism and the unit of analysis.

During development, the group may use ordinary validation, a properly configured reusable holdout or a restricted leaderboard. The choice changes which feedback it can safely interpret. Nested evaluation can keep model selection inside each outer training split when estimating the performance of a selection procedure; preprocessing and feature choices must follow that separation as well.[^selection] Repeatedly inspecting the outer results and redesigning the procedure creates another adaptive loop to account for.

After freezing a candidate, the custodian evaluates it against the reserved data using the declared procedure. The report includes uncertainty, relevant subgroup results and limitations of the sampling process. If the team changes the model after reading that report, the change starts another development decision; it does not silently retain the evidential status of the frozen candidate.

The collaborators also need an exception rule. A discovered labeling defect may justify correcting the dataset, but the correction, affected submissions and subsequent access should be recorded. A budget must survive personnel changes and service restarts. Reviewers need authority to delay a claim when the submission history is incomplete.

This arrangement makes trust depend on inspectable evidence and controlled decisions. The model's identity, the evaluation population and the history of feedback each answer a different part of the research question. An accurate record of one cannot substitute for the others.

[^selection]: Gavin C. Cawley and Nicola L. C. Talbot, [*On Over-fitting in Model Selection and Subsequent Selection Bias in Performance Evaluation*](https://www.jmlr.org/papers/volume11/cawley10a/cawley10a.pdf), Journal of Machine Learning Research 11, July 2010, pp. 2079–2107. See §4 for model-selection experiments and §5.3, Table 8 and §6 for separating model selection from performance evaluation.
[^thresholdout]: Cynthia Dwork, Vitaly Feldman, Moritz Hardt, Toniann Pitassi, Omer Reingold and Aaron Roth, [*Generalization in Adaptive Data Analysis and Holdout Reuse*](https://arxiv.org/pdf/1506.02629v2), arXiv:1506.02629v2, posted 25 September 2015. See §4.1, Figure 1, Lemma 23 and Theorem 25 for the mechanism and conditional guarantees. The internal response trace here is illustrative and is not a calibrated experimental configuration.
[^ladder]: Avrim Blum and Moritz Hardt, [*The Ladder: A Reliable Leaderboard for Machine Learning Competitions*](https://proceedings.mlr.press/v37/blum15.pdf), ICML 2015, PMLR 37, pp. 1006–1014, especially Definition 2.1, Algorithm 1 and the accompanying analysis. The four-submission example follows the basic fixed-step mechanism, not the paper's parameter-free variant.
[^meta]: Rebecca Roelofs et al., [*A Meta-Analysis of Overfitting in Machine Learning*](https://papers.nips.cc/paper_files/paper/2019/file/ee39e503b6bedf0c98c388b7e8589aca-Paper.pdf), NeurIPS 2019, §§3–6. The analysis concerns test-set reuse in the surveyed classification competitions and does not exclude every form of overfitting.
[^imagenet]: Benjamin Recht, Rebecca Roelofs, Ludwig Schmidt and Vaishaal Shankar, [*Do ImageNet Classifiers Generalize to ImageNet?*](https://proceedings.mlr.press/v97/recht19a/recht19a.pdf), ICML 2019, PMLR 97, pp. 5389–5400, especially §§2–5. The study separates adaptive reuse from sensitivity to dataset construction and sample difficulty.
