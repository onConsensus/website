---
title: "How Often Does a Private Count Miss by Two Percentage Points?"
subtitle: "A randomized-response experiment measures what happens to a rare binary signal when the cohort grows from 256 records to 4,096."
author: guillaume-lauzier
slug: experiment-randomized-response
date: 2026-12-06 00:00:00 +0000
section: research
tags: [local-differential-privacy, randomized-response, experiments]
excerpt: "At a one-in-four chance of flipping each report, an estimate missed its target by more than two percentage points in <span data-result='randomized-response:small-misses'>7,135 of 10,000 small-cohort trials</span>. A larger cohort changed the odds."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared on 6 December 2026 with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

<span data-result="randomized-response:positives">Eight</span> of <span data-result="randomized-response:small-devices">256 synthetic devices</span> recorded a particular event. A direct count gives the operator <span data-result="randomized-response:true-fraction">3.125%</span>. Suppose each device privately flips its answer one time in four before sending it. An operator who knows the rule can correct the average. How often will the corrected result land within two percentage points of the original count? In this experiment the answer was 2,865 times in 10,000 trials. When <span data-result="randomized-response:large-positives">128 of 4,096 devices</span> had the event, exactly the same underlying fraction, it was 8,558 times.

Stanley Warner proposed randomized response in 1965 to study sensitive questions under conditions where people might withhold an answer. His survey design let the respondent use a random choice unseen by the interviewer. Modern local differential privacy gives the binary version a precise interpretation. If a device flips with probability one quarter, a given output is at most <span data-result="randomized-response:likelihood">three times as likely</span> under one possible input as under the other. The natural logarithm of three is the per-report privacy parameter, commonly written epsilon. A prior belief about the respondent still matters when interpreting the answer.[^warner][^local]

## A count with a known answer

We fixed the input records throughout the experiment. Each device contributed one independently randomized bit per trial. We varied the number of devices and the probability of flipping. We then compared each estimate with the known fraction in that same cohort. The direct count had zero error in every case. A survey meant to estimate a wider population would also have sampling error, coverage questions and decisions about whose answers were missing.

The calculation gives the experiment a prediction. Write *q* for the flip probability, *t* for the true fraction, and *y* for the reported fraction of yes answers. The expected reported fraction is *q* + (1 − 2*q*)*t*. At *q* = ¼, even a cohort with zero true cases would report yes a quarter of the time on average. Subtracting that background and dividing by the remaining slope gives the estimate (*y* − *q*)/(1 − 2*q*). We retain its full value, including negative estimates.

Each randomized bit has variance *q*(1 − *q*), whichever value it started with. Independence divides the variance of the average by the cohort size *n*. Dividing by the slope to correct the average also scales its error. The resulting root mean squared error (RMSE) is √[*q*(1 − *q*)/*n*]/(1 − 2*q*), expressed as a fraction. Multiplying by 100 gives percentage points. Increasing the cohort sixteenfold should therefore divide RMSE by four at each privacy setting.

## <span data-result="randomized-response:conditions">Six conditions</span> and 60,000 trials

Each row uses <span data-result="randomized-response:trials">10,000 trials</span> and its own recorded simulation seed. The result file gives the frequency of every observed yes count, so readers can recompute the metrics or choose a different error threshold. The last column counts trials with absolute error strictly larger than two percentage points.

| Devices | Flip probability | Exact RMSE (points) | Simulated RMSE (points) | Misses in 10,000 |
| ---: | ---: | ---: | ---: | ---: |
| 256 | 1/4 | 5.41 | 5.35 | 7,135 |
| 256 | 1/8 | 2.76 | 2.77 | 5,122 |
| 256 | 1/16 | 1.73 | 1.78 | 2,586 |
| 4,096 | 1/4 | 1.35 | 1.35 | 1,442 |
| 4,096 | 1/8 | 0.69 | 0.68 | 39 |
| 4,096 | 1/16 | 0.43 | 0.44 | 0 |
{: data-result-table="randomized-response:conditions"}

In the smallest cohort at the strongest privacy setting tested, <span data-result="randomized-response:negatives">2,584 estimates</span> fell below zero. At that setting, any reported yes count below 64 yields a negative corrected estimate. A dashboard could display zero in those cases, but doing so would change its average and its measured error. The table describes the original estimator. At the other extreme, <span data-result="randomized-response:zero-misses">zero misses</span> in the last row records the outcome of a finite run. The mechanism still permits report combinations far outside the target band.

For the same small fleet, reducing the flip probability from one quarter to one sixteenth lowered observed misses from <span data-result="randomized-response:misses-before">7,135</span> to <span data-result="randomized-response:misses-after">2,586</span>. It also changed the maximum single-report likelihood ratio from <span data-result="randomized-response:ratio-before">three</span> to <span data-result="randomized-response:ratio-after">fifteen</span>. Enlarging the fleet gives the operator another option. It can reduce aggregate error while keeping the randomization rule for each participant.

The simulation uses seeded pseudorandom bits so another reader can reproduce every table entry. A separate check enumerates all sixteen possible reports for a four-device cohort and verifies total probability, mean and mean squared error with exact fractions. These checks address the arithmetic. A real service would also need private randomness at each device, an account of repeated reports from the same person and evidence that participants represent the population named on the dashboard.[^local]

## Reproduce the result

[GitHub Actions run 47640405048](https://github.com/onConsensus/website/actions/runs/47640405048/job/146053246375) ran the study with Python 3.12.12 on Ubuntu 24.04. <span data-result="randomized-response:checks">All 4 checks</span> passed. The output matched the committed result byte for byte. To repeat it from revision `307b147bc20e`, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-randomized-response
```

[Study code](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-randomized-response/experiment.py) · [Result data](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/experiment-randomized-response/result.json) · [Full experiment guide](https://github.com/onConsensus/website/blob/307b147bc20e63cdf161e7f90acd69ac7a653e41/methodology/README.md)

[^warner]: Stanley L. Warner, [*Randomized Response: A Survey Technique for Eliminating Evasive Answer Bias*](https://doi.org/10.1080/01621459.1965.10480775), *Journal of the American Statistical Association* 60(309), 63–69, March 1965.
[^local]: Peter Kairouz, Keith Bonawitz and Daniel Ramage, [*Discrete Distribution Estimation under Local Privacy*](https://proceedings.mlr.press/v48/kairouz16.html), ICML 2016, particularly §§3–4.1 on the local setting and categorical randomized response.
