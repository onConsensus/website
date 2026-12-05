---
title: "When Is an Encrypted Average Exact?"
subtitle: "Four node operators share a timing result. Two encrypted calculations show why a performance chart and a binding vote can need different arithmetic."
author: guillaume-lauzier
date: 2026-12-05 00:00:00 +0000
section: cryptography
tags: [homomorphic-encryption, encrypted-computation, privacy]
excerpt: "Four node operators share a timing result. Two encrypted calculations show why a performance chart and a binding vote can need different arithmetic."
---

> **Research draft for Guillaume Lauzier.** AI drafted this text. The proposed byline is for the human-written edition. The publication’s [editorial standards](https://onconsensus.com/standards/#ai) require human-authored analysis and independent editorial review before publication.

Four node operators agree to publish the mean time it took their machines to validate the same test block. Each will contribute one timing, recorded to the nearest hundredth of a millisecond. A research desk wants a point on a performance chart. A protocol committee wants to decide whether the mean met its 20-millisecond target. The operators would prefer to keep their individual measurements private. Can one encrypted calculation produce a number suitable for both readers?

To make the arithmetic checkable, take four invented readings of 18.12, 19.84, 20.15 and 21.13 milliseconds. Their sum is 79.24. Their mean is 19.81. An encrypted experiment with the BFV scheme recovered the integer 7,924, representing the sum in hundredths of a millisecond. A second experiment with the CKKS scheme recovered a mean of approximately 19.810002656 milliseconds. Understanding why both computations succeeded starts with asking what each ciphertext represents.[^schemes]

## An exact sum has a range

Imagine the committee appoints a custodian to generate a key pair. All four operators encrypt with the same public key and send their ciphertexts to an evaluator. The evaluator adds them and returns one ciphertext to the custodian, who holds the secret key. This arrangement lets the evaluator do its work without reading the four values. The custodian could decrypt any individual ciphertext it obtained, so restricting its access to those ciphertexts matters. The common key also matters. Four operators encrypting under four unrelated keys would require a different protocol to combine their reports.[^roles]

BFV and BGV both support arithmetic on encrypted integers modulo a chosen plaintext modulus. The letters refer to the work of Brakerski, Fan and Vercauteren, and of Brakerski, Gentry and Vaikuntanathan, respectively. In a common integer encoding, the decrypted sum is the exact residue specified by the arithmetic, provided the encryption parameters support the circuit. To turn that residue into a result in milliseconds, the committee also needs a unit, a range and a rule for interpreting the decoded integer.[^exact]

Use hundredths as the unit. The operators submit 1,812, 1,984, 2,015 and 2,113. Suppose the admissible range for this test is zero through 2,500 per operator. Four valid reports sum to at most 10,000. The plaintext modulus 1,032,193 used in the experiment comfortably contains that range, including under the library’s signed decoding convention. The custodian can recover 7,924 unambiguously and divide by 400 in ordinary arithmetic. For the committee’s decision it could instead compare the sum directly with 8,000. That integer comparison implements the 20-millisecond rule exactly for the recorded inputs.

A toy modulus of 4,096 shows what can go wrong before encryption noise enters the picture. The same sum has residue 3,828. Someone reading that residue as an ordinary, nonnegative total would report a mean of 9.57 milliseconds. The modular addition was correct. The mistake was assuming that all possible totals fit the representation. The committee also needs grounds for trusting the input bounds. A signed statement identifies which operator reported a measurement. Enforcing the range on an encrypted input takes a separate validity check.[^encoding]

## What the approximate scheme preserves

CKKS, named for Cheon, Kim, Kim and Song, encodes a vector of real or complex values into a polynomial using a scale. More scale gives the encoding room to represent finer distinctions within the available modulus. Multiplying encoded values multiplies their scales. An operation called *rescaling* brings the scale back down and consumes part of the ciphertext modulus. Rounding enters during that process. The designers treat approximation as part of the arithmetic and analyze how much precision survives the computation.[^ckks]

The performance chart can take advantage of that representation. The evaluator adds the four encrypted readings in milliseconds and multiplies the encrypted sum by a public one-quarter. The custodian receives a ciphertext representing the mean. Knowing four in advance makes this especially simple. If the denominator were also encrypted and variable, a single multiplication by a public constant would no longer compute the requested statistic. The protocol would need a different circuit or a different release rule.

Here is the complete arithmetic experiment, using Python 3.12 and TenSEAL 0.3.16. The inputs appear in the program so readers can reproduce the result. Separate context objects model the custodian and evaluator in one process. A deployment would give those roles separate access to key material. The code creates a new key pair on every call.[^implementation]

```python
from functools import reduce
from operator import add

import tenseal as ts

readings = [1812, 1984, 2015, 2113]  # hundredths of a millisecond

def run(scheme):
    if scheme == "BFV":
        custodian = ts.context(ts.SCHEME_TYPE.BFV, poly_modulus_degree=8192,
                               plain_modulus=1032193, n_threads=1)
        values, encrypt = readings, ts.bfv_vector
    else:
        custodian = ts.context(ts.SCHEME_TYPE.CKKS, poly_modulus_degree=8192,
                               coeff_mod_bit_sizes=[60, 40, 40, 60], n_threads=1)
        custodian.global_scale = 2**40
        values, encrypt = [x / 100 for x in readings], ts.ckks_vector

    public_bytes = custodian.serialize(
        save_secret_key=False, save_galois_keys=False, save_relin_keys=False
    )
    public = ts.context_from(public_bytes, n_threads=1)
    assert not public.has_secret_key()
    result = reduce(add, [encrypt(public, [x]) for x in values])
    if scheme == "CKKS":
        result = result * 0.25
    return result.decrypt(custodian.secret_key())[0]

for _ in range(3):
    print(run("BFV"), run("CKKS"))
```

In three fresh trials BFV returned 7,924 each time. The three CKKS means lay between 19.8100026561 and 19.8100026563 milliseconds, rounded outward at ten decimal places. Their error relative to the recorded mean was about 0.00000266 milliseconds. Fresh encryption can change the final digits on a rerun. BFV used TenSEAL’s default ciphertext modulus for the specified degree. CKKS used the four modulus bit sizes and initial scale shown above. This short circuit needed no ciphertext refresh, also called *bootstrapping*. Longer computations can exhaust their available levels. Bootstrapping can restore room for further operations, while precision already lost in an approximate input remains lost.[^depth]

## The number that decides a vote

Three trials establish that this implementation produced those answers. Setting a binding cutoff requires a bound that applies across the full admissible input range. Suppose, for illustration, that each encoded input contributes at most 0.002 milliseconds of absolute error and that the remaining evaluation and decoding together add at most another 0.001 milliseconds to the mean. Averaging the four input errors contributes at most 0.002, even if all four point in the same direction. The total error bound would then be 0.003 milliseconds. These figures are hypothetical terms of a guarantee. The experiment above measures neither term.

Under that guarantee a reported mean of 19.810 is comfortably below 20. A reported 19.999 corresponds to an interval from 19.996 through 20.002. The latter result cannot settle the vote. The committee could specify an exact tally for close cases, or use the exact integer procedure for every binding decision. Either procedure still inherits the precision of the operators’ original clocks and their rounding convention. Exact encrypted addition can preserve a measurement to its last recorded digit. It cannot reconstruct time that nobody measured.

## What the custodian releases

The evaluator’s ability to add ciphertexts gives it no special authority to decide which four reports belong in the average. Omitting a report would also produce a decryptable ciphertext. A reader who needs assurance about the calculation needs an agreed list of inputs and evidence linking the output to the specified computation. Work on verifiable homomorphic encryption studies how to furnish such evidence when the evaluator might depart from the instructions. Even a proof of that computation would leave each operator responsible for the timing it submitted.[^verification]

Disclosure can also happen through correct answers. Publishing the four-operator total of 79.24 milliseconds and a second total of 58.11 for the first three would reveal the fourth operator’s 21.13 by subtraction. Both encrypted jobs could have run exactly as promised. The choice of which results to release belongs in the privacy design. Differential privacy addresses a separate question about bounding what published statistics reveal about a contributor.[^release]

For the chart, a documented margin of numerical error tells readers what they can learn from a point at 19.81. For the vote, a bounded integer sum makes even a result exactly on 20 decidable. For the four operators, the crucial promise concerns who may combine those answers with another release tomorrow. All three requirements are visible once the committee specifies what the number is supposed to do.

[^schemes]: Microsoft Research, [Microsoft SEAL, introduction and supported schemes](https://github.com/microsoft/SEAL#introduction).

[^roles]: OpenMined, [TenSEAL, encrypted operations and client/server model](https://github.com/OpenMined/TenSEAL). This article’s custodian and single joint reporting round are hypothetical.

[^exact]: Junfeng Fan and Frederik Vercauteren, [*Somewhat Practical Fully Homomorphic Encryption*](https://eprint.iacr.org/2012/144). Zvika Brakerski, Craig Gentry and Vinod Vaikuntanathan, [*Fully Homomorphic Encryption without Bootstrapping*](https://eprint.iacr.org/2011/277).

[^encoding]: Microsoft SEAL, [encoders and plaintext modulus](https://github.com/microsoft/SEAL/blob/main/native/examples/2_encoders.cpp). The toy modulus illustrates integer wraparound only.

[^ckks]: Jung Hee Cheon, Andrey Kim, Miran Kim and Yongsoo Song, [*Homomorphic Encryption for Arithmetic of Approximate Numbers*](https://eprint.iacr.org/2016/421). Microsoft SEAL, [worked CKKS example showing scale and rescaling](https://github.com/microsoft/SEAL/blob/main/native/examples/5_ckks_basics.cpp).

[^implementation]: OpenMined, [TenSEAL 0.3.16 package and installation](https://pypi.org/project/tenseal/0.3.16/). Install that version before running the snippet. BGV is discussed for comparison. The experiment runs BFV and CKKS.

[^depth]: Cheon, Han, Kim, Kim and Song, [*Bootstrapping for Approximate Homomorphic Encryption*](https://eprint.iacr.org/2018/153). The paper extends leveled approximate arithmetic with a ciphertext refresh operation.

[^verification]: Christian Knabenhans, Alexander Viand, Antonio Merino-Gallardo and Anwar Hithnawi, [*vFHE: Verifiable Fully Homomorphic Encryption*](https://pps-lab.com/publications/VFHE/), WAHC 2024.

[^release]: NIST SP 800-226, [*Guidelines for Evaluating Differential Privacy Guarantees*](https://www.nist.gov/publications/guidelines-evaluating-differential-privacy-guarantees). The subtraction example follows directly from the four stated inputs.
