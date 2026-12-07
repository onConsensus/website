---
title: "Which Island Pays for Fewer Training Rounds?"
subtitle: "A federated classifier learned from real penguin measurements. The training schedule that saved the most messages placed all three additional errors on one island."
author: guillaume-lauzier
slug: experiment-penguin-islands
date: 2026-12-06 00:00:00 +0000
section: research
tags: [federated-learning, classification, experiments]
excerpt: "Across two held-out seasons, eight communication rounds matched the classification counts of thirty-two. Cutting to two rounds produced three additional mistakes on Dream Island in the later season."
---

> **Research draft for Guillaume Lauzier.** Prepared on 6 December 2026 with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

An engineer testing a federated classifier could reasonably choose the cheapest of three schedules after seeing the 2008 results. All three correctly classified 111 of 114 penguins, and the cheapest used two communication rounds. A year later, the same choice produced three extra mistakes. Every one was a Chinstrap penguin on Dream Island that the model classified as Adélie. A dashboard reporting only the total accuracy of the first trial would have given the engineer little reason to look there.

The penguins were measured in the field. The federation is a replay. Kristen Gorman and colleagues studied adult penguins in the Palmer Archipelago. Allison Horst, Alison Hill and Gorman published a simplified table which retains the island and season for each observation. These fields let us give each simulated client a real local population and evaluate on a later year. There were no field devices sending model updates in this experiment.[^data][^field]

## Three clients with different birds

Of the 344 records, 342 have complete measurements for bill length, bill depth, flipper length and body mass. Island determines the client but never enters the classifier. Among those 342 records, Torgersen contributes 51 Adélies. Dream contributes 56 Adélies and all 68 Chinstraps. Biscoe contributes 44 Adélies and all 123 Gentoos. A client on Dream therefore provides the only positive Chinstrap training examples. An update from either of the other clients sees a different classification problem.

We first trained on 109 birds from 2007 and held out the 114 from 2008. We then trained a fresh model on the 223 birds from 2007–08 and held out the 119 from 2009. Each trial standardized the four measurements using its training records alone. We used a three-class linear softmax model with an intercept, a zero start and a fixed learning rate of 0.3.

Every client participated in every round. It took a scheduled number of full local gradient steps, returned its parameters, and received the sample-weighted average for the next round. This is a full-participation, full-batch version of federated averaging. Each client processed its own training set 32 times under every schedule. As a control, the one-step schedule reproduced centralized training to within one trillionth in every parameter on both splits.[^fedavg]

## The difference between four local steps and sixteen

| Local steps per round | Rounds | Model bytes | 2008 correct | 2009 correct | 2009 mean log loss |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 23,040 | 111/114 | 117/119 | 0.167 |
| 4 | 8 | 5,760 | 111/114 | 117/119 | 0.177 |
| 16 | 2 | 1,440 | 111/114 | 114/119 | 0.219 |

The byte column is an accounting assumption. A model has 15 parameters. At eight bytes per parameter, one server transmission and one client return for each of three clients total 720 bytes per round. A real client also exchanges headers and may retry a transfer. The experiment measures neither elapsed time nor on-air traffic.

The eight-round schedule saved three quarters of the counted payload and preserved the held-out classification counts in both years. The probabilities moved even when the predicted species stayed the same. Mean log loss, the average negative natural logarithm of the probability assigned to the true species, increased from 0.164 to 0.173 in 2008 and from 0.167 to 0.177 in 2009. A service that acts only above a probability threshold would need to check that threshold separately.

At two rounds in 2009, Biscoe still scored 59 of 59 and Torgersen 16 of 16. Dream fell from 42 of 44 to 39 of 44. Its 24 Chinstraps accounted for the entire change. The model correctly identified 22 at 32 rounds and 19 at two. The result file preserves the full confusion matrix for every island, which lets a reader recover those denominators.

## What a deployment team can carry forward

For this workload, eight rounds is the first schedule I would carry into a networked trial. It preserved the observed classification counts while moving substantially fewer model bytes. A team relying on confidence scores might prefer the 32-round schedule. The comparison estimates outcomes on these three islands over two held-out seasons. It gives no estimate for a fourth island, for clients that miss rounds, or for sensor readings collected under a different protocol.

The practical change to an evaluation pipeline is small. Record each site's held-out count and confusion matrix beside the pooled score. Preserve the number of local passes and the bytes sent beside the round count. Here, those four pieces of evidence make it possible to say which transfer saving came without an additional observed classification error, and to name the population that bore the cost of the next reduction.

## Reproduce the result

The recorded run uses revision `2e9b9ed18411`. To repeat this study from that checkout, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-penguin-islands
```

[Study code](https://github.com/onConsensus/website/blob/2e9b9ed184116960e99ae1ec63919752f8a01259/methodology/experiment-penguin-islands/experiment.py) · [Recorded result data](https://github.com/onConsensus/website/blob/2e9b9ed184116960e99ae1ec63919752f8a01259/methodology/experiment-penguin-islands/result.json) · [GitHub Actions run](https://github.com/onConsensus/website/actions/runs/47656333102)

[^data]: Allison Marie Horst, Alison Presmanes Hill and Kristen B. Gorman, [Palmer Penguins data package, citation and CC0 license](https://allisonhorst.github.io/palmerpenguins/). The experiment uses the [pinned source CSV](https://github.com/allisonhorst/palmerpenguins/blob/8957207b78d6ccd1b4654a9dd9c9041b657478ab/inst/extdata/penguins.csv).
[^field]: Kristen B. Gorman, Tony D. Williams and William R. Fraser, [Ecological Sexual Dimorphism and Environmental Variability within a Community of Antarctic Penguins](https://doi.org/10.1371/journal.pone.0090081), PLOS ONE, 2014.
[^fedavg]: H. Brendan McMahan and colleagues, [Communication-Efficient Learning of Deep Networks from Decentralized Data](https://proceedings.mlr.press/v54/mcmahan17a.html), AISTATS, 2017.
