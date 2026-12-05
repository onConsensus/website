---
title: "When an Activation Still Contains the Input"
subtitle: "A split neural network keeps its first layers beside the data. An exact two-feature example and published reconstruction studies show what that boundary does and does not protect."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
math: true
tags: ["split-learning", "privacy", "deep-learning", "cybersecurity"]
excerpt: "A split neural network keeps its first layers beside the data. An exact two-feature example and published reconstruction studies show what that boundary does and does not protect."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Imagine a manufacturer training an inspection model with a remote computing provider. Photographs remain inside the factory. A local program executes the first few neural-network layers and sends their outputs to the provider, which completes the calculation. The proposed arrangement clearly relocates computation. Whether it protects the photographs depends on what can be learned from the transmitted outputs.

Split learning makes that question unusually concrete. The interface between two parts of a model becomes a communications interface between two organizations. Its activations, gradients and training state all need an explicit place in the security analysis.

## Follow one training step across the cut

Write the model as *h*ϕ(*f*θ(*x*)). The factory holds input *x* and the front module *f*θ. The provider holds the remaining module *h*ϕ. In the basic protocol described by Gupta and Raskar, the client sends the intermediate activation *z* = *f*θ(*x*) and the training label. The provider computes the prediction and loss, then returns the gradient with respect to *z*. The client uses the chain rule to continue backpropagation through its local layers. This arrangement therefore discloses labels in its basic form.[^splitnn]

The shared activation is often called *smashed data*. That name specifies its position in the computation. It does not specify an encryption scheme or an uncertainty bound. The provider receives a numerical representation and can retain it unless an additional control prevents retention.

For a correct distributed step, both sides must also agree on which forward pass the returned gradient belongs to. Consider two batches with the same activation shape. Applying batch B's gradient to the stored local computation for batch A can produce a valid-shaped but incorrect parameter update. Batch identifiers, parameter versions and a defined retry policy would make that mismatch detectable in the proposed inspection system. These controls address computation integrity while leaving the information in legitimate activations available to their recipient.

## A reversible layer has changed the coordinates

To examine that information without a reconstruction tool, replace the image with two invented numerical features. Let the local front module be a known, fixed linear layer with weight matrix

$$
W=\begin{pmatrix}1&1\\1&-1\end{pmatrix},
\qquad z=Wx.
$$

For *x* = (3, 5), the factory sends *z* = (8, −2). The provider knows *W*, perhaps because both parties approved the same documented feature transformation. There is no noise, quantization, hidden bias or unknown parameter in this example.

The determinant of *W* is −2, so it is invertible. The original features are recovered by *x*₁ = (*z*₁ + *z*₂)/2 and *x*₂ = (*z*₁ − *z*₂)/2. Substitution gives three and five exactly. The factory has sent two mixtures from which the recipient can recover both inputs. Keeping the original array in a local directory has not prevented this recipient from learning its contents.

This is an original algebraic counterexample to a general privacy claim based only on splitting a computation. It assumes knowledge of the complete local transformation. It does not establish that an arbitrary trained front module, unknown to the provider, is invertible or practically reconstructable.

Now add a rectifier, which replaces negative outputs with zero. The same input produces (8, 0). Exact recovery is no longer unique. Both (2, 6) and (4, 4) produce that activation too. Nevertheless, the provider learns that the features sum to eight and that the first is no greater than the second.

| Documented local transformation | Output for (3, 5) | Information fixed by that output |
| --- | --- | --- |
| *Wx* | (8, −2) | Both input coordinates exactly |
| Elementwise max(0, *Wx*) | (8, 0) | Sum is 8 and first coordinate does not exceed second |
| Send only *x*₁ + *x*₂ | 8 | Sum is 8, with individual values undetermined |

If the rectifier example additionally restricts both features to nonnegative values, its possible inputs have the form (*a*, 8 − *a*) for 0 ≤ *a* ≤ 4. Side information fixing *a* at three then determines the second feature. Losing information about the complete input therefore does not establish secrecy for every property of that input. A reconstruction test and a test for a sensitive attribute can answer different questions.

The equations and collisions in this table were checked with exact rational arithmetic. No images, private records, trained networks or published attack implementation were used.

## Separate an observing server from a dishonest trainer

The *UnSplit* study examines a more demanding reconstruction problem than the linear example. Its server knows the client's architecture but not its weights, has no auxiliary dataset, and follows the agreed training protocol. It uses received activations to estimate inputs and a functionally similar client module. The paper evaluates MNIST, Fashion-MNIST and CIFAR-10, considering the first six possible split positions in its chosen architectures. Its reconstruction comparison averages five sets of ten inputs, while evaluating the copied model on the datasets' test partitions. These are distinct evaluations of input reconstruction and model copying.[^unsplit]

The important scope is the observed server view and the tested models. Those results provide evidence that keeping weights local can still permit reconstruction under stated conditions. They do not supply a success rate for the manufacturer's photographs. A review would need its actual preprocessing, architecture, checkpoints and permitted observations before transferring that conclusion.

Pasquini, Ateniese and Bernaschi study an active server in *Unleashing the Tiger*. Their feature-space hijacking method changes the gradients sent to the client, steering the learned representation toward one the server can decode. Their stated threat model does not require the client's architecture or weights. It does require an auxiliary dataset from the same domain, without requiring overlap with private examples. Their experiments also investigate distribution mismatch. The returned gradient is consequently part of the attack surface, beyond whatever the forward activation already reveals.[^tiger]

For the inspection provider, these two cases imply different evaluation conditions. An observing-server assessment should preserve the intended training procedure and examine what its normal transcript reveals. An active-server assessment should consider deviations in returned computations. A successful task prediction alone would not demonstrate that every returned gradient followed the agreed objective. Nor would a failed reconstruction attempt establish that all other inference strategies must fail.

## Evaluate the proposed protection on its own terms

NoPeek adds a distance-correlation term between inputs and shared activations to the classification loss. Its objective gives separate weights to retaining task usefulness and reducing statistical dependence. It also proposes local decorrelation before communication begins, so early training does not expose the same unprotected activations. These are changes to representation learning and the initialization procedure, supported by the paper's experiments.[^nopeek]

A deployment claiming protection from that method should specify the loss weights, training stage and released tensors. A small empirical dependence metric or a poor reconstruction from one decoder does not itself state a universal bound on everything a recipient might infer. The manufacturer should identify the protected fact, such as a proprietary surface pattern, and evaluate it separately from inspection accuracy. Records used to tune that evaluation should be distinguished from records used to report its final result.

Transport encryption answers a different recipient question. It can protect the connection from a network observer, while the computing provider still receives the plaintext activation it needs. Encrypting computation, restricting where plaintext is processed, or adding a formally analyzed privacy mechanism would change the proposed system and require a new assessment of what is disclosed. The split point alone supplies none of those additional assumptions.

## The cut also determines a bandwidth bill

The manufacturer can measure the interface before making a performance claim. Suppose an illustrative batch has 32 images and the cut produces 32 × 32 × 64 four-byte activations per image. The forward tensor contains 2,097,152 numbers and occupies **8 MiB**. Returning a gradient of the same shape and precision adds another 8 MiB per training step, before framing and other messages.

For comparison, 32 input images of 128 × 128 × 3 four-byte values occupy **6 MiB**. This chosen cut expands the forward representation. The example compares uncompressed numerical tensors, not stored image files, and is not a benchmark. Moving the cut deeper would change client computation, tensor size and the representation exposed to the provider. Each candidate needs its own measurements.

The manufacturer's review record should therefore identify the exact cut, both directions of communication, label placement, the recipient's knowledge and whether it may deviate from training. It should retain reconstruction and attribute evaluations alongside task quality, bandwidth and client memory. For the linear front module, the answer is already exact. For the trained inspection network, the evidence must come from the network and protocol the manufacturer actually proposes to use.

[^splitnn]: Otkrist Gupta and Ramesh Raskar, [*Distributed Learning of Deep Neural Network over Multiple Agents*](https://arxiv.org/pdf/1810.06060), Journal of Network and Computer Applications 116, 2018, §3.1 and Algorithm 1. The manufacturer and linear-layer examples here are original illustrations.
[^unsplit]: Ege Erdoğan, Alptekin Küpçü and A. Ercüment Çiçek, [*UnSplit: Data-Oblivious Model Inversion, Model Stealing, and Label Inference Attacks against Split Learning*](https://arxiv.org/pdf/2108.09033), WPES 2022, §§3.1 and 4, especially Table 2's sampling description. The text here summarizes the model-inversion threat model rather than the paper's separate label-inference result.
[^tiger]: Dario Pasquini, Giuseppe Ateniese and Massimo Bernaschi, [*Unleashing the Tiger: Inference Attacks on Split Learning*](https://arxiv.org/html/2012.02670v5), ACM CCS 2021, §§3.1–3.4. This is an active-server threat model.
[^nopeek]: Praneeth Vepakomma, Abhishek Singh, Otkrist Gupta and Ramesh Raskar, [*NoPeek: Information Leakage Reduction to Share Activations in Distributed Deep Learning*](https://arxiv.org/html/2008.09161v1), ICDM Workshops 2020, §III and equation 1.
