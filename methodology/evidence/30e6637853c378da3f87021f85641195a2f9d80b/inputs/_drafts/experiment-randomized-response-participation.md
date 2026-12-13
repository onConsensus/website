---
title: "Can More Reports Fix a Private Count When Some Groups Answer Less?"
subtitle: "A registered randomized-response experiment holds the expected number of reports fixed and changes only who answers."
author: guillaume-lauzier
slug: experiment-randomized-response-participation
date: 2026-12-09 00:00:00 +0000
section: research
tags: [local-differential-privacy, randomized-response, experiments]
excerpt: "With the same expected number of reports, randomized response overstated the rate of a synthetic cohort by <span data-result='randomized-response-participation:excerpt-bias'>+7.04 percentage points</span> when the group with the higher true rate answered far more often than the other. More reports do not remove that bias."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared on 9 December 2026 with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

<!--
D9 draft for #133. The prose in this file was drafted by a Claude session on
9 December 2026 for the author to accept, rewrite or discard; it is not the
author's text. Every result number in the excerpt, the tables and the marked
spans is checked against
methodology/experiment-randomized-response-participation/result.json by
verify_article: edit the claims.json binding, never the number.
AWAITING THE OWNER'S REVIEW: the narrowest sentence and the separation of
estimator accuracy from privacy (D9 "done when").
TO RECORD (second editor): the fresh-seed replication, in the marked section.
Nothing in this draft is the result of that replication; it has not been run.
-->

A team that sizes a private telemetry cohort usually asks one question: how many reports does it need? The repository's sizing tool, `privacy.py`, answers it for a cohort in which every member reports. Its stated assumption is one report per member, and the methodology guide leaves selection and dropout to "separate analysis". This study is that analysis for one case. When one group answers more often than another, can the team still meet a two-point error target by collecting more reports, or must it first fix or model who answers?

The answer here is that more reports do not help. The bias that uneven participation adds is a floor. It stays the same however many reports arrive, and in eight of the ten uneven patterns tested it was larger than the two-point target on its own.

## The model

The cohort is synthetic and fixed. In the main stratum it has two groups of 2,048 members. In the first group 25% have the attribute being counted, in the second 6.25%, so the whole cohort's rate is 15.625%. A second large stratum has groups of 1,024 and 3,072 with the same two rates, for a cohort rate of 10.9375%. A small stratum of 64 members serves as an exact check.

Each member of a group answers with that group's probability, written in sixteenths. Every participation pattern in a stratum has the same expected number of reports: 2,048 in both large strata. Only who answers changes. Each answer is randomized: it reverses its bit with probability 1/4, as in the parent study. The operator corrects the share of yes reports in the usual way, (*y* − 1/4)/(1/2), and does not clip the result. A trial in which nobody answered has no estimate and is counted as censored.[^warner][^local]

The bias is the average estimate minus the whole cohort's true rate. With equal response rates it is zero: the respondents are then a random sample of the cohort. With unequal rates the respondents over-represent one group, and the corrected estimate is unbiased for the respondents' rate, not the cohort's. An analytic expectation, written in a separate file that shares no code with the simulator, gives that bias for every cell. The simulation checks it, and also measures what the expectation cannot: how often the 95% interval a practitioner would compute from the reports covers the cohort's rate.

The study was registered before any code existed, in a [protocol](https://github.com/onConsensus/website/blob/bbf1629dda0f99d9720488989edaeedd325bc278/methodology/experiment-randomized-response-participation/protocol/v1.json) that fixed the <span data-result="randomized-response-participation:cells">21 cells</span>, both hypotheses, ten controls and the trial count. Each cell ran <span data-result="randomized-response-participation:trials">32,768 simulated trials</span>, in 16 seeded blocks, and every cell of a stratum used the same random draws, so each comparison with the equal-rate cell is paired.

## Registered narrowest claim

AWAITING THE OWNER'S REVIEW. Protocol v1 fixed this sentence before the code was written. Its three values are bound to `result.json`. The registered "X points" is rendered as "X percentage points", and the second editor decides whether that wording stands.

In a synthetic cohort of 4,096 people in two equal groups with true rates of 25% and 6.25%, randomized response with flip probability 1/4 overstated the cohort rate by <span data-result="randomized-response-participation:bias-large-even-p14-02">+7.04 percentage points</span> when the first group answered 87.5% of the time and the second 12.5% (exact expectation <span data-result="randomized-response-participation:analytic-bias-large-even-p14-02">+7.03 percentage points</span>; 32,768 simulated trials). With the same expected <span data-result="randomized-response-participation:expected-reports">2,048 reports</span> and equal response rates the bias was <span data-result="randomized-response-participation:bias-large-even-uniform">0.00 percentage points</span>. The sentence makes no statement about real response behaviour or about privacy loss.

The "exact expectation" needs one qualification. In the large strata the analytic value is computed with the protocol's registered fallback, decimal arithmetic at 50 significant digits inside a window of 12 standard deviations, because exact fractions took more than three times the suite's time budget. It is a 50-digit decimal value, not a rational number, and its error is far below the two places shown. The equal-rate bias of 0.00 points has a standard error of <span data-result="randomized-response-participation:uniform-se">0.012 percentage points</span>.

## Primary result: the bias of uneven participation

The primary hypothesis, H1, compared each of the ten uneven patterns in the two large strata with its stratum's equal-rate cell, on the same draws. It predicted a difference of at least half a percentage point. Each interval below is a simultaneous 95% interval over all ten contrasts (Student's t on the 16 block means, Bonferroni-adjusted). H1 was supported in <span data-result="randomized-response-participation:h1-supported">10 of 10 contrasts</span>: every interval lies wholly outside ±0.5 points. <span data-result="randomized-response-participation:h1-precision-misses">Zero precision misses</span> were recorded: every half-width was below the registered 0.1 points.

| Groups | Response rates | Simulated bias (points) | Difference from equal rates (points) | H1 |
| --- | --- | ---: | ---: | --- |
| Equal groups | 14/16 and 2/16 | +7.04 | +7.01 to +7.08 | supported |
| Equal groups | 12/16 and 4/16 | +4.69 | +4.67 to +4.72 | supported |
| Equal groups | 10/16 and 6/16 | +2.34 | +2.33 to +2.36 | supported |
| Equal groups | 6/16 and 10/16 | −2.35 | −2.36 to −2.32 | supported |
| Equal groups | 4/16 and 12/16 | −4.69 | −4.72 to −4.64 | supported |
| Equal groups | 2/16 and 14/16 | −7.03 | −7.07 to −6.98 | supported |
| Unequal groups | 14/16 and 6/16 | +3.52 | +3.50 to +3.56 | supported |
| Unequal groups | 11/16 and 7/16 | +1.76 | +1.74 to +1.79 | supported |
| Unequal groups | 5/16 and 9/16 | −1.77 | −1.77 to −1.75 | supported |
| Unequal groups | 2/16 and 10/16 | −3.52 | −3.53 to −3.50 | supported |
{: data-result-table="randomized-response-participation:contrasts"}

The response rates are those of group 1, the group with the 25% rate, and group 2. The result was expected. The analytic value predicted support in all ten contrasts before the run, so the simulation confirms a derivable result. Its value is the check that the simulator, the analytic expectation and the interval agree, not a surprise in the direction or size of the bias.

## Coverage and the sizing question

The secondary hypothesis, H2, asked whether the practitioner's 95% interval, computed from the reports alone, still covers the cohort's rate. It predicted coverage below 90% in each uneven cell. H2 and every other secondary outcome below are **unadjusted** for multiplicity. H2 was supported in <span data-result="randomized-response-participation:h2-supported">10 of 10 uneven cells</span>. In the two cells closest to the threshold, coverage was 86.1% and 87.5%. The planning review had predicted about 88% for both from a normal approximation, so H2 there was not foregone.

| Groups | Response rates | Analytic bias, the floor (points) | Interval coverage (H2) | Two-point RMSE target |
| --- | --- | ---: | ---: | --- |
| Equal groups | 14/16 and 2/16 | +7.03 | 6.6%, supported | unreachable |
| Equal groups | 12/16 and 4/16 | +4.69 | 38.9%, supported | unreachable |
| Equal groups | 10/16 and 6/16 | +2.34 | 81.7%, supported | unreachable |
| Equal groups | 6/16 and 10/16 | −2.34 | 79.7%, supported | unreachable |
| Equal groups | 4/16 and 12/16 | −4.69 | 36.4%, supported | unreachable |
| Equal groups | 2/16 and 14/16 | −7.03 | 6.0%, supported | unreachable |
| Unequal groups | 14/16 and 6/16 | +3.52 | 61.0%, supported | unreachable |
| Unequal groups | 11/16 and 7/16 | +1.76 | 87.5%, supported | more reports than the cohort has |
| Unequal groups | 5/16 and 9/16 | −1.76 | 86.1%, supported | more reports than the cohort has |
| Unequal groups | 2/16 and 10/16 | −3.52 | 57.9%, supported | unreachable |
{: data-result-table="randomized-response-participation:sizing"}

The last column answers the protocol's decision question with the sizing tool `participation.py`, which adds `privacy.py`'s variance convention to the analytic bias. A root mean squared error (RMSE) can never fall below the size of the bias, so wherever the bias exceeds two points the target is unreachable at any number of reports. That holds in eight of the ten patterns. In the remaining two, the tool puts the expected responses needed at 8,251 and 8,258. The cohort has 4,096 members, so it cannot supply them; a larger cohort with the same composition and response rates could. Either way, counting reports is not enough: the team has to change who answers or model participation in the estimate.

## Estimator accuracy is not privacy

Every report in every cell has the same local privacy loss, ln 3, because every answer flips with the same probability. Uneven participation changes none of that, and this study makes no statement about privacy loss. What it changes is the estimator's accuracy against the cohort.

The two RMSEs the study measures separate the causes. In the most uneven pattern, the RMSE against the whole cohort's rate was <span data-result="randomized-response-participation:rmse-cohort-e14">7.30 percentage points</span>. Against the respondents' own true rate it was <span data-result="randomized-response-participation:rmse-respondents-e14">1.90 percentage points</span>, close to the equal-rate cell's <span data-result="randomized-response-participation:rmse-cohort-uniform">1.99 percentage points</span> against the cohort. The randomization behaves as designed for the people who answered. The excess over the equal-rate cell, the bias, comes from who answered; the randomization at the flip probability studied, 1/4, adds about the same error as with equal rates. The study tested no other flip probability.

## Controls

The protocol's ten controls test the run's validity, not the hypotheses, and a red control would invalidate it. The runner checked <span data-result="randomized-response-participation:controls">all ten controls</span> and the run passed. They include:

- complete participation, where every member answers, against the parent study's closed form for the error;
- the equal-rate and aligned cells in the large strata, which must show a bias within five standard errors of zero (in an aligned cell both groups have the cohort's rate, so uneven participation cannot bias it);
- every cell's simulated bias within five standard errors of its analytic value;
- in the small stratum, an analytic bias of exactly zero in rationals for the equal-rate and aligned cells.

The small stratum is a consistency check, and its simulated values are not claims. With eight expected reports, a single estimate there has a standard deviation near 34 points, and its equal-rate cell had <span data-result="randomized-response-participation:small-censored">six trials</span> in which nobody answered.

## What the run does not establish

- **The seed family was known to the implementer.** The seeds derive from the commit that registered the protocol, `bbf1629`. That commit did not exist while the protocol was written, but it did while the simulator was written. The registered run was the first under those seeds; later suite and replay runs only regenerated the same bytes. The outcome was derivable in advance, but the protocol still calls for a replication under seeds nobody knew while writing the code: see the next section.
- **The analytic value in the large strata is a decimal, not a fraction.** As described above, it uses the registered fallback.
- **One deviation from the protocol is recorded.** The control `equal_expected_count` leaves out the three complete-participation cells. The protocol both lists those cells and states that every cell of a stratum has the same expected number of reports, which a cell where everyone answers cannot satisfy. The check covers the uniform, uneven and aligned cells. The deviation is described in the study's README and goes into the edition record, where the owner's approval is owed.
- **The model is narrow.** Two groups, one flip probability, participation fixed in sixteenths and independent across members. Nothing here describes real response behaviour, more groups, other flip probabilities or adaptive collection.

## Fresh-seed replication (to be recorded)

TO RECORD BY THE SECOND EDITOR. This section is a slot, not a result. The protocol's stopping rule calls for one rerun of the registered analysis under a seed family that did not exist while the code was written: the implementation's merge commit. It has not been run. If any verdict differs from the registered run, the edition reports both and the narrowest sentence takes the weaker one.

- **Command:** the one below, run once, in the Codespace or the cold replay.
- **Seed commit:** `e4119ba3d95931c8b264712b9863aef78df0b15a`, the merge commit of the implementation.
- **Output SHA-256:** to be recorded.
- **Verdicts:** to be recorded here, H1 for each of the ten contrasts, H2 for each of the ten cells and every control, next to the registered table above. The control `seed_commit_constant` is marked not applicable for a replication, not as passed.

```sh
python3 methodology/experiment-randomized-response-participation/experiment.py \
  --seed-commit e4119ba3d95931c8b264712b9863aef78df0b15a --output <path>
```

## Reproduce

```sh
python3 scripts/run_experiments.py --study experiment-randomized-response-participation
python3 scripts/experiment-tools/participation.py --flip 0.25 --groups 2048:0.25,2048:0.0625 --response 0.875,0.125 --target-rmse-pp 2
```

The first command regenerates the registered result and checks it byte for byte. The second prints the analytic bias, the floor and the reports a two-point target needs for the narrowest sentence's pattern.

[Study code](https://github.com/onConsensus/website/tree/e4119ba3d95931c8b264712b9863aef78df0b15a/methodology/experiment-randomized-response-participation) · [Registered protocol](https://github.com/onConsensus/website/blob/bbf1629dda0f99d9720488989edaeedd325bc278/methodology/experiment-randomized-response-participation/protocol/v1.json) · [Sizing tool](https://github.com/onConsensus/website/blob/e4119ba3d95931c8b264712b9863aef78df0b15a/scripts/experiment-tools/participation.py) · [Parent study](https://github.com/onConsensus/website/tree/e4119ba3d95931c8b264712b9863aef78df0b15a/methodology/experiment-randomized-response)

[^warner]: Stanley L. Warner, [*Randomized Response: A Survey Technique for Eliminating Evasive Answer Bias*](https://doi.org/10.1080/01621459.1965.10480775), *Journal of the American Statistical Association* 60(309), 63–69, March 1965.
[^local]: Peter Kairouz, Keith Bonawitz and Daniel Ramage, [*Discrete Distribution Estimation under Local Privacy*](https://proceedings.mlr.press/v48/kairouz16.html), ICML 2016, particularly §§3–4.1 on the local setting and categorical randomized response.
