---
title: "Prover Markets Against Themselves"
subtitle: "What proof markets can verify, what their allocation rules decide, and how to measure whether independent operators can compete."
author: m-vellum
date: 2026-04-15 09:00:00 +0000
section: research
series: notes-on-rollup-centralization
tags: [zk, provers, rollups, market-design]
excerpt: "A practical guide to proof-market design: correctness, auctions, input access, deadlines, incentives, and the evidence needed to assess concentration."
featured_image: /images/posts/prover-market.svg
featured_caption: "Sketch: notional supply and demand curves for SNARK proof generation, with the long tail of would-be provers compressed into a margin. — On Consensus"
block_height: 890318
license: CC-BY-SA-4.0
corrections:
  - date: 2026-12-03
    note: "Removed unsupported claims about Q1 2026 prover counts, 60–75% market shares, competitive hardware costs, universal payment rules, and an unavailable appendix. Replaced them with documented protocol examples, explicitly hypothetical calculations, and a method for studying participation and concentration. Boundless is identified as a historical design following its November 2026 retirement announcement. This revision does not report an empirical market-share survey."
last_modified_at: 2026-12-05
math: true
---

{% include research-revision.html slug="prover-markets-against-themselves" %}

A prover market lets someone request a cryptographic proof and pay an
operator to generate it. The appealing idea is specialization: applications
buy a service, while operators compete to provide it. But a system can
verify every delivered proof correctly while concentrating job allocation,
input access, or operational control in very few hands.

To evaluate a market, separate those questions. This article examines
documented designs and develops a measurement framework. It does not claim
to have measured current market shares or operators' hardware expenditure.

## 1. What exactly is being bought?

In a validity rollup, a proof can establish that a batch of transactions
changes an earlier state into a later state according to specified rules.
The receiving verifier checks the proof before accepting that transition.
Transaction ordering, producing the proof, and checking it are distinct
roles, even when one organization performs several of them.[^rollups]

The **witness** is the information needed to demonstrate the computation:
inputs and intermediate values. The **proof** is the object submitted for
verification. A market request must identify the intended program, input or
input commitment, output conditions, acceptable proof format, and deadline.
Otherwise, a perfectly valid proof may answer the wrong request.

Think of the service as a sequence: describe the job, make its required data
accessible, choose an operator, generate the proof, verify it, and settle
payment. When evaluating a design, ask who can block or alter each stage.
Counting the final proof submissions cannot answer every question about this
pipeline.

## 2. Six properties that should not be conflated

| Property | Question to ask |
| --- | --- |
| Correctness | Does the verifier reject invalid claims under the stated assumptions? |
| Allocation | Who can submit a bid, choose a winner, or exclude an operator? |
| Data access | Can an eligible operator obtain the program and required inputs in time? |
| Liveness | What happens if the assigned operator, coordinator, or settlement chain stops? |
| Incentives | Who pays for failed work, holds collateral, or absorbs a missed deadline? |
| Concentration | How much useful work depends on each independently controlled operator? |

These are an analytical checklist, not interchangeable meanings of
“decentralized.” Cryptographic verification addresses the validity of a
specified claim. It does not, by itself, establish fair bidding or guarantee
that someone will deliver a proof tomorrow.

Data availability also needs separate treatment. Being able to verify a
validity proof is different from being able to reconstruct the underlying
state or obtain the data needed to generate the next proof. Ethereum's
documentation explains why availability must be addressed alongside
verification.[^availability] For a private computation, unrestricted witness
publication may be inappropriate; the design must explain how authorized
provers obtain it and what privacy they owe the requester.

## 3. Two documented approaches to allocation

**Boundless is a historical example.** Its Foundation announced that proving
operations would pause indefinitely from 5 November 2026; the current
repository describes the protocol as retired.[^boundless-status] Its code
remains useful for studying a mechanism, but it should not be presented as a
currently available proving service.

The published SDK implements request locking under a reverse Dutch auction:
within its price ramp, the offered payment rises until a prover accepts.
Locking reserves payment rights and exposes the operator to penalties for
failing to deliver. The SDK distinguishes the lock deadline from final
request expiry, describing slashing and a subsequent fulfillment window.[^boundless-sdk]
The analytical questions are whether entrants can obtain complete inputs,
afford collateral, and deliver before the relevant deadline.

**Succinct Prover Network.** Its published protocol specification describes
sealed bids and an auctioneer that assigns requests, with network state
transitions proved using SP1 and settled on Ethereum. The specification
identifies trusted auctioneer, executor, and verifier roles. It acknowledges
possible auctioneer censorship and unfavorable pricing within a requester's
bounds. It also distinguishes recursive checking of compressed SP1 proofs
from trusted verification attestations for certain other proof formats.[^succinct]

That makes the selected proof format and authorized services material. A
proof that a marketplace followed its programmed rules does not establish
that every eligible bidder was considered or that the price was competitive.

These descriptions were reviewed on **5 December 2026**. They describe the
cited documents, not an independent audit of deployed contracts or evidence
of achieved decentralization. Match contract addresses, software versions,
configuration, and governance powers to the documents before drawing a
conclusion about a specific deployment.

## 4. A worked incentive example

Consider an imaginary assigned job paying 12 credits on successful delivery.
Assume computing it costs 7 credits, settlement costs 1, and an operator loses
5 credits of collateral if it misses the deadline. If its probability of
timely completion is 90%, a deliberately simplified expected margin is:

$$
0.9\times12-7-1-0.1\times5=2.3\text{ credits}.
$$

This assumes the computing and settlement costs are paid in either outcome,
and failure means no payment plus the stated penalty. Actual contracts may
charge differently. Capital tied up in collateral, hardware depreciation,
idle capacity, subsidies, and correlated outages are omitted. These numbers
are invented to explain the model.

Now change the mechanism to a race in which only the first valid proof earns
payment. Suppose two identical operators each spend 8 credits and each has a
50% chance of winning 12. Each has an expected margin of −2 credits before
other costs. A reservation mechanism could avoid that duplicated work, but
introduces the risk that a selected operator occupies the job and fails.

Neither mechanism is automatically superior. The example shows why an
operator's cost per proof is insufficient: payment probability, assignment,
deadlines, and recovery rules also determine participation.

## 5. Where concentration could come from

Several mechanisms could favor incumbents. These are hypotheses to test,
not observations about every existing market.

**Utilization and specialization.** An operator with steady compatible jobs
can spread fixed equipment and integration costs over more successful
proofs. A newcomer with idle equipment may need higher prices. The relevant
hardware depends on the proof system and workload; no universal minimum
capital figure follows from the term “SNARK.”

**Input and timing advantages.** If one operator receives the witness sooner,
or estimates execution cost more accurately, equal bidding rules may coexist
with unequal opportunities. Tight deadlines can amplify that difference.
Measure when participants could obtain a complete job, not only when a
transaction appeared on-chain.

**Integration and switching costs.** Supporting another program version,
proof backend, or verifier can require engineering and operational work.
Many bidders may depend on one shared implementation or infrastructure
provider. Operator diversity and software diversity deserve separate
measurements.

Competition could also counter these forces: portable interfaces and usable
reference clients may lower entry costs. Succinct publishes a reference
prover alongside its contracts and network implementation.[^succinct-code]
That makes participation inspectable; actual ease of entry still requires a
fresh-operator experiment.

## 6. Measure useful work and independent control

Start with an explicit observation window, deployment, workload, and unit of
measurement. Then report several views rather than one operator count:

- Completed jobs, proof-related fees, and a justified measure of computational
  work attributable to each operator.
- Missed deadlines, rejected requests, failed attempts, and time to recovery.
- New entrants that completed useful work and remained active over time.
- Ownership or control clusters, with uncertainty where wallet addresses
  cannot be reliably assigned to independent entities.

Job count can mislead when one proof represents a tiny computation and
another represents a large batch. Fees can also reflect subsidies or unusual
contracts. Publish the weighting method and show how conclusions change
under alternatives.

A simple descriptive concentration statistic is the sum of squared shares,
$$H=\sum_i s_i^2$$, with shares expressed as fractions. In a hypothetical
market with shares 60%, 25%, and 15%, $$H=0.445$$. Ten genuinely independent
operators with equal shares yield $$H=0.1$$. This arithmetic describes the
chosen distribution; it is not a consensus security threshold or a verdict
about market abuse.

If the largest operator splits into ten wallets, economic control has not
necessarily changed. Conversely, several operators may share a cloud provider
without sharing ownership. Report both control concentration and correlated
infrastructure dependencies rather than treating either as the whole story.

## 7. What convincing evidence would look like

A useful study should publish reproducible event queries, contract versions,
the inclusion criteria for jobs, and its operator attribution method. A
dataset of successful settlements should be labeled as such: it may omit
unserved requests and bids rejected before settlement.

### Count requests and deliveries separately

A detail in the retired Boundless market shows how an apparently reasonable
query can overcount jobs. The contract interface says that the first
`ProofDelivered` event for a request coincides with `RequestFulfilled`.
Further qualifying deliveries for the same request can also emit
`ProofDelivered`. A delivery may be recorded even when payment requirements
failed. Payment therefore needs its own settlement evidence.[^market-events]

Consider four hypothetical requests recorded by one requester. Their
deadlines have all passed. Letters refer to the prover addresses in the
delivery events, in chain order.

| Request | First delivery | Later delivery |
| --- | --- | --- |
| 101 | A | B |
| 102 | A | — |
| 103 | B | — |
| 104 | — | — |

Dividing four deliveries by four requests would report 100% coverage.
Counting distinct requests with a first delivery gives three out of four,
or 75%. The choice changes the picture of the suppliers as well. Counting
all deliveries gives A and B two each. Counting first deliveries gives
A two of three and B one of three. For those two definitions, the sum of
squared shares is respectively $$1/2$$ and $$5/9$$. Both calculations
assume one address per operator and comparable jobs.

To reproduce the distinction for a historical deployment, keep the chain,
contract, request ID and signed-request digest with each record. Preserve
block, transaction and log order. Some requests could enter through an
off-chain order stream. A requester log that includes 104 supplies
information that a delivery-only query can never recover. Without a
complete record of submitted requests, report the distinct delivered
count and leave the overall coverage unknown.[^order-stream]

Complement that dataset with a documented entry experiment. Start with a
fresh operator, install the published client, obtain permitted inputs, bid,
complete jobs, and withdraw earned payment. Record steps requiring
discretionary approval, time spent integrating, collateral requirements, and
reasons for failure. Publish enough detail for another operator to repeat
the experiment without revealing private credentials or customer inputs.

Then test recovery: what changes when the assigned prover disappears, the
coordinator rejects a request, or the preferred input host is unavailable?
A second registered operator is useful only if it can actually take over.

Design changes should address the observed obstacle. Smaller collateral can
ease entry while weakening deterrence against abandoned jobs. Longer
deadlines can widen participation while delaying applications. Reserving jobs
can reduce wasted races while creating a temporary bottleneck. Evaluate each
choice against a stated goal and measurable failure mode.

## 8. Check your understanding and keep reading

- **Can one operator generate all proofs while verification remains sound?**
  Yes, under a sound construction; availability and dependency concerns remain.
- **Do many registered wallets establish independent supply?** No. Inspect
  completed useful work, control, and the observation window.
- **Does a market specification demonstrate decentralization in practice?**
  No. It establishes intended rules that require implementation and empirical
  checks.

Read [Folding Schemes Without Romance](/feed/folding-schemes-without-romance)
for the computation behind a proving job, and [The Quiet Violence of Emergency
Multisigs](/feed/quiet-violence-of-emergency-multisigs) for a related question:
who can change the rules on which participants depend? A proof market should
be evaluated as both a cryptographic system and a service people can enter,
use, and recover when something fails.

[^rollups]: Ethereum developer documentation, [*Zero-knowledge rollups*](https://ethereum.org/en/developers/docs/scaling/zk-rollups/), consulted 3 December 2026. See validity proofs, state transitions, and operator roles.
[^availability]: Ethereum developer documentation, [*Data availability*](https://ethereum.org/en/developers/docs/data-availability/), consulted 3 December 2026. Source for the distinction between verification and access to underlying data.
[^boundless-status]: Boundless Foundation, [*ZKC: Introducing Tokenized AI Inference*](https://boundlessfdn.org/blog/zkc-introducing-tokenized-ai-inference/), 3 November 2026, and the [official repository retirement notice](https://github.com/boundless-xyz/boundless/blob/a5c8617a6dcc2f5da404ade3d742e836c5bb886a/README.md), revision checked 5 December 2026.
[^boundless-sdk]: Boundless Foundation, [`boundless-market` 2.0.1 SDK source](https://docs.rs/boundless-market/2.0.1/src/boundless_market/contracts/boundless_market.rs.html). See `lock_request`, `Offer::time_at_price`, `Offer::lock_deadline`, and `Offer::deadline`. Historical implementation source, not a claim about an active service.
[^succinct]: Succinct Labs, [*Succinct Prover Network Protocol Specification*](https://github.com/succinctlabs/network/blob/a7453ac604925da2009f9fd8e030a751a6d6f85e/PROTOCOL.md), revision checked 5 December 2026. See participants, auction mechanism, executor/verifier roles, and trust-model limitations. This article describes the published specification, not a verified deployment inventory.
[^succinct-code]: Succinct Labs, [network repository and reference prover](https://github.com/succinctlabs/network/tree/a7453ac604925da2009f9fd8e030a751a6d6f85e), revision checked 5 December 2026.

[^market-events]: Boundless Foundation, [market contract interface, event declarations](https://github.com/boundless-xyz/boundless/blob/a5c8617a6dcc2f5da404ade3d742e836c5bb886a/contracts/src/IBoundlessMarket.sol#L40-L57) and [fulfillment implementation, payment result and proof delivery](https://github.com/boundless-xyz/boundless/blob/a5c8617a6dcc2f5da404ade3d742e836c5bb886a/contracts/src/BoundlessMarket.sol#L535-L554). The four requests are invented for the calculation.
[^order-stream]: Boundless Foundation, [off-chain submission client](https://github.com/boundless-xyz/boundless/blob/a5c8617a6dcc2f5da404ade3d742e836c5bb886a/crates/boundless-market/src/order_stream_client.rs) and [versioned SDK event queries](https://docs.rs/boundless-market/2.0.1/src/boundless_market/contracts/boundless_market.rs.html#1523-1533).
