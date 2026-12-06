---
title: "Who Governs a Shared Compute Commons?"
subtitle: "Four research institutions allocate scarce accelerator time, investigate misuse and revise their rules through an original institutional design case."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: governance
tags: ["trust-architecture", "commons", "resource-allocation", "case-study"]
excerpt: "A shared research cluster needs rules for membership, allocation, monitoring and appeal. A worked charter shows where scheduling ends and governance begins."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Four research institutions pool accelerator capacity. Their scheduler faithfully enforces quotas, yet a small institution says it cannot begin new projects, an operator says users hide idle allocations, and the largest contributor threatens to withdraw hardware. No disagreement concerns whether the scheduler executed its configured arithmetic correctly.

The dispute concerns the rules that arithmetic implements, the evidence used to enforce them and the authority to change them. This original design case explores those responsibilities. Its institutions, quantities, incidents and proposed charter are fictional. No pilot has been conducted, and the design is not presented as a validated governance model.

## Identify what is shared

Assume the pool has 2,400 allocatable accelerator-hours each week after maintenance allowances. The devices are identical for this simplified accounting, and one accelerator occupied for one hour consumes one unit. Storage, energy, staff time and software maintenance have separate budgets.

Occupied capacity is rival: a device assigned to one job cannot simultaneously satisfy every other claimant. Admission is technically controllable. Here, “commons” describes shared governance, rather than asserting that excluding users is technically difficult. Freely copying a public research paper poses a different allocation problem from booking the machine needed to reproduce it.

Ostrom's Nobel lecture examines how multiple centers of authority can coordinate and how institutional arrangements vary with their setting. Its discussion of durable resource institutions includes membership boundaries, participation in rule changes, accountable monitoring, proportionate sanctions and accessible dispute resolution. These are analytical considerations rather than a universal recipe.[^ostrom]

For this pool, the charter must specify who receives an entitlement, which capacity it covers and which obligations accompany membership. A login account establishes access to the interface. It does not establish an independent claim on the shared budget.

## Make the distributive choice visible

The institutions reserve 400 hours for agreed common purposes: onboarding, independent replication and urgent infrastructure work. That leaves 2,000 hours for ordinary allocations. The reserve is a separate authorization category with published eligibility criteria; operators cannot quietly spend it on their own projects.

Suppose recognized contributions have weights of 50%, 25%, 15% and 10%. Two possible ordinary-allocation rules produce different entitlements:

| Institution | Contribution weight | Entirely proportional | 200-hour floor plus weighted remainder |
|---|---:|---:|---:|
| A | 50% | 1,000 hours | 800 hours |
| B | 25% | 500 hours | 500 hours |
| C | 15% | 300 hours | 380 hours |
| D | 10% | 200 hours | 320 hours |
| Total | 100% | 2,000 hours | 2,000 hours |

In the second rule, four floors consume 800 hours. The remaining 1,200 are distributed by contribution weight. A receives 200 + 600 = 800; D receives 200 + 120 = 320. Relative to the proportional rule, 200 hours move from A to C and D.

Neither calculation decides which arrangement is justified. The first rewards contribution more strongly. The second supports a minimum opportunity to participate. Members need to negotiate those purposes, including whether contributions mean hardware, operating costs, technical labor or some agreed combination.

Assume they adopt the second rule for a three-month trial. If D expects to use only 200 of its 320 hours, it returns 120 to a borrowing queue at the published planning cutoff. Borrowing does not create an entitlement for the following week. The borrowing rule must also address job duration and cancellation; 120 scattered hours may not accommodate one uninterrupted 120-hour run.

## Separate scheduling fairness from membership

Real workloads need several resources. Dominant Resource Fairness defines a user's dominant share as its largest fraction of any resource and allocates by a generalization of max-min fairness. Its formal properties concern a specified resource-demand model and identifiable users; they do not choose an institution's membership or constitutional weights.[^drf]

The proposed pool could use such a mechanism inside its ordinary allocations while retaining separate admission rules. Registering ten project accounts must not turn one institution's agreed weight into ten independent institutional claims. Conversely, pooling everyone under one account would obscure who can request review and which project suffered a delay.

The charter therefore identifies institutions, projects and individual operators separately. It records responsibility for shared projects before they submit jobs. A researcher with two affiliations chooses the sponsoring allocation for a particular job; the accounting service cannot charge both and later treat the duplicate as proof of additional demand.

## Give each decision an accountable owner

The proposed structure distributes authority without assuming that every decision belongs in a general vote:

| Decision | Responsible body | Required evidence and limit |
|---|---|---|
| Prioritize work within an entitlement | Institution's project council | Published local criteria; cannot enlarge the entitlement |
| Run queues and meter use | Operations team | Versioned configuration and inspectable usage records |
| Admit members or change allocation rules | Joint assembly | Stated rationale, member notice and an effective date |
| Resolve contested charges or sanctions | Appeals panel | Relevant records; members recuse from their own disputes |
| Contain an active infrastructure incident | On-duty operator | Recorded reason and prompt review of continuing restrictions |

Local councils retain room to organize their research. The assembly controls obligations that cross institutional boundaries. Operations executes the approved rules. An appeal does not require persuading the same person who made the disputed decision to reverse it unaided.

Calling this arrangement polycentric does not establish that it works. A large funder might dominate every body through employment relationships. The pool should record overlapping roles and provide a route for a smaller member to challenge the assembly's interpretation. Formal separation is useful only if participants can exercise the assigned authority.

## Monitor both use and the service itself

Suppose the dashboard charges C for eighty accelerator-hours during a storage outage. The scheduler held the devices, but the job did no useful work. Under a wall-time rule, the charge may be arithmetically correct. Whether outage time should consume C's entitlement is a separate policy question.

For the trial, members propose charging ordinary user-controlled occupation while crediting verified provider outages. Operators preserve job identifiers, allocation intervals, relevant outage records and rule versions. Project data and model contents are unnecessary for this first review. Access to detailed records is restricted to the affected party and authorized reviewers; aggregate allocation reports are available to all members.

Ostrom and Nagendra's forest research combines field observations, remote sensing and experiments. It associates user involvement and monitoring with outcomes while rejecting a single ownership arrangement as a sufficient explanation for protection. Its field findings concern particular ecological and institutional settings, not accelerator clusters.[^forests]

The practical hypothesis for our pool is narrower: members may accept metering more readily when they can inspect how charges arise and correct demonstrable errors. The trial must test that expectation. A signed usage log would establish provenance without settling whether the outage rule was fair or correctly applied.

## Respond to misuse without making every error an expulsion

Consider a project that repeatedly reserves idle devices to keep competitors out of the queue. The proposed response begins with an explanation request and a chance to correct the configuration. Confirmed repetition can trigger a temporary borrowing restriction, followed by a broader suspension for deliberate circumvention. Each step records its basis, duration and appeal route.

An active security incident can require an immediate protective stop. That temporary containment action should not silently become a permanent finding of misconduct. Review distinguishes the evidence needed to protect the service now from the evidence needed to impose a lasting sanction on a person or institution.

Ostrom, Walker and Gardner's experiments varied communication and sanctioning opportunities in a common-resource setting. Their findings show that participants sometimes developed effective agreements without an external enforcer, while outcomes varied and sanctioning costs could reduce benefits. The research does not support assuming either inevitable cooperation or inevitable failure.[^experiments]

For the cluster, communication has a specific proposed role: before changing enforcement, members can explain why an apparently wasteful job holds devices while waiting for data. That discussion may reveal misuse, an unsuitable workload policy or a service defect. Automatically translating every low-utilization interval into punishment would erase those distinctions.

## Make amendment and exit part of the design

The trial charter fixes a review date and publishes proposed changes before they affect new bookings. Existing reservations receive an explicit transition rule. A member should be able to calculate what changes under a proposal instead of discovering a new quota after a run has started.

Exit also needs a procedure: notice, treatment of booked work, return of unused entitlements, access to accounting records and responsibility for removing hardware. If A's departure would eliminate half the capacity, the remaining institutions need a reduced-capacity plan. An exit right that strands every other member's work creates bargaining power the allocation table does not show.

The proposed trial records waiting time by institution and job size, completed work, idle reservations, outage credits, disputed charges, review time and staff effort. These measures answer different questions. High utilization could coexist with severe exclusion of new projects; few appeals could mean accurate billing or an inaccessible appeal process.

At the review, members should compare the evidence with the charter's stated aims and investigate who is missing from it, including projects that never submitted a job. The trust architecture consists of those enforceable responsibilities and opportunities for correction. Scheduling algorithms help execute it, while institutions remain responsible for deciding what access, fairness and acceptable failure mean in this particular pool.

[^ostrom]: Elinor Ostrom, [“Beyond Markets and States: Polycentric Governance of Complex Economic Systems”](https://faculty.sites.iastate.edu/tesfatsi/archive/tesfatsi/BeyondMarketsAndStates.NobelLecture.EOstrom2009.pdf), Nobel Prize Lecture, 8 December 2009, §§2A, 4E and 8. The linked file is the primary lecture text preserved by Iowa State University. The revised journal article appeared in *American Economic Review* 100(3), June 2010, pp. 641–672, [DOI: 10.1257/aer.100.3.641](https://www.aeaweb.org/articles?id=10.1257/aer.100.3.641).
[^drf]: Ali Ghodsi, Matei Zaharia, Benjamin Hindman, Andy Konwinski, Scott Shenker and Ion Stoica, [“Dominant Resource Fairness: Fair Allocation of Multiple Resource Types”](https://www.usenix.org/legacy/events/nsdi11/tech/full_papers/Ghodsi.pdf), *USENIX NSDI 2011*, §§3–4 and 6. The case's weekly entitlement calculation is not an implementation of DRF.
[^forests]: Elinor Ostrom and Harini Nagendra, [“Insights on linking forests, trees, and people from the air, on the ground, and in the laboratory”](https://pmc.ncbi.nlm.nih.gov/articles/PMC1838564/), *PNAS* 103(51), 19 December 2006, pp. 19224–19231, especially “From the Ground: Cross-Sectional Data,” “From the Ground: Over-Time Data” and “Discussion.” [Primary article PDF](https://www.stockholmresilience.org/download/18.7549e4d91267b3b988780004267/Ostrom%2BNagendra%2B2006.pdf).
[^experiments]: Elinor Ostrom, James Walker and Roy Gardner, [“Covenants with and without a Sword: Self-Enforcement Is Possible”](https://dlc.dlib.indiana.edu/dlcrest/api/core/bitstreams/0afb3404-76da-473c-ae70-b0f489e84624/content), conference manuscript presented 26–29 September 1991, §§V–VIII. The published article is [“Covenants with and without a Sword: Self-Governance Is Possible”](https://www.cambridge.org/core/journals/american-political-science-review/article/abs/covenants-with-and-without-a-sword-selfgovernance-is-possible/2191864CCB589D4B3528090CB596C254), *American Political Science Review* 86(2), June 1992, pp. 404–417, DOI: 10.2307/1964229. The section references here follow the accessible 1991 manuscript; no experimental outcomes are asserted for the proposed compute pool.
