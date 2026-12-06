---
title: "Protocols for Public Key Cryptosystems"
slug: protocols-for-public-key-cryptosystems
paper_authors: ["Ralph C. Merkle"]
venue: "1980 IEEE Symposium on Security and Privacy, pp. 122–134"
year: 1980
paper_url: "https://www.ralphmerkle.com/papers/Protocols.pdf"
doi: "10.1109/SP.1980.10006"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A reader who trusts one short value can check a single public key against a large directory. Who vouched for that first value?"
key_results:
  - "A binary hash tree lets a verifier check one directory entry using a sibling value at each level and an authenticated root."
  - "For a balanced tree, doubling the number of entries adds one sibling to the path."
  - "A matching path binds an entry to a particular directory. The directory's enrollment rules and the distribution of its root determine what that tells a reader about a person."
tags: [cryptography, authentication, merkle-tree]
---

{% include research-revision.html %}

## One key in a directory of eight

A federation of archives publishes a directory of eight members and their public keys. A reader wants to verify the key listed for the sixth archive. She already has the directory’s root digest from a bulletin she trusts. Downloading all eight entries and recalculating the root would work. Merkle shows how to obtain the same check from a much shorter receipt.[^merkle]

Number the entries from one to eight. The reader computes the leaf value for entry six. She combines it with three values supplied by whoever serves the directory.

| Step | Value supplied | What the reader can now compute |
| --- | --- | --- |
| 1 | The leaf value for entry five | The digest for entries five and six |
| 2 | The digest for entries seven and eight | The digest for the right half of the directory |
| 3 | The digest for entries one through four | The root digest for all eight entries |

Left and right matter. In the first step, entry five is on the left. In the final step, the newly computed right half goes on the right. Using the agreed encoding, the reader checks whether the resulting root equals the one in her bulletin. For a balanced directory with 1,024 entries, the corresponding receipt needs ten sibling values. The other 1,023 entries can stay on the server.[^path]

## What if the directory lists the wrong person?

Suppose the federation enrolled an outdated key for the sixth archive before it issued the bulletin. The receipt verifies successfully. It establishes that the directory contained this entry when the root was issued. Finding out whether the archive still controls the key requires evidence about enrollment, rotation, and the age of the bulletin. A reader who obtains the entry, the path, and an unverified root from the same source also lacks an independent point of comparison.[^path]

Read the discussion around Figure 1 after [Diffie and Hellman](/papers/new-directions-in-cryptography/). Their work makes a shared secret possible across a public channel. Merkle asks how its participants can authenticate material looked up in a public file. [Haber and Stornetta](/papers/how-to-time-stamp-a-digital-document/) ask a related question about evidence that a particular document existed by a particular time.

[^merkle]: Ralph C. Merkle, [author’s copy of the conference paper](https://www.ralphmerkle.com/papers/Protocols.pdf), 1980. The eight-archive directory is a worked example.
[^path]: Merkle, [tree authentication and Figure 1](https://www.ralphmerkle.com/papers/Protocols.pdf#page=4). The surrounding discussion identifies a falsely registered entry and an incorrectly distributed root as distinct risks.
