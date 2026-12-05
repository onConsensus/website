---
title: "Consensus in operation"
slug: consensus-in-operation
description: >
  Learn what agreement guarantees, how a system preserves those guarantees
  through change, and where data availability and transaction ordering add
  separate responsibilities.
curator: guillaume-lauzier
last_revised: 2026-12-04
entries:
  - slug: why-consensus-can-be-safe-yet-stop
    annotation: >
      Start with the distinction between preserving a decision and eventually
      reaching one. Work through delay, timeouts, and the conditions for progress.
  - slug: making-reads-correct-in-a-replicated-system
    annotation: >
      Connect the replicated log to a client's experience. Trace a stale read,
      a quorum barrier, and an uncertain retry.
  - slug: changing-membership-without-losing-agreement
    annotation: >
      Replace servers without disconnecting the new group's decisions from
      the old group's history. Count both quorums in a joint configuration.
  - slug: what-a-quorum-certificate-proves
    annotation: >
      Change the fault model to dishonest replicas. Check the evidence carried
      by votes and why cross-round rules matter.
  - slug: data-availability-and-light-clients
    annotation: >
      Separate inclusion, validity, availability, and retention. Calculate a
      small sampling example before examining its assumptions.
  - slug: transaction-ordering-mev-and-fairness
    annotation: >
      Finish with control over the transaction queue. Compare inclusion and
      ordering guarantees with the mechanisms proposed to improve them.
bundle:
  pdf: /lists/consensus-in-operation.pdf
  epub: /lists/consensus-in-operation.epub
---

These six articles are written under Guillaume Lauzier's byline with AI research
and writing assistance, and are marked as drafts pending human editorial review.
Each includes primary sources, an explicit model, and worked examples.

If replicated logs are new to you, begin with the
[Raft reading guide](/papers/in-search-of-an-understandable-consensus-algorithm/).
The articles then build from progress and client-visible behavior to membership,
Byzantine evidence, available data, and the rules that determine transaction order.

Read in sequence for a connected course, or use the annotations below to choose
the question you are working on. Numerical examples are teaching exercises unless
the article explicitly attributes a measurement to a cited source.
