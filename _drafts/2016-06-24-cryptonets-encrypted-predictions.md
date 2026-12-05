---
title: "Why 59,000 Encrypted Predictions an Hour Still Meant a Four-Minute Wait"
subtitle: "CryptoNets packed 4,096 images into one calculation. A factory inspection queue shows where that saves time and where an individual image still has to wait."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
archive_date: "2016-06-24"
section: cryptography
tags: [homomorphic-encryption, deep-learning, private-inference]
excerpt: "24 June 2016 retrospective. CryptoNets packed 4,096 images into one calculation. A factory inspection queue shows where that saves time and where an individual image still has to wait."
slug: 2016-06-24-cryptonets-encrypted-predictions
---

> **Archive retrospective for 24 June 2016.** Written on 5 December 2026 using sources available by the archive date. AI research draft for Guillaume Lauzier. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

In 2016, CryptoNets recognized handwritten digits at a reported rate of almost 59,000 predictions per hour on one PC. A person who submitted a single digit still faced about 250 seconds of network evaluation. Both figures came from the same experiment. Each additional digit could occupy an unused slot in the same batch. An image arriving after a batch started had to wait for the next one.[^timing]

Imagine a ceramics factory hiring a service to grade images of its tiles. The images show an unreleased design, so the factory wants to keep both the photographs and the grades private from the service. An overnight lot and a tile waiting at an inspection station pose the same confidentiality problem. CryptoNets suggests why the two jobs can have very different economics.

## How a network works on a picture it cannot see

In the CryptoNets protocol the customer holds the secret decryption key. The service holds a previously trained model, receives encrypted inputs, evaluates the network and returns encrypted scores. Its weights can remain ordinary numbers on the server. A known weight can multiply an encrypted activation, and an encrypted sum can feed another layer. The service follows a fixed sequence of operations that depends on the model architecture. With the decryption key, the customer can recover the output scores and choose the class.[^protocol]

The researchers used leveled homomorphic encryption. They chose parameters for a computation of bounded depth because multiplication consumes some of the margin available for correct decryption. This shaped the network itself. They trained it with square activations and pooled values by summing them. Successive linear operations could be composed before deployment. Two square layers separated by linear operations produce scores of polynomial degree at most four in the input pixels. Adding a third square would double that upper bound. The final sigmoid used in training could be dropped for classification because it preserves the ordering of the ten output scores. An application that consumed those numerical scores as probabilities would need to revisit that last decision.[^layers]

## Pack the same feature from different images

To follow the packing, picture a separate list for each pixel position. The first list contains the top-left pixel from every image, in order. The second contains the next pixel from those same images. When the network adds two such lists, each image's values meet their partners in the same position. A multiplication works the same way. CryptoNets encoded these parallel positions into polynomials using the Chinese remainder theorem. In algebraic terms, a polynomial operation acts on many independent values at once. This is the single-instruction, multiple-data idea studied in earlier work by Smart and Vercauteren.[^packing]

Here is a two-position example small enough to check by hand. Use arithmetic modulo 17 and a symbol *u* satisfying *u*² = −1. Both 4 and −4 satisfy that equation modulo 17. Evaluate the polynomial 2 + 4*u* at those two values. The results reduce to 1 and 3. Those are our two input features, one from each tile.

Now apply a square activation followed by a bias of one. Algebra gives (2 + 4*u*)² + 1 = 6 − *u* after reduction. Evaluating at 4 and −4 gives 2 and 10, exactly the separate results of squaring 1 and 3 and adding one. The example shows the packing arithmetic before encryption. Its tiny modulus also exposes a numerical constraint. An intended score of 26 would decode as 9, because the two values have the same remainder modulo 17. A real network needs enough room for its encoded intermediate and final values. It also needs ciphertext parameters that allow correct decryption after all the planned operations.[^packing]

## What the clock measured

The ICML paper timed network evaluation on the first 4,096 images of the MNIST test set, on an Intel Xeon E5-1620 at 3.5 GHz with 16 GB of RAM. A full batch took 250 seconds. Multiplying 4,096 by 3,600 and dividing by 250 gives 58,982 predictions per hour, rounded. Input encoding and encryption were timed separately, with a reported throughput of 24,193 images per hour. A full packed upload occupied 367.5 MB in the authors' accounting. They also report 105 classification errors among 10,000 test examples, or 98.95% accuracy. That accuracy measurement and the timed batch have different denominators.[^timing]

Suppose the factory receives exactly one image per second, under one customer's key. Assume a batch starts the instant its last image arrives, with an available worker, and count only waiting and the paper's 250 seconds of evaluation. Under those assumptions, here is the time from an image's arrival to its batch's completion.

| Images per batch | Occupied positions | First image | Last image | Mean over the batch |
|---|---:|---:|---:|---:|
| 256 | 6.25% | 505 s | 250 s | 377.5 s |
| 4,096 | 100% | 4,345 s | 250 s | 2,297.5 s |

At this arrival rate the worker can keep up with either schedule. Batches of 256 arrive six seconds farther apart than the worker needs to process them. Waiting for a full batch makes the first tile wait over an hour for the sake of cheaper evaluation per tile. If a day's images are already available together, the wait to fill the batch disappears. Uploading, encoding and decrypting still take time in either case.

## Who can vouch for the returned grade?

The factory's private key keeps the service from reading the image or its score under the scheme's security assumptions. The service can still observe that the factory submitted a job and when it arrived. Keeping a query private also leaves a distinct contractual question. A ciphertext that decrypts to a plausible grade carries no assurance on its own that the service used the agreed model. Fiore, Gennaro and Pastro formalized the additional requirement of verifying a computation on encrypted data. For a factory comparing suppliers, that is a separate item to evaluate alongside privacy, grade accuracy and the longest wait its inspection station can tolerate.[^verify]

[^protocol]: Ran Gilad-Bachrach and colleagues, [“CryptoNets: Applying Neural Networks to Encrypted Data with High Throughput and Accuracy,” ICML 2016](https://proceedings.mlr.press/v48/gilad-bachrach16.html). The introduction identifies the key holder and the inference setting.
[^layers]: CryptoNets, [sections 2, 3 and 4.2](https://proceedings.mlr.press/v48/gilad-bachrach16.pdf#page=3), for the square activation, the encryption scheme and the changes between training and prediction.
[^packing]: CryptoNets, [sections 3.2.2–3.2.5](https://proceedings.mlr.press/v48/gilad-bachrach16.pdf#page=5), distinguishes packing independent values from using several plaintext moduli to represent a large value. For the earlier SIMD construction see Nigel Smart and Frederik Vercauteren, [“Fully homomorphic SIMD operations”](https://doi.org/10.1007/s10623-012-9720-4), 2014.
[^timing]: CryptoNets, [sections 4 and 4.1 and Tables 2 and 3](https://proceedings.mlr.press/v48/gilad-bachrach16.pdf#page=6). The throughput and message sizes cited here use the ICML proceedings version.
[^verify]: Dario Fiore, Rosario Gennaro and Valerio Pastro, [“Efficiently Verifiable Computation on Encrypted Data”](https://eprint.iacr.org/2014/202), ACM CCS 2014, introduction and security definitions.
