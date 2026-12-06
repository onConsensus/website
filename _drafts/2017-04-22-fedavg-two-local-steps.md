---
title: "What Changes Between Two Local Training Steps?"
subtitle: "A two-station example shows exactly when federated averaging follows a pooled gradient and when it begins to move elsewhere."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2017-04-22"
section: research
tags: [federated-learning, optimization, machine-learning]
excerpt: "22 April 2017 retrospective. Two stations start at the best shared calibration. After two local steps, their weighted average has moved. The arithmetic explains what happened between messages."
slug: 2017-04-22-fedavg-two-local-steps
---

> **Archive retrospective for 22 April 2017.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Two recording stations need one calibration setting for an archive of field measurements. One has three times as many observations as the other. Both can calculate how a change would affect their own errors. If they take one small step from a shared setting and average their answers, the result can exactly match a step calculated from all observations. Let them take a second step before calling home and even the direction of travel can change.

This is a small version of the communication problem H. Brendan McMahan and colleagues studied at AISTATS in April 2017. In federated averaging, the server distributes a shared model. Participating devices train on local data and send back parameters to be averaged. The authors explored how much training a device could do for each exchange with the server. Training sets could differ greatly in size and content across devices.[^paper]

## One round with two stations

For an illustrative calculation, let one scalar, *w*, represent the calibration setting. Station A has 30 observations. Its average squared-error loss is (w − 2)²/2. Station B has 10 observations and a steeper average loss, 3(w + 2)²/2. These invented curves represent different sensitivities to calibration. Both stations participate in full, use every local observation at each step and begin at zero. Each moves opposite its local slope with a step size of one quarter.

At zero, the slopes are −2 at A and +6 at B. Pool the forty observations and the average slope is zero, since three quarters of −2 cancels one quarter of +6. The pooled curve has positive curvature everywhere. Zero is already its minimum. A centralized gradient step from zero would leave the setting there.

| Local work completed | Station A | Station B | Average weighted by observations |
| --- | ---: | ---: | ---: |
| Starting setting | 0 | 0 | 0 |
| One step | 0.5 | −1.5 | 0 |
| Two steps | 0.875 | −1.875 | 0.1875 |

After the first step, the two local settings differ. A now evaluates its slope at 0.5 and finds −1.5. B evaluates its slope at −1.5 and finds +1.5. Their next moves are equal in size and opposite in sign. When the server gives A three quarters of the weight, it obtains 0.1875. Two successive centralized steps would both have stayed at zero. Every station sent an accurate result. The discrepancy arose because the second pair of slopes came from different places on the curves.

The choice of weights also expresses a decision about whom the model serves. If each station counts equally, the average after the first step is −0.5. That figure is meaningful when the stated objective gives the two sites identical importance. If each recorded observation counts equally, the corresponding figure is zero. Publishing only an average would leave the reader unable to identify the intended population.

## What the experiments measured

The 2017 paper reported communication rounds needed to reach specified test accuracies. In its handwritten-digit convolutional network experiment, a configuration with five full-batch local epochs reached 99 percent in 179 rounds on the independently partitioned data, versus 626 rounds for its one-step baseline. On the study’s deliberately uneven partition by digit class, those same rows report 1,000 and 483 rounds respectively. A different mini-batch configuration improved on that baseline even on the uneven partition. Local work and the data partition both matter when interpreting the count.[^table]

The two-station arithmetic explains one reason longer intervals between exchanges can matter. It does not estimate the magnitude of the effect in those neural networks. Even the denominator of a field evaluation needs care. An April 2017 report from the researchers described scheduling work on phones when they were idle, plugged in and on a free wireless connection. A device can belong to the intended population and supply no update in a particular period.[^deployment]

For the recording archive, a useful experimental record would therefore include how many observations each station supplied, when it was available, how many local steps ran and how errors changed at each station. If one site reports steadily improving calibration while the other degrades, the archive can trace the change to its objective or its sampling process. A falling round count alone leaves that question open.

[^paper]: H. Brendan McMahan, Eider Moore, Daniel Ramage, Seth Hampson and Blaise Agüera y Arcas, [*Communication-Efficient Learning of Deep Networks from Decentralized Data*](https://proceedings.mlr.press/v54/mcmahan17a.html), AISTATS, 20–22 April 2017, §2 and Algorithm 1. The illustrative calculation uses full participation.
[^table]: McMahan et al., [conference paper, Table 2](https://proceedings.mlr.press/v54/mcmahan17a/mcmahan17a.pdf#page=6), MNIST CNN at 99 percent test accuracy. The rows specify local epochs, local batch size and partition.
[^deployment]: Google Research, [*Federated Learning: Collaborative Machine Learning without Centralized Training Data*](https://research.google/blog/federated-learning-collaborative-machine-learning-without-centralized-training-data/), 6 April 2017, description of mobile scheduling.
