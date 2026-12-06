---
title: "How to Share a Secret"
slug: how-to-share-a-secret
paper_authors: ["Adi Shamir"]
venue: "Communications of the ACM 22(11), pp. 612–613"
year: 1979
doi: "10.1145/359168.359176"
paper_url: "https://courses.csail.mit.edu/6.857/2018/files/L09-shamir.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Two trustees can recover an archive key together. What could either trustee have learned while holding one share?"
key_results:
  - "Any threshold-sized set of genuine shares recovers the secret by polynomial interpolation."
  - "With uniformly sampled coefficients, every smaller set of shares has the same distribution for every possible secret."
  - "The threshold determines how many shares can be lost before recovery becomes impossible and how many can be exposed while the secret remains private."
tags: [cryptography, secret-sharing, key-management]
---

{% include research-revision.html %}

## Who can open the archive?

A museum wants any two of three trustees to recover a key for its digital collection. Putting the whole key in three envelopes would give each trustee unilateral access. Cutting the key into three pieces would make a lost piece a lasting problem. Shamir gives the museum a choice of threshold, a minimum number of shares needed for recovery. His two-page paper makes a stronger promise than “guessing the missing piece is hard.” A single share in this example gives its holder no new information about the key.[^shamir]

## Why one share leaves every secret possible

Use the numbers 0 through 16 and do arithmetic modulo 17, wrapping around after 16. Let the museum's illustrative secret be 8. The dealer picks a slope uniformly from those same 17 numbers. Suppose the draw is 5. The line has value 8 at position zero and rises by 5 at each step. The three trustees get the values 13, 1 and 6 at positions 1, 2 and 3 respectively.

The first two trustees can recover the slope. From 13 to 1 is a change of 5 modulo 17. Going back one step from 13 gives 8. Now take the first trustee's point alone. A secret of 6 and slope 7 fits the same point. So do a secret of 13 and a slope of zero. For every candidate secret there is exactly one slope that yields 13. Since each slope was equally likely, observing 13 leaves the trustee's prior odds for those secrets unchanged.

## What the threshold leaves to the trustees

Section 2 replaces the line with a polynomial of degree at most one less than the threshold. Enough distinct points determine the value at zero. The randomness of the other coefficients supplies the privacy guarantee for smaller groups.[^shamir]

The recovery argument assumes genuine shares issued by the dealer for the same key. It gives the museum a reason to protect the integrity of its records alongside their confidentiality. Once trustees reconstruct a key, whoever sees the result can retain a copy. Requiring two people at every future use would need a separate signing or access procedure. The [Sybil guide]({{ '/papers/the-sybil-attack/' | relative_url }}) asks how the museum could establish that three separate people control the trustee identities.

[^shamir]: Adi Shamir, [the original article](https://courses.csail.mit.edu/6.857/2018/files/L09-shamir.pdf), section 1 on threshold policies and section 2 on interpolation and secrecy. The museum and the numbers modulo 17 are worked examples for this guide.
