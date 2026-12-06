---
title: "Who Can See a Safe Browsing Check?"
subtitle: "Chrome, Fastly and Google divide a URL lookup among three parties. A four-byte prefix gives each a different piece of the answer."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2024-06-06"
section: cryptography
tags: [oblivious-http, privacy, safe-browsing]
excerpt: "6 June 2024 retrospective. Chrome's real-time URL check shows how a privacy relay, a short hash prefix and a local comparison serve three different purposes."
slug: 2024-06-06-who-can-see-a-safe-browsing-check
---

> **Archive retrospective for 6 June 2024.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A browser has a few moments to decide whether a link leads to a known phishing page. A local list lets it make many decisions without announcing where its user is going. The list can also be stale. In March 2024, Google's Chrome and Safe Browsing teams described local updates arriving every 30 to 60 minutes and reported that most unsafe sites in their account survived less than ten minutes. Asking a server for a fresher answer creates a different problem. The server that knows which pages are dangerous could also acquire a record of who looks them up.[^chrome]

In June, Fastly described its part in a change to Chrome's Standard protection mode. Fastly would operate a relay between Chrome and Google's Safe Browsing service. The design used Oblivious HTTP (OHTTP), standardized in January. To understand the claim a reader has to follow two distinct operations through the system. Encrypting a request for one recipient controls who can read it along the way. Truncating a hash controls how specifically the lookup names the object, even to the recipient that decrypts it.[^fastly][^ohttp]

## Follow one request

After its cache checks, Chrome forms full, 32-byte hashes from the address according to the Safe Browsing procedure. When a remote check is needed, Chrome takes four-byte prefixes and encrypts them for Safe Browsing. Fastly receives the resulting request over a connection from the browser and forwards the encrypted contents. Safe Browsing decrypts the prefixes and identifies full hashes in its unsafe-site database that start the same way. The answer returns through the relay. Chrome performs the full comparison locally to decide whether a listed entry matches.[^chrome]

| Participant | What its role needs for this lookup |
| --- | --- |
| Chrome | The URL, its computed full hashes and the candidate full hashes in the reply |
| Fastly relay | The connecting IP address and enough routing information to forward an encrypted exchange |
| Safe Browsing | The prefixes to query and the relay connection from which they arrive |

The gateway's key matters even though ordinary HTTPS already protects connections. A relay terminates the incoming network connection and creates a separate one toward the service. OHTTP places a second layer of protection around the message itself. The relay can forward the lookup without holding the private key that opens its contents. A gateway that decrypts the lookup receives it over the relay's connection. This separation depends on the two operators remaining independent and keeping identifying fields out of the message the client encrypts.[^ohttp][^fastly]

## Worked case: one prefix, two possible decisions

Suppose a fictional threat database returns two full hashes for one queried prefix. For compactness, call them A and B. Their first four bytes agree and their remaining 28 bytes differ. Three visits produce full hashes A, C and D. All three share the prefix with A and B, while C and D differ from both entries in their remaining bytes. Assume one relevant URL expression per visit, a fresh remote lookup for each, and identical database contents throughout. This is an illustration of the comparison, independent of Chrome's cache behavior.

The server returns the same two candidate hashes on all three occasions. Three candidate lists arrive at the browsers, yet the full comparisons produce one match. In this case, warning on every prefix match would warn on all three visits. Warning on a matching full hash warns only on A. A prefix can be adequate as a database index while remaining inadequate evidence for warning the user.

Four bytes admit 4,294,967,296 values. Under a toy assumption of independent uniform prefixes, a fixed lookup and one million unrelated full hashes yield an expected **0.000233 unrelated entries** with the same prefix. That is one million divided by 2 to the power of 32. It says nothing about the number of plausible URLs behind a particular query. A service with a small dictionary of likely addresses can compare their prefixes, and the frequency of real browsing choices is highly uneven. Neither the prefix width nor the size of the global address space supplies a guaranteed anonymity set.[^chrome]

## The last join is organizational

The relay design removes a convenient way to join a network address to a query. A repeated account identifier inside the encrypted request could recreate that link at the gateway. At a different layer, an observer who sees the traffic entering and leaving a lightly used relay may be able to associate requests by timing or size. RFC 9458 discusses padding and request volume as factors in that analysis. The example above assumes no such observation and makes no claim about the deployment's measured resistance to it.[^privacy]

A privacy review of this service therefore needs three owners at the table. The browser team can explain which information it encodes and when it uses its caches. The relay operator can explain what it sees from the incoming connection and forwards to the gateway. The lookup service can explain what its records contain after decryption. The final threat decision belongs to the browser because it alone has both the visited address's full hashes and the candidate response. A reader can check each claim against a particular party and a particular message.

[^chrome]: Jasika Bawa, Xinghui Lu, Jonathan Li and Alex Wozniak, [*Real-time, privacy-preserving URL protection*](https://security.googleblog.com/2024/03/blog-post.html), 14 March 2024, especially “How it works” and “Staying speedy and reliable.”
[^fastly]: Fastly, [*Fastly and Google partner to enhance your privacy while protecting Chrome users from online threats in real-time*](https://www.fastly.com/blog/fastly-and-google-partner-to-enhance-your-privacy-while-protecting-chrome), 6 June 2024, the relay operator's deployment account.
[^ohttp]: Martin Thomson and Christopher A. Wood, [*Oblivious HTTP*, RFC 9458](https://www.rfc-editor.org/rfc/rfc9458.html), January 2024, §§2–4 on roles and encapsulation.
[^privacy]: [RFC 9458, §§6–6.3](https://www.rfc-editor.org/rfc/rfc9458.html#section-6), including client state, relay responsibilities and traffic analysis in §6.2.3.
