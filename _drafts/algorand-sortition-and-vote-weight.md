---
title: "Why One Algorand Credential Can Carry Two Votes"
subtitle: "A small sortition calculation explains stake-weighted selection, committee size and the probability assumptions behind Algorand’s original agreement protocol."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["algorand", "sortition", "verifiable-random-functions"]
excerpt: "A small sortition calculation explains stake-weighted selection, committee size and the probability assumptions behind Algorand’s original agreement protocol."
math: true
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

An account receives permission to cast two votes even though its operator ran a lottery only once. Another account with the same balance receives none. A ledger auditor wants to know whether this is a counting error.

Algorand’s cryptographic sortition makes this outcome intentional. A credential can carry several units of voting weight. The central research problem is to choose a manageable committee from a much larger population while preserving a connection between the sampled votes and the distribution of stake. That requires understanding both the cryptographic drawing and the probability of an unrepresentative result.

## A private result with a public explanation

A verifiable random function, or VRF, produces an output and a proof from a secret key and a specified input. Someone with the public key can check the proof. The security properties include uniqueness of the permitted output and pseudorandomness for observers who lack the secret key, under the construction’s assumptions. RFC 9381 describes those properties and the importance of how keys are generated.[^vrf]

Imagine an auditor has the right public key but the credential refers to yesterday’s selection input. The proof might be cryptographically valid. It still would not establish that the account was selected for today’s vote. A useful credential must bind the calculation to the particular task for which voting authority is being claimed. The auditor also needs the applicable stake record. Changing the balance in a spreadsheet after the drawing would change the meaning of the lottery.

In the 2017 Algorand paper, the selection input combines a seed with a role identifying the relevant protocol activity. If eligible stake totals *W* units and the desired expected committee weight is *τ*, each unit has selection probability *p = τ/W*. An account with *w* units receives a weight distributed as Binomial(*w*, *p*). A single VRF output selects an interval in that distribution.[^sortition]

## Four units behind one credential

Take an invented system with 1,000 eligible units and a target of 100 selected units. Then *p* is 0.1. One operator controls four units. Let *J* be the weight selected for that account.

For each possible *j*, the probability is

$$
P(J=j)=\binom{4}{j}(0.1)^j(0.9)^{4-j}.
$$

The binomial coefficient counts which particular units could have been selected. There are six ways to choose two out of four. Multiplying those six possibilities by 0.1² × 0.9² gives a probability of 0.0486 for two selected units.

| Selected weight | Probability | Corresponding normalized output interval |
| ---: | ---: | --- |
| 0 | 0.6561 | [0, 0.6561) |
| 1 | 0.2916 | [0.6561, 0.9477) |
| 2 | 0.0486 | [0.9477, 0.9963) |
| 3 | 0.0036 | [0.9963, 0.9999) |
| 4 | 0.0001 | [0.9999, 1) |

A normalized VRF output of 0.95 falls in the interval for two. The proof allows a receiver to reproduce that classification from the agreed inputs. The table treats the output as uniform on a continuous interval for readable arithmetic. An implementation maps finite cryptographic outputs into the specified distribution with an explicit numerical procedure.

The account’s expected weight is four times 0.1, or 0.4. Its chance of being represented at all is 1 − 0.6561, or **34.39%**. Those two quantities answer different questions. An operator planning how often its machine will speak cares about the second. A verifier deciding how much support a credential carries needs the realized value of *J*.

Splitting the four units among four registered one-unit accounts gives the same distribution for their total selected weight under independent unbiased selections. Expanding the product (0.9 + 0.1*z*)⁴ gives exactly the five probabilities in the table. The expected sum is still 0.4, and the probability of at least one selected unit remains 34.39%. This calculation assumes the keys and eligible weights are fixed before the relevant randomness can be exploited.

## An honest majority needs a sampling calculation

Now shrink the system further to see a risk directly. Suppose eight of ten eligible units are controlled by honest operators and two by a faulty operator. Select each unit independently with probability one half. The expected committee contains five units, four honest and one faulty.

There are 1,024 equally likely selection patterns. Define an unfavorable committee here as a nonempty selection in which the faulty units hold at least one third of the selected weight. This illustrative threshold measures committee composition.

If one faulty unit is selected, at most two honest units can join it for the threshold to be crossed. There are two ways to select that faulty unit and 1 + 8 + 28 = 37 ways to select zero, one or two honest units, giving 74 patterns.

If both faulty units are selected, up to four honest units may join them. The count is 1 + 8 + 28 + 56 + 70 = 163. Together the two cases yield **237/1,024, or about 23.14%**. With such a tiny committee, 80% honest stake in the population offers little assurance about every individual drawing. Whether that composition leads to a conflicting decision depends on the agreement protocol and the messages exchanged.

The 2017 study analyzes larger committees with protocol-specific thresholds. For its assumed 80% honest stake, it gives an ordinary-step expected committee weight of 2,000 and threshold parameter 0.685, with a stated bound of 5 × 10⁻⁹ on the relevant constraint violation. Its final step uses separate parameters.[^parameters]

## Where agreement begins

The lottery authorizes participation. Agreement still needs rules that relate votes for a block across steps. The maintained agreement-service documentation describes distinct participation and message-signing keys, committees selected for each step, and vote processing that checks round, period, vote type and proposal. This context gives a two-unit credential its actual effect.[^implementation]

For an auditor, the relevant object is therefore a vote together with its credential, signed statement, selection context and weight snapshot. Replaying the same credential in several network packets should not multiply its support. A valid credential also leaves the block’s transactions to be checked under the ledger’s validity rules. Every one of those checks can have a different failure explanation.

The original BA* paper distinguishes strong synchrony for progress from its weaker, periodically synchronous network assumption for safety. Its guarantees also rely on honest stake and bounds on committee-selection failure. Those are the conditions of the 2017 construction discussed here.[^parameters]

For the opening account, two selected units are a reproducible outcome of one private calculation. To turn those units into evidence for a ledger decision, the auditor must identify the step in which they count and verify the protocol condition reached by the collection of votes. That trail connects a private lottery to a public commitment.

[^vrf]: Sharon Goldberg, Leonid Reyzin, Dimitrios Papadopoulos and Jan Včelák, [RFC 9381, *Verifiable Random Functions*](https://www.rfc-editor.org/rfc/rfc9381.html), August 2023, §§2–3 and 7.1.
[^sortition]: Yossi Gilad, Rotem Hemo, Silvio Micali, Georgios Vlachos and Nickolai Zeldovich, [*Algorand: Scaling Byzantine Agreements for Cryptocurrencies*](https://pdos.csail.mit.edu/papers/algorand:sosp17.pdf), SOSP 2017, §5 and Algorithm 1. The four-unit and ten-unit examples use illustrative parameters.
[^parameters]: Gilad et al., [the SOSP paper](https://pdos.csail.mit.edu/papers/algorand:sosp17.pdf), §§3, 5.2 and 7.5. The numerical committee parameters and synchrony assumptions in this article refer to that construction.
[^implementation]: Algorand maintainers, [*Agreement Service*](https://github.com/algorand/go-algorand/blob/master/docs/agreement_service.md), sections on the Vote Manager, Participation Keys, Ephemeral Keys, Committee and Credential.
