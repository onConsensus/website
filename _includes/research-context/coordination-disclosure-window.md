**Research context, reviewed 3 December 2026.** This is general background on coordinated vulnerability disclosure. It does not verify the sealed article's claims, any alleged agreement among operators, or any incident chronology.

## 1. What a disclosure window is for

**Coordinated vulnerability disclosure**, or CVD, organizes the response to a security weakness: who needs information, which protective actions they can take, and when wider publication helps users. A private disclosure window can give maintainers time to investigate and deploy a remedy before publishing details that could aid exploitation. It also delays information that affected users may need.

CERT/CC describes disclosure as an ongoing process rather than a single announcement. Releasing a patch does not finish that process when vulnerable systems still need to install it.[^cvd-process] This distinction is especially useful in distributed systems, where software maintainers and operators may be different organizations. A deadline should therefore accompany named responsibilities and observable milestones, not substitute for them.

## 2. Identify roles before counting participants

CERT/CC distinguishes the **finder**, who discovers a weakness; the **reporter**, who communicates it; the **vendor**, which maintains the affected product; the **deployer**, which must install or activate a remedy; and the **coordinator**, which facilitates the response. One organization may occupy several roles.[^cvd-roles]

Applied to a rollup, a researcher might be the finder, a client team the vendor, and several chain operators the deployers. A security council may separately authorize a contract upgrade. These are illustrative assignments, not a report about particular organizations.

A **sequencer** orders transactions into rollup blocks; the OP Stack background specification describes this responsibility separately from users and other system actors.[^cvd-sequencer] Operating a sequencer therefore does not, by itself, demonstrate authority to upgrade bridge contracts or consent on behalf of every affected application. A useful coordination map records responsibilities, contact paths, and actual deployment permissions. Several signatures could cover several operational roles while leaving another important dependency unrepresented.

## 3. Separate validation, severity, and urgency

First determine whether the report identifies a real weakness in an affected version. Then assess its impact and decide what action deserves priority. CERT/CC treats validation and prioritization as distinct from developing and testing a remedy.[^cvd-phases]

A report should make the observed behavior, expected behavior, affected configuration, and reproduction conditions understandable to the recipient. Controlled reproduction is evidence about those conditions; it does not automatically establish production exposure or prove that exploitation has occurred.

Severity and urgency also differ. FIRST's CVSS guidance says a Base score measures intrinsic severity and should not serve alone as a risk assessment; threat and environmental information change the interpretation.[^cvd-cvss] For a distributed system, useful additional questions include whether affected code is enabled, which deployments use it, whether exploitation has been observed, and whether a temporary mitigation preserves essential functions.

Record uncertainty explicitly. “Reproduced in this configuration,” “suspected on other deployments,” and “observed exploitation” are different claims requiring different evidence.

## 4. Use the project's policy, then agree on exceptions

Disclosure schedules are not interchangeable standards. CERT/CC's policy uses a default **45 days from the initial report**, with scope for earlier or later publication depending on circumstances.[^cvd-cert-policy] That is CERT/CC's coordination policy, not a universal deadline imposed on every project.

Bitcoin Core's published policy instead distinguishes vulnerability classes and release conditions, allows an accelerated route for easily discoverable vulnerabilities, and treats critical issues as requiring an individual response.[^cvd-bitcoin-policy] Its repository security policy supplies a dedicated reporting channel and encryption-key information.[^cvd-bitcoin-report]

These examples, checked on 3 December 2026, show why participants should read the relevant policy before making assumptions. An agreed plan should state its start event, review checkpoints, intended publication time, and reasons to change course. Evidence of exploitation, an accidental leak, or an incomplete fix can justify revisiting the plan. A calendar commitment cannot make a vulnerable deployment safe.

## 5. An illustrative two-week window

The following exercise is **fictional**. Its fourteen days are chosen to make the stages easy to follow, not to recommend a standard deadline or describe a real operator agreement.

| Time | Work and evidence expected |
| --- | --- |
| Day 0 | Reporter uses the project's security channel; recipient acknowledges the report and agrees on the next update. |
| Days 1–2 | Maintainer validates the issue, lists affected versions, and records what remains uncertain. |
| Days 3–6 | Maintainer develops a fix or mitigation; reviewers test the relevant failure and expected behavior. |
| Days 7–10 | Authorized deployers prepare and execute a rollout, checking which systems actually received it. |
| Days 11–13 | Coordinator checks remaining exposure and prepares an advisory with clear user actions. |
| Day 14 | Participants publish the agreed advisory, or document why timing changed and establish the next review. |

If the patch is merged on day six but an operator is still vulnerable on day thirteen, “fix complete” is an ambiguous status. The coordinator needs deployment evidence or an explicit account of residual exposure.

If exploitation is observed on day four, maintaining the original silence may no longer serve users. Protective notice and mitigation may need to precede a complete technical explanation. The exercise illustrates decisions that need owners; it does not imply that every participant must have a veto over publication.

## 6. Plan for dependencies and uneven deployment

FIRST's multiparty guidance explains how upstream components, downstream products, defenders, and users complicate coordination. A maintainer may not know every dependent product, and an upstream fix may arrive before downstream teams can test and distribute it.[^cvd-first]

For a shared blockchain client, coordination should track affected versions and configurations rather than assume that every deployment of the brand is equivalent. Operators need actionable instructions and a way to report completion. Application developers, monitoring providers, or bridge teams may need a different subset of information from the people repairing the underlying client.

Use an explicit exposure record: affected, remediated, unaffected with evidence, or unknown. An unanswered message belongs in the last category. Broad reassurance is difficult to justify while that category remains material. Public advisories should explain affected versions, available remedies, remaining limitations, and where updates will appear; sensitive implementation details can be staged when necessary.

### Who is still running the affected release?

Suppose a maintainer ships client 2.4.1 on day six. Two of four fictional operators supply deployment records for the new version. A third confirms that it still runs affected 2.4.0. The fourth has yet to report its version. The coordinator can now say that two deployments are confirmed updated, one is confirmed affected, and one is unknown. Of the four, at least one and at most two still run the affected release, assuming the records are accurate and each operator runs one deployment. That range makes the next call clear. Contacting the fourth operator can narrow it. Rechecking the release tag cannot.

The OASIS Common Security Advisory Framework provides a way to express the maintainer’s part of this account. Its Vulnerability Exploitability eXchange (VEX) profile can mark a product version `fixed`, `known_affected`, `known_not_affected` or `under_investigation`. A claim that a version is unaffected needs a justification or a machine-readable flag. The profile also requires an action statement for an affected product. An operator’s silence says something about the coordinator’s knowledge of a deployment. It gives the maintainer no basis to change the status of version 2.4.0. A public update can therefore identify the fixed release and give a defensible count of verified deployments without guessing what happened at the fourth site.[^cvd-vex]

## 7. Understand what a hash and timestamp establish

A cryptographic **hash** condenses exact file bytes into a digest. Collision resistance makes it computationally difficult to find different inputs with the same digest; this supports checking whether a later file matches an earlier commitment.[^cvd-hash]

A digest alone does not establish when it was published. A successfully verified timestamp adds evidence that the committed data existed before a particular point in time. OpenTimestamps describes this existence claim and provides a format for independent verification.[^cvd-timestamp] This does not identify an exact writing time. A claimed publication date or a filename ending in `.ots` is not itself successful verification.

Neither mechanism establishes that an allegation is true, that named parties agreed to it, or that an investigation was adequate. Those conclusions require separate evidence. A hash also does not encrypt or remove the underlying document. If likely contents are guessable, someone can hash candidate texts and compare them; if the source file is public, a hidden webpage does not restore confidentiality. Integrity, timing, authenticity, confidentiality, and factual accuracy are separate properties.

## 8. Check your understanding and continue reading

**Does a merged patch mean users are protected?** Only after the relevant remedy reaches the affected deployments, with its limitations understood.

**Does an operator's participation establish authority over every contract?** No. Operational and administrative roles must be checked separately.

**Does a matching timestamped file prove a report's claims?** It supports a statement about committed bytes and their existence in time, not the truth of their contents.

Continue with [emergency multisig authority]({% post_url 2026-04-22-quiet-violence-of-emergency-multisigs %}) for the distinction between pausing and upgrading, and the [verification guide]({{ '/verify/' | relative_url }}) for checking publication evidence. The sources below provide the underlying disclosure frameworks; none verifies the sealed reporting attached to this background.

[^cvd-process]: CERT/CC, [Coordinated Vulnerability Disclosure is a Process, Not an Event](https://certcc.github.io/CERT-Guide-to-CVD/tutorials/cvd_is_a_process/).
[^cvd-roles]: CERT/CC, [Roles in Coordinated Vulnerability Disclosure](https://certcc.github.io/CERT-Guide-to-CVD/topics/roles/).
[^cvd-sequencer]: Optimism, [OP Stack Specification: Background](https://specs.optimism.io/background.html), “The Sequencer.”
[^cvd-phases]: CERT/CC, [Phases of Coordinated Vulnerability Disclosure](https://certcc.github.io/CERT-Guide-to-CVD/topics/phases/).
[^cvd-cvss]: FIRST, [CVSS v4.0 User Guide](https://www.first.org/cvss/v4.0/user-guide), especially the distinction between Base severity and risk.
[^cvd-cert-policy]: CERT/CC, [Vulnerability Disclosure Policy](https://certcc.github.io/certcc_disclosure_policy/). Policy checked 3 December 2026.
[^cvd-bitcoin-policy]: Bitcoin Core, [Security Advisories: Policy](https://bitcoincore.org/en/security-advisories/). Policy checked 3 December 2026; consult it for exact severity and release conditions.
[^cvd-bitcoin-report]: Bitcoin Core, [Security Policy](https://github.com/bitcoin/bitcoin/blob/master/SECURITY.md). Reporting details checked 3 December 2026.
[^cvd-first]: FIRST, [Guidelines and Practices for Multi-Party Vulnerability Coordination and Disclosure](https://www.first.org/global/sigs/vulnerability-coordination/multiparty/guidelines-v1-1), especially downstream coordination and guiding practices.
[^cvd-hash]: NIST Computer Security Resource Center, [Hash function](https://csrc.nist.gov/glossary/term/hash_function), definitions of collision resistance and preimage properties.
[^cvd-timestamp]: OpenTimestamps, [How it works](https://opentimestamps.org/#how-it-works).
[^cvd-vex]: OASIS, [Common Security Advisory Framework 2.0, VEX profile](https://docs.oasis-open.org/csaf/csaf/v2.0/os/csaf-v2.0-os.html#45-profile-5-vex), 18 November 2022. The product versions and deployment counts in this example are fictional.
