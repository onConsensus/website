---
title: "Which Island Pays for Fewer Training Rounds?"
subtitle: "A federated classifier learned from real penguin measurements. The training schedule that saved the most messages placed all three additional errors on one island."
author: guillaume-lauzier
slug: experiment-penguin-islands
date: 2026-12-06 00:00:00 +0000
section: research
tags: [federated-learning, classification, experiments]
excerpt: "Across <span data-result='penguin-islands:excerpt-seasons'>two held-out seasons</span>, <span data-result='penguin-islands:excerpt-eight'>eight communication rounds</span> matched the classification counts of <span data-result='penguin-islands:excerpt-thirty-two'>thirty-two</span>. Cutting to <span data-result='penguin-islands:excerpt-two'>two rounds</span> produced <span data-result='penguin-islands:extra-mistakes'>three additional mistakes</span> on Dream Island in the later season."
---

> **Research draft for Guillaume Lauzier.** Prepared on 6 December 2026 with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

An engineer testing a federated classifier could reasonably choose the cheapest of three schedules after seeing the <span data-result="penguin-islands:first-year">2008</span> results. All three correctly classified <span data-result="penguin-islands:first-season">111 of 114 penguins</span>, and the cheapest used <span data-result="penguin-islands:cheapest-rounds">two communication rounds</span>. A year later, the same choice produced <span data-result="penguin-islands:extra-body">three extra mistakes</span>. Every one was a Chinstrap penguin on Dream Island that the model classified as Adélie. A dashboard reporting only the total accuracy of the first trial would have given the engineer little reason to look there.

The penguins were measured in the field. The federation is a replay. Kristen Gorman and colleagues studied adult penguins in the Palmer Archipelago. Allison Horst, Alison Hill and Gorman published a simplified table which retains the island and season for each observation. These fields let us give each simulated client a real local population and evaluate on a later year. There were no field devices sending model updates in this experiment.[^data][^field]

## Three clients with different birds

Of the <span data-result="penguin-islands:input-rows">344 records</span>, <span data-result="penguin-islands:complete-rows">342</span> have complete measurements for bill length, bill depth, flipper length and body mass. Island determines the client but never enters the classifier. Among those 342 records, Torgersen contributes <span data-result="penguin-islands:torgersen-adelie">51 Adélies</span>. Dream contributes <span data-result="penguin-islands:dream-adelie">56 Adélies</span> and all <span data-result="penguin-islands:dream-chinstrap">68 Chinstraps</span>. Biscoe contributes <span data-result="penguin-islands:biscoe-adelie">44 Adélies</span> and all <span data-result="penguin-islands:biscoe-gentoo">123 Gentoos</span>. A client on Dream therefore provides the only positive Chinstrap training examples. An update from either of the other clients sees a different classification problem.

We first trained on <span data-result="penguin-islands:train-2008">109 birds</span> from 2007 and held out <span data-result="penguin-islands:test-2008">the 114</span> from 2008. We then trained a fresh model on the <span data-result="penguin-islands:train-2009">223 birds</span> from 2007–08 and held out <span data-result="penguin-islands:test-2009">the 119</span> from 2009. Each trial standardized the <span data-result="penguin-islands:features">four measurements</span> using its training records alone. We used a three-class linear softmax model with an intercept, a zero start and a fixed learning rate of <span data-result="penguin-islands:rate">0.3</span>.

Every client participated in every round. It took a scheduled number of full local gradient steps, returned its parameters, and received the sample-weighted average for the next round. This is a full-participation, full-batch version of federated averaging. Each client processed its own training set <span data-result="penguin-islands:passes">32 times</span> under every schedule. As a control, the one-step schedule reproduced centralized training to within one trillionth in every parameter on both splits.[^fedavg]

## The difference between four local steps and sixteen

| Local steps per round | Rounds | Model bytes | 2008 correct | 2009 correct | 2009 mean log loss |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 23,040 | 111/114 | 117/119 | 0.167 |
| 4 | 8 | 5,760 | 111/114 | 117/119 | 0.177 |
| 16 | 2 | 1,440 | 111/114 | 114/119 | 0.219 |
{: data-result-table="penguin-islands:schedules"}

The byte column is an accounting assumption. A model has <span data-result="penguin-islands:parameters">15 parameters</span>. At eight bytes per parameter, one server transmission and one client return for each of three clients total 720 bytes per round. A real client also exchanges headers and may retry a transfer. The experiment measures neither elapsed time nor on-air traffic.

The eight-round schedule saved three quarters of the counted payload and preserved the held-out classification counts in both years. The probabilities moved even when the predicted species stayed the same. Mean log loss, the average negative natural logarithm of the probability assigned to the true species, increased from <span data-result="penguin-islands:loss-2008-full">0.164</span> to <span data-result="penguin-islands:loss-2008-eight">0.173</span> in 2008 and from <span data-result="penguin-islands:loss-2009-full">0.167</span> to <span data-result="penguin-islands:loss-2009-eight">0.177</span> in 2009. A service that acts only above a probability threshold would need to check that threshold separately.

At two rounds in 2009, Biscoe still scored <span data-result="penguin-islands:biscoe-two">59 of 59</span> and Torgersen <span data-result="penguin-islands:torgersen-two">16 of 16</span>. Dream fell from <span data-result="penguin-islands:dream-full">42 of 44</span> to <span data-result="penguin-islands:dream-two">39 of 44</span>. Its <span data-result="penguin-islands:dream-chinstraps">24 Chinstraps</span> accounted for the entire change. The model correctly identified <span data-result="penguin-islands:chinstraps-full">22</span> at 32 rounds and <span data-result="penguin-islands:chinstraps-two">19</span> at two. The result file preserves the full confusion matrix for every island, which lets a reader recover those denominators.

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
