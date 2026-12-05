---
title: "Why Four Reachable Stellar Validators Can Still Be Too Few"
subtitle: "Two outages leave the same number of validators online. Checking five archives’ trust rules reveals which outage can stop the next edition."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: governance
tags: [stellar, federated-byzantine-agreement, quorum-slices]
excerpt: "Two outages leave the same number of validators online. Checking five archives’ trust rules reveals which outage can stop the next edition."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

On 15 May 2019 the Stellar network stopped closing ledgers for 67 minutes. In a retrospective, the Stellar Development Foundation attributed the halt to several newly recommended organizations taking validators down for maintenance at the same time. The account poses a practical question. If four out of five validators are answering, can the ledger advance? In the Stellar Consensus Protocol, the answer can change depending on *which* four are answering.[^halt]

Consider a fictional network run by five independent archives. They want to agree on successive editions of a catalogue. Each archive checks that a proposed update follows the catalogue rules. Two different updates can both be valid for the next edition, so the archives also need a way to settle on one. Stellar’s approach lets each archive choose which combinations of peers it will rely on. Those choices determine who can reach agreement together, including dependencies that an operator might never have written into its own configuration.[^model]

## Work out who can actually agree

Call the five validators A through E. A *quorum slice* is a set sufficient to satisfy one validator’s trust rule. In the paper’s mathematical model, each slice includes the validator itself. A *quorum* is a nonempty group in which every member has at least one whole slice inside the group. A member can have several alternative slices. Reading down the table is essential, because each member brings its own conditions with it.[^slices]

| Validator | Complete alternatives that satisfy its rule |
| --- | --- |
| A | A, B and C |
| B | A, B and C |
| C | Either A, B and C together, or C, D and E together |
| D | C, D and E |
| E | C, D and E |

The set A, B, C is a quorum. Read A’s row and B’s row, then take the first alternative in C’s row. C, D, E also works, using the second alternative. A, C, D looks just as large, but A still needs B and D still needs E. There are 31 nonempty subsets of five validators. Exactly three pass the test. They are the two triples just identified and the full five. To check completeness by hand, start with A or B and the whole first triple follows. Starting with D or E gives the second triple. C alone satisfies neither of its alternatives.

Every pair of quorums shares a member. This property is called *quorum intersection*. Look at the smallest overlap. The two triples share only C. A public listing of five separately operated validators could be perfectly accurate while leaving a reader with little idea of how much depends on one of them. Even the true statement that each of the two smaller quorums contains a majority of the network leaves out the identity of their only common witness.[^intersection]

## From a candidate to a final edition

A quorum is a set of participants. The algorithm also needs rules governing what those participants may say. For each position, or *slot*, SCP first uses nomination to assemble candidate values. The application can combine confirmed candidates into a proposed value. A validator can then begin balloting while nomination continues. A ballot pairs a counter with a proposed value. Increasing the counter lets validators retry when a round stalls, subject to constraints from ballots they have already prepared or committed to.[^ballots]

Suppose archive A nominates an edition containing a new map and archive D nominates one containing a corrected index. Seeing these two nominations establishes that different proposals exist. It tells a catalogue reader nothing yet about which edition is final. During balloting, validators exchange progressively stronger statements about what they are prepared to commit. A validator *externalizes* a value when it has confirmed commitment for that slot and can pass the decision to the catalogue application. A monitor that labels the first nomination “published” could make an ordinary exchange of proposals look like a split in the catalogue.[^externalize]

What does C contribute to this process? An honest C can hear both proposals and follow the ballot rules as rounds advance. Its protocol state constrains which later commitments it can support. The intersection argument depends on some common participant carrying those constraints from one quorum to another. A signature on a message establishes which key sent it. Whether the sender applies a consistent sequence of rules across messages is a further assumption.[^proof]

## Put one machine into maintenance

Freeze the published trust choices and start a fresh slot. First take B offline. C, D and E still form a quorum, so a decision by that group remains possible when they have valid inputs, follow the protocol and can communicate in time for their rounds to progress. A has no complete slice available. It can receive news of an edition from C, but its configured rule gives it no quorum containing A with which to confirm a fresh decision. There are four live validators, and their ability to make progress differs.

Now bring B back and take C offline. A and B can communicate, as can D and E. All four might even be able to exchange messages with one another. Every original quorum contains C, so there is no available quorum for a fresh decision. Waiting protects the catalogue from accepting an edition without the support its own rules require. A delayed edition and two conflicting final editions would be different failures. The head count alone predicts neither outcome.[^availability]

A different calculation asks what happens if C can make inconsistent statements. For this safety analysis, the white paper deletes the faulty node from the model *and from each surviving member’s slices*. The reduced left-hand rules now require A and B. The reduced right-hand rules require D and E. These two groups share nobody. The full network had intersection on paper, but the cross-group agreement argument depended entirely on C behaving correctly. That gives an auditor grounds to flag a possible divergence. Diagnosing an actual fork would require evidence of two conflicting decisions.[^delete]

It matters which calculation an operator performs. During maintenance, the other validators still demand their original evidence, so A and B waiting for C cannot simply declare themselves a quorum. Deleting C from the slices was a proof technique for examining safety under inconsistent behavior. Treating that projection as the availability calculation would predict continued service from both sides during the very outage that leaves neither side able to proceed.

## Read the network beyond the validator count

Suppose a sixth archive joins. F chooses C, D, E and itself as its only slice. Everyone else keeps the same rules. Two additional quorums appear. The smaller contains C, D, E and F. The larger contains all six. Any group containing F must contain C, D and E. Any group excluding F is evaluated exactly as before. The catalogue gains an operator able to participate and check decisions. Every available quorum still depends on C. The useful question for the maintenance calendar is whether adding F created an independent route to agreement.

Stellar Core’s monitoring documentation makes this distinction visible in operations. Its report includes the count of nodes in the transitive quorum calculation, the result of the most recent intersection check, and the ledger when that check ran. Separately, it reports missing validators and how close the local node is to losing the support it needs. A passing intersection check and a stalled ledger can therefore tell a consistent story. One describes a property of the reported trust choices. The other describes what the reachable participants have managed to do.[^monitor]

After the 2019 halt, the Foundation described changes to quorum configuration tooling, monitoring, and coordination among operators. The five-archive calculation is invented, and the incident report concerns a different deployed network. What the example contributes is a question an editor can ask before reporting that a network has become more resilient. Which formerly indispensable participant can now take a day off while the others keep closing ledgers?[^halt]

[^halt]: The Stellar Development Foundation’s [*Decentralization, Double Time*](https://stellar.org/blog/developers/decentralization-double-time) gives its account of the May 2019 maintenance overlap, duration and subsequent operational changes.

[^model]: David Mazières, [*The Stellar Consensus Protocol*, §§2–3](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=3), introduces slots, independent trust choices and federated Byzantine agreement.

[^slices]: Mazières, [§3, definitions of quorum slice and quorum](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=4). The catalogue and the slice table are constructed examples.

[^intersection]: Álvaro García-Pérez and Alexey Gotsman, [*Federated Byzantine Quorum Systems*](https://arxiv.org/abs/1811.03642), formalize the relationship between locally chosen slices, quorum systems and broadcast guarantees, including differences between the views of correct nodes.

[^ballots]: Mazières, [§6.1, nomination](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=19), and [§6.2, ballots](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=22). Stellar’s [protocol overview](https://developers.stellar.org/docs/learn/fundamentals/stellar-consensus-protocol) describes the overlap between nomination and balloting.

[^externalize]: Mazières, [§6.2.1, ballot protocol](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=23), including the conditions for externalizing a value.

[^proof]: García-Pérez and colleagues, [*Deconstructing Stellar Consensus*](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.OPODIS.2019.5), analyze the layers of federated voting and consensus and the guarantees available to intact groups.

[^availability]: Mazières, [§4, safety and liveness](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=7), and [§6.2.2, timeouts](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=25). The availability enumeration assumes silence from the named offline validator for the entire fresh slot.

[^delete]: Mazières, [§4, deletion and quorum availability](https://stellar.org/papers/stellar-consensus-protocol.pdf#page=9), defines different tests for withholding messages and for the integrity of overlap among the surviving validators.

[^monitor]: Stellar Core, [*Monitoring*](https://developers.stellar.org/docs/validators/admin-guide/monitoring), explains local quorum health, the transitive closure, the intersection result and the ledger of the most recent check.
