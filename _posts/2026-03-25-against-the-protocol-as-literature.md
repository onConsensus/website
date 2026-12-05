---
title: "Against the Protocol as Literature"
subtitle: "How to read a whitepaper critically: separate its story, specification, assumptions, and evidence."
author: guillaume-lauzier
date: 2026-03-25 09:00:00 +0000
section: culture
tags: [criticism, whitepapers, ethos, manifestos]
excerpt: "A practical guide to reading protocol documents: identify what is promised, find the assumptions behind it, and ask what evidence would show that it works."
featured_image: /images/posts/whitepaper-as-literature.svg
featured_caption: "An editorial illustration about reading protocol documents critically."
block_height: 884918
license: CC-BY-SA-4.0
corrections:
  - date: 2026-12-03
    note: "Reframed the essay as a sourced reading guide. Removed unsupported claims about an unnamed recent literary movement and the assertion that literary interpretation necessarily excuses technical falsehood. The earlier text remains in repository history."
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
last_modified_at: 2026-12-06
---

{% include research-revision.html slug="against-the-protocol-as-literature" %}

A protocol document can make an elegant argument and still leave its most important question unanswered: under what conditions does this system work? Reading it well means following both the argument and its limits. You should be able to explain what the system promises, who it trusts, and which evidence supports each promise.

No advanced mathematics is required to start. The useful habit is to distinguish a persuasive story from a precise claim, then ask how the claim could be checked.

## First, identify the document's job

“Whitepaper” is an informal label. Treating every document with that label as a complete implementation specification creates confusion. Use this reading guide to classify the material in front of you:

| Document | Question it should help answer | Evidence to look for |
| --- | --- | --- |
| Manifesto or vision essay | Why should this system exist? | Explicit goals, values, and acknowledged tradeoffs |
| Design proposal | How might the system achieve those goals? | Mechanisms, alternatives, assumptions, and unresolved choices |
| Protocol specification | What exactly should implementations do? | Message formats, state transitions, error behavior, and version rules |
| Security analysis | Which properties follow under which assumptions? | Definitions, an adversary model, and an argument or proof |
| Implementation and evaluation | What was built, and how does it behave? | Versioned code, tests, measurements, and reproducible procedures |

These categories can overlap. A document can also succeed at one job while remaining incomplete at another. That is a reason to find its companion material, rather than dismiss it or treat it as sufficient on its own.

Ethereum Improvement Proposal (EIP) 1 makes a related distinction in a real process: proposals have different types and statuses, and the expected sections include motivation, specification, rationale, and security considerations. A proposal's existence is not evidence that every deployed client implements it.[^eip]

## Turn promises into questions about assumptions

Suppose a proposal promises reliable agreement. Agreement among whom? Can participants crash, restart, or send conflicting messages? Is membership fixed? Can the network delay a message indefinitely? Does the argument count machines, voting weight, or some other resource?

Two terms make these questions easier to organize. **Safety** asks whether an unacceptable result can occur, such as two correct replicas committing conflicting values for the same position. **Liveness** asks whether useful progress eventually occurs. A protocol can preserve safety while temporarily losing liveness. The precise definitions belong to the protocol being studied; our [Paxos reading guide](/papers/paxos-made-simple/) develops one example.

For a first reading, write a three-column note: *promise, assumption, evidence*. Leave a cell blank when the document does not answer your question. An honest blank is more useful than filling it with an attractive inference.

For example, a requirement that “most nodes are honest” needs further explanation. Open membership makes the number of identities a different quantity from the number of independent participants. A security argument must explain how it measures influence before a reader can interpret its threshold.

## Learn how requirements differ from explanations

In specifications that adopt the Internet Engineering Task Force's requirement vocabulary, `MUST` marks an absolute requirement, while `SHOULD` allows justified exceptions whose consequences need consideration. RFC 2119 defines those terms; RFC 8174 clarifies their special uppercase usage. Normative requirements can also be written without these keywords.[^requirements][^capitalization]

This matters when prose moves between a rule and a rationale. “A node MUST reject an invalid signature” prescribes behavior. “Signatures help protect participants” explains a motivation but does not specify which bytes are signed, which keys are authorized, or how errors are handled.

Read the surrounding text before turning either sentence into a test. A signature check over the wrong message can satisfy an informal slogan while failing the intended security property. Similarly, an example may illustrate one valid message without defining every valid message.

Keep a vocabulary list as you read. If a document uses “confirmed,” “committed,” and “final” interchangeably, check whether it actually defines them that way. Terminology becomes especially consequential when an application decides when it can release goods, display a balance, or acknowledge a write.

### Which bytes does a signature cover?

A real specification lets us make a sharper prediction. Suppose two election monitors sign a JSON tally using the JSON Canonicalization Scheme (JCS) from RFC 8785. One program writes the round number first. The other writes the label first and adds a space. JCS sorts object properties, removes insignificant whitespace and serializes the result as UTF-8. For the ASCII property names and integer in this example, both programs should give the signature algorithm the same 27 bytes.[^jcs]

| Incoming JSON | Bytes after JCS | First eight bytes of SHA-256 |
| --- | ---: | --- |
| `{"round":1,"label":"caf\u00e9"}` | 27 | `7f03afb8cd94c3d0` |
| `{"label":"caf\u00e9", "round":1}` | 27 | `7f03afb8cd94c3d0` |
| `{"label":"cafe\u0301","round":1}` | 28 | `debf4ee848e49e95` |

The last label may look identical on screen. Its final letter consists of an `e` followed by a combining acute accent. The first two labels use a single accented character. JCS preserves that difference. To reproduce the digest in the first row, hash the UTF-8 encoding of `{"label":"café","round":1}`, with the composed letter and no trailing newline. The digest prefixes display the comparison compactly. A signature implementation uses the complete specified input.[^jcs]

This turns “both monitors sign the same tally” into a question the author can answer. Does the election define equality by the submitted Unicode characters, or must two visually equivalent labels denote one candidate? The canonicalization rule settles the byte order. The election still needs a rule for candidate identity.

## A worked example: the promise of fast recovery

Consider this **fictional** proposal: “If the primary server fails, a backup takes over immediately, so customers never lose a confirmed order.” The sentence combines several different claims.

First, define “confirmed.” Does the primary reply before saving an order, after saving it locally, or after enough replicas have durably recorded it? Second, define “fails.” A server that has stopped and a server separated by a network partition can look identical to its peers. Third, define the takeover rule. Which backup may act, and what stops an isolated former primary from continuing to accept orders?

Imagine three servers, A, B, and C. A accepts order 17 and replies to the customer, but becomes unreachable before B or C records it. B then starts serving customers. If the protocol permits this sequence, the promise about confirmed orders does not follow from the description.

This example does not prove that every backup design loses data. It identifies the missing condition a particular claim needs. The reviewer can now ask for an acknowledgment rule and a recovery procedure, then test whether those rules exclude the problematic execution.

A useful review ends with a concrete question: “Which durable records must exist before the client receives success, and how does a replacement primary recover them?” That question gives an implementer something to answer.

## Understand what formal evidence establishes

A formal model describes selected states and transitions mathematically. A model checker explores behavior within its configured model; a proof establishes a stated result from stated premises. Neither automatically establishes that a deployed binary faithfully implements the model or that every environmental assumption holds.

In their account of formal methods at Amazon Web Services, Chris Newcombe and colleagues describe using TLA+ specifications and model checking to find subtle design errors. Their experience supports treating models as an engineering tool for examining failure sequences, while keeping the distinction between a design and its implementation.[^formal]

When reading such evidence, ask what was modeled, which property was checked, and what was excluded. A result about agreement does not by itself establish privacy, economical operation, or fair access. A benchmark answering “how quickly?” does not replace an argument answering “under what failures?”

The next useful artifact may therefore be a test vector, a model, a proof, an implementation comparison, or an operational experiment. Choose it according to the claim.

## Work through the assumptions of a theorem

Consider another **fictional** document, this time with a theorem about a three-replica order register. It promises to preserve acknowledged orders while at most one replica is unavailable. Its model requires a successful write to reach two durable logs, retained protocol state across restarts, and a recovery procedure that brings a replica up to date before it votes again.

A careful review can translate these premises into deployment questions without pretending to have reproduced the proof.

| Premise in the imagined model | Question for the implementation | Evidence to request |
| --- | --- | --- |
| An acknowledgment follows two durable records | What operation establishes durability before replying? | Storage configuration and the acknowledgment path |
| Restart preserves voting history | Can recovery start from an empty data directory? | Startup rules and a restart trace |
| A recovering replica waits for safe state | Which condition restores its voting rights? | Recovery state transitions |
| Membership stays fixed during the proof | Can operators replace voters during an outage? | A separate reconfiguration argument |
| At most one replica is unavailable | Can maintenance overlap with an unrelated failure? | The deployment's actual failure assumptions |

Now construct a counterexample to a proposed implementation shortcut. A and B record an order and acknowledge it. C has not caught up. A restarts from an empty directory, and the shortcut lets it vote immediately. B then becomes unavailable. A and C may now supply a majority without knowing the acknowledged order.

Only one machine need be unavailable at a time in this sequence. The shortcut nevertheless broke the premise about recovery and retained state. The appropriate finding is that the theorem does not cover this implementation behavior. It would be inaccurate to report that majority intersection had been disproved.

The reviewer should mark the exact transition where the implementation leaves the model. That produces a specific engineering question about recovery, followed by a test that exercises that transition. A passing test would support the implementation check. It would still leave the proof's other premises to be assessed.

Timing assumptions deserve the same treatment. The partial-synchrony models of Dwork, Lynch, and Stockmeyer allow bounds that are initially unknown, or bounds that start holding after an unknown time. A progress result under such a model does not by itself promise recovery within a fixed number of seconds after an operator notices trouble.[^partial-reading]

## Read a benchmark as an experiment with a boundary

Suppose the fictional document also reports 12,000 completed writes per second and an 8 millisecond median latency. Assume its methods describe three replicas in one data center, 32-byte values, 100 concurrent clients, and no injected failures. Those invented numbers are a practice case, not results from any cited system.

The result supports a narrow performance statement about that workload and configuration. Before applying it to a service using 4 KB values across three regions, list the differences. Request size, network delay, batching, storage behavior, and client concurrency can change the work done per completed request. A headline throughput value does not specify how those changes interact.

Also inspect what entered the denominator. Were timed-out requests counted among attempted operations? Were retries counted as new logical writes? Did the measurement begin before the client queued a request or after it obtained a connection? A system can report attractive latency for successful requests while omitting the requests that waited longest and failed.

| Claim in the imagined review | What the supplied evidence establishes | Additional evidence needed |
| --- | --- | --- |
| The system sustains the reported workload | Completion rate in the described run | Run duration, repetitions, errors, and load generation details |
| Users usually see low latency | The reported median for the measured population | Tail percentiles and the treatment of failures |
| A leader failure is inexpensive | Nothing about failure cost from this run | A timed failure experiment with backlog and recovery measurements |
| The system remains safe under partitions | No safety conclusion from a throughput chart alone | The safety argument and targeted failure traces |

There is a further distinction between the experiment and its interpretation. If increasing client concurrency raises throughput but sharply worsens the 99th-percentile latency, the operator needs to choose a useful service point. The largest number in the chart may describe saturation rather than an acceptable operating target. Record the chosen latency and error constraints alongside the throughput.

A useful revision request is concrete. Ask for the same workload under a declared leader failure, a plot covering the failure interval, and an account of which acknowledged operations survived. That experiment can illuminate recovery behavior without claiming to prove all possible executions safe.

**Exercise.** A model checker explores three replicas and two values without finding a safety violation. A separate benchmark processes a million writes successfully. Does either result establish safety for arbitrary cluster sizes? Neither does on its own. The first covers the explored model and configuration. The second covers the observed executions. A general claim needs an argument connecting those results to the wider class of systems, including the assumptions preserved by that connection.[^formal]

## Read the social story as carefully as the mechanism

Technical documents also frame choices. They decide which costs are emphasized, who appears as a trusted participant, and which forms of coordination remain outside the protocol. Literary and political analysis can make those choices visible. It does not inherently weaken technical scrutiny.

The recommendation here is to keep both readings active. Ask what a metaphor makes easy to understand, then ask what it leaves out. A phrase such as “community control” invites questions about proposal rights, voting eligibility, emergency powers, and the ability to exit.

Those questions are not answered by the beauty or awkwardness of the prose. They require inspectable rules and evidence about the actual deployment. Our [guide to emergency multisigs](/feed/quiet-violence-of-emergency-multisigs) applies that approach to administrative authority.

## Make a one-page review before forming a verdict

Record the exact document version and publication status. Summarize its intended problem in your own words, then select two or three consequential promises. For each promise, list its assumptions and the evidence supplied.

Next, construct one ordinary example and one failure example. Trace the relevant messages, decisions, or permissions. Mark the step at which the document becomes ambiguous. Check whether a linked specification resolves that ambiguity before calling it an error.

Finally, distinguish a demonstrated flaw from missing evidence. “The proof assumes eventual message delivery” is an observation about scope. “The implementation violates that assumption in this deployment” needs additional evidence. A careful review can be critical without claiming more than it has established.

**Check your understanding:** If a protocol is proved safe, does that show it always responds quickly? No. A safety result excludes a specified bad outcome under its assumptions. Response time and continued progress need their own arguments and measurements.

For a concrete next step, read [Raft](/papers/in-search-of-an-understandable-consensus-algorithm/) and identify its failure model, commitment rule, and election mechanism. Then use the [incident-reading guide](/feed/postmortem-shadow-fork-of-march-third) to see how those kinds of distinctions change the interpretation of a real outage report.

[^eip]: Ethereum contributors, [EIP-1: EIP Purpose and Guidelines](https://eips.ethereum.org/EIPS/eip-1), especially proposal types, workflow, and required sections. Living process document, consulted 3 December 2026.
[^requirements]: Scott Bradner, [RFC 2119: Key words for use in RFCs to Indicate Requirement Levels](https://www.rfc-editor.org/rfc/rfc2119), 1997, sections 1–6.
[^capitalization]: Barry Leiba, [RFC 8174: Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words](https://www.rfc-editor.org/rfc/rfc8174.html), 2017, section 2.
[^formal]: Chris Newcombe et al., [How Amazon Web Services Uses Formal Methods](https://www.amazon.science/publications/how-amazon-web-services-uses-formal-methods), *Communications of the ACM*, 2015; also the [author-hosted abridged text](https://lamport.azurewebsites.net/tla/amazon-excerpt.html).
[^partial-reading]: Cynthia Dwork, Nancy Lynch, and Larry Stockmeyer, [Consensus in the Presence of Partial Synchrony](https://groups.csail.mit.edu/tds/papers/Lynch/jacm88.pdf), *JACM* 35(2), 1988, abstract and §2. The timing assumptions should be read separately from a deployment's response-time objective.
[^jcs]: A. Rundgren, B. Jordan and S. Erdtman, [RFC 8785, §§3.1–3.2.4](https://www.rfc-editor.org/rfc/rfc8785.html#section-3.1), June 2020. The inputs, lengths and SHA-256 prefixes above are original test cases.
