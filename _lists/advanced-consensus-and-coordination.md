---
title: "Advanced consensus and coordination"
slug: advanced-consensus-and-coordination
description: "Work through leader recovery, transaction commit, distributed observation, and the choices that let replicas coordinate less."
curator: guillaume-lauzier
last_revised: 2026-12-05
entries:
  - slug: flexible-paxos
    annotation: "Work out how many machines must answer a writer and how many must answer its successor."
  - slug: leaderless-dependencies
    annotation: "Trace two competing reservations through a dependency cycle and determine when the customer can receive an answer."
  - slug: consensus-transaction-commit
    annotation: "Compare two possible histories of a prepared sale, then recover one participant’s outcome with Paxos Commit."
  - slug: distributed-snapshots
    annotation: "Reconstruct a transfer using local states and messages in flight. Use the same reasoning to restore a stream processor."
  - slug: invariant-confluence
    annotation: "Test a capacity constraint against concurrent sales, then allocate escrow rights and try the same failure again."
  - slug: dag-consensus
    annotation: "Use a seven-validator graph to determine which anchor is supported and what a replica can deliver next."
bundle:
  pdf: /lists/advanced-consensus-and-coordination.pdf
  epub: /lists/advanced-consensus-and-coordination.epub
---

A service can keep accepting writes while it lacks the votes to elect another leader. Two ticket offices can remain online while neither can safely sell the last seat. These six articles ask what evidence each decision needs, who holds it, and what happens when that evidence is delayed. Each chapter includes a worked example, a question with an answer, and links to the primary research.

For an introduction to liveness, quorum certificates, and replicated reads, start with [Consensus in operation](/lists/consensus-in-operation/).
