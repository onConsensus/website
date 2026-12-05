---
title: "In Search of an Understandable Consensus Algorithm"
slug: in-search-of-an-understandable-consensus-algorithm
paper_authors: ["Diego Ongaro", "John Ousterhout"]
venue: "USENIX Annual Technical Conference (ATC '14), pp. 305–319"
year: 2014
paper_url: "https://www.usenix.org/conference/atc14/technical-sessions/presentation/ongaro"
pdf_url: "https://raft.github.io/raft.pdf"
annotator: r-okafor
annotated: 2026-12-05
deck: "A reading guide to replicated logs: how elections preserve committed history, why a majority needs precise rules, and where the application still has work to do."
key_results:
  - "Raft organizes replicated-log consensus around leader election, log replication, and safety."
  - "Election and commitment rules work together to preserve committed commands after a leader changes."
  - "The algorithm assumes crash faults; Byzantine behavior requires a different model."
  - "A correct consensus implementation still needs durable storage, careful reads, client retry handling, and safe membership changes."
tags: [consensus, raft, replication, leader-election]
math: true
last_modified_at: 2026-12-05
---

{% include research-revision.html slug="in-search-of-an-understandable-consensus-algorithm" %}

## Start with a shared sequence of commands

Suppose five servers maintain a shared inventory counter. If one sees “add 4” before “sell 3” and another sees the reverse, they may make different decisions about whether the sale is allowed. A replicated service needs an agreed command order as well as several copies of the data.

Raft maintains a **replicated log**, an ordered list of commands. Servers apply committed commands to a deterministic state machine: the same starting state and command sequence must produce the same result. Raft addresses crashes and recovery, not replicas that deliberately forge their protocol state.[^paper]

For learning, keep three questions separate: Who is coordinating? Which commands have been copied? Which commands are safe to execute? A server being called “leader” answers only the first.

## Roles, terms, and elections

| Concept | Meaning |
| --- | --- |
| Follower | Accepts valid leader messages and participates in elections. |
| Candidate | Requests votes after an election timeout. |
| Leader | Coordinates replication of log entries to followers. |
| Term | An increasing logical number identifying an election period. |
| Log index | A command's position in the sequence. |
| Committed entry | An entry protected by the protocol's commitment rules. |

A candidate needs a majority of votes to become leader. Each server votes at most once per term. Randomized election timeouts reduce repeated split votes; they do not establish safety by themselves.[^paper]

## Two rules that prevent a misleading shortcut

**The newest campaign number is not enough to win.** A voter also compares logs. It first compares the terms of their last entries, then their last indices if those terms match. It refuses a candidate whose log is less up to date. “Up to date” therefore does not simply mean “contains more entries.”[^thesis]

**A majority of copies is not always enough to declare an old entry committed.** A leader directly commits by counting replicas for entries from its own current term. Once such an entry is committed, earlier entries in that log become committed as well. Merely observing an entry from an older term on a majority can be insufficient.[^thesis]

These rules are worth tracing together. The election restriction preserves the history future leaders must carry. The current-term commitment restriction prevents an apparently convincing copy count from being used too early.

## Worked example: five servers, one partition

This hypothetical trace uses servers A–E and a majority of three. Assume they initially agree through index 11, and A is the term-4 leader.

| Event | What the evidence permits |
| --- | --- |
| A appends `sell 3` at index 12, term 4 | A has a proposed log entry. |
| B and C durably accept the matching entry | A, B, and C form a majority. |
| A receives their acknowledgments | A can mark this current-term entry committed. |
| The network splits into A/B/C and D/E | A/B/C can continue if communication and leadership remain stable; D/E cannot form a majority. |
| Communication returns | D and E can catch up before applying the missing committed commands. |

Now change one fact: suppose A reached only B before failing. Two copies are not a majority. The client must not infer success from the fact that some servers have the command. Depending on the later election and replication history, that uncommitted command might survive or be replaced.

For a second variation, let A become isolated while B–E elect another leader in a later term. A may not immediately know about the election. That observation explains why “this process thinks it is leader” is insufficient evidence for a fresh read. Consensus must turn a local belief into a justified response to the client.

## Reads are part of the consistency contract

A **linearizable read** behaves as though it happened at one instant between the request and response, respecting completed operations that came before it. Reading a local follower—or an isolated former leader—without the relevant checks may return old state.

The etcd Raft library documents quorum-checked reads and safe read indices. It also offers lease-based reads, whose correctness depends on additional clock assumptions. The log replication algorithm alone is not a blanket guarantee that every way of reading the database is fresh.[^library]

As a concrete API example, etcd's version-3.6 documentation distinguishes its default linearizable key-value operations from the optional `serializable` read mode, which may return older state. It also states that watches do not provide the same linearizability guarantee. These implementation details were checked on 3 December 2026; they should not be generalized to every Raft-based product.[^api]

For the inventory example, ask what a customer should see after a completed sale. If a subsequent lookup may still display the previous stock count, the product needs to explain or eliminate that behavior. Choosing Raft is only one step toward defining that experience.

## A timeout is not a transaction result

If a request times out, the client may not know whether it was committed. etcd documents this uncertainty when communication fails or leadership changes.[^api] Retrying “subtract 3” as an unrelated command could cause a second subtraction if the first already succeeded.

A robust client protocol can attach a unique request identifier and have the service remember completed requests and their results. Ongaro's dissertation develops this client-session and duplicate-suppression layer.[^thesis] The important design question is where that remembered result lives and whether it survives the same failures as the command itself.

Here is a useful test scenario: submit a request, cut the connection after replication but before the reply, reconnect, and retry. Check the final application state as well as the returned error. A consensus cluster that preserves its log can still expose confusing retry semantics if the surrounding API is underspecified.

## Storage, snapshots, and membership

The etcd Raft implementation deliberately leaves networking and disk integration to its users. Its documented processing loop specifies how entries, persistent state, and snapshots must be saved and when messages may be sent. Treating these ordering requirements as optional can invalidate the assumptions behind a correct protocol core.[^library]

A **snapshot** summarizes an applied prefix so a service need not retain every old command forever. A recovering member must restore enough state and metadata to continue consistently. Snapshots are therefore part of recovery design, not just a file-size optimization.

Membership changes also affect which majority counts. The original Raft paper describes **joint consensus**, requiring majorities of both the old and new configurations during the transition.[^paper] Ongaro's later dissertation adds a simpler membership-change treatment; the author's publication notes explicitly distinguish the two.[^publications]

Suppose the inventory service moves from A/B/C to C/D/E using the original paper's joint-consensus algorithm. During the joint configuration, a decision needs two votes from A/B/C and two from C/D/E. C belongs to both. With an eligible leader, up-to-date logs and reliable delivery among the listed servers, which sets have enough votes?[^joint]

| Servers available | Old votes | New votes | Enough for a joint majority? |
| --- | ---: | ---: | --- |
| A, B, C | 3 | 1 | No |
| B, C, D | 2 | 2 | Yes |
| A, B, D, E | 2 | 2 | Yes |

Only four of the ten possible three-server sets qualify. They are A/C/D, A/C/E, B/C/D and B/C/E. C matters when exactly three machines are available. With four, A/B/D/E can meet both thresholds while C is offline. This is why a maintenance dashboard for the transition needs to show *which members* acknowledged an entry. A single count of reachable machines would make the first two rows look identical. Once the new-only configuration is committed, C/D/E supply the voting population and two of those three form a majority.[^joint]

## Timing affects availability

Short election timeouts may detect a stopped leader quickly, but ordinary delays can then cause unnecessary elections. Long timeouts reduce that sensitivity while making genuine failover slower. etcd's tuning documentation explicitly includes network latency and slow disks when discussing time parameters.[^tuning]

Measure the environment in which the cluster will run. A timeout copied from a paper or a local test is not a universal setting. Also distinguish a slow service from an unsafe one: a cluster can retain consistent committed history while repeatedly losing the conditions needed to make progress.

## Check your understanding

**Does the longest log always win an election?** No. Compare the last entry's term first, then its index if the terms match.

**Does a successful election make every entry on the new leader committed?** No. Election and commitment are separate steps; the current-term rule matters.

**Does a client timeout prove the operation failed?** No. It can mean the outcome is unknown to that client. Retries need deliberate semantics.

## Reading route

Read the paper's Figure 2 together with sections 5.2–5.4, then trace a failure in the example above. Read the dissertation's client-interaction chapter before designing an API. Compare [Paxos](/papers/paxos-made-simple/) to see another organization of the crash-fault problem, and [PBFT](/papers/practical-byzantine-fault-tolerance/) before assuming the same rules tolerate dishonest replicas.

[^paper]: Diego Ongaro and John Ousterhout, [*In Search of an Understandable Consensus Algorithm*, extended version](https://raft.github.io/raft.pdf), 2014, especially Figure 2 and sections 2 and 5.
[^thesis]: Diego Ongaro, [*Consensus: Bridging Theory and Practice*](https://ongardie.net/var/blurbs/pubs/dissertation.pdf), Stanford PhD dissertation, 2014, sections 3.6 and 6.3.
[^library]: etcd maintainers, [Raft library documentation](https://github.com/etcd-io/raft), read-only query modes, persistent-storage integration, and processing loop; accessed 3 December 2026.
[^api]: etcd maintainers, [etcd v3.6 API guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/), consistency modes, watches, and operation-completion semantics; accessed 3 December 2026.
[^publications]: Diego Ongaro, [publication notes](https://ongardie.net/pubs/), distinguishing the conference paper, extended version, and dissertation.
[^tuning]: etcd maintainers, [etcd v3.6 tuning guide](https://etcd.io/docs/v3.6/tuning/), time parameters and storage delays; accessed 3 December 2026.

[^joint]: Diego Ongaro and John Ousterhout, [*In Search of an Understandable Consensus Algorithm*, §6 and Figure 11](https://raft.github.io/raft.pdf#page=11). The table applies the separate-majorities rule during the joint configuration. Implementations using a different reconfiguration protocol have different transition rules.
