---
title: "How Many Sites Share a TLS Cover Name?"
subtitle: "Twelve journals share a hosting provider. What a network observer can infer about a reader depends on decisions the journals made together."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2026-03-03"
section: cryptography
tags: [tls, metadata-privacy, encrypted-client-hello]
excerpt: "3 March 2026 retrospective. Twelve university journals share a host. Follow a reader’s choice through DNS discovery, TLS negotiation and a key rotation."
slug: 2026-03-03-how-many-sites-share-a-tls-cover-name
---

> **Archive retrospective for 3 March 2026.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A reader opens one of twelve journals hosted by a university press. The articles travel over an encrypted connection. The press would also like someone watching the reader’s network to have difficulty telling which journal they chose. Before the server can send the first page, the browser has to tell the hosting platform which journal to serve. A name sent in the opening handshake can answer the observer’s question before the browser downloads a single word.

In 2020, Christian Huitema documented a practical difficulty with concealing that name. A host serving several domains needs enough information to route a new connection. A dedicated network address can identify the destination just as effectively as a name. The IETF’s work eventually produced two companion specifications. On 3 March 2026 it recorded the publication of RFC 9849 for TLS Encrypted Client Hello (ECH) and RFC 9848 for distributing the configuration through the Domain Name System (DNS). The press is an illustrative case for reading those documents together.[^requirements][^dates]

## Follow one reader

Suppose the reader selects the ornithology journal. Through a DNS service binding the browser obtains the hosting platform’s ECH public configuration. It prepares a private opening message naming the journal and encrypts it for the platform. A public opening message carries that encrypted content and uses the platform’s public name. The client-facing server can recover the journal name and direct the handshake to the appropriate backend. In a split deployment those two servers can be separate systems.[^handshake]

Who learns the choice depends on where they stand. A recursive DNS resolver that receives the request for the journal learns its name. Encrypted DNS can keep that query from a passive observer between the reader and resolver. The ECH service sees the private handshake name so it can route the connection. The journal receives the request. An access-network observer still sees the destination address. These facts give the press three different questions to ask of its resolver, hosting provider and own staff.[^dns][^requirements]

## Count the plausible journals

Consider a deliberately small deployment. All twelve journals use ECH. Eight share one externally indistinguishable configuration and address. Three share a second such arrangement. One has a dedicated address. Assume the observer knows this directory, can identify the group on every connection, sees only these group distinctions, and initially expects each journal to receive the same number of visits.

| Group visible to the observer | Journals in group | Chance of a correct single guess within the group |
| --- | ---: | ---: |
| Main press host | 8 | 1 in 8 |
| Second host | 3 | 1 in 3 |
| Dedicated host | 1 | 1 in 1 |

Across twelve equally likely destinations, a guesser can pick one journal per group and be right three times in expectation per twelve visits. That gives 25%. Putting all twelve into one genuinely indistinguishable group would yield 1 in 12, about 8.3%, under the same assumptions. Both arrangements could report exactly the same headline statistic of twelve sites supporting ECH.

Now suppose one journal receives 70% of visits within the group of eight. An observer who knows those shares and always guesses that journal would be right 70% of the time *within that group*. Computing a new press-wide rate would require the traffic shares of the groups as well. RFC 9848 explicitly identifies popularity and traffic analysis as sources of extra information. The example illustrates why a directory count alone cannot establish a reader’s probability of being identified.[^dns]

## A failed handshake during a key change

Imagine the press rotates its ECH key while a browser still has an earlier configuration. The client-facing server receives a handshake it can handle only under the public name. The browser can authenticate the outer connection to that name. If the server supplies suitable replacement configurations through that authenticated exchange, the browser can retry on a new connection. The rejected connection closes before the browser sends application data. A certificate for the press’s public name would answer the wrong question if the browser used it alone to send the reader’s request for the ornithology journal.[^retry]

The press can test this distinction without collecting reader histories. It can use a synthetic subscription, a deliberately stale configuration and a known article path. A recorded test should show which connection received the article request and which server identity the client authenticated. The person responsible for changing keys now has a criterion that a green dashboard reporting successful TLS handshakes would miss.

One last decision belongs to the journals together. If a journal moves to a dedicated address to simplify its own operations, the move changes what a network observer can infer about its readers even when every encryption check still passes. A truthful privacy statement would identify which services share observable characteristics, who handles the name lookup and how the press tests configuration changes. Each of those claims has an owner who can check it when hosting arrangements change.

[^requirements]: Christian Huitema, [*Issues and Requirements for Server Name Identification (SNI) Encryption in TLS*](https://www.rfc-editor.org/rfc/rfc8744.html), July 2020, §§2–3. The paper describes the routing need and alternate ways to identify a service.
[^dates]: IETF Datatracker, publication records for [RFC 9849](https://datatracker.ietf.org/doc/rfc9849/history/) and [RFC 9848](https://datatracker.ietf.org/doc/rfc9848/history/), both 3 March 2026.
[^handshake]: Eric Rescorla, Kazuho Oku, Nick Sullivan and Christopher A. Wood, [*TLS Encrypted Client Hello*](https://www.rfc-editor.org/rfc/rfc9849.html#section-3), March 2026, §§3, 7 and 10.1, on shared and split deployments, acceptance and observable configuration.
[^dns]: Benjamin M. Schwartz, Mike Bishop and Erik Nygren, [*Bootstrapping TLS Encrypted ClientHello with DNS Service Bindings*](https://www.rfc-editor.org/rfc/rfc9848.html#section-8), March 2026, §§3–5 and 8. The security discussion identifies DNS visibility, group size and popularity as distinct factors.
[^retry]: Rescorla et al., [RFC 9849, §§6.1.6–6.1.7](https://www.rfc-editor.org/rfc/rfc9849.html#section-6.1.6), March 2026, on public-name authentication, replacement configurations and the application-data restriction.
