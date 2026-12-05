---
title: "When Does Removing Someone from an Encrypted Group Take Effect?"
subtitle: "An eight-device research channel removes a contractor. Follow the TreeKEM update and two competing Commits to find the epoch where access changes."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: cryptography
tags: ["messaging-layer-security", "treekem", "group-encryption"]
excerpt: "An eight-device research channel removes a contractor. Follow the TreeKEM update and two competing Commits to find the epoch where access changes."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

Eight engineers share an encrypted incident channel while commissioning a telescope. One contractor’s access ends at noon. An administrator presses Remove, then posts the afternoon’s access instructions. The contractor’s device has been offline since breakfast. What must have happened between the button press and the new message for the removal to protect that message?

Messaging Layer Security, standardized in RFC 9420, gives the group a sequence of cryptographic states called epochs. A proposal describes a change. A Commit applies changes and starts the next epoch. This makes the moment of removal something that clients can identify in the protocol history. The application still has to ensure that the message follows the accepted change.[^mls]

## A tree of eight devices

Give the engineers’ devices the labels A through H and assume a balanced, fully populated tree. Its lowest pairs are AB, CD, EF and GH. The next level contains ABCD and EFGH. The root covers all eight. Every parent node has a public encryption key. Each member holds private keys along the path from its own leaf toward the root. For this example, assume all parent nodes are populated and there are no unmerged leaves.

These labels describe which members share access to particular private keys. Device F knows the private keys for F, EF, EFGH and the root. Device C knows C, CD, ABCD and the root. Both know the public tree. They can inspect where a key belongs without knowing every corresponding secret. The arrangement allows an update to reach a whole subtree through a shared parent key.

At noon, A commits a proposal to remove E. Removing that leaf blanks the nodes on E’s path, including EF, EFGH and the old root. A also replaces its own leaf key and creates fresh secrets along its update path. To distribute those secrets, it resolves each sibling subtree into the nearest surviving nodes whose keys can cover the remaining members. That operation is defined by the tree’s *resolution* rule.[^tree]

| New secret on A’s path | Recipient key or keys | Devices reached through those keys |
| --- | --- | --- |
| AB | B | B |
| ABCD | CD | C and D |
| Root | F and GH | F, G and H |

There are three new parent nodes and four encryptions of path secrets. B can derive the next secrets up A’s path. C and D start at the ABCD secret and derive upward. F, G and H receive the root’s path secret. A already generated the material. Thus all seven remaining devices can obtain the fresh contribution used in the next epoch’s key schedule.

The reason for the extra encryption at the root is visible in the tree. EFGH used to have one usable parent key, but E knew its private half. After E’s removal, its surviving members are covered by F and GH. Encrypting the new root secret to the former EFGH key would give the removed member a way to obtain it. The resolution splits that audience into two independently covered sets.

This count also shows why “logarithmic update” needs a description of the tree’s state. In our fully populated eight-member tree, an ordinary A update would use three recipient encryptions. Removing E makes it four. If some parent nodes were already blank, the corresponding resolutions could contain more recipients. The table checks this specific tree, independently of network encoding, signatures or the time required for public-key operations.

## The old root is only part of the past

E can retain everything it learned before noon, including old group secrets and downloaded plaintext. In the example it has no private key for B, CD, F or GH. Assuming the remaining devices and new randomness are secure, E therefore cannot decrypt any of the fresh path secrets in the table. The next epoch’s schedule combines fresh key material with the relevant prior state and the group context. Possession of old material alone leaves the fresh contribution missing.[^tree]

For the telescope team, this gives a concrete review question. Which key could the contractor’s device use to obtain the fresh secret? A review that checks only the visible membership list misses that relationship. A test of the removal should examine the actual tree state and recipient cover after the Commit, including the cases where a contractor had multiple devices.

The 2025 analysis by Théophile Wallez, Jonathan Protzenko and Karthikeyan Bhargavan formalizes TreeKEM using an executable specification and a machine-checked symbolic proof. Its treatment composes with work on authenticated group management. The authors also examine how keeping historical secret state affects the guarantee. This research connects the cryptographic claim to protocol details that can disappear in a diagram containing only eight leaves.[^proof]

An application audit still has work to do. It needs to establish which specification its implementation follows, what credentials represent each engineer, how it erases old secrets and which backup facilities retain group state. If a captured device continues reading new secrets from memory, the premise behind recovery after compromise has not been reached. If a person has two enrolled devices, removing one leaf leaves the second membership to be handled explicitly.

## Two valid Commits arrive at once

Return to the noon change. Suppose the group is in epoch 41. A prepares the removal Commit while H, who has not yet received the proposal, prepares an ordinary key update from the same epoch. Both messages can be individually valid. They propose two different successors to the same state.

In the delivery design described in RFC 9750, an ordering service can broadcast one agreed sequence. Clients apply the first valid Commit for an epoch. A client waits to apply its own proposed Commit until it sees which message the service accepted. This is an application and delivery decision with a direct consequence for the removal.[^architecture]

If A’s Commit wins, epoch 42 excludes E and the afternoon message can use that state. If H’s Commit wins, epoch 42 still includes E. A must update its view and propose the removal again. Displaying a local “removal pending” state until the appropriate Commit is accepted makes the user interface correspond to the cryptographic boundary. A timestamp on the original button press cannot establish that boundary by itself.

The ordering service also affects what the engineers can know when delivery fails. A malicious or broken service can show different groups of clients different histories. The architecture describes comparing epoch authenticators through an independent channel as a way to detect such a split. Encryption supplies no delivery receipt for a message that the service simply withholds.[^architecture]

The afternoon instructions are ready once the sender has accepted a group state that excludes all of the contractor’s devices and uses that state for the message. The tree explains how fresh secrets reach the remaining engineers. The Commit history establishes which membership change those secrets implement. The application’s delivery and identity records let an administrator connect that change to the person whose access ended at noon.

[^mls]: Richard Barnes et al., [RFC 9420, *The Messaging Layer Security (MLS) Protocol*](https://www.rfc-editor.org/rfc/rfc9420.html), July 2023, §§3 and 12.4. The telescope team and eight-device trace are illustrative.
[^tree]: Barnes et al., [RFC 9420, §§4.1, 7.4–7.6 and 12.1.3](https://www.rfc-editor.org/rfc/rfc9420.html#section-4.1), on resolution, path updates and removal. Section 8 and §12.4.2 describe the epoch key schedule. The table assumes populated parent nodes and no unmerged leaves before the removal.
[^proof]: Théophile Wallez, Jonathan Protzenko and Karthikeyan Bhargavan, [*TreeKEM: A Modular Machine-Checked Symbolic Security Analysis of Group Key Agreement in Messaging Layer Security*](https://eprint.iacr.org/2025/410), 2025, especially the introduction, security theorem and discussion of key erasure.
[^architecture]: Benjamin Beurdouche et al., [RFC 9750, *The Messaging Layer Security (MLS) Architecture*](https://www.rfc-editor.org/rfc/rfc9750.html), April 2025, §§3.6–3.7, 5.2 and 6.7. The epoch-41 race illustrates the ordering-server approach in §5.2.1.
