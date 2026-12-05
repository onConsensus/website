---
title: "Practical Byzantine Fault Tolerance"
slug: practical-byzantine-fault-tolerance
paper_authors: ["Miguel Castro", "Barbara Liskov"]
venue: "3rd Symposium on Operating Systems Design and Implementation (OSDI '99)"
year: 1999
paper_url: "https://css.csail.mit.edu/6.824/2014/papers/castro-practicalbft.pdf"
pdf_url: "https://css.csail.mit.edu/6.824/2014/papers/castro-practicalbft.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-05
deck: "A guide to agreement when replicas can lie: authenticated messages, quorum evidence, and preserving history across leadership changes."
key_results:
  - "The standard configuration uses $$3f+1$$ replicas to tolerate up to $$f$$ Byzantine faults under its stated model."
  - "Pre-prepare, prepare, and commit establish an order that remains safe across changes of primary."
  - "Safety survives arbitrary delay; eventual progress still requires sufficiently timely communication."
  - "The paper demonstrates a working replicated service; its performance measurements describe that experiment, not a universal overhead."
tags: [consensus, bft, byzantine, replication, classical]
math: true
last_modified_at: 2026-12-06
corrections:
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
---

{% include research-revision.html slug="practical-byzantine-fault-tolerance" %}

## Why crashes are not the whole problem

A crashed server stops answering. A faulty server can do something more confusing: approve a request for one peer, deny it to another, or invent a response. The name **Byzantine fault** covers arbitrary behavior, including this inconsistency. The foundational Byzantine Generals paper predates PBFT and explains why the communication and authentication model changes what agreement can guarantee.[^generals]

PBFT asks how a replicated service can remain correct when some replicas behave this way. Its contribution is a concrete protocol and implementation, with optimizations evaluated through a replicated file service. “Practical” should be read in that historical experimental context, not as a claim that Byzantine replication is inexpensive for every workload.[^pbft]

For a running example, imagine a shared booking service operated by four organizations. Each replica holds the same reservation state. One organization might become compromised. A client should not receive a false booking result simply because it contacted that organization first.

## Define the model before counting votes

A **replica** is one service copy. A **primary** proposes the order of client requests. A **view** identifies a period with a particular primary. A **certificate** is a collection of authenticated messages supporting a protocol fact; it is evidence to check, not an assertion to trust.[^hotstuff]

The standard configuration has $$n=3f+1$$ replicas and assumes at most $$f$$ are Byzantine. Replica identities and authentication credentials are established: PBFT does not decide who may create a voting identity. Correct replicas must execute a deterministic service, so equal state and ordered inputs produce equal outputs.[^recovery][^state-machine]

Authentication prevents an adversary from impersonating a correct participant under the cryptographic assumptions. It cannot stop an authorized faulty participant from sending contradictory messages in its own name.[^generals] Nor does counting four identities prove four independent failure domains. If one operator controls three keys, the assumed one-fault limit is already a questionable description of that deployment.

## Why the quorum contains three out of four

Here is the arithmetic, using two sets of size $$2f+1$$ within a population of $$3f+1$$:

$$
|Q_1\cap Q_2|\geq (2f+1)+(2f+1)-(3f+1)=f+1.
$$

Their overlap therefore contains at least one correct replica when at most $$f$$ are faulty. This is the useful property: conflicting evidence cannot rely entirely on dishonest overlap. The protocol must also specify which messages correct replicas may send; set arithmetic alone does not make a consensus algorithm.[^hotstuff]

For four replicas A, B, C, and D with one possible fault, consider quorums `{A,B,C}` and `{B,C,D}`. Their shared members are B and C. Even if B is dishonest, C remains a correct witness. Compare that with sets of only two: `{A,B}` and `{C,D}` share nobody. Requiring three also leaves room for one silent replica, because the other three can communicate without it.

These numbers are specific to this model. Earlier work already distinguished systems with different timing and authentication assumptions. PBFT did not establish a universal rule that every conceivable Byzantine protocol must always use exactly this threshold.[^generals][^partial]

## Follow a booking through the normal path

The original protocol's three stages establish an assignment, supporting evidence, and commitment:[^pbft]

| Stage | Evidence being established |
| --- | --- |
| Pre-prepare | The primary assigns a request digest to a sequence number in the current view. |
| Prepare | Backups exchange matching evidence about that assignment. |
| Commit | Replicas establish sufficient support to preserve the order across views. |

In the four-replica example, a backup becomes prepared after receiving the request, the primary's matching pre-prepare, and two matching prepares from different backups, including its own where applicable. It commits locally after being prepared and obtaining three matching commits. It executes requests in sequence order. A client normally waits for two matching replies from different replicas: at least one must be correct.[^pbft]

Now suppose D lies to the client and reports that a rejected reservation succeeded. One reply is insufficient. If A, B, and C agree on the correct outcome, D cannot manufacture a second identity's authenticated reply. The client-side rule is part of the service's protection, rather than an optional convenience.

This example assumes the application itself checks that a seat is available. Consensus orders requests; it cannot repair a deterministic application bug that causes every correct replica to allocate the same seat twice.

## What happens when the primary is faulty?

A stalled or equivocating primary can trigger a **view change**. The replacement must recover evidence about earlier requests and checkpoints. It cannot simply start assigning sequence numbers from scratch. Otherwise an already completed booking could disappear when leadership changes.[^recovery]

A **checkpoint** summarizes service state after an agreed prefix of requests. A lagging replica needs authenticated evidence that the recovered state is appropriate. Checkpoints allow old protocol records to be discarded without treating one server's unaudited snapshot as authoritative. The extended work also studies proactive recovery: periodically refreshing replicas so compromise does not accumulate indefinitely, subject to a bounded number of compromised replicas within the recovery window.[^recovery]

The practical question is therefore broader than “can the system elect another primary?” Ask which history the replacement must preserve, how it proves that history, and how a recovering member obtains trustworthy state.

## Safety and liveness during a partition

**Safety** means correct participants do not complete incompatible histories. **Liveness** means requests eventually complete. A useful timing model is **partial synchrony**: communication can be unpredictable for a period, but eventually sufficiently useful delay bounds apply. Dwork, Lynch, and Stockmeyer formalized versions with unknown bounds or bounds that begin holding after an unknown time.[^partial]

For the example, split four replicas into two isolated pairs. Neither side has three responses. Waiting is the expected outcome. If an application requires both sides to continue independently accepting the last seat, it is asking for a different consistency contract.

Restored communication and an effective view-change mechanism can permit progress again. “Safe during delay” does not mean “available during every delay.” The original paper explicitly separates its timing-independent safety argument from the timing conditions needed for liveness.[^pbft]

## Costs, descendants, and boundaries

Exchanging prepare and commit messages among replicas creates substantial communication as the group grows. Later protocols reconsider both the normal path and leadership replacement. HotStuff, for example, targets linear communication and responsiveness after the network becomes synchronous, using a different structure for quorum evidence and view changes.[^hotstuff] That is a specific design comparison, not a claim that every later BFT protocol is interchangeable.

### How can one benchmark show both 3% and 26% overhead?

Castro and Liskov timed the Andrew file-system benchmark, a five-phase workload that includes copying a source tree and compiling it. The same replicated file system, BFS-strict, completed the workload in a mean of 64.48 seconds. Tables 2 and 3 of the paper compare that one result to two different baselines. Each mean covers ten runs.[^andrew]

| Baseline | Mean elapsed time | Extra time for BFS-strict |
| --- | ---: | ---: |
| Digital Unix NFS V2 (NFS-std) | 62.52 seconds | 1.96 seconds, or 3.1% |
| Authors' file system with replication disabled (BFS-nr) | 51.07 seconds | 13.41 seconds, or 26.3% |

A team deciding whether it could replace the existing NFS server would care about the first comparison. A team investigating the cost within the authors' implementation would start with the second and examine the durability contract. BFS-nr could reply before its modified state reached disk. Its lower time came with a weaker acknowledgment. Neither comparison measured a view change or state transfer. Quoting the runtime with its baseline and workload makes the original result usable for both decisions.[^andrew]

For system design, list authentication, state transfer, recovery, and client behavior alongside application execution and network placement before drawing conclusions from a historical benchmark. PBFT protects agreement within an authenticated group. It does not itself provide open membership or a governance process for replacing operators. Those are additional design questions; calling a system “BFT” does not answer them.

## Recovering from a checkpoint

PBFT's checkpoint mechanism makes recovery evidence explicit. Section 4.3 describes a stable checkpoint supported by matching messages from $$2f+1$$ distinct replicas. Those messages bind a sequence number to a state digest. The stable checkpoint permits removal of older protocol messages and advances the range of sequence numbers a replica accepts.[^pbft]

Consider a hypothetical four-replica service with at most one Byzantine member. Replica A is recovering. It receives three earlier authenticated checkpoint messages from A, B, and C, including its own message relayed back to it. Each identifies sequence number 200 and digest `H`. It also receives snapshot bytes from D. The questions are different at each step.

| Check | What it establishes in this example |
| --- | --- |
| A, B, and C are distinct eligible members | The evidence contains three legitimate identities. |
| Their authenticated messages agree on 200 and `H` | The certificate supports one checkpoint. |
| The received snapshot hashes to `H` | These bytes match the certified state digest, under the hash assumption. |
| Later requests are recovered and applied in order | The replica can advance beyond the checkpoint. |

Suppose D changes a booking in the snapshot before sending it. The digest check should fail. D's possession of a valid network identity does not make arbitrary supplied bytes match `H`. Conversely, a valid certificate received from an untrusted relay can still be useful when its constituent messages and membership are checked correctly. The relay and the signers play different roles.

Now suppose all checks succeed, but the live service has already executed through sequence 240. The checkpoint establishes a coherent state at 200. It does not establish that 200 is the latest available state, that requests 201–240 were rejected, or that the recovering replica is ready to answer every client query. A progress indicator should expose that remaining catch-up work.

The example suggests several recovery exercises. Supply bytes with the right length but a different digest. Repeat one signer's message three times. Mix messages for sequence 200 with a message for 201. Offer an older, internally valid checkpoint while withholding the later log. These cases probe different properties, so a single “snapshot download succeeded” result would hide useful information.

There is an application question as well. Imagine the service remembers a client's completed request to avoid repeating a charge. A snapshot design that restores the booking table but omits that remembered request can expose the customer to a duplicate effect after recovery. This is a hypothetical application defect, not a claimed omission in PBFT. Inventory, permissions, request records, and other replicated state need a consistent boundary.

The operational goal is to make each transition explainable. A replica can possess authenticated evidence, finish downloading matching bytes, restore an agreed prefix, and still be catching up. Treating those as separate states helps an operator locate a failure without declaring the consensus protocol broken merely because recovery is incomplete. For a closer examination of signed evidence, continue to [what a quorum certificate proves](/feed/what-a-quorum-certificate-proves).

## Check your understanding

**Why not trust one signed reply?** A faulty replica can sign its own lie. With one allowed fault, two matching replies ensure at least one came from a correct replica.

**Does a new primary get to erase uncertain history?** No. It must follow the view-change rules and preserve the evidence required by earlier progress.

**Do three matching votes make any four-server system safe?** No. Authentication, fault bounds, message rules, application behavior, and transitions between views all matter.

## Reading route

Read sections 2–3 of the original paper before section 4's protocol. Draw the four-replica example and count distinct senders at each stage. Then read the recovery extension. Compare [Paxos](/papers/paxos-made-simple/) for a crash-fault model and [Bitcoin](/papers/bitcoin-a-peer-to-peer-electronic-cash-system/) for participation weighted by computational work.

[^pbft]: Miguel Castro and Barbara Liskov, [*Practical Byzantine Fault Tolerance*](https://css.csail.mit.edu/6.824/2014/papers/castro-practicalbft.pdf), OSDI 1999, especially sections 2–4, with checkpoints and recovery in sections 4.3–4.4. MIT-hosted copy of the original paper.
[^generals]: Leslie Lamport, Robert Shostak, and Marshall Pease, [*The Byzantine Generals Problem*](https://lamport.azurewebsites.net/pubs/byz.pdf), 1982.
[^state-machine]: Fred B. Schneider, [*Implementing Fault-Tolerant Services Using the State Machine Approach: A Tutorial*](https://www.cs.cornell.edu/fbs/publications/SMSurvey.pdf), 1990.
[^partial]: Cynthia Dwork, Nancy Lynch, and Larry Stockmeyer, [*Consensus in the Presence of Partial Synchrony*](https://groups.csail.mit.edu/tds/papers/Lynch/jacm88.pdf), 1988. The timing model is background for understanding progress, not a claim that every PBFT timeout detail is identical to this paper's protocols.
[^recovery]: Miguel Castro and Barbara Liskov, [*Practical Byzantine Fault Tolerance and Proactive Recovery*](https://pages.cs.wisc.edu/~remzi/Classes/739/Papers/p398-castro.pdf), ACM Transactions on Computer Systems 20(4), 2002.
[^hotstuff]: Maofan Yin and colleagues, [*HotStuff: BFT Consensus in the Lens of Blockchain*](https://arxiv.org/abs/1803.05069), 2019 version, model, quorum certificates, and comparison with PBFT.

[^andrew]: Miguel Castro and Barbara Liskov, [*Practical Byzantine Fault Tolerance*, §7.3, Tables 2–3](https://css.csail.mit.edu/6.824/2014/papers/castro-practicalbft.pdf#page=12). Percentages here use the published total times and each row's own baseline, rounded to one decimal place.
