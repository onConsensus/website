---
title: "The Quiet Violence of Emergency Multisigs"
subtitle: "How signing thresholds, contract permissions, and emergency exceptions determine who can change a protocol."
author: guillaume-lauzier
date: 2026-04-22 09:00:00 +0000
section: governance
tags: [multisig, governance, emergency-powers, dao]
excerpt: "Learn to read an emergency multisig: distinguish signer count from independence, pausing from upgrades, and ordinary timelocks from emergency authority, with documented Optimism and Arbitrum examples."
featured_image: /images/posts/multisig-broadsheet.svg
featured_caption: "Diagram: an emergency multisig as the apex of a notional constitutional pyramid. — On Consensus"
featured: true
block_height: 891204
license: CC-BY-SA-4.0
corrections:
  - date: 2026-04-25
    note: "An earlier version of this piece described the Optimism Security Council as a 4-of-7 multisig. It is, at the time of writing, configured 5-of-8. The headline figure is unchanged; the body has been corrected."
  - date: 2026-04-29
    note: "Footnote 2 originally suggested the legal redaction was at the request of the protocol's foundation; in fact it was at the request of On Consensus's own counsel. The footnote has been rewritten."
  - date: 2026-12-03
    note: "This research revision supersedes the unsupported Optimism 5-of-8 statement in the April 25 correction, the universal claims about multisig powers and conduct, and the purported lending-protocol case study and legal-redaction claims referenced in the April 29 correction. Those historical entries remain for transparency; their assertions are not substantiated by this revision. The body now distinguishes documented configurations checked on December 3, 2026 from illustrative examples."
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
last_modified_at: 2026-12-06
---

{% include research-revision.html slug="quiet-violence-of-emergency-multisigs" %}

An emergency multisig is a group approval mechanism attached to exceptional powers. Those powers may protect users when software fails, but they also create a concentrated route for changing a system. Evaluating that route requires more than counting signers: readers need to know what actions are permitted, which delays apply, and who can revoke the authority.

This article develops that method. The protocol examples describe official documentation checked on **3 December 2026**, not an independent audit of every deployed contract.

## 1. What an m-of-n threshold means

A **multisignature account** requires approvals from multiple authorized accounts. In an **m-of-n** configuration, at least *m* of *n* owners must authorize a transaction through the ordinary signature path. Safe implements this with an owner list and an approval threshold; an owner can itself be a smart contract rather than one person's wallet.[^safe]

For a simple 5-of-7 arrangement, five approvals suffice. Two unavailable owners still leave five who can act; three unavailable owners leave only four. Under the narrow assumption that every owner controls a separate key and there are no alternative authorization paths, an attacker controlling four owners cannot independently authorize a transaction.

These numbers describe **authorization and availability**, not the soundness of the decision. Five people can approve the wrong transaction. Nor is a governance multisig automatically a consensus protocol: authorizing an administrative call is a different task from maintaining agreement over an ordered history despite network faults.

## 2. Seven keys may represent fewer independent decisions

Threshold arithmetic becomes misleading when failures are correlated. Imagine seven signers, five of whom use devices managed by the same organization. A compromise of that management system could affect several signers together. Similarly, five people reading the same compromised transaction preview may independently press “approve” while making the same mistake.

These are hypothetical failure scenarios, not allegations about a named council. They explain why an assessment should distinguish **key separation**, **organizational independence**, and **independent verification**. Different addresses establish none of the latter two by themselves.

A useful review asks who controls each owner's signing process, how replacement keys are authorized, and whether signers can verify the destination, value, function arguments, and network without trusting one shared interface. Independence also creates coordination costs: people in different organizations may be harder to reach during an incident. Raising the threshold can increase resistance to unauthorized approval while reducing the number of unavailable signers the group can tolerate. Neither direction is a universal improvement.

## 3. Map capabilities before judging the threshold

The same 5-of-7 account can have radically different consequences depending on its permissions. Use a capability inventory:

| Capability | What a reader needs to establish |
| --- | --- |
| Pause | Which functions stop, for how long, and who can resume them? |
| Upgrade | Which implementations can change, and is another approval required? |
| Move assets | Which balances, destinations, and spending limits are accessible? |
| Change administrators | Can the group alter its own owners or grant equivalent authority elsewhere? |
| Cancel or schedule proposals | Can it delay governance or introduce actions outside a public vote? |

“Pausable” does not mean that every contract function stops. OpenZeppelin's `Pausable` provides modifiers that developers must apply to the relevant functions; inheriting the module alone does not pause everything.[^pause] A pause can therefore be narrow or broad, depending on implementation.

Also inspect **modules**, which are extensions with their own authorization logic. Safe documents that enabled modules can execute transactions through a separate path and warns that a malicious module can take over an account.[^modules] A dashboard's owner threshold is consequently an incomplete description if a module has broader authority. Record the complete permission graph, including other contracts that can grant, bypass, or replace those permissions.

## 4. Two documented arrangements, with different authority paths

Optimism's official material describes a Security Council of **13 voting members** with a **75% threshold**, corresponding to **10 approvals**.[^op-council] Its OP Stack specification separately describes upgrade control shared between the Security Council and Optimism Foundation in a **2-of-2 arrangement**. It assigns the Guardian role to the Council and distinguishes an optional Pause Deputy that can trigger a pause but cannot independently reset it or unpause.[^op-roles]

These nested roles matter. “Ten signers” is not a complete account of upgrade authority, and the ability to trigger a pause should not be conflated with the ability to replace contract code. A specification also does not establish that every independently operated OP Stack chain uses the same deployment configuration.

Arbitrum's amended constitution describes a **12-member Security Council**. **9-of-12** approval authorizes emergency actions without delay, subject to an emergency mandate and subsequent transparency reporting. Its documented non-emergency path also requires **9-of-12**, but retains the specified waiting and execution phases. The DAO can amend or eliminate Council powers through its constitutional process.[^arbitrum]

How much time does that distinction buy a user? Trace a **non-emergency Council upgrade that sends an L2-to-L1 message** through the amended Arbitrum constitution. Section 3 sends the approved action into Phase 4. Section 2 assigns eight days to the L2 wait on this route. Phase 5 takes at least one rollup challenge period for the message to finalize. Once that step completes, Phase 6 adds a further three days on L1. Phase 7 implements the change. Together the stated waits amount to **at least 11 days plus one challenge period**. The actual execution can be later, for example if nobody redeems the finalized message immediately.[^arbitrum-phases]

For contrast, the constitution allows the same number of signers to act without that delay in a qualifying emergency. A user shown only “nine signatures collected at noon” still lacks the information needed to calculate a deadline. A review should identify the route, the chains involved and the event that started the current wait. The emergency transparency report answers a different question afterwards, when the Council must explain why using the faster authority was justified.[^arbitrum]

## 5. A timelock protects only the paths that pass through it

A **timelock** separates scheduling an operation from executing it. OpenZeppelin's `TimelockController` provides proposer and executor roles and enforces a minimum delay. Changing that minimum through its normal mechanism is itself a timelocked operation.[^timelock]

The practical question is whether the relevant permission belongs exclusively to the timelock. A separate administrator with direct upgrade authority can make a “48-hour governance delay” an incomplete account of the system. Arbitrum's documented emergency route illustrates why ordinary and exceptional paths must be described separately.

A delay can provide time for inspection or exit. Its value depends on whether users receive meaningful notice, understand the proposed change, and can actually withdraw before execution. A pause or settlement delay may limit that opportunity. Conversely, delaying a defensive action can leave an exploitable defect active. Good analysis names this tradeoff and checks which actions receive which delay; it does not equate every fast path with abuse or every waiting period with effective protection.

## 6. Worked example: a fictional bridge council

Consider a fictional bridge with these deliberately simplified rules:

- A 5-of-7 council can pause withdrawals for up to one hour.
- The pause cannot be renewed by that council alone.
- Upgrades require governance approval followed by a 48-hour timelock.
- The council has no direct asset-transfer permission.

A researcher reports a withdrawal-validation bug. Five available council members verify the affected contract and approve the pause. This buys investigation time, but it does **not** fix the bug. Nor can those five signers deploy a repair through an authority the example never granted them.

The one-hour pause and 48-hour upgrade delay now reveal a design gap: the pause expires before the normal repair can execute. A useful review would require a predefined continuation procedure and an explanation of its additional trust assumptions. Simply increasing the signer count would not repair the timing mismatch.

Now suppose three signers are unreachable. Only four remain, so even the temporary pause is unavailable. This is the availability cost of this threshold. The example offers no recommended universal numbers; it shows how timing, scope, and threshold interact.

### Turn the hypothetical charter into an operation matrix

The fictional arrangement can now be reviewed operation by operation. Some cells remain unknown because the example has not granted the corresponding power. Keeping those blanks visible prevents a reader from assuming that the same group controls every administrative action.

| Operation | Authority established in the example | Timing constraint | Evidence still needed in an implementation |
| --- | --- | --- | --- |
| Pause withdrawals | Five of seven council approvals | At most one hour | Exact method, affected contracts, and expiry condition |
| Resume before expiry | Not specified | Not specified | Authorized caller and any separate approval rule |
| Extend the pause | Council alone cannot renew it | No continuation path specified | Whether another authority exists and how it acts |
| Upgrade the implementation | Governance approval and the timelock path | At least 48 hours after scheduling | Proposer, executor, target, payload, and predecessor requirements |
| Transfer assets directly | No council permission granted | No applicable council path | Whether modules or another administrator supply an alternative |
| Replace owners or the threshold | Not specified | Not specified | Administrative method and who can invoke it |

The distinction between proposing and executing matters operationally. OpenZeppelin's `TimelockController` documents separate proposer, executor, and canceller roles. An approved operation still needs to become ready and be executed through its authorized path.[^timelock] A governance vote is therefore only one event in a complete repair procedure.

Constraints can also prevent intended emergency action. Safe documents guards that check transactions and warns that a broken guard can block execution.[^guards] In a deployment review, record whether the pause path is subject to a guard and how recovery from a guard failure works. Having five available owners does not establish that their transaction can execute.

Run the matrix against a concrete transaction before an incident. Resolve the contract address, method, arguments, chain, and expected state change. Then verify that the people expected to approve that transaction can independently recognize those details. This gives the authorization claim an observable operational meaning.

### Measure the interval the emergency action must cover

Extend the same fictional example with an invented drill. All times below are relative to the first observable anomaly in the drill. They illustrate what to measure and are not reported performance for a real council.

| Elapsed time | Event | Record that makes the timing checkable |
| --- | --- | --- |
| 0 minutes | First observable anomaly | Timestamped monitoring evidence |
| 3 minutes | Alert reaches the responders | Delivery and acknowledgment records |
| 8 minutes | Responders validate the affected withdrawal path | Written scope and agreed pause payload |
| 14 minutes | The fifth valid approval arrives | Approvals bound to the same transaction |
| 17 minutes | The pause takes effect on chain | Transaction receipt and verified paused state |
| 77 minutes | The one-hour pause expires | Contract's expiry condition and observed state |

Detection consumed three minutes, validation five, approval six, and submission through effective execution three. The total intervention time was seventeen minutes. These components identify different improvement opportunities. Recruiting more signers would not directly fix delayed alert delivery or a transaction that could not be included.

The first observable anomaly may occur after the underlying fault begins. An incident report should distinguish that unknown exposure from the measured response interval. It should also distinguish the time a transaction is submitted from the time its effect is verified under the chain's confirmation policy.

Now grant the repair procedure an unusually favorable assumption. Suppose governance has already approved the repair and it is scheduled at minute seventeen. Its earliest execution is forty-eight hours later. The pause ends after one hour, leaving a forty-seven-hour interval without that protection before the repair becomes eligible. Any additional governance or execution delay increases the gap.

That calculation turns the original design gap into a measurable requirement. Before relying on this council, the protocol needs a specified way to handle the interval, with its authority, duration, and consequences documented. A monitoring dashboard cannot supply a missing permission. An operator's intention to keep users safe cannot extend a pause whose contract forbids renewal.

Repeat the drill with two owners unavailable, a rejected signature, and a blocked transaction path. Record whether the action completed, which step failed, and how long the functioning path took. Do not replace missing completion times with the intended response target. A slow successful drill and an unavailable emergency mechanism require different fixes.

**Exercise.** If collecting approvals falls from six minutes to one minute, has the forty-seven-hour repair gap been solved? No. Faster approval shortens the period before the initial pause. The gap between a one-hour protective window and a forty-eight-hour repair delay still needs its own procedure. This is why a governance assessment should connect permissions to the full incident timeline.

## 7. Make exceptional authority reviewable

A practical governance review should produce a short, versioned record of the following:

- **Scope:** exact chains, contracts, methods, and asset permissions.
- **Authorization:** ordinary owners, thresholds, modules, and alternative paths.
- **Time:** minimum delays, maximum pause periods, renewal rules, and exceptions.
- **Accountability:** appointment, replacement, removal, and retrospective reporting.

Distinguish restrictions enforced by code from commitments enforced through governance or reputation. A charter can require emergency-only use while the contract accepts any correctly authorized call. That difference determines where users are relying on human judgment.

After an intervention, a useful explanation identifies what happened, which transaction executed, what authorization was used, and why the chosen action was proportionate. Disclosure may need staging while a vulnerability remains exploitable. That should produce an explicit follow-up process, rather than an assumption that an on-chain transaction explains its own purpose.

## 8. Check your understanding and continue reading

**Can a 5-of-7 account act with two owners offline?** Yes, through the ordinary path, if the other five approve. With three offline, it cannot.

**Does a higher threshold prove greater decentralization?** No. Independence, alternative authorization paths, and the breadth of authority still matter.

**Does a published timelock guarantee an exit window?** Only if the relevant action must traverse it and exit remains usable within the available time.

For the separate problem of replicated agreement, continue with [Raft]({{ '/papers/in-search-of-an-understandable-consensus-algorithm/' | relative_url }}). For assessing the evidence behind governance reporting, read the site's [verification guide]({{ '/verify/' | relative_url }}) and [editorial standards]({{ '/standards/' | relative_url }}). The primary documentation below is the starting point for checking a particular deployment, not a substitute for that check.

[^safe]: Safe, [How do Safe Smart Accounts work?](https://docs.safe.global/advanced/smart-account-overview), especially “High Security” and “Advanced access management.” Checked 3 December 2026.
[^pause]: OpenZeppelin Contracts 5.x, [`Pausable`](https://docs.openzeppelin.com/contracts/5.x/api/utils#Pausable). Checked 3 December 2026.
[^modules]: Safe, [Safe Modules](https://docs.safe.global/advanced/smart-account-modules), including execution and security considerations. Checked 3 December 2026.
[^op-council]: Optimism, [Governance, Sequencer & Enterprise Facts](https://optimism.io/blog/optimism-governance-sequencer-enterprise-facts); [OP Security Council dashboard](https://opsc.vercel.app/) documents the 10/13 threshold. Checked 3 December 2026. The threshold here supersedes this article's unsupported historical 5-of-8 correction.
[^op-roles]: Optimism, [Stage 1 Roles and Requirements](https://specs.optimism.io/protocol/stage-1.html), definitions of Proxy Admin Owner, Guardian, and Pause Deputy. Checked 3 December 2026; these are documented roles, not independently verified live permissions on every chain.
[^arbitrum]: ArbitrumDAO, [Amended Constitution](https://docs.arbitrum.foundation/dao-constitution), Section 3, “The Security Council.” Checked 3 December 2026.
[^timelock]: OpenZeppelin Contracts 5.x, [Governance: Timelock](https://docs.openzeppelin.com/contracts/5.x/api/governance#TimelockController), especially roles, scheduling, and `updateDelay`. Checked 3 December 2026.
[^guards]: Safe, [Safe Guards](https://docs.safe.global/advanced/smart-account-guards), transaction checks and the warning about guards blocking execution. Consulted 4 December 2026. This documents a possible mechanism and does not establish that either named council uses it.
[^arbitrum-phases]: ArbitrumDAO, [Amended Constitution, §§2–3](https://docs.arbitrum.foundation/dao-constitution), especially §2 Phases 4–7 and §3 “Non-Emergency Actions,” checked 5 December 2026. The eight-day Phase 4 period applies to an L2-to-L1 message. The constitution gives a different period for actions related to the DAO Treasury. This calculation follows the documented route and makes no claim about the elapsed time for any specific transaction.
