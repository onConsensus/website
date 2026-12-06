---
title: "Three Clocks in an ACME Certificate Handover"
subtitle: "A library changes hosting providers. Its authorization, unfinished order and deployed certificate each keep a different time."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2019-03-11"
section: cryptography
tags: ["acme","public-key-infrastructure","certificate-management"]
excerpt: "11 March 2019 retrospective. A library hands over two hostnames and discovers which of its old provider’s credentials can still support issuance."
slug: 2019-03-11-acme-certificate-handover
---

> **Archive retrospective for 11 March 2019.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A library hands its catalog to a new hosting provider on Friday morning. The DNS records now point to the new machines. The old provider has shut down its web server. Has the library also ended the old provider’s authority to obtain a certificate? To answer, the library needs records from the certificate authority as well as the hosting tickets.

On 11 March 2019, Let’s Encrypt announced that the Internet Engineering Task Force had standardized the Automatic Certificate Management Environment in RFC 8555. Let’s Encrypt had used an earlier version since 2015. The standard gave certificate authorities and their customers a shared vocabulary for ordering a certificate, demonstrating control over names and requesting revocation. A handover exposes why those verbs each deserve a separate entry in an operator’s log.[^announcement][^acme]

## Whose key signs which document?

Consider an ACME account that orders a certificate for two names. A signature from the account key identifies the account sending the request. The certificate signing request supplies the public key to put in the certificate and identifies the names it should cover. A third piece of evidence answers a different question. For each authorization required by its policy, the certificate authority decides whether that account may represent the relevant identifier. The standard permits an authority to reuse an authorization it still considers valid.[^order]

These distinctions matter even when one service holds every key. An engineer can move the TLS key to a new server, open a fresh ACME account, or change who can demonstrate control over a domain. Each action changes a different relationship. A certificate in a browser records a public key and the certified names. Reading it alone cannot tell the library which account could place another order tomorrow.

## A worked handover

Suppose a fictional library uses `catalog.example` and `images.example`. At 09:00 on day 1 its old provider places one order for both names. The authority sets an order deadline of 09:00 on day 3. It already holds a valid authorization for the old account to represent the catalog name until 09:00 on day 8. It requires a fresh demonstration for the images name. The durations and reuse decision are assumptions for this case.

| Record at 09:00 on day 1 | What the library can establish |
| --- | --- |
| Two-name order, pending | One required authorization still needs work. |
| Catalog authorization, valid | This authority accepts this account’s recorded evidence until expiry, subject to an earlier status change. |
| Images authorization, pending | The old account still has to satisfy the authority for this name. |
| Previously issued catalog certificate | Its signed validity interval and any applicable revocation determine its status independently of the open order. |

The provider completes the images authorization at noon on day 1. Assume the order becomes ready and there is no earlier change to either authorization. There are 45 hours left until the order deadline. A job that wakes at 10:00 on day 3 has missed that deadline by one hour. The catalog authorization still has four days and 23 hours remaining. If the authority permits reuse, a new order for the catalog name alone could draw on that authorization. The two-name order itself is lost. Submitting a signing request for only one name to the old two-name order would also conflict with the requirement that the requested identifier sets match.[^order]

Suppose the operations team sees an old catalog certificate whose validity interval ends at 09:00 on day 31. The elapsed order deadline on day 3 does not change the date signed into that certificate. Its private key and the services able to use it belong in the inventory until the team accounts for them. A certificate can also be revoked before its stated end date. An authorization’s expiry therefore cannot serve as a certificate revocation record.[^validity][^revoke]

## What to put on the handover sheet

The registrar, hosting service and certificate authority may each give a conscientious librarian a correct answer to a different question. The registrar can confirm the DNS change if it also operates the zone. The hosting service can identify the systems where it installed the old key. The certificate authority can report the status of the old account’s authorization and process a revocation request under its rules. A single field labelled “domain transferred” discards all three answers.

For this handover the library records the account responsible for future orders, the disposition of each outstanding authorization and order, and the serial numbers and expiry dates of the deployed certificates. It verifies what the replacement endpoint actually serves. For an authorization that should end immediately, the old account can request deactivation. If an issued certificate also requires revocation, someone authorized to act must address that certificate separately.[^revoke] The resulting record lets the next operator establish exactly what Friday’s change accomplished.

[^announcement]: Josh Aas, [The ACME Protocol is an IETF Standard](https://letsencrypt.org/2019/03/11/acme-protocol-ietf-standard/), Internet Security Research Group, 11 March 2019.
[^acme]: Richard Barnes et al., [RFC 8555, §§1 and 4](https://www.rfc-editor.org/rfc/rfc8555.html#section-4), March 2019, scope and protocol overview.
[^order]: [RFC 8555, §§7.1.3–7.1.6 and 7.4](https://www.rfc-editor.org/rfc/rfc8555.html#section-7.1.3), order and authorization lifetimes, status transitions and finalization.
[^validity]: David Cooper et al., [RFC 5280, §4.1.2.5](https://www.rfc-editor.org/rfc/rfc5280.html#section-4.1.2.5), May 2008, the signed certificate validity interval.
[^revoke]: [RFC 8555, §§7.5.2 and 7.6](https://www.rfc-editor.org/rfc/rfc8555.html#section-7.5.2), deactivation of an authorization and revocation of a certificate.
