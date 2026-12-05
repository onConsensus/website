---
title: "What a Quorum Certificate Proves"
subtitle: "Follow seven replicas through quorum intersection, conflicting rounds, signature checks, and the rules that turn votes into commitment."
author: guillaume-lauzier
date: 2026-12-04 08:30:00 +0000
last_modified_at: 2026-12-04
section: research
tags: [consensus, bft, quorum-certificates, hotstuff, signatures]
excerpt: "A certificate proves that a qualifying set supported a particular statement. Its meaning depends on membership, signed fields, protocol phase, locking rules, and the evidence preserved across leader changes."
license: CC-BY-SA-4.0
math: true
---

{% include research-revision.html slug="what-a-quorum-certificate-proves" %}

A quorum certificate packages authenticated support for a protocol statement. Reading one properly means identifying the statement, the authorized voters, the required threshold, and the rule that gives the certificate its effect. A valid signature can support a proposal, a lock, a checkpoint, or a final decision. Those are different claims.

This distinction matters when software displays a block as finalized or a bridge accepts an external state update. The verifier has to establish the protocol's actual decision condition. A certificate with impressive cryptography can be perfectly valid evidence for an earlier phase.

The running example below is hypothetical. Seven equally weighted replicas participate, at most two may behave arbitrarily, and authenticated votes cannot be forged under another correct replica's identity. These are assumptions to examine, including how identities and keys are established. The [PBFT reading guide](/papers/practical-byzantine-fault-tolerance/) introduces that fault model.[^pbft]

## Derive the threshold before trusting it

For the familiar fixed configuration with $$n=3f+1$$ replicas, take a quorum of $$2f+1$$. Two such quorums have an intersection of at least

$$
|Q_1\cap Q_2|\geq |Q_1|+|Q_2|-n
=2(2f+1)-(3f+1)=f+1.
$$

If at most f replicas are faulty, the intersection contains at least one correct replica. The intersection can contain faulty replicas too. Correctness does not follow from shared membership alone. It follows when the shared correct participant obeys a rule that makes the two alleged outcomes incompatible.

Set f to two. There are seven replicas, A through G, and each quorum contains five. Let the first quorum be `A, B, C, D, E` and the second `C, D, E, F, G`. Their intersection is C, D, E. Even if C and D are faulty, E remains correct.

| Set in the example | Members | What its size establishes |
| --- | --- | --- |
| First quorum | A, B, C, D, E | Five supporting identities |
| Second quorum | C, D, E, F, G | Five supporting identities |
| Intersection | C, D, E | Three shared identities |
| Maximum faulty subset | C, D | At least E in the intersection is correct |

Five votes also leave room for two silent replicas. The other five can form a quorum if they communicate and follow the protocol. With only four votes per certificate, however, sets `A, B, C, D` and `D, E, F, G` overlap solely at D. A faulty D could support both outcomes without any correct replica voting twice.

The arithmetic assumes equal voting weight. A stake-weighted protocol needs an intersection argument over weight and an explicit bound on faulty weight. Seven addresses with unequal influence cannot be analyzed by counting five signatures.

## A one-round argument does not settle later rounds

Suppose a toy protocol allows a correct replica to vote for at most one value per round. In round 10, A, B, C, D, and E sign X. A certificate for X exists. A conflicting round-10 certificate for Y would require a shared correct voter to violate that one-vote rule.

Now move to round 11. C, D, E, F, and G sign Y. E has signed once in each round, so the toy rule permits both certificates. If the toy protocol declares every certificate final, it has allowed conflicting final decisions without E breaking its stated rule.

This example deliberately omits the mechanism that a real protocol needs. A round number distinguishes votes but does not say which later votes are safe. The intersection proof must connect correct behavior across rounds.

A lock records an obligation that survives a change of leader. A view-change procedure brings evidence of earlier progress into the next leader's proposal. A protocol also needs a justified way to move beyond tentative choices, or conflicting partial progress can leave honest replicas unable to cooperate. The precise lock, unlocking, and decision rules must be read together.

PBFT's view-change messages carry checkpoint and prepared-request evidence. The new primary uses that evidence to construct assignments that backups validate. A collection of leader-replacement votes therefore has a different role from the normal-path commit evidence.[^pbft]

For the toy example, ask what E must retain after supporting X, what evidence a replacement leader must gather, and what would authorize E to support Y. “The next leader is honest” leaves those questions unanswered. An honest leader can be missing information that another correct replica already possesses.

## Verify the statement that was actually signed

Authentication establishes a relationship between a key and specific bytes. A verifier must also interpret those bytes under the same protocol rules as the signer. The CometBFT signing specification provides a concrete example of canonical vote fields covering message type, height, round, block identity, timestamp, and chain identity. It also specifies signer state used to prevent conflicting signatures.[^signing]

The following table is a review aid. Particular protocols encode context differently, sometimes through a signed object digest or the verification key itself. Every required distinction needs an unambiguous binding somewhere in the verification procedure.

| Context to establish | Example of a mistake to exclude |
| --- | --- |
| Protocol and network | Accepting a test-network vote as production authority |
| Configuration or epoch | Counting a removed member under the current threshold |
| Position or height | Reusing support for one log position at another |
| Round or view | Mixing votes from separate attempts into one certificate |
| Phase or message type | Relabeling proposal support as commitment |
| Value and its ancestry | Certifying one digest while executing different bytes |
| Signer identity and weight | Counting one key repeatedly as distinct voters |
| Canonical encoding | Parsing the signed bytes differently on two implementations |

Imagine a verifier that checks five signatures over only a block digest. Its caller supplies the height and phase separately. The signatures might verify, yet the caller could label the same bytes as both an initial vote and a final vote. The missing phase binding makes the application's interpretation stronger than the signed statement.

A configuration mismatch is equally serious. Five valid signatures from yesterday's seven-member committee do not automatically form a quorum for today's committee. The verifier needs the authorized membership associated with that certificate and the transition evidence connecting it to the history being checked. The [membership guide](/feed/changing-membership-without-losing-agreement) develops this problem.

## Check the decision rule for the named protocol

In Basic HotStuff, a prepare QC and a commit QC have different effects. The decide phase carries the commit QC. Chained HotStuff pipelines phases and uses a specified three-chain relationship to commit an ancestor. Possessing an arbitrary QC does not satisfy either decision rule.[^hotstuff]

An application review should therefore contain one complete acceptance trace. Identify the object being accepted, the certificate types checked, and the exact relationship among any parent or justification links. Then point to the implementation branch that marks the object committed. A count of valid signatures cannot replace that trace.

CometBFT's documented Tendermint-style process distinguishes prevotes from precommits and bases its commit step on more than two-thirds precommit support for a block. Its terminology and state machine should be interpreted on their own terms.[^consensus]

Protocol names also cover evolving families. HotStuff-2 presents a two-phase design with its own argument for responsiveness and communication costs.[^hotstuff2] Applying the original three-chain rule to it, or deleting a phase from the original protocol without adopting the replacement rules, would mix incompatible descriptions.

For our seven-replica example, “five signatures” is only the beginning of a report. A useful report says which five authorized identities supported which bytes, in which phase and view, and why that evidence satisfies the decision rule for the selected version.

## Compression changes the evidence available to an observer

A certificate can contain individual signatures, an aggregate of signatures, or a threshold signature produced from shares. These encodings need different verification inputs. With individual signatures, a reviewer can inspect each claimed signer. An aggregate usually requires the signer set or corresponding public keys. A threshold signature can verify against one group key without publicly naming the participants that supplied shares.

The HotStuff paper's theoretical construction uses threshold signatures with a threshold of $$2f+1$$.[^hotstuff] The group key and threshold setup are therefore part of the trust boundary. A public key advertised as belonging to a committee does not by itself demonstrate how its secret material was distributed.

For ordinary BLS aggregation, the CFRG's version-07 draft distinguishes schemes with different protections against rogue public keys. Its proof-of-possession scheme requires validated possession proofs for the relevant verification operations. This is a cryptographic prerequisite, alongside the application's separate membership and quorum checks.[^bls]

Suppose an incident reviewer receives two contradictory threshold signatures and a committee list. The signatures may establish that the required signing capability was exercised on both statements under the setup assumptions. They need not reveal which replicas contributed. A signer bitmap supplied afterward is useful only if its relationship to the signature is authenticated or otherwise verifiable.

If individual accountability is a requirement, decide which partial votes, signed messages, or participation records must be retained and by whom. Retention should follow the protocol's evidence rules and threat model. It is a separate design decision from producing a compact certificate for fast verification.

Likewise, two certificates at different rounds are not automatically an accusation against every shared signer. The reviewer must determine whether that protocol allowed the later vote. The toy counterexample showed why round-specific signatures and a complete safety rule are different pieces of evidence.

## Put the communication claim inside its conditions

HotStuff's linear communication result counts authenticators and assumes threshold signatures. After network stabilization, a designated correct leader can drive a decision with linear communication, including leader replacement. A stable correct leader is one favorable case. Repeated faulty leaders can produce a quadratic total in the stated worst case. Payload distribution, state transfer, and every implementation's total byte count are broader questions.[^hotstuff]

The timing condition has substance. Dwork, Lynch, and Stockmeyer's partial-synchrony models distinguish unknown delay bounds from known bounds that begin holding only after an unknown time. Such assumptions can support eventual progress without giving an operator a deadline for when instability ends.[^partial]

For a hypothetical capacity comparison, keep the workload fixed and record both control evidence and application bytes. A 1 MB proposal sent to many recipients can dominate a small certificate's size. Changing from individual signatures to a compact certificate may reduce control traffic while leaving payload replication and execution as the principal bottlenecks.

Availability also remains conditional. If only four of our seven replicas can communicate, none can obtain the required five votes. A timeout can trigger another attempt or leader, but it cannot create a fifth authorized response. Lowering the threshold would require a new argument about the allowed failures.

## Check your understanding

**Two five-vote certificates overlap in three replicas. Does that prove both cannot exist?** Only when the certificates assert incompatible statements under rules that at least one correct shared replica must obey. Different phases, rounds, or values on the same permitted branch may produce compatible certificates.

**Can five signatures from one operator satisfy the arithmetic?** Five authorized identities may satisfy an equal-weight threshold. If the operator controls enough keys to exceed the assumed faulty bound, the deployment has lost the premise that makes the safety argument useful.

**Does a verified QC establish that every replica has executed the block?** No. Certificate verification, protocol commitment, payload possession, and application execution are separate events. An integration needs to specify which event authorizes its own action.

Try reviewing a fictional explorer entry that says “finalized, five signatures.” Write the unanswered fields from the verification table, then identify the additional evidence its commit rule requires. That exercise turns a reassuring label into a claim another person can check. The [protocol-reading guide](/feed/against-the-protocol-as-literature) offers a broader method for reviewing such claims.

[^pbft]: Miguel Castro and Barbara Liskov, [Practical Byzantine Fault Tolerance](https://static.usenix.org/publications/library/proceedings/osdi99/full_papers/castro/castro_html/castro.html), 1999, §§2–4, especially [§4.4, View Changes](https://static.usenix.org/publications/library/proceedings/osdi99/full_papers/castro/castro_html/node4.html).
[^signing]: CometBFT, [Signing specification](https://github.com/cometbft/cometbft/blob/main/spec/consensus/signing.md), “Votes,” “ChainID,” and “Double Signing.” Repository documentation consulted 4 December 2026.
[^hotstuff]: Maofan Yin et al., [HotStuff, version 6](https://arxiv.org/html/1803.05069v6), 2019, §§3–5, including “Complexity measure,” “Phases,” and the chained decision rule.
[^consensus]: CometBFT, [Consensus specification](https://github.com/cometbft/cometbft/blob/main/spec/consensus/consensus.md), “State Machine Overview” and “State Machine Diagram.” Repository documentation consulted 4 December 2026.
[^hotstuff2]: Dahlia Malkhi and Kartik Nayak, [HotStuff-2](https://eprint.iacr.org/2023/397), Cryptology ePrint 2023/397, abstract. This is a distinct protocol variant.
[^bls]: Dan Boneh et al., [BLS Signatures, draft-irtf-cfrg-bls-signature-07](https://datatracker.ietf.org/doc/html/draft-irtf-cfrg-bls-signature-07), July 2026, §§1.3, 3.3, and 3.3.4. An Internet-Draft and work in progress.
[^partial]: Cynthia Dwork, Nancy Lynch, and Larry Stockmeyer, [Consensus in the Presence of Partial Synchrony](https://groups.csail.mit.edu/tds/papers/Lynch/jacm88.pdf), *JACM* 35(2), 1988, abstract and §2.
