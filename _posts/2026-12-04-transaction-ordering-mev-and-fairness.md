---
title: "Transaction Ordering, MEV, and Fairness"
subtitle: "How to define an ordering policy, measure its outcomes, and compare mechanisms that constrain different kinds of discretion."
author: guillaume-lauzier
date: 2026-12-04 08:50:00 +0000
section: governance
tags: [mev, transaction-ordering, censorship-resistance, market-design, inclusion-lists]
excerpt: "Define transaction fairness through observable rules, then compare inclusion lists, encrypted mempools, and batch auctions under explicit assumptions."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-04
math: true
---

{% include research-revision.html slug="transaction-ordering-mev-and-fairness" %}

Two transactions can both be valid while their order determines who receives
an opportunity. A booking contract might sell the last seat to whichever
purchase executes first. An exchange might execute a trade at a different
price after another trade changes its reserves. Agreement on the resulting
history settles which sequence occurred. Whether that sequence followed an
acceptable policy is a further question.

“Fair ordering” becomes useful when it names an observable rule. That rule
needs a definition of eligible transactions, an observation point, a way to
resolve conflicting observations, and a remedy for violations. Otherwise
participants can agree that fairness matters while expecting incompatible
behavior from the same system.

This guide develops those choices and uses hypothetical arithmetic to show
what a measurement could establish. It makes no estimate of current MEV
revenue or operator market shares.

## Begin with inclusion and ordering

| Property | Example requirement | Evidence needed |
| --- | --- | --- |
| Inclusion | An eligible transaction appears within a specified deadline | Receipt evidence, eligibility checks, finalized outcomes |
| Relative order | Transaction A precedes B under a stated rule | Both observations, the rule's applicable conditions, final positions |
| Resistance to censorship | An adversary cannot sustain exclusion under the model | A protocol argument and tests of its communication and fault assumptions |

An operator could preserve the order of every included transaction while
excluding a particular sender entirely. Conversely, it could include
everyone promptly while choosing a profitable sequence. A useful policy
addresses both opportunities.

The original *Flash Boys 2.0* paper studied transaction reordering and
competition for priority in decentralized exchanges. It introduced miner
extractable value as a way to analyze value available through control over
transaction inclusion and ordering, including consequences for consensus
incentives.[^flashboys] The broader contemporary term “maximal extractable
value” is often shortened to MEV.

For analysis, separate the existence of an ordering opportunity from the
judgment about who should receive its value. A liquidation, arbitrage trade,
and transaction inserted ahead of a user's purchase may have different
effects on the application. Counting all ordering revenue together cannot
settle whether a proposed policy improves users' outcomes.

## Whose clock defines “first”?

Suppose two observation nodes receive transactions X and Y in the following
order. The timestamps are invented local readings in milliseconds.

| Observer | X received | Y received | Local order |
| --- | --- | --- | --- |
| A | 100 | 104 | X before Y |
| B | 102 | 99 | Y before X |

Both observations can be honest. Different routes can deliver messages in
different orders even if clocks are perfectly synchronized. With imperfect
clocks, comparing timestamps across observers introduces another uncertainty.
If two clocks may each differ from a reference by up to five milliseconds,
two recorded times separated by four milliseconds cannot alone establish
their real-time order.

Lamport's account of distributed clocks distinguishes causal order from a
total order selected by an algorithm. Concurrent events need not come with
a naturally observable global priority. Extending causal order into a total
order requires an additional rule.[^clocks]

Signing a receipt proves that a key endorsed its contents, assuming the
signature is secure. It does not establish that the claimed timestamp is
accurate or that the signer recorded every request. A receipt protocol must
specify who may sign, how equivocation is handled, and what happens when a
participant refuses to acknowledge a transaction.

This matters for the last-seat example. Priority at the user's device,
priority at an application gateway, and priority at a quorum of consensus
nodes describe three different policies. Choosing one affects who bears
network delay and who can influence admission.

## Majority observations can disagree cyclically

The Aequitas work formalizes order fairness separately from agreement and
liveness. It studies both attainable definitions and impossibility results
under specified network and adversary models. One relaxation allows certain
transactions to be delivered in the same block when strict pairwise ordering
cannot be maintained.[^aequitas]

A three-observer example explains the difficulty.

| Observer | Received sequence |
| --- | --- |
| A | X, Y, Z |
| B | Y, Z, X |
| C | Z, X, Y |

Two observers saw X before Y, two saw Y before Z, and two saw Z before X.
A total sequence cannot satisfy all three preferences. Even this honest
observation set needs a rule for cycles. Treating the three transactions as a
group can satisfy a weaker inter-group policy, but their execution order
within the group still matters to a stateful application.

Therefore a claim of receive-order fairness should identify its threshold,
fault assumptions, timing model, and treatment of ties or cycles. A high
compliance score under one definition may coexist with behavior another
definition rejects.[^aequitas]

## Trace the parties that can influence a payload

A **searcher** identifies an opportunity and may submit transactions or a
bundle expressing a desired execution. A **builder** assembles a candidate
execution payload. A **proposer** exercises the protocol's authority to
propose the corresponding block. Some architectures also use relays or
other services between these roles. Their responsibilities depend on the
specific design.

EIP-7732 describes an enshrined proposer-builder separation design in which
a proposer selects a builder commitment and the builder later reveals its
execution payload. It specifies payment and payload-timeliness machinery.
The page consulted on 4 December 2026 was marked **Last Call**.[^epbs] That
status records the document's review stage and supplies no independent
deployment evidence.

Separating the roles changes where discretion sits. It does not determine a
fair transaction policy by itself. A proposer choosing among bids might see
a payment and commitment without seeing every excluded transaction. A
builder might face restrictions on inclusion while retaining freedom over
relative order. A relay might affect which candidates reach proposers.

For an investigation, draw each actual submission path and identify its
admission rules. Record direct access, private paths, receipts, deadlines,
and fallback behavior. Counting proposers alone cannot reveal how many
independent organizations control the payloads they select.

## Turn a fairness promise into a measurement

Consider a hypothetical two-slot inclusion promise. An observer records
1,000 submitted transactions during a fixed window. Applying a declared
eligibility rule excludes 100 because they fail the specified checks.
Of the remaining 900, 810 finalize within two slots.

$$
\text{Timely inclusion rate}=\frac{810}{900}=90\%.
$$

The study must retain the other ninety in its denominator. Measuring only
successful transactions would erase precisely the delays the promise was
meant to constrain. Report how long these transactions waited, whether they
expired, and whether the observation window ended before their outcome was
known.

Now suppose 200 pairs of included transactions meet a separately defined,
auditable ordering condition. Eighteen appear in the reverse order.

$$
\text{Observed pairwise compliance}
=1-\frac{18}{200}=91\%.
$$

This score concerns that pair set. Pairs containing an excluded transaction
need a separately reported inclusion outcome. Transactions outside the
observers' view need a coverage statement. An aggregate percentage cannot
establish the treatment of users who never obtained a receipt.

The two results answer different questions. A system might improve its
pairwise score by delaying difficult pairs until they fall outside the
measurement window. Publishing inclusion delays alongside ordering
compliance makes that maneuver more visible.

The study should also examine economic outcomes under a specified
counterfactual. Suppose a hypothetical purchase would receive 100 units
under the declared reference sequence but receives 97 under the observed
sequence. The difference is three units before fees. Calling all three
“extractable profit” would require tracing who received value and deducting
their costs. The execution difference alone measures an effect on this
purchase.

Keep the initial state, eligible transaction set, execution rules, and fee
assumptions fixed when comparing sequences. Otherwise a changed outcome may
come from a different experiment rather than from ordering.

## Inclusion lists constrain eligibility decisions

EIP-7805's FOCIL proposal gives a committee of validators a role in producing
inclusion lists and uses fork-choice behavior to enforce payload conditions.
In the **Draft** text consulted on 4 December 2026, attesters decline to
extend a payload that fails those conditions. The corresponding beacon
block can remain canonical without that execution payload.[^focil]

The specification allows exceptions for transactions that fail applicable
validation or do not fit remaining capacity, and its list-construction
policy leaves discretion to implementers. These details define the scope of
the proposed guarantee. Appearing on a list does not require a fixed
execution position.[^focil]

For evaluation, ask which transactions reach committee members, how much
list capacity exists, and whether omitted transactions have a genuine
eligibility failure. A sender whose transaction never reaches an honest
participant cannot benefit from a rule applied only to received
transactions.

An application could combine inclusion rules with a relative-order policy.
It would then need to show that both remain satisfiable when transactions
conflict, fees change, or available capacity shrinks. Stronger inclusion
constraints can also consume validation and networking resources.

## Encryption constrains information available before commitment

An encrypted mempool can conceal transaction contents until an ordering
commitment has been made. Shutter's published design uses threshold
encryption, with multiple key holders collaborating to release decryption
material. Its confidentiality and timely-decryption arguments depend on
the corruption threshold and sufficient responsive participants.[^shutter]

Consider a hypothetical five-member decryption group requiring three
shares. Two compromised members cannot decrypt by themselves under the
assumed scheme. Three colluding members can. If only two members respond,
the system cannot obtain the required threshold through the normal path.
This arithmetic makes both the privacy boundary and the availability
boundary explicit.

The application must decide what follows a missed decryption deadline.
Waiting preserves the possibility of executing the committed contents but
delays users. Discarding the batch needs rules for resubmission and duplicate
execution. A fallback that reveals transactions before their order is fixed
changes the privacy guarantee.

Encryption also leaves some policy choices intact. A system might exclude
all encrypted submissions, prioritize visible metadata, or exploit
information revealed by another venue. Its protection should be described
in terms of which contents stay hidden, from whom, and until which
irreversible ordering event.

## Batch auctions change the application

Budish, Cramton, and Shim propose frequent batch auctions that group orders
into discrete intervals and clear them through uniform-price auctions.
Their analysis studies how market design changes competition for speed in
financial trading.[^batch] Applying this idea to a blockchain requires
specifying an application's auction and settlement rules.

Imagine two buyers willing to pay up to 12 and 11 credits for one unit
each, and two sellers willing to accept at least 9 and 10. In a hypothetical
uniform-price double auction, a clearing price anywhere from 10 to 11
permits both units to trade. An explicit pricing rule must select the
price. Within-batch arrival order need not choose the winners in this
example.

Now add a third buyer and keep only two units for sale. The mechanism needs
allocation and tie-breaking rules. It also needs a trustworthy batch
boundary and a policy for late or withheld orders. The batching interval
introduces waiting time, and transactions interacting with other contracts
still need defined execution semantics.

These are choices for the application designer. A batch-auction result for
an exchange does not automatically establish fairness for every stateful
contract sharing its settlement chain.

## Check your understanding

**Can an inclusion list prevent every sandwich?** No. Inclusion and relative
position are distinct constraints. Examine the positions a builder may still
choose.

**Does encryption guarantee eventual execution?** No. Decryption,
communication, inclusion, and fallback rules all affect delivery.

**Can majority receipt order always produce a strict total order?** No.
Pairwise preferences can form cycles, as the three-observer example shows.

**Does a 91% ordering score prove fair access?** No. It describes the
declared pair set. Access and delayed or missing transactions require their
own evidence.

Read [Prover Markets Against Themselves](/feed/prover-markets-against-themselves)
for another market where correct verification and fair allocation need
separate analysis. [The PBFT reading guide](/papers/practical-byzantine-fault-tolerance/)
explains agreement on an ordered log and the fault assumptions behind it.

## Sources and scope

The cited proposal pages and design documentation were consulted on
4 December 2026. Their status and mechanisms are described as documented
designs. All timestamps, transaction counts, thresholds in worked examples,
and credit amounts above are hypothetical.

[^flashboys]: Philip Daian and colleagues, [*Flash Boys 2.0*](https://arxiv.org/abs/1904.05234), 2019 preprint, published at IEEE Security and Privacy 2020. Historical research on priority auctions, transaction reordering, and consensus incentives.
[^clocks]: Leslie Lamport, [*Time, Clocks, and the Ordering of Events in a Distributed System*](https://lamport.azurewebsites.net/pubs/time-clocks.pdf), Communications of the ACM 21(7), 1978. Causal ordering, logical clocks, and physical-clock assumptions.
[^aequitas]: Mahimna Kelkar, Fan Zhang, Steven Goldfeder, and Ari Juels, [*Order-Fairness for Byzantine Consensus*](https://eprint.iacr.org/2020/269), full version dated 9 August 2020, especially definitions and limitations in sections 4–5.
[^epbs]: Ethereum Improvement Proposal authors, [EIP-7732, *Enshrined Proposer-Builder Separation*](https://eips.ethereum.org/EIPS/eip-7732), abstract and specification, page marked Last Call when consulted.
[^focil]: Ethereum Improvement Proposal authors, [EIP-7805, *Fork-choice enforced Inclusion Lists*](https://eips.ethereum.org/EIPS/eip-7805), Draft text as consulted, including execution-layer conditions and list-building policy.
[^shutter]: Shutter design authors, [*The Road Towards an Encrypted Mempool on Ethereum*](https://docs.shutter.network/docs/shutter/research/the_road_towards_an_encrypted_mempool_on_ethereum), threshold assumptions, commitment, decryption, and failure considerations.
[^batch]: Eric Budish, Peter Cramton, and John Shim, [*The High-Frequency Trading Arms Race*](https://cramton.umd.edu/papers2015-2019/budish-cramton-shim-hft-frequent-batch-auctions.pdf), Quarterly Journal of Economics 130(4), 2015. Author-hosted paper on frequent batch auctions.
