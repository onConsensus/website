---
title: "Which Neural Network Did the Proof Actually Verify?"
subtitle: "An archive’s scan changes queues after rounding. Following one score through a proof circuit shows what a verifier learns about the model and what requires labeled scans."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [zero-knowledge-proofs, deep-learning, model-verification]
excerpt: "An archive’s scan changes queues after rounding. Following one score through a proof circuit shows what a verifier learns about the model and what requires labeled scans."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

Suppose a photo archive pays a service to flag poor scans. A faint pencil annotation disappears in the digital copy. The service produces a valid cryptographic proof that its neural network sent the scan to the routine queue. What has the archive learned? If it chose the verifier and registered the model in advance, it can establish that the service returned the result required by that computation. The missing annotation raises two further questions. Did the computation preserve the behavior of the model the archive evaluated? Did that model recognize the kinds of damage the archive cares about?

## Put the approved model into the statement

In the prediction protocol of Liu, Xie and Zhang's 2021 zkCNN paper, a provider commits to its model. For a public input and output, the provider can then prove that the committed model produced that output while keeping the weights private. A commitment binds the provider to particular values. The archive still has to identify which commitment it approved. A verifier that accepts any provider-chosen commitment gives the provider freedom to choose the network that answers today's query.[^zkcnn]

An approval record for the scan service would identify the weights commitment and the verification rules that fix the graph, number representation and class labels. The archive would associate each result with the input used for that decision. If the statement starts with a public feature vector, a valid proof leaves open how the service converted the image into that vector. To cover the conversion, the archive could bind the original image to the request and include the specified crop, rescaling and feature extraction in the checked computation. There is also a privacy decision here. A protocol with public features can hide the weights while revealing those features to anyone who sees the statement.[^zkcnn]

## Two rectifiers and one changed decision

Consider an intentionally small network. Let *x* measure normalized edge strength and *y* normalized brightness, each between zero and one. A hidden unit computes *h* = max(0, *x* − *y*/2). An output unit computes the score *s* = max(0, 2*h* − 1/4). A score strictly above 1/4 sends the scan for inspection. At exactly 1/4 it goes to routine processing. These features and coefficients are illustrative, so we can examine every arithmetic choice without making a claim about scan quality.

Suppose the proof circuit accepts inputs rounded to eighths, with halfway cases rounded to the even integer after scaling. Write *X* = round(8*x*) and *Y* = round(8*y*). The circuit computes *H* = max(0, 2*X* − *Y*) and *K* = max(0, *H* − 2). The hidden activation is in sixteenths and the output is in eighths. The circuit sends a scan for inspection when *K* > 2. All coefficients are exact, and the circuit needs no further rounding.

| Edge strength | Brightness | Reference score | Circuit score | Reference decision → circuit decision |
|---|---|---|---|---|
| 0.33 | 0.50 | 0 | 0 | Routine → routine |
| 0.51 | 0.50 | 0.27 | 0.25 | Inspect → routine |
| 0.83 | 0.50 | 0.91 | 1 | Inspect → inspect |

In the middle row, rounding 0.51 to 0.50 brings the output exactly to the cutoff. The circuit faithfully executes its rule. We can bound the discrepancy for every allowed input. Rounding each feature changes it by at most 1/16. The first linear expression therefore changes by at most 1/16 + 1/32. A rectifier cannot increase the distance between two values, and the second linear expression doubles it. The final score moves by at most 3/16. Any reference score farther than 3/16 from the cutoff keeps its decision. Checking all 10,201 pairs of hundredths from zero through one with exact fractions yields 390 changed decisions. That count describes this artificial grid. Estimating a rate for an archive requires measuring its scans.

The arithmetic also specifies a circuit-review question. With *X* and *Y* restricted to integers from 0 through 8, the quantity 2*X* − *Y* lies between −8 and 16. In a prime field, the element representing −1 is also represented by the unsigned integer one less than the field modulus. A verifier needs constraints enforcing the chosen signed range and comparison to zero. A check of the linear equations alone leaves the rectifier's behavior unspecified. Chen and colleagues' ZKML compiler illustrates how fixed-point encoding and choices for implementing nonlinear layers enter a real proving system.[^compiler]

## Read the benchmark as a protocol measurement

For one prediction from their VGG16 variant on CIFAR-10, the zkCNN authors report **88.3 seconds to generate a proof, 341 KB for the proof and 59.3 milliseconds to verify it**. The model had about 15 million parameters. The paper identifies a single-core run on an AMD EPYC 7R32 host with 128 GB of memory and reports averages over ten executions. Those figures describe three different budgets. Proof generation matters to the model provider, proof size matters to the transfer or storage service, and verification time matters to the archive. An archive measuring the time from upload to a human-review decision would also have to time image preparation, queueing and delivery.[^bench]

The paper also measures a different claim. Its accuracy experiment on 20 images takes about 520 seconds to prove, with a 635 KB proof. Here the statement concerns performance on the supplied labeled examples. The choice of those examples determines which conclusion the archive can draw. Twenty clean flatbed scans offer little evidence about faint handwriting in photographs taken under uneven light, even if every label comparison in the evaluation is cryptographically verified.[^bench]

## What belongs in the release record

For each release, the archive can retain the model commitment, the verifier version, the precise preprocessing and rounding rules, and a test set of near-threshold examples with expected integer outputs. Those items let a reviewer trace a disputed decision to a particular image, circuit and release. A separate evaluation record should give the sample counts and miss rates for material the archive encounters, such as faint pencil, carbon copies and ordinary print. Where outcomes affect people, it should also document the relevant groups, the available evidence for each and the conditions under which the model was evaluated. Model Cards provides a published framework for reporting that evidence.[^cards]

When the archivist returns to the missing annotation, the proof can establish which computation routed the scan. The near-threshold tests can show whether the numeric representation changed the decision. Labeled examples from similar documents can show whether the model repeatedly misses pencil marks. Each piece of evidence answers a question the other two leave open.

[^zkcnn]: Tianyi Liu, Xiang Xie and Yupeng Zhang, “zkCNN: Zero Knowledge Proofs for Convolutional Neural Network Predictions and Accuracy,” ACM CCS, 2021. See the prediction protocol and its public statement in [the authors' paper](https://eprint.iacr.org/2021/673.pdf).
[^compiler]: Bing-Jyue Chen, Suppakit Waiwitlikhit, Ion Stoica and Daniel Kang, “ZKML: An Optimizing System for ML Inference in Zero-Knowledge Proofs,” EuroSys, 2024. See the treatment of fixed-point representations, nonlinear operations and quantization in [the paper](https://ddkang.github.io/papers/2024/zkml-eurosys.pdf).
[^bench]: Liu, Xie and Zhang, [zkCNN, Section 5 and Table 1](https://eprint.iacr.org/2021/673.pdf). Single-prediction and multi-image accuracy measurements refer to separate experiments.
[^cards]: Margaret Mitchell and colleagues, [“Model Cards for Model Reporting”](https://arxiv.org/abs/1810.03993), FAT*, 2019.
