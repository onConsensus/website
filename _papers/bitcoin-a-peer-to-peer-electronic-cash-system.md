---
title: "Bitcoin: A Peer-to-Peer Electronic Cash System"
slug: bitcoin-a-peer-to-peer-electronic-cash-system
paper_authors: ["Satoshi Nakamoto"]
venue: "Self-published white paper, bitcoin.org"
year: 2008
paper_url: "https://bitcoin.org/bitcoin.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-05
deck: "Why signatures cannot stop double spending on their own, how computational work orders competing histories, and what confirmations actually establish."
key_results:
  - "Bitcoin combines transaction validation with a chain-selection rule weighted by computational work."
  - "Creating extra identities does not by itself create extra proof-of-work influence."
  - "Settlement confidence depends on confirmation depth and explicit assumptions about adversarial hashpower and communication."
  - "Incentives encourage participation, but the security model must also consider malicious behavior and network attacks."
tags: [consensus, bitcoin, proof-of-work, nakamoto, classical]
math: true
last_modified_at: 2026-12-06
corrections:
  - date: 2026-12-06
    note: "Updated the current editorial attribution to Guillaume Lauzier at his request. Earlier editions and their attribution are available in the repository history."
---

{% include research-revision.html slug="bitcoin-a-peer-to-peer-electronic-cash-system" %}

## The double-spending problem

A digital signature can show that someone authorized a payment. It cannot show that the same person did not authorize a conflicting payment elsewhere. Nakamoto's paper proposes a shared transaction history without a central party deciding which conflicting spend counts.[^whitepaper]

Imagine a payment instruction copied into two envelopes. Both envelopes can contain an authentic signature. The difficulty is establishing a consistent history of what has already been spent. This is the consensus question underneath the currency: how can participants agree on an order when participation is open and messages take time to spread?

The paper is a compact design proposal, not a complete specification of today's Bitcoin software. Read it for the relationship between ownership, ordering, proof of work, and incentives. Use implementation documentation and later research to examine the details and limitations.

## Start with an unspent output

Bitcoin transactions consume earlier **unspent transaction outputs**, or **UTXOs**, and create new outputs. An input identifies the previous transaction and output being spent; spending conditions determine whether the attempted spend is authorized. A wallet balance represents value held across outputs, rather than a single balance field in a global account record.[^transactions]

Consider this invented example:

| Item | Amount |
| --- | ---: |
| An existing output Alice can spend | 50,000 satoshis |
| New output paying Bob | 30,000 satoshis |
| New output returning change to Alice | 19,000 satoshis |
| Difference available as transaction fee | 1,000 satoshis |

The arithmetic is $$50{,}000=30{,}000+19{,}000+1{,}000$$. Suppose Alice also signs another transaction spending that same original output to Carol. Each can satisfy the spending conditions considered separately against the earlier state; both cannot coexist as accepted spends of the same output in one valid history.[^transactions]

This separates two checks: **authorization** asks whether a spend satisfies its conditions; **ordering** determines which competing spend appears in the accepted history. The example does not require either recipient to forge a signature.

## What miners do, and what they cannot decide

A miner constructs a candidate block and searches for a block-header hash meeting a target. Each hash attempt is another trial; finding a qualifying result is expensive in expectation, while checking it is straightforward. Mining software changes the nonce and, as needed, other candidate data to obtain more trials.[^mining]

An illustrative lottery makes the distinction concrete. If a toy target accepts one out of every 1,000 equally likely hash outputs, each independent attempt succeeds with probability $$1/1000$$. The expected number of attempts is 1,000, but a miner might succeed on the first attempt or after many more. This is an expectation, not evidence that exactly 1,000 trials were performed.

Proof of work makes influence depend on a resource rather than the number of claimed identities. Splitting the same mining equipment among a hundred names does not multiply its aggregate hash rate.[^whitepaper]

A **full node** independently checks blocks against its consensus rules. Work does not authorize an otherwise invalid block. When choosing among valid competing histories, the relevant comparison is cumulative work, not simply the number of block objects. “Longest chain” is therefore shorthand that can mislead when difficulty differs.[^blockchain]

## Worked example: two valid tips

Assume nodes agree through block H. Two miners independently produce valid children, X and Y, before hearing about the other result. For this example, both blocks satisfy the same difficulty target.

| Observation | Local view |
| --- | --- |
| Some nodes receive X first | Their current chain ends H → X. |
| Others receive Y first | Their current chain ends H → Y. |
| A new block Z extends X | H → X → Z has more work than H → Y. |
| Nodes validate the stronger branch | They can reorganize onto the branch through X. |

The example illustrates an ordinary temporary fork; disagreement near the tip does not alone prove an attack. Transactions found only in Y must be reconsidered against the selected history. A transaction conflicting with one accepted on the stronger branch cannot simply be copied into it.[^blockchain]

Now imagine Bob's payment was in Y and a conflicting spend was in X. Learning that a payment appeared in one valid block was not the same as establishing durable settlement. This is why confirmation depth matters to the interpretation of a payment.

## What a Merkle branch proves about a payment

Block 170 on Bitcoin mainnet is a small test of the simplified payment verification described in section 8. The block contains two transactions. In the usual display order their identifiers start with `b1fea524` (the block reward) and `f4184fc5` (the transfer). A reader who already has the transfer, its position and the header needs just one other 32-byte hash to check inclusion. That hash is the reward transaction's identifier.[^block170]

To reproduce the check, take both full identifiers from the block record. Reverse the bytes of each from display order to Bitcoin's internal order. Concatenate the reward hash first and the transfer hash second, then hash those 64 bytes twice with SHA-256. Reversing the result for display gives a root beginning `7dac2c56` and ending `cb4c10ff`. The full 32 bytes match the root in the block's 80-byte header. Swapping the leaves changes the root. A reader can perform this check without downloading the reward transaction itself.[^merkle]

Now return to Bob's payment on branch Y. Bob could keep a correct proof tying his payment to Y even after his node selected the branch through X. The original header and Merkle branch would still verify together. His confirmation count on the selected chain would have changed. Checking which chain the header belongs to, and independently validating each spend against earlier outputs, are additional steps with different data requirements.[^spv]

## What confirmations mean

**Confirmations** count the payment's containing block and the blocks after it in the selected chain. More depth means an alternative history must overcome more accumulated work. The whitepaper models an attacker's attempt to catch up and shows how its probability depends on the attacker's share of hashing power and the honest chain's lead.[^whitepaper]

A confirmation count is not a universal safety percentage. The model needs assumptions about the adversary, mining behavior, and communication. Nor is a familiar fixed count a mathematical point after which reversal becomes impossible.

Later *Bitcoin Backbone* research makes related properties explicit. **Common prefix** concerns agreement after ignoring a recent suffix of blocks. **Chain quality** concerns how much of the chain is contributed by honest participants. Its ledger results distinguish **persistence**, preserving sufficiently settled transactions, from **liveness**, eventually including appropriate transactions, under a specified hashpower and network model.[^backbone]

These definitions improve the reading question. Instead of asking whether every participant has the identical tip at every instant, ask how large a recent region can remain uncertain, how the uncertainty shrinks, and which assumptions support that conclusion. This is a different contract from a committee protocol's explicit commit certificate.

## Incentives are not a substitute for an adversary model

The whitepaper discusses rewards and fees as reasons to contribute work. That incentive argument is distinct from assuming an attacker has bounded resources. An attacker may value causing failures more than revenue; a security analysis must still describe what that attacker can do.[^whitepaper]

Eyal and Sirer's selfish-mining research studies strategic block withholding that can give a coalition more revenue than its hashpower share would suggest under its model. The profitability threshold depends on assumptions including how honest miners choose between competing branches. This result challenges a simple “following the protocol is always individually optimal” story; it is not a proof that any small miner can deterministically reverse arbitrary payments.[^selfish]

Keep three questions separate when comparing claims: Can an attacker make money by deviating? Can it censor transactions? Can it replace a particular accepted history? A threshold answering one question does not automatically answer the others.

## Network access is part of the security boundary

Heilman and colleagues' eclipse-attack research examines an adversary monopolizing a victim node's peer connections. Controlling what the victim hears can support attacks on mining and payment confirmation. Their 2015 study concerns a particular protocol implementation and proposed countermeasures; it should not be presented as a current exploit report.[^eclipse]

The enduring lesson is about assumptions. A recipient isolated from honest information is not in the same situation as a well-connected recipient observing competing work. “The attacker has less than half the global hash rate” is therefore insufficient as a complete account of every recipient's security. Backbone analyses likewise relate allowable adversarial power to network conditions.[^backbone]

## What a Merkle proof leaves unresolved

Section 8 of the whitepaper describes simplified payment verification using block headers and a Merkle branch linking a transaction to a block. It also distinguishes that method's assumptions from independently checking transactions as a full node. Read the section together with the communication assumptions behind finding the chain with the most work.[^whitepaper]

For an illustrative tree, take four leaves `a`, `b`, `c`, and `d`. Suppose the root is built by hashing each adjacent pair and then hashing those two results. A proof for `c` can supply `d` and the hash of the pair `a,b`. The verifier combines these with `c` to reproduce the root. This is a generic Merkle-tree exercise, not a complete description of Bitcoin's transaction serialization or its tree construction edge cases.

The exercise makes the scope of the evidence easier to state. A successful calculation links the supplied leaf to the specified root under the hash assumptions. Several other questions remain.

| Question | Evidence still needed |
| --- | --- |
| Does the proof refer to the intended transaction? | The correctly parsed transaction and the intended identifier. |
| Does the header belong to the relevant chain? | Header validation and justified selection among available histories. |
| Did the transaction satisfy the spending rules? | The relevant validation context and checks, or an explicit trust assumption. |
| Can another observer retrieve the underlying block? | Access to the data, which the inclusion calculation alone does not provide. |
| Has the payment reached an acceptable settlement depth? | Its place in the selected history and the recipient's stated risk model. |

Imagine an observer receiving a valid inclusion proof for a transaction in a block on a branch that later loses the work comparison. The proof can remain mathematically correct for that block while the transaction no longer appears in the observer's selected history. There is no contradiction. The root names a particular collection of data. It does not promise that every future chain-selection decision will preserve that collection.

For a second exercise, suppose a service supplies the transaction and its branch but refuses to deliver the rest of the block. The recipient may have enough bytes to check that one inclusion claim. This does not establish that the complete block is publicly retrievable. A user interface that labels both facts “verified” has collapsed two separate questions.

These examples suggest a practical way to read security claims. Write the object being checked, the property established, and the assumptions left outside the check. “This transaction is included under this root” is a precise statement. Turning it into “this payment cannot be reversed” requires additional reasoning. So does turning it into “all relevant data is available to everyone.”

Try the exercise without a product name first. Then compare what a header-based client, a fully validating node, and a remote service actually check for the user. The difference is a distribution of verification work and trust, with different resource costs. The companion article on [data availability and light clients](/feed/data-availability-and-light-clients) extends this distinction to sampling and reconstruction.

## Check your understanding

**Can valid signatures appear on two conflicting spends?** Yes. Authorization alone does not establish that an output remains unspent in the selected history.

**Can extra proof of work make an invalid spend valid?** No. Full nodes apply validity rules before selecting a chain among acceptable candidates.

**Does the selfish-mining result mean every minority attacker can always rewrite history?** No. Revenue advantages under a strategy and successful transaction reversal are different claims.

## Reading route

Read the whitepaper's transaction and network sections before its calculations. Recreate the two-tip example, then identify every assumption you would need for a confirmation-risk estimate. Continue to the Backbone paper for formal properties. Compare [PBFT](/papers/practical-byzantine-fault-tolerance/) for authenticated committees and [Paxos](/papers/paxos-made-simple/) for agreement under crash failures; compare their models before comparing their performance.

[^whitepaper]: Satoshi Nakamoto, [*Bitcoin: A Peer-to-Peer Electronic Cash System*](https://bitcoin.org/bitcoin.pdf), 2008, especially sections 1, 4, 6–8, and 11.
[^transactions]: Bitcoin developer documentation, [Transactions](https://developer.bitcoin.org/devguide/transactions.html), input/output model and spending conditions. The numerical payment example above is illustrative.
[^mining]: Bitcoin developer documentation, [Mining](https://developer.bitcoin.org/devguide/mining.html), block construction and header hashing. The toy probability example uses an invented target.
[^blockchain]: Bitcoin developer documentation, [Block Chain](https://developer.bitcoin.org/devguide/block_chain.html), independent validation, proof of work, and competing branches.
[^backbone]: Juan Garay, Aggelos Kiayias, and Nikos Leonardos, [*The Bitcoin Backbone Protocol: Analysis and Applications*](https://eprint.iacr.org/2014/765), EUROCRYPT 2015, with later author revisions available through the linked record. Its guarantees apply to the specified analytical model.
[^selfish]: Ittay Eyal and Emin Gün Sirer, [*Majority Is Not Enough: Bitcoin Mining Is Vulnerable*](https://www.cs.cornell.edu/~ie53/publications/btcProcFC.pdf), Financial Cryptography 2014.
[^eclipse]: Ethan Heilman, Alison Kendler, Aviv Zohar, and Sharon Goldberg, [*Eclipse Attacks on Bitcoin's Peer-to-Peer Network*](https://www.usenix.org/conference/usenixsecurity15/technical-sessions/presentation/heilman), USENIX Security 2015.

[^block170]: Bitcoin mainnet [block 170](https://blockstream.info/block/00000000d1145790a8694403d4063f323d499e655c83426834d4ce2f8dd4a2ee), January 2009. The [transaction identifiers in block order](https://blockstream.info/api/block/00000000d1145790a8694403d4063f323d499e655c83426834d4ce2f8dd4a2ee/txids) and the [serialized header](https://blockstream.info/api/block/00000000d1145790a8694403d4063f323d499e655c83426834d4ce2f8dd4a2ee/header) supply the inputs for this calculation. Prefixes and suffixes in the text are display abbreviations.
[^merkle]: Bitcoin developer reference, [Block Headers and Merkle Trees](https://developer.bitcoin.org/reference/block_chain.html#merkle-trees), including internal byte order and the order of transaction hashes.
[^spv]: Satoshi Nakamoto, [*Bitcoin: A Peer-to-Peer Electronic Cash System*, §8](https://bitcoin.org/bitcoin.pdf#page=5), on linking a payment to a block and the assumptions of simplified verification.
