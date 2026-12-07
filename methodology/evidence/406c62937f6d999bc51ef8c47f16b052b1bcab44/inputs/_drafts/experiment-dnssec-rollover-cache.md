---
title: "How Long Must a Retired DNSSEC Key Stay in the Zone?"
subtitle: "A two-server cache replay follows the last old signature all the way to its expiry."
author: guillaume-lauzier
slug: experiment-dnssec-rollover-cache
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: [dnssec, cryptography, experiments]
excerpt: "<span data-result='dns:schedules'>Two signing schedules</span> had the same longest cache lifetime and the same replication delay. Retaining the old public key for <span data-result='dns:early-long'>720 seconds</span> covered one schedule. The other needed <span data-result='dns:late-long'>810 seconds</span>."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

At second 900, a resolver has a fresh copy of a zone’s public keys and a still-cacheable answer from the same zone. The key list contains only the new zone-signing key. The answer carries a signature made with the old one. Both authoritative servers behaved exactly as scheduled. How did the resolver get here?

The last place to look is the secondary server just before it picked up a zone update. In our replay it could still serve the old signature at second 509.5. That answer had a cache lifetime of 600 seconds. It could therefore be paired with the newly fetched key list at second 900 and remain in the cache until 1109.5. A resolver attempting to authenticate the answer with those two inputs would be missing its signing key. Whether a particular resolver retries, serves an already validated answer or returns an error requires a separate resolver test.

## Which clock starts the wait?

A DNSSEC prepublication rollover introduces a new zone-signing key into the zone’s DNSKEY record set, then starts signing data with it. After the switch, the operator retains the old **public** key while old signatures can still be encountered. A separate key-signing key continues to authenticate the DNSKEY set in our model. The parent delegation stays fixed throughout.[^practice]

We modeled two authoritative servers, two signed data record sets and two times to live (TTLs) for the data. The primary publishes the additional key at second zero. The secondary applies each update <span data-result="dns:lag">120 seconds later</span>. DNSKEY responses can be <span data-result="dns:key-ttl">cached for 300 seconds</span>. One data record set has an effective signed-answer TTL of 180 seconds, the other 600. One acquires its new signature as soon as signing switches, the other 90 seconds later. The old signatures remain within their cryptographic validity periods throughout the experiment. Real validators also cap cache lifetimes by the remaining signature validity and other TTL fields.[^ttl]

The first schedule starts signing at second 300 and removes the old public key 600 seconds after that. A cache that fetched the old-only key set from the secondary at 119.5 can use it until 419.5. The primary can already serve the first new signature at 300. Reading the clock at each whole second gives <span data-result="dns:publish-gap">120 query instants</span> with a possible mismatch for that record set. <span data-result="dns:wait">Waiting 420 seconds</span> from initial publication covers both the 120-second transfer and the 300-second DNSKEY cache lifetime.[^timing]

## Why two zones with the same maximum TTL behave differently

For the second clock, the relevant event is the last time an authority could supply an old signature for each record set. We swapped which record acquired its signature last, keeping both TTLs and the 90-second re-signing delay fixed.

| Time from publication to signing | Time from signing to key removal | Long-lived record signed first | Long-lived record signed last |
| ---: | ---: | ---: | ---: |
| 300 s | 600 s | 120 query instants | 210 query instants |
| 420 s | 720 s | 0 | 90 query instants |
| 420 s | 810 s | 0 | 0 |
{: data-result-table="dns:plans"}

The table counts whole-second instants when an old signature on the **long-lived record** can coexist with a new-only DNSKEY set. Each count requires at least one compatible pair of cache fill times. The count in the first row’s final column is the opening example. The initial publication gap is measured separately. These are possible cache states, with no assumption about how often clients query.

When the long-lived record is signed first, it can reach the slower authority 120 seconds after activation, and its old answer can then persist for another 600 seconds. The other record takes 90 seconds longer to sign but expires in 180 seconds. The later of the two deadlines is <span data-result="dns:early-long">720 seconds</span> after activation. Swap the signing order and the long record takes 90 + 120 + 600, or <span data-result="dns:late-long">810 seconds</span>. RFC 7583 gives the conservative zone-wide retirement interval as the sum of re-signing delay, propagation delay and maximum signature TTL. In this two-record experiment, shortening that bound requires knowing which actual record held each TTL and when its signature changed.[^timing]

## A boundary case for a rollover controller

The replay samples possible responses from either authority every half second and inspects pairings at every whole second. A cache entry becomes ineligible at its exact expiry. Because all modeled update times and TTLs are integer seconds, the half-second immediately preceding each change captures the old version at every whole-second observation where it can survive. We checked every measured interval against an independent calculation from the transition times.

For a controller regression test, make the 600-second record the last to receive its new signature. Advance signing one second early, to second 419. Then remove the old key 809 seconds after activation. The early record exposes the first mismatch at 419, and the long-lived record exposes the second at 1228. Waiting the additional second on each clock eliminates both mismatches. The result file includes the authority, fetch time and expiry of the two responses that witness each interval.

A production rehearsal needs an inventory of signed record sets, observed propagation times and the signer’s completion evidence. This fixture assumes fixed transfer delays, a stable trust chain and ordinary unexpired caches. It exercises key availability for a modeled validator with two independently acquired inputs. Cryptographic signature verification, stale-answer policies and end-user outage rates require different evidence.

## Reproduce the experiment

From the repository root, run the standard-library Python study. Its output records <span data-result="dns:combinations">all sixteen plan, signing-order and record combinations</span>. Witness timestamps are stored in half-second ticks.

```sh
python3 scripts/run_experiments.py --study experiment-dnssec-rollover-cache
```

[^practice]: [RFC 6781 §4.1.1.1, pre-publish zone-signing key rollover](https://www.rfc-editor.org/rfc/rfc6781.html#section-4.1.1.1).
[^timing]: [RFC 7583 §3.2.1, pre-publication method and timing](https://www.rfc-editor.org/rfc/rfc7583.html#section-3.2.1).
[^ttl]: [RFC 4035 §5.3.3, validating the signature and limiting the cache TTL](https://www.rfc-editor.org/rfc/rfc4035.html#section-5.3.3).
