---
title: "Who Spends the Privacy Budget When a Dashboard Refreshes?"
subtitle: "An eight-week repair dashboard shows how contribution limits, fresh releases and accounting choices determine what differential privacy protects."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["differential-privacy", "privacy-accounting", "case-study"]
excerpt: "An eight-week repair dashboard shows how contribution limits, fresh releases and accounting choices determine what differential privacy protects."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A repair cooperative wants to publish eight weekly counts of completed work orders. Its dashboard automatically refreshes whenever someone opens it. The team proposes adding noise to each count and describing the result as private. That design leaves its most consequential question unanswered: how many independently informative answers can an observer collect?

This illustrative case follows one person's contributions through the entire eight-week publication. All counts and parameters below are synthetic. They establish an auditable calculation, not a recommended privacy budget or evidence from a deployed service.

## Decide whose absence the guarantee covers

The cooperative chooses **person-level, add-or-remove adjacency**: two neighboring datasets differ by all the records of one person during the eight weeks. A guarantee about one work-order row would protect a different unit. A frequent customer might contribute many rows.

Before counting, the cooperative limits each person to three completed orders per week, using a documented rule applied separately to that person's records. The weekly statistic therefore changes by at most three when one person disappears. Calendar files are disjoint, but people can appear in every file; this is not a basis for treating the weeks as disjoint populations.

Under pure differential privacy, neighboring datasets produce output-event probabilities whose ratio is bounded by the exponential of epsilon. The Laplace mechanism adds noise calibrated to the statistic's sensitivity. Basic sequential composition adds the epsilons of releases concerning the same protected unit.[^foundations] These statements concern distributions over possible releases, not a promise that any particular displayed value is close to the truth.

Identity resolution matters before that calculation starts. If the cooperative mistakes one person's three accounts for three unrelated people, the assumed contribution bound no longer describes that person. The system should document which identifier defines the protected unit and what assurance connects it to an individual. Its written guarantee must match that assurance.

## Calculate one release and the complete schedule

Allocate epsilon 0.5 to each weekly count. With sensitivity three, the ideal continuous Laplace mechanism has scale six:

$$
b=\frac{\Delta}{\varepsilon}=\frac{3}{0.5}=6.
$$

Eight fresh releases have a basic composed guarantee of epsilon four, with delta zero. The noise has standard deviation about 8.49 orders. Its two-sided tail probability is exponential, giving a 95% absolute noise bound of about 17.97 orders:

$$
\Pr[|Z|>t]=e^{-t/6},\qquad t_{0.95}=6\ln(20).
$$

This is a noise bound around the **bounded count**. It excludes errors in collection, identity resolution and contribution clipping. It is also pointwise: with independent weekly noises, the probability that all eight errors fall within their individual 95% bounds is only approximately 66.3%. A union-bound calculation gives about 30.45 orders per week for at least 95% simultaneous coverage across eight releases. The dashboard should say which interpretation its uncertainty display uses.

| Publication choice | Noise scale per released count | Basic budget for the protected person | Consequence |
| --- | --- | --- | --- |
| One release each week for eight weeks | 6 | Epsilon 4 | The planned publication |
| Four fresh releases of one fixed week's count | 6 each | Epsilon 2 for that week | Averaging reduces noise standard deviation to about 4.24 |
| Repeatedly serve an already released value | No additional draw | No additional expenditure | Every viewer receives the same public result |
| One eight-coordinate release, cap three per person per week | 6 | Epsilon 4 | A person can affect the vector by up to 24 in total absolute change |

The vector calculation supplies a useful cross-check. Combining the eight counts into one API response does not make sensitivity three. The person's bounded contribution can affect every coordinate. At total epsilon four, sensitivity 24 again gives scale six.

If the cooperative instead allowed only three contributions **across the entire period**, sensitivity of the vector would be three and scale would be 0.75 at epsilon four. That apparent utility improvement changes the statistic: many more legitimate orders may be excluded. A better noise number alone does not establish a better dashboard.

## Refreshing is a release decision

For four independent draws of the same weekly count, the variance of their average is 72 divided by four, or 18. Its standard deviation falls from about 8.49 to 4.24. A reader has learned more precisely what the bounded count was; the service has also spent four times that week's original budget.

Reusing the exact released answer, by contrast, is post-processing and adds no privacy expenditure.[^foundations] The cache key must identify the approved dataset snapshot and statistic. A failed request retried after publication should retrieve that released result rather than draw new noise without recording the extra release.

Reusing a random offset while changing the underlying data is a different operation. If two counts are 100 and 101 and both receive the same offset, their released difference is exactly one. This original counterexample explains why “keep the seed fixed” is not a substitute for a release policy. Methods that deliberately correlate noise need a proof for their complete output sequence.

The accounting boundary should cover the cooperative's entire publication service. Creating another browser session, API key or server replica cannot create another independent entitlement to publish about the same people. For this design, a shared ledger should authorize and record a release atomically, with recoverable state after crashes.

## Measure clipping error separately

Consider twelve synthetic weekly contributions:

`1, 2, 3, 4, 5, 0, 1, 2, 7, 0, 3, 6`.

They total 34 orders. Capping each contribution at three produces 24. The ten-order reduction exists before noise is added; increasing epsilon cannot recover those excluded orders. A release accidentally near 34 would not validate the bounded estimator.

At bounded count 24, a noise allowance of approximately 18 is large relative to the signal. At a hypothetical bounded count of 2,400, the same absolute allowance is approximately 0.75%. These comparisons do not establish which population should be published. They show why evaluating utility on realistic, authorized test data must include small cells, unequal participation and the downstream decision.

The cooperative can predefine broader public categories or publish less frequently. If it discovers categories or chooses clipping thresholds from confidential data, those decisions also need privacy analysis. Suppressing a category only because its exact private count is small can itself disclose information. This example avoids that additional problem by fixing the weekly schedule and category in advance.

## Locate the trust boundary

This design uses the **central model**: a curator sees the records and releases private statistics. Differential privacy of those statistics does not protect the curator's raw database from compromise. Under the **local model**, each participant randomizes data before submission, reducing trust in the collector but usually imposing a substantial accuracy cost for comparable statistical tasks. NIST's evaluation guidance treats the trust model as part of the guarantee.[^nist]

The cooperative therefore needs to decide whether its concern is inference by dashboard readers, access by the collector, or both. These are different boundaries. Encryption, access controls and retention limits can protect collection and storage, while differential privacy addresses what authorized statistical releases reveal. The numerical central-model calculation above cannot simply be relabeled local privacy.

## Check what a library actually enforces

OpenDP's documented workflow starts with a privacy unit and loss parameters, then mediates queries through a composition context. Its `Context.compositor` can allocate a shared budget among queries. The caller must configure that unit consistently with the data pipeline; a one-row example is not automatically person-level protection.[^opendp]

Google's low-level differential-privacy libraries explicitly leave contribution enforcement to callers. Their current README flags specific floating-point sensitivity vulnerabilities and says its integer implementations are unaffected by those attacks; Java lacks an integer implementation. A count pipeline should review the selected numeric path and documented attack model.[^google] Privacy on Beam supplies a higher-level Go pipeline that incorporates contribution bounding, partition selection and noise addition.[^beam] Neither choice removes the need to coordinate separate jobs and publications.

The scale-six calculation uses ideal continuous Laplace noise for transparent arithmetic. A production integer mechanism may have discrete accuracy formulas; its actual implementation and accounting must be checked together. This article does not benchmark either library or certify a deployment.

For this dashboard, the reviewable deliverable is a release specification: the protected person and period, identifier assumptions, contribution rule, statistic, public categories, total budget, mechanism and recovery behavior. Epsilon four here is an illustrative allocation, not a universal safe value. Approving that specification gives every refresh a clear meaning: a view of an existing public result, or a newly authorized expenditure with a recorded cost.

[^foundations]: Cynthia Dwork and Aaron Roth, *The Algorithmic Foundations of Differential Privacy*, Foundations and Trends in Theoretical Computer Science 9(3–4), 2014, §2.3 (definition and post-processing), §3.3 (Laplace mechanism, Theorem 3.6), and §3.5 (Corollary 3.15 and Theorem 3.16): <https://www.cis.upenn.edu/~aaroth/Papers/privacybook.pdf>. The dashboard data, budget allocation, variance calculations and coverage comparison are original worked examples.

[^nist]: Joseph P. Near, David Darais, Naomi Lefkovitz and Gary S. Howarth, *Guidelines for Evaluating Differential Privacy Guarantees*, NIST SP 800-226, March 2025, §§4.2.1–4.2.2, printed pp. 55–57, on central and local trust models: <https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-226.pdf>.

[^opendp]: OpenDP, “Typical Workflow,” stable documentation inspected December 6, 2026, §§1–4, especially “Identify the Unit of Privacy” and “Mediate Access to Data”: <https://docs.opendp.org/en/stable/getting-started/typical-workflow.html>. This citation identifies the inspected documentation rather than claiming a particular installed runtime version.

[^google]: Google, *Differential Privacy*, README at commit `41a40b396b9f7630ed8a053e15e622927dd89f0d` (December 4, 2026), “Caveats of the DP building block libraries” and “Known issues”: <https://github.com/google/differential-privacy/blob/41a40b396b9f7630ed8a053e15e622927dd89f0d/README.md>. Inspected December 6, 2026.

[^beam]: Google, *Privacy on Beam*, README at the same December 4, 2026 commit, introductory description and “How to Use”: <https://github.com/google/differential-privacy/blob/41a40b396b9f7630ed8a053e15e622927dd89f0d/privacy-on-beam/README.md>. Inspected December 6, 2026.
