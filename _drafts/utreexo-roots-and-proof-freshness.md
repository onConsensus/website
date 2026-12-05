---
title: "Why Does One New Output Change an Old Utreexo Proof?"
subtitle: "An eight-output example follows a Merkle forest through an insertion, separates stored roots from supplied witnesses, and examines the state a compact validator still needs."
author: guillaume-lauzier
date: 2026-12-06 00:00:00 +0000
section: research
tags: ["utreexo", "merkle-trees", "bitcoin", "ledger-design"]
excerpt: "A small Merkle forest shows why compact ledger state still needs current proofs, validation rules and a dependable way to obtain witnesses."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. This manuscript awaits editorial review under the publication’s [editorial standards](https://onconsensus.com/standards/).

A node operator wants to validate a ledger while retaining less of its unspent-output database. One proposal is to keep a compact cryptographic commitment and require evidence that each spent output belongs to the committed set. The operator immediately gains another responsibility: determining which version of the set a supplied proof describes.

Utreexo makes that exchange concrete. Thaddeus Dryja's 2019 paper describes a dynamic accumulator built from a forest of perfect binary Merkle trees. A compact node keeps roots and supporting structural information; other participants can supply membership proofs. Additions and proven deletions update the accumulator.[^utreexo]

Consider an original example with eight output records, named A through H. The letters stand for distinct records already hashed into leaves. The example initially permits additions only, so its tree shapes can be checked without modeling a deletion algorithm. It is a structural exercise, not an implementation benchmark or a claim about Bitcoin's current deployment.

## Seven outputs need three roots

With A through G present, arrange the leaves in perfect trees containing four, two and one leaves. Write ABCD for the root of the four-leaf tree, EF for the two-leaf root, and G for the single-leaf root. A name such as ABCD denotes a recursively computed hash, not a concatenated record stored at the root.

The arrangement follows the binary decomposition of seven: 4 + 2 + 1. A membership proof for E needs the neighboring leaf hash F. Combining E and F reconstructs EF, which the verifier compares with its stored root for that tree. It also needs enough position and structural information to interpret the path correctly.

Now append H. The singleton G combines with H into GH. That two-leaf tree combines with EF into EFGH. The resulting four-leaf tree combines with ABCD, leaving one eight-leaf tree. The operation resembles carrying across the occupied low-order bits of a binary counter. This insertion pattern follows the paper's forest construction.[^utreexo]

Nothing has changed inside output E. Nevertheless, its proof against the new root needs three sibling hashes: F, then GH, then ABCD. The last combination places ABCD on the left. Forgetting left/right position would compute a different tree.

| Quantity in the addition-only example | Before H | After H |
| --- | --- | --- |
| Perfect-tree sizes | 4, 2, 1 | 8 |
| Stored roots | ABCD, EF, G | ABCDEFGH |
| Auxiliary hashes for E | F | F, GH, ABCD |
| Root hash material at 32 bytes per hash | 96 bytes | 32 bytes |
| E's proof hash material | 32 bytes | 96 bytes |

Adding an output has reduced the root storage while increasing this particular proof. The counts include only hashes. They exclude leaf records, target positions, encodings, transaction data and signatures. They should not be read as serialized Utreexo message sizes.

## The old proof is about the old state

After the insertion, E plus F still reconstructs EF. That computation has not become false. Its result simply is not the current eight-leaf root. A verifier that silently accepts the obsolete root would answer a historical membership question while the transaction processor needs a question about its present state.

For this example, a proof holder that retained F can extend the path if it obtains GH and ABCD with the correct structure. It need not download every leaf in those subtrees. Conversely, a holder retaining only F cannot derive their hashes from E and F alone. Small persistent state has moved information requirements to updates, caches and other participants.

An independent check constructed these two forests using SHA-256 and explicit, distinct prefixes for leaf and internal-node inputs. It verified membership for every leaf before and after the insertion, rejected a changed leaf, and confirmed that E's old path did not reach the new root. Those hashing conventions were chosen for the educational check. They are not a reproduction of Utreexo's serialization or protocol hashing.

A useful cache entry in the proposed node therefore records the chain state to which a witness applies. A transaction identifier alone cannot establish that context. Following a different branch or processing another block may require updating or replacing the witness even though the referenced output record is unchanged. The operator should define what happens to cached proofs at a reorganization and test that transition explicitly.

## Two nearby outputs can share evidence

Suppose one transaction spends both E and F after H has been added. Proving them independently uses three auxiliary hashes for E and three for F. These six hash values repeat upper-path information and include each target as its neighbor's sibling.

If the verifier already has both target leaves, it can construct EF itself. It then needs only GH and ABCD to reach the root. The original example's combined proof therefore uses two auxiliary hashes: 64 bytes of hash material instead of the 192 bytes in two separate paths. This comparison again excludes positions and framing.

The primary Utreexo library represents a proof with target positions and a shared list of proof hashes. Its proof-generation code determines which nodes are required for the complete target set. The numerical saving above is our eight-leaf calculation; the library's representation supplies the implementation context.[^proof]

Closeness matters. A transaction whose targets share useful internal nodes can reuse more evidence than a different target arrangement. A communication estimate must identify the target distribution and caching policy. Multiplying a typical single-output path length by every input can miss savings; assuming every batch resembles neighboring E and F can exaggerate them.

## Read the implementation's state variables precisely

For implementation details, this article pins the `utreexo/utreexo` repository at commit `a4a905f65434cd610c9ed8c48e59ce9f55ba06a0`. Its `Stump` stores roots and `NumLeaves`. The source describes `NumLeaves` as the number of leaf positions allocated, and additions increase it. It must not be interpreted as the current number of live unspent outputs after deletions.[^stump]

The same file's update routine verifies the deletion proof, applies the deletions, then adds new leaves. It returns information for updating cached proofs. Deletion handling can change the relevant hashes and structure; the addition-only table above does not implement that behavior. The file also states that a stump can validate supplied proofs but cannot generate proofs on its own.[^stump]

That last boundary affects the node's operating plan. A compact verifier and a proof-serving participant have different storage responsibilities. The original paper describes bridge nodes retaining the forest and an index so they can furnish the evidence compact nodes need.[^utreexo] An operator should identify who supplies those witnesses and what happens when one supplier becomes unavailable. Checking a received proof is useful only after the node has received enough evidence to attempt the check.

## Membership is one part of transaction validity

A malicious peer can offer a root for a set of its own choosing and a perfectly consistent proof about that set. The mathematical check succeeds relative to the supplied commitment. The validator must separately establish that the commitment belongs to the chain state it accepts, through validated history or an explicitly stated bootstrap assumption.

Bitcoin's transaction rules also require an input to refer to an unspent output and forbid spending the same output twice. For ordinary transactions, output value cannot exceed input value. A block header's transaction Merkle root commits to transactions in that block; it is not interchangeable with an accumulator of the current unspent set.[^bitcoin]

Return to the example and imagine two conflicting transactions both referring to E. If each membership check is independently made against the same pre-spend state, both can receive the same affirmative answer about E's presence. The transaction-processing rules must still reject the conflicting use. The proof answers set membership, while authorization, value accounting and the permitted state transition remain additional obligations.

For an implementation trial, the operator could retain counts for root storage, cached witness storage, proof traffic, verification time and time stalled awaiting evidence. The trial should include a newly created output, adjacent targets like E and F, a stale proof, a spent output and a branch change. These are proposed evaluation cases, not reported measurements.

The eight-output calculation establishes a specific trade-off: a smaller root list can coexist with a longer witness for an unchanged output. Keeping the validator small therefore requires a continuing agreement between its accepted chain state, the proofs it receives and the rules it applies to transactions.

[^utreexo]: Thaddeus Dryja, [*Utreexo: A Dynamic Hash-Based Accumulator Optimized for the Bitcoin UTXO Set*](https://eprint.iacr.org/2019/611), 2019, §§4.1–4.5; [author-repository PDF](https://github.com/mit-dci/utreexo/blob/master/utreexo.pdf). The A–H example and byte counts are original calculations.
[^proof]: Utreexo contributors, [`prove.go`](https://github.com/utreexo/utreexo/blob/a4a905f65434cd610c9ed8c48e59ce9f55ba06a0/prove.go), commit `a4a905f65434cd610c9ed8c48e59ce9f55ba06a0`, especially `Proof` and `Pollard.Prove`. Reviewed 6 December 2026.
[^stump]: Utreexo contributors, [`stump.go`](https://github.com/utreexo/utreexo/blob/a4a905f65434cd610c9ed8c48e59ce9f55ba06a0/stump.go), the same pinned commit, especially `Stump`, `Update`, `del` and `add`. The allocation counter described here is specific to this implementation version.
[^bitcoin]: Bitcoin developer documentation, [*Block Chain*](https://developer.bitcoin.org/devguide/block_chain.html), especially the introduction's transaction, UTXO and value rules. Consulted 6 December 2026. These validation requirements are separate from a membership witness.
