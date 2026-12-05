---
title: "Making reads correct in a replicated system"
subtitle: "From a committed log to linearizable responses, with ReadIndex, leases, retries, and fencing."
author: guillaume-lauzier
date: 2026-12-04 08:10:00 +0000
section: development
tags: [consensus, raft, linearizability, distributed-systems, api-design]
excerpt: "A consistent replicated log does not automatically make every read correct. Work through stale leaders, application lag, clock assumptions, retry identities, and the boundary between reading authority and using it."
license: CC-BY-SA-4.0
last_modified_at: 2026-12-04
math: true
---

{% include research-revision.html slug="making-reads-correct-in-a-replicated-system" %}

A replicated service can commit every write correctly and still answer a client from an obsolete view. The gap often sits in an optimization that looks harmless. A read does not change state, so an implementation returns whatever the local replica currently holds.

Whether that response is correct depends on the API's promise. A historical query may deliberately ask for old state. A dashboard may accept delayed information. A permission check may require a view consistent with every relevant operation that finished before the check began. Those are different contracts, even when they read the same key.

The examples below assume a correctly implemented crash-tolerant Raft service, reliable persistent state, and a fixed voter configuration. They are original teaching histories. Changes of membership, Byzantine behavior, and external side effects introduce additional obligations.

## Start with the client history

Herlihy and Wing define linearizability by relating concurrent operations to a legal sequential history that respects real-time precedence. If one operation returns before another is invoked, their order must be preserved. Overlapping operations can be ordered either way when the object's semantics permit it. Pending invocations require explicit treatment because some may already have taken effect.[^linearizability]

Consider a register initially containing `open`. The following history has no concurrent write after the first row.

| Event | Client-visible result | Consequence for a later read |
| --- | --- | --- |
| Client P writes `closed` | Success response arrives | The write has completed |
| P tells Q that the write completed | Q receives that message | Q can establish a real-time dependency |
| Q invokes a read | The service returns `open` | This history violates the register's linearizable contract |

Now move the read invocation earlier, so it overlaps the write. Returning `open` may be legal because the read can be placed before the write. “Latest value” is therefore incomplete shorthand. A read needs a legal position within its invocation-response interval, consistent with the rest of the history. It need not predict a write that finishes while the response travels back.

This test uses causal order established by client messages. Comparing loosely synchronized server timestamps is unnecessary. The important boundary is what completed before the next operation began.

## A safe log still needs a read protocol

Raft's client-interaction discussion identifies two hazards for reads that bypass the log. A newly elected leader may not yet know the full committed prefix. An isolated former leader may still believe it leads after another leader has been elected. The paper requires additional precautions before serving such reads.[^raft]

Imagine A, B, and C have applied `mode=open`. A leads in term 8, then loses contact with B and C. B becomes leader in term 9 and commits `mode=closed` with C. A client receives success from B and then reaches A through an old connection. A's local memory can still contain `open`.

A has not necessarily corrupted its log. Its local view is simply insufficient evidence for the new read. The response would expose a contradiction at the API boundary even if the write-replication mechanism preserved every committed entry.

Application lag is another boundary. A replica can know that log index 52 is committed while its state machine has applied only through index 49. Reading its in-memory map may omit the effect of entries 50–52. The relevant review follows the request through consensus, state application, and response construction. Looking only at the log's tail misses the last two steps.

Three common approaches address these obligations in different ways.

| Read approach | Evidence used before answering | Main cost or assumption |
| --- | --- | --- |
| Ordered read command | Read is committed and evaluated at its log position | A replicated log operation |
| ReadIndex-style barrier | Current-term commitment, fresh quorum confirmation, applied state | Communication and application catch-up |
| Lease-based read | Authority remains exclusive for a justified time interval | Clock and election assumptions |

The last two approaches still need a state-machine query that observes a coherent version. A race between applying a multi-field command and copying its result can undermine the API even after the consensus checks succeed.

## Follow the ReadIndex dependency chain

Ongaro's dissertation describes a read procedure that first establishes commitment of an entry in the leader's current term. For a read, it records the commit index, confirms leadership through a fresh heartbeat exchange with a majority, waits until its state machine has applied through that index, and evaluates the query. The recorded index is a lower bound on the state to read. A follower can obtain such a barrier from the leader and perform the application wait locally.[^readindex]

The ordering connects several facts. The current-term commitment establishes the committed prefix. The quorum exchange supplies a fresh authority check for the request. The application wait ensures the queried data includes the necessary prefix. Keep the index, leadership term, and quorum round connected throughout processing. A cached heartbeat acknowledgment from before the read cannot automatically justify a request that arrived afterward.

Consider a second original trace. The leader has satisfied the current-term requirement and captures index 52 for read R. During its quorum exchange, the application advances from 49 to 54. Once the barrier is established, R may query the coherent state at 54. It need not rewind to 52, provided the chosen snapshot remains compatible with R's interval and the service's other ordering rules.

If the application is still at 51, completing the quorum exchange has not completed the read. The missing step is application of entry 52. Instrument these waits separately. A slow read caused by application backlog calls for a different investigation from one caused by failure to contact a quorum.

Batching also needs a precise boundary. Suppose one barrier covers requests already received when its confirmation round begins. A later request arriving after that round cannot inherit the earlier evidence merely because the batch object remains in memory. Record which requests a barrier certifies and retire that association explicitly.

## A lease puts time into the safety argument

The versioned etcd Raft library distinguishes `ReadOnlySafe`, which communicates with a quorum, from `ReadOnlyLeaseBased`, which relies on a leader lease. Its documentation warns that unbounded clock drift can make lease reads unsafe and requires `CheckQuorum` for lease mode. Its `ReadState` API also makes request matching and application progress responsibilities explicit.[^raft-library]

Clock offset and clock rate deserve separate attention. Two clocks can display different wall times yet measure durations at acceptable rates. A timer can also advance too slowly, pause with a process, or resume in a way the lease proof did not model. “We use a monotonic clock” needs an accompanying account of these behaviors.

Here is an illustrative duration calculation, not a prescription for configuring any library. Suppose a quorum grants authority for local duration $$L$$, each relevant clock's rate is between $$1-\rho$$ and $$1+\rho$$ relative to real time, and the leader starts its timer before sending grant requests. No grant expires before $$L/(1+\rho)$$ real seconds have elapsed from that starting point. A slow leader clock can take $$D/(1-\rho)$$ real seconds to measure local duration $$D$$. A conservative condition is

$$
\frac{D}{1-\rho}<\frac{L}{1+\rho}.
$$

With $$L=1$$ second and an exaggerated $$\rho=0.01$$ for easy illustration, $$D$$ must be below $$0.980198\ldots$$ seconds before additional margins. Starting the timer again when delayed replies arrive would invalidate this reasoning. So would permitting another leader to obtain conflicting authority before the grants expire.

The calculation exposes the dependencies a real implementation must justify. It does not cover restart behavior, changes of membership, or timers that stop advancing during suspension. Lease duration, grant semantics, and election rules must be reviewed together.

## Retries need an operation identity

A client timeout leaves an ambiguous result. The server may have committed a command and lost the response. If the client retries an increment as a new command, the state can change twice even though the user intended one operation.

The RIFL paper addresses this boundary using unique RPC identifiers and durable completion records. The record must be stored atomically with the operation's effects, and retries must find it after migration or recovery. Reclaiming records also requires a protocol so a sufficiently late retry is not mistaken for new work.[^rifl]

For an original example, suppose request `(client-7, 41)` reserves the final available seat. Its success response is lost. The client retries using the same identity, and the service returns the recorded reservation. Generating `(client-7, 42)` would instead express a new request under this contract.

An identifier stored only in the first leader's memory is insufficient after failover. A completion record written separately from the reservation permits a crash between the two writes. The review should ask whether snapshots preserve the deduplication state and whether session expiry clearly ends the guarantee available to delayed clients.

Idempotence helps when repetition has the same effect, but the object's surrounding history still matters. A retried `set status=reserved` can overwrite a later completed `set status=cancelled`. Repeating identical bytes is not always harmless when another operation intervenes. An API must define whether a retry represents the original invocation or a new one.

## Reading ownership does not reserve the future

Even a correct read has a point-in-time meaning. A worker can read that it owns a resource, pause, and resume after ownership has changed. The earlier answer can remain linearizable while the worker's later action is unauthorized.

Chubby's paper describes sequencers carrying lock identity, mode, and generation information to resource servers. Those servers check the sequencer and reject inappropriate requests. This brings authority validation to the operation that uses the protected resource.[^chubby]

Consider a file service that durably records monotonically increasing authority epochs. Worker A receives epoch 18, then pauses. Worker B receives epoch 19 and establishes that epoch at the file service before using it. A's delayed write with epoch 18 must be rejected by that service, with the epoch check atomic with the protected effect.

The ordering of establishment matters. If the file service has never learned epoch 19, comparing A's request only against a remembered 18 does not reveal the transfer. A complete design must explain how the newer epoch becomes effective at each destination. The coordinator's decision alone cannot update a separate service by implication.

A fencing epoch also differs from a retry identifier. The epoch tells the receiver which authority generation may act. The request identifier tells it whether a particular operation has already happened. Some systems need both. Neither field helps if an alternate endpoint ignores it.

## Make the API contract visible

etcd's versioned API documentation offers a concrete example of an explicit choice. Range requests are linearizable by default. Setting `serializable` enables member-local reads that can return stale data. An explicit historical revision asks a different question again.[^etcd-api]

An application should choose the mode where it defines the operation's meaning. A monitoring view might tolerate an old value. An authorization decision might require current coordination and still need validation at the subsequent write. A bulk report might require one coherent historical snapshot instead of many individually fresh reads.

For review, draw a request history that crosses a leadership change, then add a delayed application step and a lost response. Identify what permits each response. Test histories with writes that complete before reads begin, overlapping operations, repeated request identifiers, and expired sessions. Preserve invocation and response information so a checker can compare the observed history with the object's sequential specification.

Try one final case. A follower obtains a valid barrier at index 90 but has applied only through 89. Its local value happens to match what a client expects. May it answer merely because this one value looks plausible?

The barrier protocol has not yet established the required state. A special proof that entry 90 cannot affect this query could justify a more selective scheme, but absent that proof the follower must apply through 90. Correctness concerns all allowed histories, including the one where the missing entry changes the answer.

The [Raft annotation](/papers/in-search-of-an-understandable-consensus-algorithm/) supplies the replication background. [Why consensus can be safe yet stop](/feed/why-consensus-can-be-safe-yet-stop) explains why a read may have to wait even while its implementation preserves safety. The [operator review briefing](/feed/on-the-wire-april-twenty-ninth) extends these checks to failover evidence and the authority of operational roles.

[^linearizability]: Maurice P. Herlihy and Jeannette M. Wing, [Linearizability](https://cs.brown.edu/people/mph/HerlihyW90/p463-herlihy.pdf), *ACM TOPLAS* 12(3), 1990, pp. 463–492. Section 2.2 defines histories, real-time precedence, and legal linearizations, including pending invocations.
[^raft]: Diego Ongaro and John Ousterhout, [In Search of an Understandable Consensus Algorithm, extended version](https://raft.github.io/raft.pdf), 2014. Section 8 explains stale-leader reads, commitment in the current term, and client retry handling.
[^readindex]: Diego Ongaro, [Consensus: Bridging Theory and Practice](https://ongardie.net/var/blurbs/pubs/dissertation.pdf), Stanford dissertation, 2014. Section 6.4, printed pp. 72–73, gives the read procedure and follower variant. Section 6.4.1 discusses lease timing.
[^raft-library]: etcd contributors, [`go.etcd.io/raft/v3` at v3.6.0](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0), especially `Config.ReadOnlyOption`, `ReadOnlyOption`, `ReadState`, and `Node.ReadIndex`. Consulted 4 December 2026. This is a versioned API reference, with no claim about a particular deployed configuration.
[^rifl]: Collin Lee, Seo Jin Park, Ankita Kejriwal, Satoshi Matsushita, and John Ousterhout, [Implementing Linearizability at Large Scale and Low Latency](https://web.stanford.edu/~ouster/cgi-bin/papers/rifl.pdf), *SOSP*, 2015. Sections 3–4 describe identifiers, atomic completion records, retry rendezvous, and record reclamation.
[^chubby]: Mike Burrows, [The Chubby Lock Service for Loosely-Coupled Distributed Systems](https://www.usenix.org/legacy/event/osdi06/tech/full_papers/burrows/burrows.pdf), *OSDI*, 2006. Section 2.4 explains delayed requests and sequencers. Section 2.6 describes checking them at the recipient.
[^etcd-api]: etcd contributors, [etcd API, v3.6 documentation](https://etcd.io/docs/v3.6/learning/api/), Range request fields `serializable` and `revision`. Consulted 4 December 2026. The document's member-local mode does not itself supply a numeric staleness bound.
