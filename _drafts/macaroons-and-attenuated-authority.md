---
title: "How Much Authority Should a Delegated Token Carry?"
subtitle: "An ecology data service narrows a manager’s grant to two files, then tests caveat interpretation, third-party discharges and revocation."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["macaroons", "authorization", "capabilities", "trust-architecture"]
excerpt: "An ecology data service delegates access to two files. Macaroons narrow the grant, while verification and revocation determine when it remains usable."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

An ecology project stores 48 sensor files. Its manager can read each file and request a processed export. A contractor needs to inspect six files; a colleague helping that contractor needs only two. Creating a full project account for every temporary participant would require the service to maintain more permissions than this task needs.

A delegated credential can carry the narrower permission with the request. The interesting question is whether each recipient can reduce that permission without being able to enlarge it. Macaroons offer such attenuation, but the service must still interpret the restrictions correctly and decide when the grant stops working.

This is an original design exercise. The project, identifiers, times and permission counts are invented. No software deployment or cryptographic implementation has been tested here.

## Start with a grant that can only shrink

Birgisson and colleagues introduced macaroons as bearer credentials whose caveats restrict authorized requests. Their construction chains message authentication codes: a holder can append a restriction using the current credential, while recovering an earlier unrestricted credential is intended to remain infeasible under the construction’s assumptions. First-party caveats are conditions checked by the target service; third-party caveats require additional discharge credentials.[^paper]

The project defines an initial grant containing its identifier, the allowed file set, the operations `read` and `export`, and an expiry. A first delegation restricts the file set to six identifiers and the operation to `read`. A second restricts those six identifiers to two. The service evaluates all restrictions together.

| Credential in this example | Eligible files | Eligible operations | File-operation pairs before other checks |
| --- | ---: | --- | ---: |
| Manager’s initial grant | 48 | Read, export | 96 |
| Contractor’s derived grant | 6 | Read | 6 |
| Colleague’s further derivation | 2 | Read | 2 |
| Colleague also appends `operation = export` | 2 | None satisfy both operation conditions | 0 |

The final row matters. A restriction is a conjunction with earlier restrictions. Appending an export condition cannot overwrite the existing read condition. For a request with one operation, the two conditions are incompatible. A verifier that treats later fields as replacements would implement a different, unsafe authorization rule.

The counts describe possible requests within this deliberately small model. They do not measure security strength or probability of compromise. The manager still possesses the original grant, and creating a narrower copy does not erase it. Likewise, a contractor who retains the six-file credential can still use that credential after sending the two-file version onward.

The manager should therefore issue the contractor’s narrower credential directly into the handoff process. Sending the broad grant first and asking the recipient to delete it would make the restriction depend on that recipient’s cooperation.

## Make the caveat language part of the security boundary

The cryptographic layer protects the caveat representation. The application supplies its meaning. The Macaroon Bakery checker documentation exposes registered caveat conditions, namespaces and an error for unrecognized caveats; its time condition checks the time of verification against the deadline.[^checkers]

For this project, a file caveat should refer to an immutable internal file identifier. A path supplied by the client is a poor substitute if aliases, relative paths or decoding rules can resolve it to another object. The service should resolve the request once, then authorize the same resolved object that the storage operation actually opens.

The example also needs a versioned operation vocabulary. Today `read` returns sensor data. If a later implementation interprets it as permission to retrieve private annotations as well, old credentials gain a consequence their issuers did not intend. The project’s proposed policy associates each grant with an API permission version and requires deliberate migration when those meanings change.

An unknown restriction must fail closed in this design. Otherwise, a newer client could hand a credential containing `no-location-data` to an older server that silently ignores that condition. All cryptographic checks might pass while the requested restriction disappears at the interpretation layer.

These choices apply Saltzer and Schroeder’s principles of fail-safe defaults, complete mediation and least privilege: permission must be established at the access boundary, and the executing component should receive only the authority its task needs.[^principles] In this service, checking a token at login would be insufficient if later requests select different files without renewed authorization.

## Ask another institution a narrow question

The project also requires participants to have current training approval from their institution. Its proposed third-party caveat makes access conditional on a discharge from that institution’s training service. That service decides whether its own records justify issuing the discharge. The data service still decides whether the requested file and operation fit the delegated grant.

This divides responsibility without making the training service an administrator of the data archive. An incorrectly issued training discharge would undermine the training condition, but should not convert a two-file read grant into authority to export all 48 files. The two services’ acceptance rules need to preserve that separation.

A discharge is more than an arbitrary signed statement attached to an HTTP request. The library’s documented workflow prepares it for presentation by binding it to the primary macaroon. The `libmacaroons` example rejects an unprepared discharge and explains that the prepared discharge is usable alongside the corresponding primary credential.[^library]

For this case, the presentation contains the narrowed primary credential and every required bound discharge. The verifier must validate the whole collection. A “training approved” string obtained from a client-controlled header is not a substitute. Any restrictions embedded in the discharge must also be satisfied.

The binding has a specific scope. It prevents treating the prepared discharge as freely interchangeable between unrelated primary credentials; it does not establish that the current network sender is a particular human. A copied usable presentation can still be dangerous if the application has imposed no additional sender constraint.

## Separate credential binding from sender binding

Suppose the colleague forwards the complete credential collection to an unauthorized acquaintance. If possession is sufficient and all caveats remain satisfied, the service has no basis for distinguishing the acquaintance from the intended colleague. Narrow authority limits the consequence; it does not automatically make a bearer credential nontransferable.

OAuth DPoP illustrates a different mechanism: a client proves possession of a key through a signed proof tied to request details, with validation requirements for binding and replay resistance.[^dpop] DPoP is an OAuth specification, not a ready-made macaroon extension. A macaroon application that needs sender binding must choose and correctly integrate its own supported mechanism.

For the ecology project, the design review should first establish whether transferability is acceptable for two nonsensitive files. If it is not, the review must specify how a recipient key is authenticated, how each request proves possession, and what happens when that key is lost. Writing an email address inside a caveat does not answer those questions unless the target independently establishes that identity.

The same reasoning applies to the third-party training check. Authenticating someone when issuing a discharge and authenticating the sender of a later data request are separate events. Their connection must be defined explicitly.

## Decide how a grant ends

The original paper discusses expiry, freshness requirements and authoritative state such as revocation lists or epoch counters as ways to withdraw authority.[^paper] For the example, consider a primary grant expiring at 15:00 and a training discharge valid from 14:00 until strictly before 14:05.

If training approval is withdrawn at 14:02, an offline verifier that knows only the already issued discharge can continue accepting otherwise eligible requests before 14:05. Under the example’s exact-clock assumption, that is a remaining interval of three minutes. It cannot discover the withdrawal from the unchanged credential. At 14:05, the discharge expires even though the primary grant has another 55 minutes remaining.

The project can choose a shorter discharge lifetime or require a current authoritative check. That choice changes availability: an unreachable training service may prevent fresh access. It also changes privacy because the service observing new discharge requests may learn when participants are active.

Revoking an entire grant family is a separate administrative choice from stopping one request. A proposed grant registry can mark the manager’s original grant identifier inactive and reject all its descendants. For a narrower withdrawal, the project needs a deliberate identification and revocation scheme; it should not assume that arbitrary descendants have independently registered identifiers.

Finally, expiry does not retract bytes already downloaded. The project’s handoff agreement and data-handling process must address retained copies. A correct macaroon verifier governs future requests at its boundary. The practical trust architecture includes the issuer who defines the grant, the delegator who narrows it, the third party who supplies evidence and the operator who can withdraw access when circumstances change.

[^paper]: Arnar Birgisson, Joe Gibbs Politz, Úlfar Erlingsson, Ankur Taly, Michael Vrable and Mark Lentczner, [“Macaroons: Cookies with Contextual Caveats for Decentralized Authorization in the Cloud”](https://www.ndss-symposium.org/wp-content/uploads/2017/09/04_3_1.pdf), NDSS 2014, §§II–IV and §V-E. The case and permission counts in this article are original illustrations.
[^checkers]: Macaroon Bakery maintainers, [`bakery/checkers` package documentation, v3.0.2](https://pkg.go.dev/github.com/go-macaroon-bakery/macaroon-bakery/v3@v3.0.2/bakery/checkers), 12 July 2024, `ErrCaveatNotRecognized`, `Checker`, `Namespace` and `TimeBeforeCaveat`. This reference identifies a specific implementation interface, not a universal caveat syntax.
[^principles]: Jerome H. Saltzer and Michael D. Schroeder, [“The Protection of Information in Computer Systems,” Basic Principles of Information Protection](https://web.mit.edu/saltzer/www/publications/protection/Basic.html), *Proceedings of the IEEE* 63(9), September 1975, pp. 1278–1308.
[^library]: Robert Escriva and contributors, [`libmacaroons` documentation](https://github.com/rescrv/libmacaroons), “Adding Third-Party Caveats,” including `prepare_for_request` and the verification example; accessed 6 December 2026. This implementation walkthrough is separate from the original paper’s presentation of the construction.
[^dpop]: Daniel Fett et al., [RFC 9449: OAuth 2.0 Demonstrating Proof of Possession (DPoP)](https://www.rfc-editor.org/rfc/rfc9449.html), September 2023, §§4.1–4.3 and 11. Replay detection, request binding and token binding depend on the complete specified validation procedure.
