---
title: "How Four Positive Updates Became a Negative Sum"
subtitle: "A federated analytics experiment measures what clipping, rounding and a narrow accumulator each do to the number a coordinator receives."
author: guillaume-lauzier
slug: experiment-federated-sum-encoding
date: 2026-12-06 00:00:00 +0000
section: research
tags: [federated-learning, privacy, experiments]
excerpt: "<span data-result='encoding:excerpt-bits'>A four-bit accumulator</span> turned a total of <span data-result='encoding:excerpt-total'>+2.5</span> into <span data-result='encoding:excerpt-decoded'>−1.5</span>. At <span data-result='encoding:excerpt-scale'>four ticks per unit</span>, modular wraparound affected <span data-result='encoding:four'>352 of 2401 cohorts</span> in an exhaustive <span data-result='encoding:excerpt-clients'>four-client experiment</span>."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Four depots report how much bus arrivals have moved relative to the timetable. Each submits one correction in minutes, positive for late arrivals and negative for early ones. Three report +0.75 and one reports +0.25. Every correction points toward a delay. Their total is +2.5 minutes, giving a mean delay of 0.625 minutes. One plausible implementation returned a total of −1.5 minutes. Dividing that answer by four would tell the scheduler to expect an early arrival.

The figures come from a synthetic experiment with public inputs. It isolates an engineering decision that a federated team can test before deploying private computation. The protocol studied by Bonawitz and colleagues lets a coordinator recover a sum while protecting participants’ individual inputs under its stated assumptions. Its inputs are vectors of integers modulo a chosen number. A team reporting minutes, temperatures or model updates has to decide which integers represent its measurements and how to interpret the sum.[^bonawitz]

## Follow the four readings

Our clients first clip each contribution to the interval from −1 to +1 minute. They multiply by a shared scale and round to the nearest integer, choosing the even integer at an exact tie. The resulting integers are ticks. With four ticks per minute the depots send the residues for 3, 3, 3 and 1. All four readings survive clipping and rounding exactly.

The sum is ten ticks. A four-bit field offers sixteen residues, from 0 through 15. Our decoder reserves residues 0 through 7 for nonnegative ticks and reads residues 8 through 15 as −8 through −1. It therefore reads residue 10 as −6 ticks, or −1.5 minutes. Six bits leave room for +10 ticks and recover +2.5 minutes from the same contributions. Modular addition returned the prescribed residue in both runs. The reported sign depends on the range that the decoder can represent.

Three choices affect the reading at different points. Four reports of +1.5 minutes have a raw total of +6 minutes. Clipping reduces it to +4 minutes. Even a sufficiently wide field recovers only that clipped total. At four ticks per minute, a four-bit field takes the sixteen ticks for +4 minutes back to residue zero. Two reports of +1.5 and two of −1.5 also give residue zero, this time through genuine cancellation. A coordinator seeing the residue alone cannot distinguish those two cohorts.

## How often did the field run out of room?

We gave each of four named depots seven possible readings, namely −1.5, −0.75, −0.25, 0, +0.25, +0.75 and +1.5 minutes. We tried every ordered combination, including each possible placement of an outlier. For each scale and field width we counted the cases where the decoded tick sum differed from the ordinary integer sum of the encoded client contributions. Estimating the incidence of wraparound on a bus network would also require observations of how often the depots report each combination.

| Ticks per minute | Four-bit wraps | Five-bit wraps | Six-bit wraps | Seven-bit wraps | Cohorts whose clipped total changed during rounding |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 16 | 0 | 0 | 0 | 1,792 |
| 4 | 352 | 1 | 0 | 0 | 0 |
| 8 | 1,147 | 352 | 1 | 0 | 0 |
{: data-result-table="encoding:wraps"}

At four ticks per minute, the four-bit field wrapped in <span data-result="encoding:four">352 of 2401 cohorts</span>. With five bits the count fell to <span data-result="encoding:five">1 of 2401 cohorts</span>. The remaining case was four reports of +1.5, each clipped to +1. The encoded total of +16 ticks exceeds the five-bit maximum of +15 by one. Four reports at the opposite extreme decoded correctly because −16 is representable. Six bits produced wraparound in <span data-result="encoding:six">0 of 2401 cohorts</span>.

Reducing precision can hide that boundary while introducing a different error. At two ticks per minute, +0.75 rounds to +1 minute and +0.25 rounds to zero under the specified tie rule. Our opening cohort then produces +3 minutes. Across the grid, rounding changed <span data-result="encoding:rounded">1,792 clipped totals</span> at this scale, with a maximum absolute change of one minute. Increasing the scale to eight bought no extra precision for quarter-minute inputs and doubled the largest possible tick sum.

## Size the sum for the busiest round

For at most *n* clients with encoded magnitudes bounded by *K* ticks each, the ordinary total can reach +*nK*. A signed field of *b* bits has a maximum of 2<sup>b−1</sup> − 1. Choose a width for which that maximum covers *nK*. In this example, four clients and four ticks per minute give a bound of sixteen ticks. <span data-result="encoding:width">6 bits</span> is the smallest width covering both extremes. A real deployment needs to account for weights, added noise and the maximum number of accepted reports if its aggregation contract includes them.[^kairouz]

A useful integration test starts with the arithmetic the service promises. Feed it the aligned positive extreme, the aligned negative extreme, the cancelling outliers and the four positive readings above. Record the cohort bound, clipping limit, scale, rounding rule and decoding convention with the test. TensorFlow Federated’s modular aggregator, for example, documents a symmetric-range option whose modulus convention differs from the power-of-two field used here. Its API choice belongs in that record as well.[^tff]

The [Python method](../methodology/experiment-federated-sum-encoding/experiment.py) uses public integers throughout. It exercises the numerical layer of one unweighted coordinate. Masking, key exchange, privacy noise and dropouts would require separate experiments. The [result file](../methodology/experiment-federated-sum-encoding/result.json) contains <span data-result="encoding:profiles">all twelve profiles</span>, <span data-result="encoding:traces">eight worked traces</span> and independent controls that recover the wrap counts from a histogram of possible integer totals. Run the study from the repository root with the following command.

```sh
python3 scripts/run_experiments.py --study experiment-federated-sum-encoding
```

[^bonawitz]: Keith Bonawitz and colleagues, [Practical Secure Aggregation for Privacy-Preserving Machine Learning](https://research.google/pubs/practical-secure-aggregation-for-privacy-preserving-machine-learning/), CCS 2017, especially §5.
[^kairouz]: Peter Kairouz, Ziyu Liu and Thomas Steinke, [The Distributed Discrete Gaussian Mechanism for Federated Learning with Secure Aggregation](https://proceedings.mlr.press/v139/kairouz21a.html), ICML 2021. Their system jointly studies discretization, noise and modular arithmetic.
[^tff]: TensorFlow Federated, [SecureModularSumFactory](https://www.tensorflow.org/federated/api_docs/python/tff/aggregators/SecureModularSumFactory), including its description of the symmetric output range and the underlying modulus.
