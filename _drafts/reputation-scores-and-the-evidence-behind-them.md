---
title: "What Does a Ninety Percent Reputation Score Actually Mean?"
subtitle: "Two archive mirrors receive the same score. A Bayesian calculation, missing observations and shared failure domains show what an allocation committee still needs to know."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: governance
tags: ["reputation", "trust-architecture", "case-study"]
excerpt: "Two archive mirrors receive the same reputation score. Their evidence, uncertainty and incentives lead to different decisions about the work they can receive."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

An archive cooperative distributes retrieval jobs among independently operated mirrors. Its dashboard gives Alder and Birch the same reputation score: 90%. An allocation committee wants to send valuable work to the most reliable service while leaving room for new operators to demonstrate competence.

The number is insufficient to decide. Alder has completed eight monitored jobs without failure. Birch has completed ninety-eight, with eighty-nine successes and nine failures. The dashboard uses a statistical estimate that gives both records the same mean, but their uncertainty differs considerably.

This is an original illustrative case. The operators, observations, thresholds and allocation policy are invented. The calculations describe a conditional model; they are not measurements of an archive or probabilities that particular people are honest.

## Define the event before calculating the score

The cooperative defines a successful monitored retrieval as returning the specified object, matching its independently registered digest, within ten seconds. The clock starts at the monitor's dispatch, and the eligible object sizes, probe locations and maintenance exclusions are fixed in advance. An unavailable service produces a failure, rather than disappearing from the denominator.

Even this definition makes choices. A network failure between monitor and mirror can count against the service without establishing operator negligence. A valid digest establishes which bytes arrived, while the deadline measures performance from a particular location. Neither establishes how the operator handles a confidential request or resolves a complaint.

The cooperative therefore calls the quantity **retrieval reliability for this probe class**. It retains separate evidence for incident handling, access control and ownership. Combining those properties into one unexplained score would make an appealing dashboard harder to interpret.

## Use a model whose assumptions can be inspected

Beta distributions provide a simple way to represent uncertainty about the probability of a binary outcome. Jøsang and Ismail develop a reputation framework using that family, including feedback combination and forgetting.[^beta] Here the cooperative uses only a basic conjugate update, rather than claiming to implement their complete system.

Let the unknown success probability be theta. Assume the monitored outcomes are conditionally independent given theta, that theta stays constant over the observation window, and that future jobs come from the same probe distribution. With a uniform Beta(1,1) prior, observing s successes and f failures gives:

$$
\begin{gathered}
\theta\mid s,f \sim \mathrm{Beta}(s+1,f+1),\\
\mathbb{E}[\theta\mid s,f] = \frac{s+1}{s+f+2}.
\end{gathered}
$$

The prior is an explicit modeling choice. It prevents a short perfect record from producing an estimated success probability of one; it does not prove that the prior fits these services.

| Quantity | Alder | Birch |
| --- | ---: | ---: |
| Observed successes | 8 | 89 |
| Observed failures | 0 | 9 |
| Posterior distribution | Beta(9,1) | Beta(90,10) |
| Posterior mean | 0.900 | 0.900 |
| Equal-tailed 95% credible interval | 0.664–0.997 | 0.834–0.950 |
| Posterior probability theta exceeds 0.8 | 86.6% | 99.7% |

The intervals come from the 2.5th and 97.5th percentiles of each stated beta distribution. For Alder, the cumulative distribution at x is x to the ninth power, so the probability above 0.8 is one minus 0.8 to the ninth power, approximately 0.865782. Birch's corresponding beta-tail calculation gives approximately 0.997330. These arithmetic checks do not test the assumptions against real traffic.

Under this model, the posterior predictive probability of the next comparable retrieval succeeding is 0.9 for either service. The interval instead describes uncertainty about the underlying theta. It is neither an interval around a particular future binary outcome nor a guarantee that every later batch will achieve that success fraction.

Suppose the committee requires at least 95% posterior probability that theta exceeds 0.8 before assigning a certain class of jobs. Birch qualifies and Alder does not. That threshold is the committee's chosen decision rule. A different cost of failure or a different prior could produce another decision. Printing a mean without the rule would conceal who made that choice.

## Preserve the missing observations

Consider a separate failure in the evidence pipeline. A monitor dispatches one hundred requests but uploads only completed records. If sixty succeed, ten fail and thirty disappear before upload, counting the missing records as successes gives ninety successes. Dropping them gives a reported sixty out of seventy. Neither treatment is supported merely by their absence.

If the thirty outcomes are genuinely unknown, the complete sample's observed success fraction could be anywhere from 60% to 90%. Those are arithmetic bounds on this sample, not a confidence interval for future service. The ingestion system should retain dispatch identifiers and reconcile every dispatch with an outcome before computing the agreed metric. If the contract defines a missed deadline as failure, the monitor needs enough evidence to apply that definition.

Public feedback has related selection problems. Nosko and Tadelis's eBay research compares conventional positive-feedback percentages with a measure whose denominator includes transactions receiving no feedback. Their published study also evaluates a randomized search-ranking intervention that incorporated this additional signal and increased subsequent purchasing.[^market] This demonstrates the value of examining how evidence enters a metric in that marketplace. It does not establish that every missing archive observation is a failure, or that the marketplace's ranking rule transfers to infrastructure.

## Count independent evidence, not repeated copies

If Alder's eight records instead came from eight monitors reading the same successful response from a shared cache, they would not be eight independent retrievals. Likewise, a common upstream outage can affect many mirrors at once. The beta calculation would still return a neat answer if fed these records, but its assumed likelihood would describe the wrong process.

The case's proposed remedy is to retain probe origin, object, time, cache policy and infrastructure dependencies. Analysts can then investigate clusters and choose a model or evaluation design appropriate to them. Arbitrarily dividing the sample count by a convenient factor would hide another assumption.

Human ratings can also respond to earlier ratings. Muchnik, Aral and Taylor randomly altered initial votes on comments in a social news site and observed asymmetric effects on subsequent voting, including positive herding.[^influence] That finding concerns a particular social setting, not automated retrieval probes. It matters if this cooperative later adds subjective reviews: publishing the current score before reviewers record their own observations can change the evidence being collected.

## Bind a history to the entity that earned it

A signed monitoring record helps identify its issuer and detect changes. The cooperative must still establish that the recorded request occurred, the monitor applied the right procedure and the history belongs to the operator now requesting work.

Douceur's Sybil analysis addresses the danger of one entity presenting multiple identities and defeating assumptions of independent participation.[^sybil] Here, ten registered mirror keys might share one administrator and one network. A rule capping work per key would then provide much less concentration control than the committee intended.

Replacement identities introduce another issue. Friedman and Resnick analyze cooperation when participants can abandon reputations through cheap pseudonyms, including the costs imposed on newcomers by rules intended to deter that behavior.[^pseudonyms] Their equilibrium result rests on a specified repeated-interaction model. It does not justify treating every new archive operator as dishonest.

For this case, the cooperative proposes continuity records for ownership changes and key rotations, a limited probation allocation, and an appeal when unrelated operators are incorrectly grouped. It can investigate common control without publishing every operator's private contact details. The evidence requirements and correction process need named owners.

## Let the score inform an accountable allocation

The committee proposes reserving one hundred of each thousand routine evaluation jobs for new or uncertain operators. It assigns the remaining nine hundred among eligible operators, with a ceiling of three hundred per independently administered group. At full utilization, that ceiling requires at least three such groups. Three groups can still share a cloud provider or upstream network, so the policy also examines common failure domains.

These figures are design choices to evaluate. They are not an optimal allocation theorem. If fewer than three groups qualify, the committee must explicitly choose whether to queue work, reduce capacity or authorize an exception; silently exceeding the ceiling would change the policy.

| Responsibility | Required record in this proposal |
| --- | --- |
| Monitor operator | Dispatches, outcomes and probe configuration |
| Metric maintainer | Model version, prior, exclusions and uncertainty |
| Membership steward | Key continuity and common-control evidence |
| Allocation committee | Thresholds, concentration limits and exceptions |
| Appeals reviewer | Challenged observations and resulting corrections |

Before expanding the policy, the cooperative would compare predictions with later outcomes across relevant job classes and investigate where performance changes. A new software release or ownership transfer may warrant a fresh evaluation window; the reason should be recorded rather than hidden inside a convenient decay factor.

A reputation algorithm supplies a conditional interpretation of accumulated evidence. In this archive, trust also depends on who collects that evidence, which failures remain visible, how newcomers can establish a record and who can challenge an allocation. The ninety-percent label becomes useful when readers can inspect those decisions alongside it.

[^beta]: Audun Jøsang and Roslan Ismail, [*The Beta Reputation System*](https://sites.cc.gatech.edu/fac/Charles.Isbell/classes/reading/papers/josang/JI2002-Bled.pdf), 15th Bled Electronic Commerce Conference, 17–19 June 2002, §§2.1–2.3 and §2.6. The example here uses integer binary observations and a stated prior, not the paper's complete feedback framework.
[^market]: Chris Nosko and Steven Tadelis, [*The limits of reputation in platform markets: An empirical analysis and field experiment*](https://link.springer.com/article/10.1007/s11129-026-09313-1), *Quantitative Marketing and Economics* 24, article 9, published 4 August 2026, §§3 and 6. The randomized ranking intervention and its reduced-form effect are distinct from the paper's supplementary instrumental-variable interpretation.
[^influence]: Lev Muchnik, Sinan Aral and Sean J. Taylor, [*Social Influence Bias: A Randomized Experiment*](https://snap.stanford.edu/class/cs224w-readings/muchnik13bias.pdf), *Science* 341(6146), 647–651, 9 August 2013, experimental assignment on pp.647–648 and Figure 1; [DOI](https://doi.org/10.1126/science.1240466).
[^sybil]: John R. Douceur, [*The Sybil Attack*](https://www.microsoft.com/en-us/research/wp-content/uploads/2002/01/IPTPS2002.pdf), IPTPS 2002, identity-validation model and analysis in §§2–4. The mirror example applies the identity distinction; it does not claim the paper proves a bound for this allocation policy.
[^pseudonyms]: Eric J. Friedman and Paul Resnick, [*The Social Cost of Cheap Pseudonyms*](https://presnick.people.si.umich.edu/papers/identifiers/), *Journal of Economics & Management Strategy* 10(2), 173–199, 2001. The authors' page supplies the abstract and identifies its linked manuscript as the 11 August 1999 version, rather than the final printed text.
