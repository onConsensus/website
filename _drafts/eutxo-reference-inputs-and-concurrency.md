---
title: "Can Two Bicycle Rentals Share the Same Ledger State?"
subtitle: "Two independent rentals reference one tariff. Six possible transaction orders show how a price update can invalidate both prepared requests."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: development
tags: ["eutxo", "cardano", "reference-inputs"]
excerpt: "Two independent rentals reference one tariff. Six possible transaction orders show how a price update can invalidate both prepared requests."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A bicycle rental service represents each available bicycle with its own ledger output. Alice wants bicycle 17 and Bruno wants bicycle 21. Both prepare transactions using the same published price list. Their requests concern different bicycles, so it is reasonable to expect both rentals to succeed. Then the manager updates the price list before either request reaches the ledger.

The bicycles are still available, yet both prepared requests can now fail. The extended unspent transaction output model makes a transaction’s dependencies explicit, including the data it merely reads. Cardano’s reference inputs allow many transactions to consult one output. If another transaction consumes that output, the readers’ original reference no longer identifies an available ledger object. This example follows that dependency through every possible order of the three requests.[^eutxo][^reference]

## Give each bicycle an identity

An unspent transaction output, or UTXO, is an object identified by the transaction that created it and its output index. A transaction consumes existing outputs and creates new ones. In the extended model, a script can validate a proposed transition using attached data, a redeemer describing the requested action, and transaction context. Chakravarty and colleagues formalized this model and related its ledger transitions to state machines using the Agda proof assistant.[^eutxo]

For the rental service, imagine a unique token for each bicycle and a script that recognizes it. The output for bicycle 17 contains its token and an available status. A rental consumes that output and creates a successor carrying the token, the renter’s identifier and the agreed terms. The validator checks the authorized transition and the preservation of that identity. The script and token-issuance policy together must prevent a second usable copy of the same bicycle record.

This represents a rental entitlement on the ledger. Unlocking the physical bicycle still requires a lock or an operator to recognize that entitlement. Recording the wrong physical bicycle under token 17 would produce a faithfully tracked mistake. An operational case study would therefore measure the association between the physical identifier, the token and the lock’s acceptance of a committed rental.

## Read the tariff without spending it

Let output R7 carry a tariff of 12 units for a rental period. The units and prices are invented. The manager can spend R7 and create R8 with a revised tariff of 15. Alice and Bruno each include R7 as a reference input, while spending their respective bicycle output and the inputs needed to pay.

CIP-31 introduced reference inputs so scripts could inspect data without consuming the output that holds it. The referenced output must exist, and its value does not contribute to paying for the transaction. Simply reading an output also supplies no authorization to spend it. Later output references identify particular versions, so a replacement cannot silently stand in for R7.[^reference]

The price list needs an identity the rental validator can authenticate. A customer could otherwise create a different output containing a price of zero and invite the script to read it. In this illustration, a unique tariff token identifies the manager’s list and the validator enforces the relevant address and datum rules. The token’s issuance policy and the manager’s update authority belong in the contract specification. A reference to arbitrary data is insufficient evidence that those data are the rental service’s tariff.

Alice’s transaction A spends bicycle 17 and references R7. Bruno’s transaction B spends bicycle 21 and references R7. The manager’s transaction U spends R7 and creates R8. Assume the signatures, fees, script requirements, validity intervals and payment inputs satisfy their checks. Consider only the presence and consumption of these three named outputs.

| Order attempted | Accepted rentals | Dependency check |
| --- | --- | --- |
| A, B, U | Alice and Bruno | Both read R7 before its replacement |
| B, A, U | Bruno and Alice | Both read R7 before its replacement |
| A, U, B | Alice | Bruno’s reference R7 has been consumed |
| B, U, A | Bruno | Alice’s reference R7 has been consumed |
| U, A, B | Neither | Both reference the consumed R7 |
| U, B, A | Neither | Both reference the consumed R7 |

Here “order attempted” means sequential validation against the state produced by preceding accepted transactions. A rejected transaction makes no transition in this simplified model. The table enumerates six schedules. It gives no estimate of how frequently a production network would choose any one of them.

A and B can both succeed because neither consumes R7. U changes the availability of an input on which both rely. The table therefore exposes a dependency that looking only for shared spending inputs would miss. Conversely, U can still succeed after either rental because reading R7 leaves it available to the manager.

## What advance execution can establish

The EUTXO paper makes script behavior depend on the transaction’s supplied context, permitting advance execution and resource analysis. It represents permitted time through a validity interval. The ledger still checks whether the transaction’s inputs are available and whether the transaction arrives within that interval. Successful local script execution supplies evidence about the proposed computation under its specified inputs.[^determinism]

For Alice, preparing a transaction against R7 can establish that its payment and rental terms satisfy the script for that version. A network delay leaves time for U to consume R7. Rebuilding against R8 changes the proposed price, so Alice needs an opportunity to accept the new terms. A wallet that substitutes R8 automatically while presenting the earlier price would have lost the relationship between the user’s approval and the transaction being signed.

Reference inputs also interact with representation choices. CIP-32 permits a datum to be stored directly in an output, making the data available where readers find the output. With a datum hash, readers need the matching datum separately. CIP-33 permits a reference script to be stored in an output for later use. These features address the carriage of data and code. Each application still has to account for the lifetime of the referenced output.[^datums][^scripts]

## Design the period during which a quote holds

The service has several possible business policies. It could let a tariff output survive for a defined quote period, allowing rentals already prepared against it to complete. The script would then need to check the applicable version and permitted validity interval. The service would also need a policy for retiring old tariffs so that obsolete cheap quotes cannot be used indefinitely.

It could instead replace the tariff immediately and ask affected customers to approve a refreshed quote. That favors prompt price changes while making resubmission part of the customer journey. An immutable signed quote for a particular customer and period would be another design, with its own rules for issuer authority, expiry and repeated use. The choice follows the commercial promise the service wants to make.

For independent bicycle records, reference inputs remove the need to consume a common tariff merely to read it. A shared tariff update still affects every prepared reader of that version. A useful concurrency review lists the outputs each transaction spends, the outputs it references, and which other actions can consume them. Alice and Bruno can then understand exactly what the price promise covers while their rentals wait to settle.

[^eutxo]: Manuel M. T. Chakravarty et al., [The Extended UTXO Model](https://plutus.cardano.intersectmbo.org/resources/eutxo-paper.pdf), Financial Cryptography workshops 2020, §§3–4. The rental service is an original illustrative model.
[^reference]: Michael Peyton Jones, [CIP-31, Reference Inputs](https://cips.cardano.org/cip/CIP-31), specification and rationale. The dependency calculation applies to the stipulated input sets and assumes the other transaction checks pass.
[^determinism]: Chakravarty et al., [The Extended UTXO Model](https://plutus.cardano.intersectmbo.org/resources/eutxo-paper.pdf), §3.4 on deterministic script context and Figure 6 on ledger validity, including unspent inputs and the validity interval.
[^datums]: Michael Peyton Jones, [CIP-32, Inline Datums](https://cips.cardano.org/cip/CIP-32), specification and rationale.
[^scripts]: Michael Peyton Jones, [CIP-33, Reference Scripts](https://cips.cardano.org/cip/CIP-33), specification and the relationship between stored scripts and transaction witnesses.
