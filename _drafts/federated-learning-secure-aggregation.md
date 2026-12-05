---
title: "What Can a Keyboard Learn Without Seeing One Phone’s Update?"
subtitle: "A four-phone calculation and a Gboard deployment show who can see a training update and how repeated participation changes a device’s privacy guarantee."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [federated-learning, secure-aggregation, differential-privacy]
excerpt: "A four-phone calculation and a Gboard deployment show who can see a training update and how repeated participation changes a device’s privacy guarantee."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

Imagine a phone keyboard learning when to suggest “platform” after “which train.” The phone can use examples in its local typing history to adjust a copy of a neural network. The service needs a direction in which to move the shared model. It has little reason to see which direction one commuter’s phone preferred. Once the new keyboard ships, a different question arises. How much could that commuter’s participation have changed what everyone else receives?

Those questions concern different observers. Secure aggregation governs what a coordinator can learn while collecting updates. Differential privacy bounds how much one participant can affect the distribution of a released result. A training system can use both, and the point where it adds noise determines which observers benefit from the statistical guarantee.[^secure][^distributed]

## What a phone contributes

In federated averaging, a server sends a model to participating devices. Each device takes local training steps and computes the change from its starting parameters. Combining those changes gives the server an update to the global model. A device can train on many examples before responding. The original algorithm permits weighting clients by how much training data they hold. The example below gives each device one equally weighted contribution so the arithmetic and its privacy assumptions are explicit.[^fedavg]

Bonawitz and colleagues described a secure sum for large vectors. In a simplified account, pairs of devices derive matching masks and apply them with opposite signs. As the coordinator adds the masked vectors, paired contributions cancel. A phone leaving midway presents a practical problem. Its counterpart may already have sent a masked value. The full protocol uses secret sharing and a recovery exchange to deal with missing participants. Which secrets the server may reconstruct depends on which messages arrived. A round needs sufficient surviving participants to finish. The paper treats a passive coordinator and an actively misbehaving one under explicit threshold and trust assumptions.[^secure]

The result of a successful round can still be an exact aggregate. If the coordinator receives that value and later adds noise, the noise protects recipients of the resulting release. The coordinator already had access to the earlier sum. Distributed noise generation offers another design. Clients can supply noise before secure aggregation, so the coordinator receives a noisy sum. Kairouz, Liu and Steinke analyze how discretization, modular summation and the amount of noise provided by participants affect that construction.[^distributed]

## Four phones and two model parameters

Suppose a keyboard changes just two model parameters. Reserve four public contribution slots and represent an empty slot by the zero vector. Clip each device’s **whole update** to a maximum Euclidean length of five. An update longer than five is scaled down, preserving its direction. All numbers here are illustrative.

| Slot | Local update | Update entering the sum |
| --- | --- | --- |
| A | (6, 8) | (3, 4) |
| B | (−3, 4) | (−3, 4) |
| C | (0, −4) | (0, −4) |
| D | (0, 0) | (0, 0) |
| **Total** | **(3, 8)** | **(0, 4)** |

Phone A’s original update has length ten. Halving both coordinates brings it to five. With A present, the clipped mean is (0, 1). With its slot empty, the mean becomes (−0.75, 0). The distance between these means is 1.25. This pair reaches the largest possible change under our rule because removing one clipped contribution can move the sum by at most five, and we always divide by four. A rule that divides by the number of responses would need its own calculation.

Now add an independent Gaussian draw of standard deviation ten to **each coordinate of the clipped sum**, then divide by four. The released mean has noise standard deviation 2.5 per coordinate. For this mechanism, with sum sensitivity Δ and noise standard deviation σ, a zero-concentrated differential privacy bound is ρ = Δ²/(2σ²). Here it is 25/200, or **1/8**. Using the mean’s sensitivity and noise gives the same answer. The parameter ρ measures how differently outputs can be distributed across neighboring inputs. A smaller ρ gives a tighter bound for the same neighboring relation.[^zcdp]

The definition of *neighboring* does real work. So far one person is represented by one device, and the comparison replaces their entire update with zero. If the promise instead allows replacing that device’s data with any other permitted data, updates at opposite ends of the clipping ball can be ten units apart. The same noise then gives ρ = 1/2 for a single release. A person contributing through two phones also falls outside the one-device comparison unless the accounting explicitly covers both.

## A number attached to a training run

Suppose the service releases eight such noisy rounds with fresh independent noise and the same guarantee at each round, conditional on the earlier releases. Basic composition gives an upper bound of **ρ = 1** for the sequence. A final model computed only from those releases inherits that bound through post-processing. A separate metric computed from the private typing histories needs separate accounting. The accounting therefore follows the path from a device’s contributions to the checkpoint the service publishes.[^zcdp]

The Gboard production study by Zheng Xu and colleagues illustrates what a real accounting record looks like. Its US-English next-word model marked with an asterisk in Table 1 ran for **1,360 rounds** with secure aggregation and a reporting target of **6,500 devices per round**. The authors report a minimum separation of 622 rounds, a maximum of two participations per device, and a device-level bound of **ρ = 0.25**. Against the previously deployed non-DP neural model, the live test recorded a relative accuracy change of **+0.15%** and a relative suggestion pick-rate change of **−0.30%**. Accuracy counted predictions that matched what was ultimately typed. Pick rate counted candidates the typist selected. The authors also specify that their privacy calculation excludes the cost of a modest amount of hyperparameter tuning.[^keyboard]

That deployment used DP-FTRL, an optimizer with stateful noise and accounting that can use limits on recurring device participation. The four-phone calculation explains sensitivity and composition. Reproducing the deployment’s ρ requires its own algorithm, participation constraints and noise schedule. For a reader assessing another keyboard, the most revealing specification would identify who gets to see the pre-noise sum, how often a single device can contribute, and which models or measurements leave the training system. Each answer connects a privacy claim to an observable engineering decision.[^keyboard]

[^fedavg]: H. Brendan McMahan et al., [*Communication-Efficient Learning of Deep Networks from Decentralized Data*](https://proceedings.mlr.press/v54/mcmahan17a.html), AISTATS 2017, §2 and Algorithm 1. The four-slot example uses equal weights.
[^secure]: Keith Bonawitz et al., [*Practical Secure Aggregation for Privacy-Preserving Machine Learning*](https://acmccs.github.io/papers/p1175-bonawitzA.pdf), ACM CCS 2017, §§4–6. Pairwise cancellation illustrates one ingredient of the full dropout-tolerant protocol.
[^distributed]: Peter Kairouz, Ziyu Liu and Thomas Steinke, [*The Distributed Discrete Gaussian Mechanism for Federated Learning with Secure Aggregation*](https://proceedings.mlr.press/v139/kairouz21a.html), ICML 2021, especially the overview and end-to-end mechanism. The finite-precision distributed construction differs from the ideal Gaussian calculation here.
[^zcdp]: Mark Bun and Thomas Steinke, [*Concentrated Differential Privacy: Simplifications, Extensions, and Lower Bounds*](https://arxiv.org/pdf/1605.02065), §§1.2 and 2.3, especially Lemmas 2.3 and 2.5 on adaptive composition and multivariate Gaussian noise. The neighboring updates and arithmetic in the table are original.
[^keyboard]: Zheng Xu et al., [*Federated Learning of Gboard Language Models with Differential Privacy*](https://aclanthology.org/2023.acl-industry.60.pdf), ACL Industry Track 2023, Figure 2, §§2.1–2.4 and Table 1, row en-US*. The utility figures are reported relative changes against the baseline. The privacy unit in the table is one device.
