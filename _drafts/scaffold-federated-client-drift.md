---
title: "Why More Local Training Can Move a Shared Model Backward"
subtitle: "Two factories improve their own calibration models and worsen their shared one. A calculation compares federated averaging, SCAFFOLD and FedProx."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["federated-learning", "scaffold", "fedprox"]
excerpt: "Two factories improve their own calibration models and worsen their shared one. A calculation compares federated averaging, SCAFFOLD and FedProx."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Two factories train a shared sensor model. Each keeps its measurements on site and sends a proposed model update to a coordinator. The coordinator begins at the best possible common setting. Both factories improve their own models, send back accurate calculations, and make the shared model worse.

The difficulty is visible in a model with a single parameter. Several local training steps let a factory move toward its own optimum before the coordinator hears from it again. Combining those endpoints can move the common model away from the optimum of the combined objective. The number of local steps therefore changes the optimization problem that an implementation effectively solves.

## A model that leaves its optimum

Call the adjustable calibration parameter *w*. Give Factory A the loss *f*ₐ(*w*) = *w*²/2 and Factory B the loss *f*ᵦ(*w*) = 3(*w* − 2)²/2. These are invented, normalized loss curves. Their minima are zero and two. B's steeper curve means the same calibration error costs three times as much in its local objective. Each factory receives half the weight in the common objective.

Averaging the losses gives *F*(*w*) = *w*²/4 + 3(*w* − 2)²/4. Its derivative is 2*w* − 3, so the global minimum is **1.5**. At that setting A's gradient is +1.5 and B's is −1.5. Their average is zero.

Use a local learning rate of 1/4. One gradient step sends A to 1.125 and B to 1.875. Their mean remains 1.5. If each takes a second step before reporting, A reaches 0.84375 and B reaches 1.96875. Their mean is **1.40625**. Both factories reduced their own loss, and the shared setting moved away from its optimum.

The gradients changed at different speeds as the factories trained. For a server value *w*, two steps at A produce 9*w*/16. Two steps at B produce *w*/16 + 15/8. Averaging gives the round update *w* → 5*w*/16 + 15/16. Repeating that update converges to **15/11**, approximately 1.364. Its fixed point differs from 1.5 even though both factories participate in every round, use exact gradients and report honestly. With one local step, the fixed point is 1.5. With arbitrarily many local steps, the endpoints approach zero and two, whose average is one.

McMahan and colleagues' Federated Averaging algorithm combines locally trained models, ordinarily weighting clients by their number of examples. The example here fixes equal weights and full participation to expose the effect of local work. In an actual factory network, weighting by records would be another substantive choice. A site that records every second can produce many more observations than one that records every minute, even if the operator wants equal attention paid to their equipment.[^fedavg]

## Remember the direction each site tends to pull

SCAFFOLD introduces a control vector *c*ᵢ for each client and a server vector *c*. A local step uses the corrected direction *g*ᵢ(*y*) − *c*ᵢ + *c*. One update rule reuses the completed local steps to set *c*ᵢ′ = *c*ᵢ − *c* + (*w* − *y*)/(*Kη*), where *K* is the local step count and *η* its learning rate. Clients retain their controls across rounds. The server updates its control so it remains the average across all clients, including clients absent from the current round.[^scaffold]

At the factories' optimum, imagine the controls have reached +1.5 for A and −1.5 for B. Their mean is zero. A's corrected direction is 1.5 − 1.5 = 0. B's is −1.5 + 1.5 = 0. Both stay at 1.5 for any number of local steps. Remembering each factory's usual pull lets the update recognize that those pulls cancel at the common optimum.

Those exact controls are an explanatory state. To see a run that learns them, initialize both controls at zero, keep two local steps, and use the update rule above. Give the server a learning rate of one. The first round is identical to ordinary averaging. The local endpoints then yield controls of 1.3125 and −0.9375, whose mean is 0.1875. The next round uses those values.

| Completed rounds | Ordinary averaging | SCAFFOLD with learned controls |
| ---: | ---: | ---: |
| 0 | 1.500000 | 1.500000 |
| 1 | 1.406250 | 1.406250 |
| 2 | 1.376953 | 1.447266 |
| 3 | 1.367798 | 1.480591 |

Every entry follows from the same two quadratic losses using exact fractions before rounding the display. In this trace, the first ordinary update causes drift and the learned correction starts reversing it in round two. The table is an original calculation on a deliberately small problem. It establishes what these update rules do on these curves. A claim about training time on sensor measurements would also require model size, communication delays, noise and a measured objective.

## Penalize movement away from the server

FedProx approaches local work by adding a term μ‖*y* − *w*‖²/2 to each client's local loss, where *w* is the received server model. The parameter μ sets the cost of moving far from that starting point. The method also permits clients to solve their local objectives to different degrees of accuracy, accommodating devices that can perform different amounts of work. Its convergence analysis places conditions on the local objectives, their dissimilarity and the quality of those local solutions.[^prox]

For the two factories, set μ = 2 and start at 1.5. Solving the modified local objectives exactly gives A a value of 1 and B a value of 1.8. Their mean is 1.4. The penalty has brought the two local endpoints closer together than the unpenalized optima of zero and two. It has also left a residual shift from the shared optimum. This calculation uses exact local solutions, so it is a different work budget from the two-step experiment. It shows precisely what the penalty changes in the objective. Choosing μ requires considering both the movement it restrains and how quickly useful common progress occurs.

## What the factories must retain

A practical SCAFFOLD trial needs a record linking each client's control vector to its training state. If A loses its stored control while the coordinator still counts the previous value in its global average, the next round starts from an inconsistent pair of states. Versioning the checkpoint, recording the participating clients and checking the control sum after recovery would make that failure observable in this two-site implementation.

The operator also needs a shared definition of success. The equal-weight objective above gives the two factories equal influence while accepting their different loss scales. Changing a scale, dropping a persistently slow factory or resampling its observations changes the calculation. A trial should preserve those choices in its record and report the resulting error at each factory. The three algorithms offer different ways to manage local optimization. The calibration objective determines which shared setting the factories are asking them to find.

[^fedavg]: H. Brendan McMahan et al., [*Communication-Efficient Learning of Deep Networks from Decentralized Data*](https://proceedings.mlr.press/v54/mcmahan17a/mcmahan17a.pdf), AISTATS 2017, §2 and Algorithm 1. The two-factory objectives and all numerical traces here are original illustrations.
[^scaffold]: Sai Praneeth Karimireddy et al., [*SCAFFOLD: Stochastic Controlled Averaging for Federated Learning*](https://proceedings.mlr.press/v119/karimireddy20a/karimireddy20a.pdf), ICML 2020, Algorithm 1 and §4, particularly control-update option II. The trace uses full participation and initializes all controls at zero.
[^prox]: Tian Li et al., [*Federated Optimization in Heterogeneous Networks*](https://proceedings.mlsys.org/paper_files/paper/2020/file/1f5fe83998a09396ebe6477d9475ba0c-Paper.pdf), MLSys 2020, §§3–4. The proximal calculation uses exact solutions with μ = 2.
