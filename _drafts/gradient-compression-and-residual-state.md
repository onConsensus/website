---
title: "What a Sparse Gradient Leaves on the Device"
subtitle: "A five-round calculation follows the updates that top-k compression postpones, then counts the bytes, memory and recovery state a federated training system needs."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["federated-learning", "gradient-compression", "error-feedback"]
excerpt: "A five-round calculation follows the updates that top-k compression postpones, then counts the bytes, memory and recovery state a federated training system needs."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Consider a research consortium training a shared model from instruments aboard ships. For this design exercise, the model has ten million parameters represented by four-byte numbers. A complete update occupies 40 million bytes before network framing. The team proposes sending only the largest one thousandth of its coordinates.

That choice immediately raises three questions. Which small updates disappear, how does a receiver identify the coordinates that remain, and what must a ship remember between transmissions? Answering them changes both the expected communication saving and the system's recovery procedure.

## Keep an account of the omitted coordinates

Top-*k* compression retains the *k* coordinates with greatest absolute magnitude and sets the others to zero. Error feedback adds a persistent residual. At step *t*, let *g*ₜ be the gradient, *η*ₜ the learning rate and *r*ₜ the stored residual. Form *p*ₜ = *η*ₜ*g*ₜ + *r*ₜ, transmit *c*ₜ = top-*k*(*p*ₜ), and retain *r*ₜ₊₁ = *p*ₜ − *c*ₜ. A single-worker optimizer applies *w*ₜ₊₁ = *w*ₜ − *c*ₜ. Initialize the residual at zero. This is the error-feedback pattern analyzed by Karimireddy and colleagues.[^feedback]

Here the residual has the units of a parameter update. The learning rate has already been applied when information enters it. Multiplying the whole residual by a later learning rate would implement a different recurrence. Stich, Cordonnier and Jaggi make this timing explicit in their memory-based sparsification algorithm.[^memory]

In a distributed implementation, each sender can maintain its own residual while a coordinator combines its received vectors with specified weights. The mathematical trace below isolates one sender, with immediate delivery and no momentum, stochastic sampling or client selection. It does not model several local epochs between messages.

## Five rounds with an exact gradient

Use the invented objective *F*(*w*) = (*w*₁² + *w*₂²)/2. Its gradient is *w*, and its minimum is at zero. Start at (4, 1), set *η* = 1/2, retain one coordinate per message, and break equal-magnitude ties in favor of the first coordinate. All entries below are exact.

| Round | Fresh step *ηg* | Transmitted *c* | Residual after transmission | Parameters after update |
| ---: | --- | --- | --- | --- |
| 1 | (2, 0.5) | (2, 0) | (0, 0.5) | (2, 1) |
| 2 | (1, 0.5) | (1, 0) | (0, 1) | (1, 1) |
| 3 | (0.5, 0.5) | (0, 1.5) | (0.5, 0) | (1, −0.5) |
| 4 | (0.5, −0.25) | (1, 0) | (0, −0.25) | (0, −0.5) |
| 5 | (0, −0.25) | (0, −0.5) | (0, 0) | (0, 0) |

During the first two rounds, the second coordinate contributes 0.5 twice without being transmitted. Its accumulated contribution wins the selection in round three. Applying 1.5 moves that parameter from 1 to −0.5. The next fresh gradient therefore reverses sign. Error feedback has preserved a pending contribution, while the gradient continues to depend on the model's current position.

The accounting identity is useful independently of this objective. Rearranging the residual update and summing gives **Σ*c*ₜ = Σ*η*ₜ*g*ₜ − *r*ₜ₊₁**, when the initial residual is zero and the sums end at step *t*. In the five-round trace, both sums equal (4, 1) and the final residual vanishes.

This identity concerns gradients evaluated along the compressed trajectory. Dense gradient descent follows a different trajectory and reaches (0.125, 0.03125) after five rounds. Top-one descent without feedback reaches (0.25, 0.5). The feedback method's exact arrival at zero is a feature of these chosen coefficients and tie rule. It establishes no general advantage in iteration count. The example was checked with exact rational arithmetic, without training a statistical model or reproducing a paper's experiment.

The published guarantees are also qualified. The strongly convex result in *Sparsified SGD with Memory* assumes smooth component objectives, a bounded gradient second moment and a specified decreasing learning-rate schedule. Its leading asymptotic term matches ordinary SGD, while additional terms depend on the compression ratio. That result cannot establish identical finite-run behavior for an arbitrary neural network, optimizer or intermittent-client schedule.[^memory]

## Count indices alongside values

Return to the ships' ten-million-parameter model. Set *k* to 10,000 and store each transmitted value and its absolute coordinate index in four bytes. A sparse message then contains 40,000 bytes of values and 40,000 bytes of indices. The payload reduction is **500-fold**, although the coordinate count fell one thousandfold. These are decimal byte counts, excluding framing, authentication and retransmissions.

| Item in the proposed implementation | Bytes | Where the cost occurs |
| --- | ---: | --- |
| Dense update | 40,000,000 | Uplink in the baseline |
| Sparse values | 40,000 | Compressed uplink |
| Sparse coordinate indices | 40,000 | Compressed uplink |
| Dense residual | 40,000,000 | Persistent client memory |
| Full model received each round | 40,000,000 | Downlink in this design |

With that full-model downlink, one client's upload-plus-download payload falls from 80,000,000 to 40,080,000 bytes per round. The combined reduction is approximately **twofold**. A more efficient downlink would change that calculation. It needs its own protocol and measurements.

The table assumes a dense residual allocation. It excludes model weights, gradients, momentum, optimizer statistics and temporary selection buffers. A small message consequently gives little information about peak device memory. Four-byte absolute indices are also an encoding choice. Delta encoding, packed indices or shared coordinate masks change the budget and decoding rules.

The dense implementation must also form the corrected vector before selecting coordinates. That requires work across all ten million entries, even though only 10,000 entries leave the device. At the coordinator, sparse inputs can produce a much denser aggregate. If 100 stations select disjoint sets of 10,000 coordinates, their sum can have one million nonzero entries, assuming no cancellation. If their selections coincide, it can have only 10,000. A transmission budget for the combined update must account for this union of coordinates. The size of one client's message cannot establish the size of the coordinator's response.

Lin and colleagues' *Deep Gradient Compression* provides a concrete research comparison. Its four-node ImageNet experiment reports ResNet-50 gradients shrinking from 97.49 MB to 0.35 MB, with a reported 277-fold ratio. The method combines accumulation with momentum correction, local gradient clipping, momentum masking and increasing sparsity during warm-up. Its encoding uses 32-bit nonzero values and 16-bit zero-run lengths. Those implementation choices differ from the absolute-index budget above. The paper's larger-cluster scalability figures use a performance model combining profiling with analytical communication costs. They should not be presented as measurements from an equally large deployed fleet.[^dgc]

Quantization offers another choice. QSGD uses randomized rounding whose expectation preserves the input gradient, trading encoded size against additional variance. Its encoding and convergence analysis describe that trade-off. An unbiased compressed vector need not equal the original vector in an individual round. The ships' evaluation would therefore compare time and bytes to a chosen validation result, including the extra training that a configuration requires.[^qsgd]

## Recovery becomes part of the optimizer

Suppose the illustrative worker crashes after round two. Its parameters are (1, 1), and its residual is (0, 1). Restoring only the parameters and resetting the residual produces a proposed step of (0.5, 0.5). Under the stated tie rule, the next message becomes (0.5, 0), instead of (0, 1.5). A checkpoint that discards residual state changes the subsequent calculation even when the restored model weights are correct.

For the proposed ship network, a recovery record should bind residuals to the model version, coordinate ordering and acknowledged transmission sequence. A message applied twice changes the model twice. A message marked transmitted but never accepted leaves a different gap. The implementation needs a defined retry and checkpoint policy so both sides agree which contributions have taken effect. The residual should also follow the retention and access rules assigned to other training state, because it contains information derived from local updates.

Compression alone establishes no confidentiality guarantee. A receiver of the specified sparse message sees both selected coordinates and their values. Authentication establishes which participant sent those bytes, but does not establish that they came from honest training. Bounds checks on indices, rejection of duplicate or non-finite entries, and allocation limits address malformed messages. They do not make a well-formed poisoned update trustworthy.

A useful trial would retain per-round payload counts, selection and decoding time, peak memory, residual norms and the chosen validation metric. It would include an interrupted-client recovery run. Those records would show whether the consortium saved transfer time, displaced costs into the devices, or changed the training behavior it intended to preserve.

[^feedback]: Sai Praneeth Karimireddy, Quentin Rebjock, Sebastian U. Stich and Martin Jaggi, [*Error Feedback Fixes SignSGD and Other Gradient Compression Schemes*](https://proceedings.mlr.press/v97/karimireddy19a/karimireddy19a.pdf), ICML 2019, Algorithm 2 and §4. The objective and five-round trace here are original illustrations.
[^memory]: Sebastian U. Stich, Jean-Baptiste Cordonnier and Martin Jaggi, [*Sparsified SGD with Memory*](https://proceedings.neurips.cc/paper/2018/file/b440509a0106086a67bc2ea9df0a1dab-Paper.pdf), NeurIPS 2018, equation 8, Theorem 2.4 and Remark 2.6.
[^dgc]: Yujun Lin et al., [*Deep Gradient Compression: Reducing the Communication Bandwidth for Distributed Training*](https://arxiv.org/pdf/1712.01887), ICLR 2018, §§3–5, Table 3 and its encoding footnote. The ship-network byte budget is an independent design calculation.
[^qsgd]: Dan Alistarh et al., [*QSGD: Communication-Efficient SGD via Gradient Quantization and Encoding*](https://proceedings.neurips.cc/paper/2017/file/6c340f25839e6acdc73414517203f5f0-Paper.pdf), NeurIPS 2017, §§2–3.
