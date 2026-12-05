---
title: "Who Gets to Decide That a Workload May Act?"
subtitle: "A shared maintenance study separates the organization issuing an identity from the people authorizing data access, ending sessions and answering for mistakes."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: governance
tags: ["trust-architecture", "workload-identity", "authorization", "accountability"]
excerpt: "A shared maintenance study separates the organization issuing an identity from the people authorizing data access, ending sessions and answering for mistakes."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Two transport operators invite a university laboratory to compare maintenance histories. The laboratory runs its analysis on a hosted computing platform. Its workload presents a valid identity credential to both operators. One accepts the request; the other refuses because its data steward has not approved the proposed fields.

Both responses can be correct. The university has authority to identify its workload. Each operator retains authority over its own records. The hosting provider supplies infrastructure without acquiring the right to approve the study. A workable trust architecture must preserve these distinctions when people disagree, systems fail or approval is withdrawn.

This article develops an original, hypothetical design. Its organizations, deadlines and latency bounds are assumptions for review, not a deployed case study. NIST SP 800-207 separates authentication from authorization and assigns distinct policy-decision and enforcement functions.[^nist] Those technical functions need corresponding institutional owners.

## Allocate authority before issuing credentials

The proposed study needs equipment category, maintenance date and repair duration. It does not need technician names or unrestricted database exports. The parties agree to a specific dataset snapshot and read-only API, with separate approval at each operator.

| Responsibility | Accountable party in this design | Decision it may make |
|---|---|---|
| Workload identity issuance | University platform team | Which processes qualify for the laboratory identity |
| Study purpose and requested fields | Named university investigator | What analysis is requested and why |
| Resource-owner authorization | Each operator's data steward | Whether its records may be used under the proposed scope |
| Policy implementation | Each operator's security engineering team | How approved conditions become executable rules |
| Runtime enforcement | Each operator's API service owner | Whether every request and stream obeys those rules |
| Incident coordination | Named contacts at all three institutions | Who can suspend access, notify partners and authorize recovery |

The approval record binds the requesting workload, investigator, dataset snapshot, permitted fields, operation, purpose, expiry and policy version. Changing the study's purpose requires a new decision. A successful handshake cannot supply missing consent from an operator's steward.

This arrangement also makes disagreement manageable. Operator A may approve the three fields while operator B asks for a narrower dataset. The investigator can revise the study or appeal through B's review process. A platform administrator should not resolve that disagreement by broadening B's access rule merely to make the job run.

## Know what the workload credential establishes

Assume the laboratory uses the example identity `spiffe://lab.example.org/studies/maintenance`. SPIRE maps registered identities to selectors and uses node and workload attestation to determine which workloads may receive credentials. Its workload checks rely on configured local authorities, such as operating-system or orchestration information.[^spire]

The university must therefore defend its registration process and the authorities supplying those facts. A rule that accidentally assigns the study identity to unrelated jobs is an institutional provisioning failure even if every issued certificate is mathematically valid. The data stewards need assurance about how that rule is maintained, who may change it and how the university reports misissuance.

An X.509-SVID carries a SPIFFE identity and requires standard certificate validation plus SPIFFE-specific checks.[^svid] In the assumed mutual-TLS exchange, proof of the corresponding private key helps authenticate the peer. It does not establish that the workload's future behavior matches the investigator's stated purpose. Application restrictions, supervision and consequences for misuse remain necessary.

The identity is also a service identity, not automatically the identity of the researcher requesting a particular run. The approval record must connect those two actors. Reusing one service identity for many projects makes that separate association especially important.

## Federation introduces an issuer, not a data-sharing agreement

SPIFFE federation distributes the bundles needed to authenticate identities across trust domains. Validators must preserve the binding between a trust domain and its bundle. Ending a federation relationship requires removing the foreign bundle and propagating that removal to validators.[^federation]

In this design, recognizing the university's bundle means accepting its authority to identify workloads in its domain. The operator still decides which of those identities may read which records. A policy allowing every identity from the university would delegate much more power than the narrowly approved study.

The parties should document the practical terms of that relationship: issuer administrators, change notifications, incident contacts and the procedure for replacing compromised trust material. These are proposed governance requirements for the case. Bundle exchange does not negotiate them on the institutions' behalf.

## Put the decision where it can actually constrain access

NIST's model distinguishes a policy engine that decides, a policy administrator that carries out decisions, and enforcement points that control access paths.[^nist] SP 800-207A applies identity-aware controls to distributed applications, including gateways, proxies and external authorization services.[^cloud]

Here each operator's gateway authenticates the workload and evaluates its grant. The application additionally checks the requested snapshot and fields. Database credentials available to the job must not provide a second route around those controls. The API service owner is responsible for demonstrating that restriction, rather than assuming that the presence of a gateway proves it.

A human approval is an input to the decision, not a permanent exemption from evaluation. Each request must match the approved operation and an active grant. The service records both denials and successful access so that a steward can distinguish “the study was approved” from “these particular records were released.”

## Give withdrawal an observable deadline

Suppose an identity certificate issued at 09:00 expires at 10:00. Operator A later learns that the study requested an unapproved output and suspends its grant. Waiting for certificate expiry would confuse identity lifetime with authorization lifetime.

The following UTC timeline assumes policy changes reach decision services within fifteen seconds and cached allow decisions last at most thirty seconds. Active streams have a twenty-second revalidation cycle including decision processing and termination on denial. New requests consult the current cached decision; all checks reject an expired or revoked grant once the relevant state is available.

| Time | Event | Expected consequence |
|---|---|---|
| 09:00:00 | University issues the workload credential | Identity can be authenticated until expiry, subject to validation conditions |
| 09:02:00 | A has approved the grant; B has not | A permits the scoped request; B denies it |
| 09:12:10 | A records grant suspension | Revocation propagation begins |
| By 09:12:55 | Fifteen-second propagation plus thirty-second cache bound has elapsed | New requests to A are denied |
| By 09:13:15 | One additional twenty-second stream interval has elapsed | Previously permitted streams to A stop |

The conservative withdrawal bound is **15 + 30 + 20 = 65 seconds** after suspension. A stale allow decision could be created just before the updated policy arrives, so its remaining cache life must be included. A stream could then recheck just before that decision expires. The certificate remains unexpired throughout this example.

This is a design calculation, not a SPIFFE guarantee. The SPIFFE Workload API defines streamed credential and bundle updates, including removal of previously supplied trust material; the consuming application still needs appropriate behavior when its authorization changes.[^api] Removing issuance eligibility does not, by itself, demonstrate that every previously established application session has stopped.

The bound also assumes functioning enforcement, bounded delivery and timers. During a control-plane outage, decision services must refuse to renew approvals whose policy freshness they cannot establish. This design denies further access when cached authorization expires. A different availability choice would need explicit acceptance by the resource owner. Data already delivered cannot be recalled by terminating the connection.

## Emergency access needs its own accountable decision

The operators may need a narrowly defined emergency procedure when ordinary approval services are unavailable. For this proposed design, a named incident commander and an independent data steward can authorize a fifteen-minute, read-only diagnostic grant for one operator's records. It uses a separately identifiable emergency principal and produces an immediate alert to that operator's audit function.

This is an explicit exception with a limited purpose, not permission to disable enforcement. Its dependencies need separate testing: a route relying on the same unavailable approval service provides no fallback. The emergency principal cannot approve its own grant, enlarge its field scope or renew itself. If the institution requires access when the second approver is unreachable, it must decide who may accept that additional risk and how the decision is reviewed afterward.

Operator A's emergency procedure cannot authorize access to B's records. Institutional boundaries remain relevant even when the organizations share an incident and a technical platform.

## Make accountability survive the session

An investigation should reconstruct the chain from human approval to actual disclosure. For this case, the audit record needs the issuer and workload identity, investigator, approval reference, policy version, dataset snapshot, permitted fields, decision time and observed session termination. The institutions should agree on clock handling, retention and who may inspect those records.

Logs need protected storage outside the workload's control. They also need an owner who investigates discrepancies: a recorded denial alongside a successful database read indicates an enforcement gap; an approved grant without a responsible steward indicates a governance gap. An immutable record alone does not assign responsibility or repair either failure.

The acceptance exercise is practical. Ask the university to demonstrate how an incorrect identity assignment is corrected, ask each operator to withdraw a grant during an active stream, and ask an independent reviewer to explain every resulting disclosure from the records. Trust becomes a set of bounded authorities and observable obligations that the participating institutions can defend.

[^nist]: Scott Rose, Oliver Borchert, Stu Mitchell and Sean Connelly, [*Zero Trust Architecture*, NIST SP 800-207](https://doi.org/10.6028/NIST.SP.800-207), August 2020, §2.1 on resource-specific access and §3 on policy engine, administrator and enforcement points. The organizational assignments and exception procedure in this article are proposed case-study choices.
[^cloud]: Ramaswamy Chandramouli and Zack Butcher, [*A Zero Trust Architecture Model for Access Control in Cloud-Native Applications in Multi-Location Environments*, NIST SP 800-207A](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207A.pdf), September 2023, policy framework and identity-tier recommendations, particularly ID-SEG-REC-3 and ID-SEG-REC-5. Title follows the publication PDF.
[^spire]: SPIFFE project, [“SPIRE Concepts”](https://spiffe.io/docs/latest/spire-about/spire-concepts/), “Workload Registration” and “Workload Attestation,” inspected 6 December 2026. These explain configured selectors and attestation authorities; no particular SPIRE release or production deployment is tested here.
[^svid]: SPIFFE project, [“X509-SVID” specification](https://spiffe.io/docs/latest/spiffe-specs/x509-svid/), §§2 and 5, inspected 6 December 2026. Certificate validation and proof of key possession authenticate an identity under the configured issuer trust; application permission remains separately defined.
[^federation]: SPIFFE project, [“SPIFFE Federation” specification](https://spiffe.io/docs/latest/spiffe-specs/spiffe_federation/), §§2, 6.3 and 7.3, inspected 6 December 2026. Bundle removal must reach validators; the protocol's federation relationship does not itself define resource-owner authorization.
[^api]: SPIFFE project, [“SPIFFE Workload API” specification](https://spiffe.io/docs/latest/spiffe-specs/spiffe_workload_api/), §§4.2–4.4 and 5.2, inspected 6 December 2026. The sixty-five-second withdrawal bound is original arithmetic under the article's explicit application-level assumptions.
