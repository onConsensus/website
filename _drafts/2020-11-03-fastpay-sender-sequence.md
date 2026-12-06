---
title: "Who Has to Agree Before a FastPay Payment Is Final?"
subtitle: "A shopkeeper can verify a transfer certificate while some replicas still show yesterday’s balance. Two payments explain how both observations can be correct."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2020-11-03"
section: research
tags: ["fastpay","distributed-systems","settlement"]
excerpt: "3 November 2020 retrospective. A merchant follows two transfers through a seven-authority FastPay committee and distinguishes a final payment from a fully updated balance."
slug: 2020-11-03-fastpay-sender-sequence
---

> **Archive retrospective for 3 November 2020.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A shopkeeper receives a payment certificate. One settlement server has already credited the shop. A second still returns the old balance. Which observation should decide whether to release the goods? In FastPay the shopkeeper can check the certificate. The account display tells a different story about how far a particular replica has progressed.

On 3 November 2020, Mathieu Baudet, George Danezis and Alberto Sonnino posted a revised account of FastPay, following its October conference publication. Their design supports prefunded transfers through a committee of authorities, some of which may be faulty or act dishonestly. It builds on a distinction explored by Guerraoui and colleagues in 2019. When each account has a single authorized spender, preventing double spending requires agreement about conflicting debits. Independent payments need no universal position in a single history.[^version][^asset]

## Which operations actually conflict?

A transfer has a sender, an amount, a destination and a sequence number belonging to the sender. An honest authority checks the sender’s signature, available balance, expected sequence number and any pending order for that account. Once it signs, the authority remembers which transfer is pending. Several independent authorities signing the same order can turn it into a certificate. The sender or recipient can then submit that certificate so authorities record the debit and arrange the credit.[^protocol]

A credit has a useful property here. Adding seven units and then eleven to a balance has the same net effect as adding eleven and then seven. A debit is conditional on sufficient funds and has an assigned place in the sender’s sequence. Reversing two debits can change which one is affordable. The protocol depends on preserving the order that matters while allowing credits from different senders to arrive at different times.

## A worked payment at the counter

Suppose seven authorities operate a fictional local payment system under FastPay’s committee assumptions. At most two can behave arbitrarily. A certificate needs five distinct authority signatures. Mira has 12 units and her next outgoing sequence number is 4. She signs an order paying the shop seven units at sequence 4. Authorities A through E sign. Once the shop has checked the complete certificate against its known committee, it has evidence the payment will settle under the protocol’s assumptions.[^protocol]

Consider a competing order from Mira for eight units to a different shop at the same sequence. Each amount fits the opening balance separately. Could both shops obtain certificates? Two sets of five drawn from seven have at least three members in common. At most two common members can be dishonest. At least one honest authority would have to sign conflicting orders for Mira’s sequence 4. Its pending-order rule and its record of the next sequence prevent that. This count explains why a signature from Mira alone was insufficient at the counter.

Now Jules sends the same shop eleven units from a separate funded account. Suppose the shop started with three. A replica applying Mira’s credit first records ten, then 21. A replica applying Jules’s credit first records fourteen, then 21. Those intermediate balances disagree, yet both replicas can hold valid evidence and reach the same result. A shop trying to spend 20 from its new balance may have to supply missing evidence or wait for lagging authorities to catch up. Incoming transfers can commute even when their arrival determines how soon a later purchase succeeds.[^availability]

## What a receipt should promise

The paper calls presentation of a certificate to the recipient *confirmation*. Submitting the certificate to the authorities moves settlement forward. A recipient holding the certificate can do that work even if the sender disconnects. A shop displaying “five signatures received” and “local balance updated” as separate events could explain a delay to its cashier without asking Mira to pay twice. A duplicate delivery of the same certificate must also leave only one credit. The authors describe how their design carries that requirement across shards.[^protocol]

There is a price for dispensing with global ordering. A sender that signs conflicting orders can split honest authorities across incompatible pending transfers and strand its own funds. The shop in that situation should ask whether it has a valid certificate. A bundle of promises totalling fewer than five signatures supplies different evidence. Nor can the shop use the payment mechanism alone to decide who wins the last ticket in a sale. Selling one remaining ticket to two independently funded buyers introduces a shared condition at the merchant, even when both payments are sound. The merchant must order reservations for that inventory or define how to refund a second customer. FastPay’s account rules explain exactly where the extra decision enters.[^availability]

[^version]: Mathieu Baudet, George Danezis and Alberto Sonnino, [FastPay, arXiv version 3](https://arxiv.org/abs/2003.11506v3), 3 November 2020, and the [AFT conference publication](https://doi.org/10.1145/3419614.3423249), 26 October 2020.
[^asset]: Rachid Guerraoui et al., [The Consensus Number of a Cryptocurrency](https://doi.org/10.1145/3293611.3331589), PODC 2019, single-owner asset transfers.
[^protocol]: Baudet, Danezis and Sonnino, [FastPay, §4 and Figures 1–2](https://arxiv.org/pdf/2003.11506#page=4), version 3, transfer, confirmation and sharding.
[^availability]: Baudet, Danezis and Sonnino, [FastPay, §5 and Appendix A](https://arxiv.org/pdf/2003.11506#page=6), including availability and settlement of certificates and the assumptions on honest behavior.
