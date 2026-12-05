---
title: "On the Wire: Five Questions for Protocol Operators"
subtitle: "A research briefing on failover, voting, cryptographic libraries, emergency powers, and reproducible builds."
author: guillaume-lauzier
date: 2026-04-29 17:30:00 +0000
section: dispatches
tags: [link-blog, on-the-wire]
excerpt: "Five practical ways to read protocol claims more carefully, with primary-source documentation, worked examples, and questions to take into an engineering review."
block_height: 891987
license: CC-BY-SA-4.0
corrections:
  - date: 2026-12-03
    note: "Replaced five unsupported news items with a researched educational briefing. Withdrew the unnamed failover and governance incidents, arkworks v0.7 release claim, unlinked court-filing claim, and unnamed client-build announcements. Sources were consulted for this December revision; they are not represented as reporting available on 29 April."
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
last_modified_at: 2026-12-06
---

{% include research-revision.html slug="on-the-wire-april-twenty-ninth" %}

A claim that a network has failover, voting, cryptographic verification, or reproducible builds is the beginning of an investigation. Each phrase covers a different guarantee, and each leaves something outside its scope.

This briefing provides five questions to use in a technical review. The briefing was revised on 3 December 2026. The release-artifact check below was added on 5 December. The original April dateline remains part of the archive; the unsupported news claims previously published here have been withdrawn.

## 1. What stops the old leader from acting after failover?

A **sequencer** orders transactions for a rollup. A backup sequencer may improve availability, but selecting a replacement is only one part of safe failover. The system must also keep an isolated or recovering former leader from publishing a conflicting stream of work.

The OP Stack's `op-conductor` is a useful concrete design to study. Its versioned documentation describes a service that uses Raft to coordinate sequencer leadership and store the latest unsafe block, alongside health checks and control of sequencing. It explicitly assumes honest participants and does not provide Byzantine fault tolerance.[^conductor]

“Unsafe” here is an OP Stack confirmation category, not an accusation that a block is malicious. Distinguish recent sequencer output from data incorporated into the base-chain-derived history and from finality. A failover report should say which category was affected.[^op-background]

Consider a **fictional** three-server deployment. A loses contact with B and C, which can still communicate. B and C may have enough votes to select a replacement. A may still be running. Ask what prevents A's outputs from being accepted after it loses authority, what state the replacement must recover, and how the system behaves when no group can make progress safely.

The evidence to request is a partition test with logs from both sides, a description of the authorization or fencing mechanism, and a documented recovery procedure. A successful restart after a clean shutdown tests less than a failure during an ambiguous network partition.

Continue with [Raft's election and commitment rules](/papers/in-search-of-an-understandable-consensus-algorithm/) and [how to read a consensus incident report](/feed/postmortem-shadow-fork-of-march-third).

## 2. What does the turnout denominator measure?

A turnout percentage is incomplete until its numerator, denominator, snapshot, and counting rules are identified. Token ownership, delegated voting weight, votes cast, and the number of independent people are different quantities.

Ethereum Request for Comments (ERC) 5805 specifies an interface for delegated voting weight and historical lookups. Its design makes the distinction between balances and voting power explicit. ERC-6372 supplies a contract-clock interface because a timepoint may be based on block numbers or timestamps. Analysts must use the same clock as the relevant contracts.[^votes][^clock]

Here is an **illustrative calculation**, not a report about a real vote. Suppose a system has 1,000 eligible voting units, of which 400 are delegated, and 100 units participate. Participation is 10% of eligible units and 25% of delegated units. Both calculations can be correct. Publishing either without naming the denominator changes what readers are likely to infer.

If 90 participating units vote for a proposal and 10 abstain, “90% support” refers to participating weight. A system that counts only for-versus-against votes might describe the same vote as unanimously supported among decisive votes. Neither phrase means that 90% or 100% of all eligible holders endorsed it.

For an actual review, collect the proposal identifier, snapshot timepoint, vote totals, delegation rules, quorum calculation, and executable actions. Then inspect what the proposal authorizes. A successful vote and a completed execution are separate events. A descriptive forum title is not a substitute for the payload.

Ask who could exercise influence, who did, and what decision resulted. A label such as “low turnout” leaves those questions unanswered. Avoid inferring independent participants from address counts alone.

## 3. Which inputs does the cryptographic API validate?

A cryptographic library converts external bytes into mathematical objects. That boundary deserves attention because a function that parses bytes successfully may offer different guarantees from one that validates all properties required by the calling protocol.

The `ark-serialize` 0.6.0 API exposes checked and unchecked deserialization methods. Its documentation warns that unchecked methods omit validation and require the caller to guarantee input validity. The exact checks also depend on the type being decoded.[^serialization]

This is a reason to inspect an upgrade carefully, not a claim that a particular release is defective. Follow the actual release notes and code diff for the version you use. Record compression choices, encodings, validation flags, and the protocol's additional requirements.

For a **fictional** integration, imagine an application replacing its checked decoder with an unchecked variant after a microbenchmark improves. A faster parse does not establish that the full verification path remains safe. The reviewer needs to know where the omitted checks happen, whether hostile inputs can reach the function, and which tests cover rejection behavior.

Useful tests include malformed encodings, boundary values, incompatible serialized data, and values disallowed by the surrounding protocol. A round-trip test for locally generated values may never exercise the cases an adversary can submit.

The research habit is to trace data from its source through parsing, validation, and final verification. Record the security assumption at each boundary. Our [folding-schemes guide](/feed/folding-schemes-without-romance) applies the same separation to witnesses, accumulated checks, and final proofs.

## 4. What operation can each emergency role execute?

Counting signers is useful, but the first question is the authority of the account they control. Can it pause one function, replace an implementation, change role assignments, or transfer assets? Can another contract reach the same operation through a different authorization path?

OpenZeppelin's access-control documentation distinguishes ownership from role-based permissions and explains how administration can grant or revoke roles. Its timelock discussion adds a delay between scheduling and execution. The lesson for a reviewer is to inspect the complete permission path, including whoever can change that path.[^access]

Consider a **fictional** application with a seven-member council. Five approvals are needed to pause deposits, while a separate administrator can replace the contract implementation. Advertising only the council's threshold would leave out a more powerful route. Conversely, a narrowly scoped pause key need not have the power to move funds.

Build a small permission table for the deployment showing each operation, authorized account, approval rule, delay, bypass, and removal process. Verify the relevant addresses and configuration at a stated block. Then compare that evidence with the governance documentation.

This is an engineering description of authority. It does not establish legal liability, personal motives, or how a court would treat signers. The earlier unlinked court-filing item supplied no reliable basis for those conclusions and has been withdrawn.

The guide to [emergency multisigs, capabilities, and accountability](/feed/quiet-violence-of-emergency-multisigs) develops this review.

## 5. What did an independent builder compare?

The Reproducible Builds project defines reproducibility in terms of recreating identical specified artifacts from the same source, build environment, and instructions. A useful claim therefore identifies the source revision, dependencies, toolchain, relevant environment, and output artifacts.[^builds]

Bitcoin Core 28.0 leaves a public record a reader can check. Take the release archive `bitcoin-28.0-x86_64-linux-gnu.tar.gz` exactly as downloaded. Its computed SHA-256 digest begins with `7fe294b0` and ends with `04a82fbc`. The complete 64 hexadecimal digits matched the entry for that filename in the project’s release manifest. They also matched the entries in the `all.SHA256SUMS` manifests submitted by builders `fanquake` and `hebasto`. The two manifests’ detached OpenPGP signatures verified against their respective public keys in the pinned attestations repository.[^guix-record]

The choice of manifest matters. Bitcoin Core’s build process first compiles the software, then attaches platform signatures where applicable. The project designates the second-stage manifest for comparison with distributed files. Hashing an unpacked executable checks a different sequence of bytes from hashing the compressed release archive.[^guix-method]

What can a release editor report from this exercise? The downloaded archive matches the bytes identified by two signed builder records. A reader who trusts those keys gains evidence that both builders attested to the same artifact. Rebuilding from source would supply a third observation. Testing the installed software’s behavior under a network partition would answer a separate question.

A release review can ask for the exact source tag or commit, a pinned environment description, a build command, output hashes, and independent reproduction results. If the results differ, investigate details such as timestamps, paths, ordering, or toolchain versions before assuming malicious modification.

Claims that a build is deterministic in one environment, that another party reproduced the release, and that the release's behavior was tested each require their own evidence. Reproducibility complements source review and testing because it helps connect the software people inspect with the artifacts people install.

## Put the five questions to work

For the next proposal or release you read, write down one claim, its assumptions, and the artifact that would let someone check it. A failover trace, voting query, validation test, permission map, and independent build result answer different questions. Request the evidence appropriate to the promise.

## Work through one release review

Consider a fictional release R for a replicated ordering service. Its announcement promises automatic failover, a governance-approved configuration, faster decoding, a limited emergency pause, and reproducible binaries. These are teaching inputs for a review exercise. There is no underlying deployment or benchmark result.

Start by turning each promise into a question with a bounded answer. A reviewer can maintain the following evidence map while the release is still a candidate.

| Promise | Concrete question | Artifact needed to answer it |
| --- | --- | --- |
| Automatic failover | Which acknowledged operations survive an isolated old leader and a new election? | Client histories matched to log commitment and application |
| Approved configuration | Does the executable action install the configuration described to voters? | Proposal payload, snapshot rules, and resulting state |
| Faster decoding | Does the measured path still reject every input category required by the protocol? | Versioned call path, rejection corpus, and measurement method |
| Limited pause authority | Which entry points and alternate roles can change the paused behavior? | Deployed permission graph and callable operations |
| Reproducible binaries | Which exact artifact did another builder recreate? | Source revision, environment, command, and output digest |

The table exposes a useful dependency. If the proposal installs one configuration but the failure test uses another, both artifacts may be internally correct while their combination fails to support the release claim. Join the evidence using the source revision, configuration digest, and relevant state identifiers. Keep a distinct identifier for the test input corpus so “the tests passed” refers to a reproducible set of cases.

For failover, define acknowledgment before designing the experiment. An HTTP success response might mean that an ingress server queued a command, that a quorum committed it, or that the state machine applied it. A history can be evaluated only against the meaning promised to the client. Include requests whose responses disappear during the transition, since retry behavior affects what clients subsequently observe. The [read-correctness guide](/feed/making-reads-correct-in-a-replicated-system) supplies an exercise for that boundary.

For the decoder change, separate the workload used for timing from the corpus used for rejection testing. A benchmark of valid, locally generated objects can answer a performance question without exercising malformed external input. A useful review records both results and follows the same production call path through the validation options. Faster execution and preserved acceptance rules each require evidence.

## Distinguish a running process from a delivered service

A status endpoint can remain reachable while the operation a user needs cannot complete. Google's SRE terminology distinguishes an SLI, the quantitative service measure, from an SLO, its target. The measurement location and definition determine what the number represents.[^sli]

For release R, suppose a proposed indicator counts well-formed operations that return the promised result within two seconds, measured at the client. In an illustrative window, 10,000 operations are attempted, 9,800 satisfy the condition, 150 time out, and 50 return errors. The indicator is 9,800 divided by 10,000, or 98%. These values are an arithmetic example, with no claim that a test was run.

If a timed-out operation succeeds after a later retry, its eventual completion can be recorded separately. It does not retroactively meet the original two-second condition. Counting each retry as a new successful user operation would also change the denominator. Define whether the unit is a transport attempt, a logical operation, or a user session before comparing releases.

A second indicator could measure how long the committed index remains unchanged while admissible work is pending. A third could measure the gap between commitment and local application. Neither is interchangeable with client success. Together they help distinguish an idle service from blocked consensus, slow application, or a response-path failure.

State what the sample excludes. A probe from one region does not directly measure reachability from every region. Server-side latency omits time before a request arrives and after a response leaves. An aggregate percentage can hide one client's complete loss of service, so retain the dimensions needed to investigate a concrete complaint.

## Give unresolved claims a precise status

Complete the exercise by assigning evidence states such as supported for the tested configuration, contradicted by a recorded history, or unresolved because an artifact is missing. Those states describe the review's evidence. They do not imply editorial approval, a production deployment, or a guarantee about untested inputs.

Suppose R has matching build digests and a successful clean-shutdown failover test, but no partition history. The justified conclusion covers artifact reproduction and that tested shutdown path. The isolated-old-leader question remains open. Name the missing experiment and the acceptance condition so a later reviewer can close the gap without reconstructing the entire discussion.

Consider whether a reproducible binary establishes that failover preserves acknowledged transactions. Reproducibility concerns build artifacts. Preserving acknowledged transactions depends on the protocol, implementation, storage behavior, and failure assumptions, which need separate examination.

For a longer reading exercise, use [the whitepaper review guide](/feed/against-the-protocol-as-literature) to turn these questions into a structured critique. The goal is a conclusion another reader can inspect and reproduce.

[^conductor]: OP Stack contributors, [`op-conductor` documentation at v1.19.6](https://pkg.go.dev/github.com/ethereum-optimism/optimism@v1.19.6/op-conductor). This is a versioned design reference, not an independent availability measurement or a claim about every deployment.
[^op-background]: OP Stack contributors, [Derivation specification: Engine Queue](https://specs.optimism.io/protocol/derivation.html#engine-queue), including safe and unsafe heads and finality. Consulted 3 December 2026.
[^votes]: Hadrien Croubois and Francisco Giordano, [ERC-5805: Voting with delegation](https://eips.ethereum.org/EIPS/eip-5805). Consulted 3 December 2026; verify the proposal's current status before treating it as a deployment requirement.
[^clock]: Hadrien Croubois and Francisco Giordano, [ERC-6372: Contract clock](https://eips.ethereum.org/EIPS/eip-6372), clock modes and timepoints.
[^serialization]: arkworks contributors, [`CanonicalDeserialize`, ark-serialize 0.6.0](https://docs.rs/ark-serialize/0.6.0/ark_serialize/trait.CanonicalDeserialize.html), especially the unchecked-method warnings.
[^access]: OpenZeppelin, [Access Control](https://docs.openzeppelin.com/contracts/5.x/access-control), ownership, role administration, and delayed operation. Consulted 3 December 2026.
[^builds]: Reproducible Builds project, [Definitions](https://reproducible-builds.org/docs/definition/). The examples and distinctions here are an application of the definition, not a report about unnamed client releases.
[^sli]: Chris Jones, John Wilkes, and Niall Murphy with Cody Smith, [Service Level Objectives](https://sre.google/sre-book/service-level-objectives/), *Site Reliability Engineering*, chapter 4, 2016. See “Indicators,” “Objectives,” and the discussion of measurement choices. The release R review and all numerical inputs above are original illustrative examples.
[^guix-record]: Bitcoin Core, [28.0 release files and checksum manifest](https://bitcoincore.org/bin/bitcoin-core-28.0/). The [fanquake](https://github.com/bitcoin-core/guix.sigs/tree/15aa366609653998c5254acc697cf04c373ed8c5/28.0/fanquake) and [hebasto](https://github.com/bitcoin-core/guix.sigs/tree/15aa366609653998c5254acc697cf04c373ed8c5/28.0/hebasto) records contain the full hashes and detached signatures. The check used the [builder keys at the same revision](https://github.com/bitcoin-core/guix.sigs/tree/15aa366609653998c5254acc697cf04c373ed8c5/builder-keys) on 5 December 2026.
[^guix-method]: Bitcoin Core, [Guix attestations repository, build stages and directory structure](https://github.com/bitcoin-core/guix.sigs/blob/15aa366609653998c5254acc697cf04c373ed8c5/README.md).
