---
title: "Probabilistic Encryption"
slug: probabilistic-encryption
paper_authors: ["Shafi Goldwasser", "Silvio Micali"]
venue: "Journal of Computer and System Sciences 28(2), pp. 270–299"
year: 1984
doi: "10.1016/0022-0000(84)90070-9"
paper_url: "https://people.csail.mit.edu/silvio/Selected%20Scientific%20Papers/Encryption/Probabilistic_Encryption.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "If a reader predicts a confidential decision nine times out of ten, how much of that success came from seeing the ciphertext?"
key_results:
  - "Randomized encryption allows many ciphertexts to represent the same message, while the recipient can still decrypt each one."
  - "The security definition asks whether an efficient observer gains a meaningful advantage in predicting any property of the message from its encryption."
  - "The authors give a public-key construction with a security argument based on the difficulty of deciding quadratic residuosity for specified composite moduli."
tags: [cryptography, public-key-cryptography, semantic-security]
---

{% include research-revision.html %}

## Start with the prediction someone can already make

A records office sends an encrypted, fixed-length report for each application. A reader wants to know a single detail about one report, whether it calls for a second review. Historically nine in ten applications have completed the first review without a referral. Someone who always predicts “no referral” can already expect to be correct 90 percent of the time. Keeping the entire report unreadable would say little about whether the ciphertext improves that prediction.

Imagine evaluating two predictors on the same 1,000 cases. Both know the office’s published referral rate. One has only that public information. The other also receives the encrypted reports. If they each produce 900 correct predictions, that observation alone gives no evidence that the reports helped. If the second repeatedly does much better on fresh cases, the gap is the quantity to explain. A single experiment with two chosen predictors cannot establish security against every efficient observer. This thought experiment illustrates the comparison made precise in section 5.[^definition]

## A bit can have many encodings

Goldwasser and Micali allow a sender to make fresh random choices for each encryption. In their construction a message is treated bit by bit. The value of a bit determines the mathematical class from which its ciphertext is drawn. The randomness determines which member represents this instance. The recipient has secret information that makes the class recognizable. The construction's security depends on how hard it is to distinguish the two classes with only the public information.[^construction]

Consider two offices that both send “no referral.” They can produce different strings using the same public key. Merely observing that strings vary would be a poor test of the design. A scheme could vary nearly every part of a string and still expose a particular field. The proof needs to cover what a computationally bounded observer can infer about that field as well.

Read section 1.3 for the randomized model and section 5 for the security definition. Then compare [Shannon’s perfect-secrecy criterion]({{ '/papers/communication-theory-of-secrecy-systems/' | relative_url }}). Shannon asks whether an observation changes the message probabilities at all. Goldwasser and Micali ask what an efficient computation can extract under a stated hardness assumption. The distinction matters whenever a design claims that published encrypted data will protect a decision for years.[^definition]

[^definition]: Shafi Goldwasser and Silvio Micali, [original journal article](https://www.sciencedirect.com/science/article/pii/0022000084900709), 1984, especially sections 1.3 and 5. The records office is an illustrative example.
[^construction]: Goldwasser and Micali, [authors’ copy](https://people.csail.mit.edu/silvio/Selected%20Scientific%20Papers/Encryption/Probabilistic_Encryption.pdf), sections 3–4 and 6 on trapdoor predicates, the encryption scheme, and quadratic residuosity.
