---
title: "Why a PBFT Client Can Accept Three Replies from Seven Replicas"
subtitle: "A reservation trace distinguishes prepared evidence, local commitment and the smaller reply threshold that reaches the client."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["pbft", "byzantine-fault-tolerance", "client-evidence", "view-change"]
excerpt: "A reservation trace distinguishes prepared evidence, local commitment and the smaller reply threshold that reaches the client."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A client reserves the last available slot in a replicated booking service. Seven servers participate, and the design permits at most two to behave arbitrarily. The client receives three authenticated replies saying that the reservation succeeded. Why is three sufficient when the replicas need five commit messages?

The answer depends on the work behind a correct reply. In the ordinary, unoptimized PBFT execution path, a correct replica replies after establishing local commitment and executing the operation in sequence. The client's smaller threshold ensures that at least one of its matching replies comes from such a replica.[^proof] It does not replace the replica protocol with a three-vote decision rule.

The following trace is an original teaching example for the base protocol described by Castro and Liskov in 1999. It excludes tentative-execution and read-only optimizations, which require their own acceptance rules. The service and message schedule are hypothetical.

## Give every piece of evidence a precise meaning

Name the replicas R0 through R6. R0 is the current primary; R5 and R6 are Byzantine. The remaining replicas follow the protocol. The request has a unique client identity and timestamp, and all replicas use the same deterministic reservation logic. Sequence number 80 is already executed; the proposed reservation occupies number 81 in view 0.

For a fault bound **f = 2**, the normal-path evidence requirements are as follows.[^original]

| Stage | Evidence at the observer | Count for this example |
|---|---|---:|
| Prepared at a replica | Request, primary's pre-prepare and matching prepares from distinct backups | One pre-prepare plus 4 prepares |
| Committed-local at a replica | Prepared, plus matching commits from distinct replicas | 5 commits, possibly including its own |
| Executed at a replica | Committed-local and all preceding sequence numbers executed | A state transition, not another vote threshold |
| Accepted by the client | Authenticated replies from distinct replicas matching its request timestamp and result | 3 replies |

The pre-prepare and prepare evidence binds a view, sequence number and request digest. In the base protocol, the primary sends the pre-prepare; backups send prepares. A backup's own prepare can be among the four it records. Copying one replica's message into four network packets still contributes one sender.

Suppose R1 holds R0's pre-prepare and prepares from R1, R2, R5 and R6. R1 is prepared. However, the two malicious backups can send their prepares without following the rest of the protocol, and R2 may not yet have received enough prepares to become prepared itself. The evidence at R1 does not imply that four other replicas have reached the same local stage.

That distinction explains why treating “prepared” as a customer-visible success condition is unsafe reasoning. The observer possesses a particular collection of messages. The protocol must establish stronger facts before an execution result becomes available.

## Follow the five commits to three correct prepared replicas

Allow further messages to arrive so that R1, R2 and R3 each become prepared for the same reservation. They send commits. The Byzantine replicas also send matching commits, and R1 receives the set **{R1, R2, R3, R5, R6}**.

Five distinct commit senders minus at most two Byzantine senders leaves at least three correct senders. Each correct sender emitted its commit only after becoming prepared. Consequently, at least **f + 1 = 3** correct replicas have prepared the request. PBFT calls this a global *committed* condition; *committed-local* additionally describes the evidence available to a particular replica.[^authentication]

In this schedule, R1 has five commits and is committed-local. R2 and R3 need not yet have collected five commits themselves. Knowing that three correct replicas were prepared is different from knowing that three correct replicas have executed. Delivery can remain uneven without changing the meaning of R1's certificate.

Because R1 has executed number 80, it can now execute 81. If number 80 were unresolved, the five commits for 81 would not permit R1 to skip it. Here the reservation consumes the last slot, so R1 records success and stores the corresponding reply for the client's request identifier.

## The three replies borrow strength from correct execution

Imagine R5 and R6 first send the client an invented result: “reservation rejected.” Two messages cannot satisfy the client's threshold. Repeating either message, or signing multiple versions under the same replica identity, does not produce a third distinct replica.

Now suppose both malicious replicas instead copy the actual success result, and R1's valid success reply arrives. The client has three matching replies from R1, R5 and R6. Only one is necessarily honest, but that is sufficient: a correct replica has executed the operation through the stronger internal protocol.

The arithmetic is **3 − 2 = 1**, but the justification also needs authenticated membership and the rule governing correct replies. Three unauthenticated packets prove nothing about three replicas. Three authentic replies about different request timestamps do not establish a result for this reservation either.

The formal correctness report models authenticated operations and proves safety for the unoptimized algorithm; it explicitly does not prove liveness.[^proof] For this example, its scope is a useful reminder that accepting a result and eventually receiving enough evidence are different claims.

A client timeout leaves the reservation uncertain. The customer may have lost the response after R1 executed successfully. Retrying the same request identifier allows the service to recognize the retry. Creating a fresh reservation identifier merely because the first call timed out would ask the application to process another operation. Exactly-once handling therefore depends on preserving the protocol's client request identity across retransmissions.

## A new primary must carry the evidence forward

Suppose messages from the primary are delayed after R1 commits locally, while the client still lacks three replies. A view change may follow. A new view cannot erase slot 81 merely because its new primary has not seen the reservation.

The base view-change mechanism collects **2f + 1** view-change messages, including the new primary's own. These carry checkpoint evidence and prepared-request evidence above the checkpoint. The new-view construction retains the required requests; backups validate it before proceeding.[^proof]

Our committed set contains three correct prepared replicas, **{R1, R2, R3}**. Any five-member view-change set selected from seven intersects that set, because **3 + 5 − 7 = 1**. For example, **{R1, R2, R4, R5, R6}** includes R1 and R2. Avoiding all three correct prepared replicas would leave only R0, R4, R5 and R6: four participants, too few.

This is why the protocol preserves prepared evidence during a view change. R1 can supply information that the new primary lacks. A stable checkpoint covering 81 can supersede the older messages, but only with the protocol's checkpoint evidence and corresponding state. Deleting the prepare records just because a process has voted to change views would discard the very information needed to constrain its successor.

The intersection calculation is necessary evidence for this trace, not a complete proof of PBFT. Full correctness also depends on valid message checks, selection across successive views, checkpoint handling and deterministic execution. The formal report supplies invariants and a simulation argument for the specified base algorithm.[^proof]

## Authentication changes who can verify an artifact

Castro and Liskov also described replacing normal-operation public-key signatures with vectors of message authentication codes. Their authentication paper explicitly addresses the difficulty of convincing a third party that a MAC-authenticated message is genuine.[^authentication]

For the booking service, a reply that the intended client can verify is not automatically a public receipt that an unrelated auditor can verify. The deployment must decide whether its audit workflow requires transferable signatures, access to trusted service records or another evidence mechanism. This choice should be explicit before a support team promises customers that an exported message bundle independently proves a reservation.

Authentication also cannot fix a mismatch between request bytes and application meaning. The client must bind its evidence to the intended service and operation, and every replica must interpret that operation consistently. A valid signature on the wrong service's message does not reserve this service's slot.

## Availability still needs a functioning network

PBFT's safety tolerates arbitrary message delay within its fault and authentication assumptions. Progress needs additional timing and delivery conditions: correct processes must eventually communicate well enough for the protocol's timers and view changes to complete.[^original] A partition cannot be resolved merely by naming a new primary.

For this seven-replica service, five correct replicas remain when the two faulty replicas withhold everything. They can supply the needed internal messages once communication permits. A partition containing only four replicas lacks that capacity. The client should see a pending operation, not a fabricated completion.

Long-running services also need a fault model that covers recovery over time. The later PBFT work on proactive recovery bounds faults within a vulnerability window; its lifetime guarantee is conditional on that bound, rather than unlimited simultaneous compromise.[^recovery]

The booking team's acceptance check can now be stated precisely: three matching, authenticated client replies suffice on this base execution path because at least one came from a replica that completed the stronger ordering and execution procedure. That chain of evidence is what makes the smaller client threshold meaningful.

[^original]: Miguel Castro and Barbara Liskov, [“Practical Byzantine Fault Tolerance”](https://www.cs.cmu.edu/~gibbons/15-712/papers/castro99.pdf), OSDI 1999, §§3–4.4. Counts and predicates here refer to the unoptimized normal path in §4, with **n = 3f + 1**.
[^proof]: Miguel Castro and Barbara Liskov, [“A Correctness Proof for a Practical Byzantine-Fault-Tolerant Replication Algorithm”](https://www.microsoft.com/en-us/research/wp-content/uploads/2017/01/tm590.pdf), June 1999, introduction, protocol specification and safety proof. The PDF identifies itself as MIT/LCS/TM-590 and states that its proof covers safety, not liveness.
[^authentication]: Miguel Castro and Barbara Liskov, [“Authenticated Byzantine Fault Tolerance Without Public-Key Cryptography”](https://publications.csail.mit.edu/lcs/pubs/pdf/MIT-LCS-TM-595.pdf), June 1999, §4.2 on committed predicates and §5 on authentication. The PDF's title page identifies the memo as MIT/LCS/TM-589 despite the different filename in this MIT archive URL.
[^recovery]: Miguel Castro and Barbara Liskov, [“Practical Byzantine Fault Tolerance and Proactive Recovery”](https://www.microsoft.com/en-us/research/publication/practical-byzantine-fault-tolerance-proactive-recovery/), *ACM Transactions on Computer Systems* 20(4), November 2002, pp. 398–461, [DOI 10.1145/571637.571640](https://doi.org/10.1145/571637.571640). The vulnerability-window qualification belongs to its proactive recovery model.
