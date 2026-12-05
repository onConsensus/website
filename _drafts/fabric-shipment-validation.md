---
title: "Why a Signed Shipment Can Still Fail at Commit"
subtitle: "Two dispatchers obtain signatures for thirteen pallets when only ten are available. Fabric’s version checks determine which shipment changes the ledger."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: development
tags: ["hyperledger-fabric", "ledger-validation", "concurrency"]
excerpt: "Two dispatchers obtain signatures for thirteen pallets when only ten are available. Fabric’s version checks determine which shipment changes the ledger."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Two dispatchers approve shipments from the same warehouse. Its ledger shows ten pallets. One order requests six and the other requests seven. Both obtain the required organizations’ signatures, and both appear in the next block. The warehouse has received two convincing-looking records and enough stock to fulfill only one order.

Hyperledger Fabric gives those records different outcomes. Endorsers first simulate a proposed update, an ordering service establishes its position, and peers validate it against the preceding accepted state. A signed proposal can therefore enter the historical record with an invalid status. Understanding that sequence matters whenever an application uses a blockchain event to release goods. The following case uses Fabric’s versioned 2.5 documentation and invented shipment data.[^architecture][^flow]

## What the endorsers signed

Imagine a channel shared by a supplier and a carrier. Its policy requires one endorsement from each organization. A chaincode function reads the available stock, checks that it covers the requested shipment, and proposes a new stock balance and a shipment receipt. The endorsers run the function against their current state and sign matching results. Simulation produces a read set containing the keys and versions observed, and a write set containing proposed values. The stock is still ten while the dispatchers collect their signatures.[^flow]

Let the stock key have version 40. This is a simplified version label. Fabric actually derives a key’s version from the block and transaction position that last updated it. Both dispatchers simulate before either order commits. Order A proposes six pallets and a resulting balance of four. Order B proposes seven and a resulting balance of three. Their proposed stock changes are equally plausible when considered separately.[^versions]

| Proposal | Stock version read | Quantity requested | Proposed stock | Required endorsements |
| --- | ---: | ---: | ---: | --- |
| A | 40 | 6 | 4 | Supplier and carrier |
| B | 40 | 7 | 3 | Supplier and carrier |

The first purpose of the signatures is to associate the execution result with the organizations whose approval the channel requires. Each signer has attested to a simulation against a particular version. An application that displays “shipment released” immediately after collecting those signatures has advanced its business process beyond the evidence it holds.

## What the peers do with the block

Suppose the order is A followed by B. Peers check A’s endorsements and compare its observed version 40 with the current stock version. The comparison succeeds. They apply A’s proposed balance of four and assign a new version. When B is checked, its read set still identifies version 40. That comparison fails. B’s proposed balance of three and its receipt are discarded as state updates. Its transaction remains in the block, marked invalid.[^versions][^ordering]

The resulting state has four pallets and one successful shipment receipt. Reversing the order would leave three pallets and B’s receipt. Neither order can produce both successful shipments under this function and validation rule. The result depends on the sequence chosen by the ordering service, so a dispatcher interested in priority needs an application rule for priority as well.

A peer can process the block and acknowledge it while B has failed. The application needs the validation status of its own transaction. Fabric Gateway exposes endorsement, submission and commit-status operations, and its blocking submission operation combines these stages. That interface gives the dispatcher a point at which it can decide whether the intended state change succeeded.[^gateway]

The ordering service has its own fault model. The Raft ordering service documented for Fabric 2.5 tolerates crash failures with a reachable majority. In a three-orderer deployment, two orderers form that majority. The supplier and carrier signatures belong to a separate endorsement policy. Counting the two signatures does not establish that an ordering node will behave correctly. An architecture review needs to identify the organizations operating both kinds of node and the assumptions made about each.[^ordering]

## Retrying the business request

B can ask for a fresh simulation after learning the failure. It will now find four pallets, so a request for seven should fail the stock check. Sending the old signed result again cannot make version 40 current. The business decision has changed from “wait for confirmation” to “obtain more stock, reduce the shipment or cancel it.” This is why useful failure feedback includes the order identifier and the state the application must revisit.

A lost connection presents a different problem. A dispatcher might receive no reply even though A committed. A fresh transaction identifier alone would allow the application to express the same business request again. One design is to identify the receipt by the external order number and read that receipt key during simulation. The function creates the receipt and decrements stock together only when the order has no receipt. If a receipt already exists, the application returns the recorded outcome after checking that the payload agrees.

Consider two fresh attempts for the same order number, both initially finding its receipt absent. That absence becomes a read dependency. The first successful attempt creates the receipt. The second has a stale observation and fails validation. If the first reply disappears, a later lookup can recover the order’s recorded outcome. This argument depends on the receipt and inventory changes being part of the same transaction. A receipt written later by a separate service would leave an interval in which two attempts could both act on the apparent absence.

The physical handoff introduces another boundary. Even after a valid commit, the carrier could receive the same notification twice. Associating the loading instruction with the same order number lets the carrier recognize a repeated request. The warehouse can then reconcile a ledger receipt, a loading receipt and the actual movement of pallets.

## How the key design affects throughput

Suppose twenty different one-pallet orders all simulate against a single stock key before any commits. Assume sufficient inventory, valid endorsements and no other failure. Only the first can pass that version check in this wave. Nineteen must return through simulation. The useful completion fraction is 1/20, or 5%, even if the network rapidly records all twenty transactions.

Separating inventory into independently allocated lots can reduce that contention, provided the business rules allow each lot to be reserved independently. A single purchase requiring goods from several lots still needs every relevant read dependency. A benchmark should report successful business orders per second alongside submitted transactions, invalidations and retry latency. The twenty-order calculation is a consequence of the specified schedule, with no claim about a measured Fabric deployment.

A developer must also choose how to query the lots. Fabric’s documented validation checks range-query results for intervening changes. Its general rich-query interface has different guarantees. An allocation rule that depends on finding every eligible pallet must account for newly inserted or modified matching records, as well as records it happened to read. That choice determines which changes validation can detect.[^queries]

For the two dispatchers, the ledger supplies a precise history. Both organizations endorsed two candidate shipments, the ordering service placed A first, and peer validation accepted its update. Four pallets remain. The record explains the failed second shipment and gives the application enough information to ask for a new business decision.

[^architecture]: Elli Androulaki et al., [Hyperledger Fabric: A Distributed Operating System for Permissioned Blockchains](https://web.eecs.umich.edu/~manosk/assets/papers/hyperledger-fabric.pdf), EuroSys 2018, §§2–3, on the execute-order-validate design and its division of responsibilities.
[^flow]: Hyperledger Fabric, [Transaction Flow, release 2.5](https://hyperledger-fabric.readthedocs.io/en/release-2.5/txflow.html), proposal, execution and endorsement. The warehouse and all of its transaction values are illustrative.
[^versions]: Hyperledger Fabric, [Read-Write Set Semantics, release 2.5](https://hyperledger-fabric.readthedocs.io/en/release-2.5/readwrite.html), simulation, version checks and updates to world state.
[^ordering]: Hyperledger Fabric, [The Ordering Service, release 2.5](https://hyperledger-fabric.readthedocs.io/en/release-2.5/orderer/ordering_service.html), the three transaction phases and Raft fault tolerance. The explanation uses that documented configuration.
[^gateway]: Hyperledger Fabric, [Fabric Gateway, release 2.5](https://hyperledger-fabric.readthedocs.io/en/release-2.5/gateway.html), submission and commit-status APIs.
[^queries]: Hyperledger Fabric, [CouchDB and chaincode queries, release 2.5](https://hyperledger-fabric.readthedocs.io/en/release-2.5/couchdb_as_state_database.html), limitations of rich queries in transactions that update ledger state.
