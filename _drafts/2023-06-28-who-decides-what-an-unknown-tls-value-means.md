---
title: "Who Decides What an Unknown TLS Value Means?"
subtitle: "A reserved value in a handshake makes a quiet disagreement visible before another protocol version depends on it."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2023-06-28"
section: governance
tags: [tls, protocol-governance, interoperability]
excerpt: "28 June 2023 retrospective. A fleet appears to complete every connection, yet a first-attempt test finds that one family of servers rejects a harmless TLS offer."
slug: 2023-06-28-who-decides-what-an-unknown-tls-value-means
---

> **Archive retrospective for 28 June 2023.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A client offers a server several ways to secure their connection. The server understands one of them. Should it matter that the client also offers a cipher suite the server has never seen? In Transport Layer Security (TLS), the server can select the mutually supported suite. A server that abandons the handshake on seeing the unfamiliar offer gives its own implementation an accidental veto over what future clients may advertise.[^grease]

On 28 June 2023 the Internet Architecture Board announced *Maintaining Robust Protocols*. The authors, Martin Thomson and David Schinazi, addressed a problem familiar to anyone who has replaced an implementation. A protocol may have a public specification, yet its working rules can include undocumented accommodations made by every established participant. A newcomer learns those rules when an otherwise conforming implementation fails. The board's informational guidance treated the repair of such discrepancies as continuing work for implementers, operators and specification authors.[^iab][^maintenance]

## A test with no feature attached

David Benjamin's GREASE design reserves several values in TLS. A client can include a reserved cipher-suite value alongside genuine offers. That value has no algorithm attached to it. A server following the negotiation rules skips it and can select an ordinary shared suite. The rule is different when the server sends its *selection*. A client receiving a reserved value as the negotiated cipher suite must fail the handshake. The offer demonstrates the ability to read past an unfamiliar choice. Selecting it would claim agreement on an algorithm neither endpoint can perform.[^grease]

This makes two ordinary interoperability tests possible. One asks whether the client and server still connect when the client offers a reserved value. The other asks whether the client detects an invalid selection. A test harness that only checks for successful connections can reward an incorrect implementation in the second case. These are tests of two different obligations, even though the same reserved number appears on the wire.[^grease]

## Worked case: the fleet that reports 100% success

Consider a fictional cooperative with three families of TLS endpoints. Each serves the same application and supports a common cipher suite. The cooperative runs a conventional handshake and then a handshake with one extra reserved offer against every endpoint. The numbers below are invented. Each endpoint is counted once in each column.

| Server family | Endpoints | Conventional successes | Successes with reserved offer |
| --- | ---: | ---: | ---: |
| Alder | 70 | 70 | 70 |
| Birch | 20 | 20 | 20 |
| Cedar | 10 | 10 | 6 |
| Total | 100 | 100 | 96 |

Four of 100 endpoints fail the second trial. Within Cedar the observed fraction is four of ten. Those denominators answer different questions. The fleet count describes the tested installations. Cedar's count directs a maintainer toward a smaller group to investigate. Neither gives the fraction of customer connections affected without knowing how traffic reaches those installations.

Now suppose the test harness automatically retries those four failed connections using the conventional offer and all four succeed. A report that counts only the eventual result records 100 successful endpoint visits. A report that counts attempts records 100 successes in 104 attempts, approximately 96.15%. The compatibility test that motivated the exercise still reports **96 successes on 100 first attempts with the reserved offer**. A client team needs that last denominator before it decides whether it can retire its workaround.

Ordinary operational differences could still explain the four failures. For example, the order of the two trials could coincide with a restart. The cooperative can repeat them in alternating order and record which component terminated the handshake. Servers behind a common intermediary share another potential cause. Four failed endpoints alone do not assign blame to four server implementations.

## The maintenance decision

If investigation identifies a single intermediary rejecting unknown offers, the cooperative can give its supplier a paired test and a statement of the expected behavior. A planned period of compatibility work may be justified when operators cannot replace equipment immediately. Recording the affected versions, owner and retirement condition gives the next client team a way to tell whether the workaround still has a purpose. RFC 9413 also discusses the harder case where a specification leaves the outcome unclear. The people maintaining the specification then have a reason to clarify it, informed by deployed behavior and by the costs to other participants.[^maintenance]

One successful reserved offer establishes a narrower fact than successful deployment of a new feature. A future cipher suite needs negotiation, implementation and interoperability testing of its actual cryptography. An intermediary might even tolerate a familiar set of reserved numbers while rejecting other unknown values. The earlier IAB study on extensibility calls out the limited reach of exercises that mimic use. For the cooperative, the evidence worth preserving is the paired result, the component responsible for each failure, and the agreed interpretation that lets an independent implementer predict what happens next.[^viability]

[^iab]: Internet Architecture Board, [*RFC 9413 on Maintaining Robust Protocols*](https://www.iab.org/announcements/rfc-9413-on-maintaining-robust-protocols/), 28 June 2023.
[^maintenance]: Martin Thomson and David Schinazi, [*Maintaining Robust Protocols*, RFC 9413](https://www.rfc-editor.org/rfc/rfc9413.html), June 2023, §§2.2, 4 and 5, including the migration discussion in §5.2.
[^grease]: David Benjamin, [*Applying Generate Random Extensions And Sustain Extensibility (GREASE) to TLS Extensibility*, RFC 8701](https://www.rfc-editor.org/rfc/rfc8701.html), January 2020, §§2–3 on reserved values, client offers and server selection.
[^viability]: Martin Thomson and Tommy Pauly, [*Long-Term Viability of Protocol Extension Mechanisms*, RFC 9170](https://www.rfc-editor.org/rfc/rfc9170.html#section-3.3), December 2021, §3.3 on exercising an extension point and the limits of greasing.
