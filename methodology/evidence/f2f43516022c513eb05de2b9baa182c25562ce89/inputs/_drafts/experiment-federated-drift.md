---
title: "When Forty Rounds of Federated Training Settle at the Wrong Number"
subtitle: "Three sites agree on an optimum they can compute together. Their training schedule determines whether their shared model reaches it."
author: guillaume-lauzier
slug: experiment-federated-drift
date: 2026-12-06 00:00:00 +0000
section: research
tags: [federated-learning, optimization, experiments]
excerpt: "A reproducible experiment holds the global objective fixed while changing the losses at three sites. A FedProx penalty reduces one measured error by 70.7%, and a control shows when it slows convergence."
---

> **Research draft for Guillaume Lauzier.** Prepared on 6 December 2026 with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Suppose three laboratories need one calibration setting for an instrument. Their measurements carry different weights, so they agree to count each observation equally. They also know the best shared setting is zero. After forty exchanges, one training schedule gives 0.0000201. A second gives 0.397433. The second schedule gives each laboratory sixteen times as much computation between messages. Why does all that work take the instrument farther from the agreed target?

Federated averaging (FedAvg) lets clients take local training steps before sending parameters back to a server. The FedProx method adds a penalty for moving away from the model received at the beginning of the round. Here we give both methods the same three sites and derive the limiting setting independently of the simulation. The experiment asks whether a lower error after forty rounds reflects a better destination or simply a faster trip to it.[^avg][^prox]

## Give both networks the same target

The experiment uses three invented local loss functions. The sites carry weights of 60, 30 and 10 observations out of 100. At setting zero their local slopes are −1, +1 and +3. The weighted slope is exactly zero. With the instrument slightly above or below zero, a site's *curvature* determines how fast its slope changes.

In the first network all three curvatures are 2. In the second they are 1, 3 and 5 respectively. Their weighted mean is still 2. In either network the pooled loss at setting *x* exceeds its minimum by exactly *x*². Moving from the first network to the second changes how individual laboratories respond while preserving the calibration penalty for every shared setting. The sites already disagree about their preferred settings in the first network, which makes it a control specifically for unequal curvature.

Every site starts each round from the same broadcast value, uses its full local gradient and takes steps of size one eighth. The server averages the returned values by observation count. Li and colleagues sample devices in their algorithm. Here every site participates in every round so a change in attendance cannot explain an observed difference.[^prox] We ran one, four and sixteen local steps for forty rounds, starting at 2. For FedProx the penalty coefficient is 2. A local step adds twice the signed displacement from the broadcast value to the ordinary gradient. At the very first local step that extra term is zero. The one-step schedules must therefore agree exactly.

## What came back after forty exchanges

| Local steps per round, unequal curvatures | FedAvg setting | FedProx setting | FedAvg excess loss | FedProx excess loss |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.0000201 | 0.0000201 | 4.05 × 10⁻¹⁰ | 4.05 × 10⁻¹⁰ |
| 4 | 0.174404 | 0.162513 | 0.030417 | 0.026411 |
| 16 | 0.397433 | 0.215001 | 0.157953 | 0.046226 |

At sixteen steps the penalty reduced excess loss by 70.7% relative to FedAvg. The percentage describes the pooled quadratic loss at a fixed number of communications. Both sixteen-step methods used 1,920 local gradient evaluations across the three sites. The one-step methods used 120. A report that gives only the number of rounds would conceal that difference in work.

The shared-curvature control gives a different ordering. After sixteen local steps per round, both methods have zero limiting error, but FedAvg approaches zero faster. Each further round retains about 1.0% of its previous distance from zero. With the penalty, each round retains about 50.0%. Here the laboratories’ different preferred settings balance under the agreed weights. Restricting their motion makes each exchange accomplish less.

## Check where another forty rounds would go

Each local gradient is linear in the setting. Repeated steps at a site therefore produce an affine map, and their weighted average gives a whole-round update of the form *next = A × current + B*. Whenever the magnitude of *A* is below one, the round settles at *B / (1 − A)*. The program derives that map from the geometric sum of each site's gradient steps. It separately executes the individual steps and checks all twelve forty-round endpoints against the formula with exact rational arithmetic.[^surrogate]

For sixteen unpenalized steps with unequal curvature, further rounds retain only about 7.1% of the remaining distance to the map’s own fixed point. That point is 0.397433 to six decimals. Waiting longer simply estimates that offset more precisely. With FedProx, the fixed point moves to about 0.215001 and each round retains 54.9% of the remaining distance. The penalty changes both quantities in this case.

These are deterministic results for one scalar, three fully participating sites and one choice of learning rate and penalty. They give no estimate of accuracy on real measurements, network delays or behavior under device dropout. What they offer a laboratory is a diagnostic it can carry into a larger experiment. Record the target loss as well as the change between successive models. The latter can become tiny while the former still records a substantial calibration error.

## Reproduce the result

[GitHub Actions run 47640405048](https://github.com/onConsensus/website/actions/runs/47640405048/job/146053246375) ran the study with Python 3.12.12 on Ubuntu 24.04. All 5 checks passed. The output matched the committed result byte for byte. To repeat it from revision `307b147bc20e`, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-federated-drift
```

[Study code](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-federated-drift/experiment.py) · [Result data](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-federated-drift/result.json) · [Full experiment guide](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/README.md)

[^avg]: H. Brendan McMahan et al., [*Communication-Efficient Learning of Deep Networks from Decentralized Data*](https://proceedings.mlr.press/v54/mcmahan17a.html), AISTATS 2017, §2 and Algorithm 1.
[^prox]: Tian Li et al., [*Federated Optimization in Heterogeneous Networks*](https://proceedings.mlsys.org/paper/2020/hash/1f5fe83998a09396ebe6477d9475ba0c-Abstract.html), MLSys 2020, §3 and Algorithm 2, the local objective centered on the current global model.
[^surrogate]: Zachary Charles and Jakub Konečný, [*Convergence and Accuracy Trade-Offs in Federated Learning and Meta-Learning*](https://proceedings.mlr.press/v130/charles21a.html), AISTATS 2021, analysis of the objectives induced by local updates on quadratic losses.
