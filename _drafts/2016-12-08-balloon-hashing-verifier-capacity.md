---
title: "How Many Password Checks Fit in Memory?"
subtitle: "Balloon hashing made memory a cost of guessing. A login service pays that cost when legitimate users arrive together."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
archive_date: "2016-12-08"
section: cryptography
tags: [password-hashing, memory-hardness, capacity-planning]
excerpt: "8 December 2016 retrospective. Forty readers sign in after a library outage. A memory budget shows why the cost of one password check cannot predict the wait at the back of the queue."
slug: 2016-12-08-balloon-hashing-verifier-capacity
---

> **Archive retrospective for 8 December 2016.** Written on 6 December 2026 for Guillaume Lauzier with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

A library reopens its digital collection after maintenance. Forty readers try to sign in together. The engineer who configured the password verifier has measured how long one check takes on an idle machine. The librarian has a different concern. How long will the fortieth reader wait? A password hashing algorithm designed to consume memory makes the difference between those questions measurable.

At ASIACRYPT in 2016, Dan Boneh, Henry Corrigan-Gibbs and Stuart Schechter presented Balloon hashing. Their starting point was a copied password database. Someone holding the stored salts and hashes can test candidate passwords without using the service’s login form. A cost imposed by the hash function follows those offline guesses. The same cost also follows an honest reader through the front door.[^balloon]

## What the cost buys

A salt is a per-record input stored alongside the verifier. Distinct salts mean the same password can produce different stored results on different accounts. For a particular account, a party holding the record can still evaluate candidates with its known salt. The cost of each such evaluation therefore matters independently of the number of different salts in the database.[^scrypt]

Balloon expands a starting value into a buffer of hash blocks and repeatedly mixes information between positions. The block addresses used in this work are independent of the password. This matters when another process on the same machine can observe which memory locations a computation visits. The contents still depend on the password. Removing password-dependent addresses from the design addresses this particular channel. Other implementation behavior, such as a comparison of the final result, deserves its own review.[^balloon]

Why keep the buffer at all? An evaluator that discards an intermediate value can later need it again. Reconstructing it may require regenerating other discarded values. The authors analyzed that tradeoff in a sequential computation model with an idealized underlying hash. Parallel specialized hardware is a separate case discussed in the paper. Neither model supplies a library with an estimate of how many milliseconds a particular server will spend verifying one reader.[^balloon]

## Forty arrivals, twenty-four spaces

Consider an illustrative four-GiB memory allocation. The library reserves one GiB for the application and other work. Suppose each active verification occupies exactly 128 MiB of the remaining memory. Use binary units throughout. Three GiB gives 3,072 MiB for checks, which accommodates 24 buffers. Forty checks running together would need 5,120 MiB of scratch space. Even before accounting for network requests or user sessions, sixteen must initially wait if the service respects its reservation.

Suppose tests at the intended concurrency showed each admitted check taking 300 milliseconds, even when all 24 run together. This timing is an assumption for the example. With simultaneous arrivals, an empty queue and negligible scheduling overhead, the first 24 checks finish at 300 milliseconds. The remaining sixteen finish at 600 milliseconds. All forty checks used exactly the same password parameters. Sixteen users experienced twice the response time because their clocks started before a buffer became available.

Now double each buffer to 256 MiB. The memory pool accommodates twelve simultaneous checks. The burst requires four waves of 12, 12, 12 and 4 checks. A new timing measurement is necessary before putting milliseconds beside those waves. Additional memory traffic and contention can change how long each check takes. Raising a limit in software cannot create the missing 128 MiB per active verification.

## A record that an operator can interpret

A service examining these two configurations could record three values per trial. Queue time runs from receipt to admission. Verification time runs from admission to completion. Peak resident memory captures what the operating system actually saw. Performing that measurement on a burst as well as a single request would reveal whether the assumed scratch-space allowance covers the implementation. A policy for queue capacity and what the reader sees when it fills would make the cost visible outside the engineering team.

A period comparison comes from the August 2016 scrypt specification. Its security considerations describe the resource consequences of accepting unreasonable parameters, and its parameter discussion points to memory and processor characteristics when choosing a configuration. The specifications concern different algorithms. The operational question they leave with the library is shared. What resource commitment can the verifier honor repeatedly during the busiest minute of its day?[^scrypt]

[^balloon]: Dan Boneh, Henry Corrigan-Gibbs and Stuart Schechter, [*Balloon Hashing: A Memory-Hard Function Providing Provable Protection Against Sequential Attacks*](https://doi.org/10.1007/978-3-662-53887-6_8), ASIACRYPT 2016, pp. 220–248. The mechanism and security-model discussion here refer to that conference edition.
[^scrypt]: Colin Percival and Simon Josefsson, [*The scrypt Password-Based Key Derivation Function*](https://www.rfc-editor.org/rfc/rfc7914.html), RFC 7914, August 2016, §§2, 6 and 14.
