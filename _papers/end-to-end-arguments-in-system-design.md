---
title: "End-to-End Arguments in System Design"
slug: end-to-end-arguments-in-system-design
paper_authors: ["Jerome H. Saltzer", "David P. Reed", "David D. Clark"]
venue: "ACM Transactions on Computer Systems 2(4), pp. 277–288"
year: 1984
paper_url: "https://web.mit.edu/Saltzer/www/publications/endtoend/endtoend.pdf"
doi: "10.1145/357401.357402"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A network can acknowledge every packet of a file while its recipient stores the wrong bytes. Where should the check for a successful transfer live?"
key_results:
  - "Some guarantees require knowledge held by the application. A communication subsystem can perform its own job correctly and still leave those guarantees untested."
  - "Detecting errors close to where they occur can save the cost of repeating a long operation. The value of that extra check depends on the workload."
tags: [distributed-systems, reliability, verification]
---

{% include research-revision.html %}

## What did the receipt actually certify?

A city archive sends a set of council minutes to a second library for safekeeping. Every packet arrives, and the receiving host acknowledges the last one. The archivist wants to delete the temporary transfer copy. Is there enough evidence that the library has stored the minutes? The receiver still has to write the file. A disk that fills up between receipt and storage would leave the sender holding a perfectly accurate receipt for the wrong event.

Saltzer, Reed and Clark use a file transfer to ask where a system has enough information to check a promise. Their example takes a checksum at the source, reads the destination file back from storage, and compares the two checksums before declaring success. A check performed during transit covers a shorter stretch of the journey.[^transfer]

## Write down what counts as success

For the archive, follow the same delivery through three observations.

| Observation | What the archivist can establish |
| --- | --- |
| The receiving host acknowledges the packets. | The data reached the receiving host under the transport protocol’s rules. |
| The application computes a matching digest from its incoming buffer. | The bytes presented to the application match the expected digest, subject to the digest’s error-detection properties. |
| The library reads the saved object back and obtains the expected digest. | At the time of that read, the library could retrieve content matching the source from the intended object. |

The third check answers the transfer question. It still gives the archivist no evidence about how many copies will survive a flood next year. A preservation guarantee would need a retention policy and checks over time. Changing what the archive promises changes where its evidence must come from.

## When a lower-level check pays for itself

Suppose a long transfer usually succeeds, but one link regularly drops packets. Repairing a loss on that link can save the libraries from starting the whole transfer again. The authors make room for such repairs on performance grounds. The appropriate balance depends on how often faults occur and the cost of local recovery compared with repeating the whole operation.[^transfer]

Read the paper’s discussion of delivery acknowledgements alongside [the guide to linearizability](/papers/linearizability/). In one case the question is whether an application finished a request. In the other it is which outcomes a client may observe after the request returns. Both start by giving the word *finished* a precise meaning.[^ack]

[^transfer]: Jerome H. Saltzer, David P. Reed, and David D. Clark, [authors’ copy of the 1984 journal paper](https://web.mit.edu/Saltzer/www/publications/endtoend/endtoend.pdf), especially the file-transfer example and the discussion of performance.
[^ack]: Saltzer, Reed, and Clark, [discussion of delivery acknowledgement](https://web.mit.edu/Saltzer/www/publications/endtoend/endtoend.pdf#page=5). The authors’ [publication record](https://www.mit.edu/~Saltzer/publications/pubs.html) distinguishes the 1981 conference paper from the revised 1984 journal version.
