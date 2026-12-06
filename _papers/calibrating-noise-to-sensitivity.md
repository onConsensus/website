---
title: "Calibrating Noise to Sensitivity in Private Data Analysis"
slug: calibrating-noise-to-sensitivity
paper_authors: ["Cynthia Dwork", "Frank McSherry", "Kobbi Nissim", "Adam Smith"]
venue: "Theory of Cryptography Conference (TCC 2006), LNCS 3876, pp. 265–284"
year: 2006
doi: "10.1007/11681878_14"
paper_url: "https://www.microsoft.com/en-us/research/publication/calibrating-noise-to-sensitivity-in-private-data-analysis/"
pdf_url: "https://www.microsoft.com/en-us/research/wp-content/uploads/2006/03/dmns06.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "How much noise belongs in a published count? Start by measuring how much one person's record could change the answer."
key_results:
  - "The privacy condition compares the probabilities of observable outputs on neighboring databases."
  - "The Laplace mechanism sets the noise scale using the query’s global sensitivity and a chosen privacy parameter."
  - "For a histogram under the paper’s replace-one-record convention, moving one record between bins changes the sum of absolute count differences by two."
tags: [privacy, differential-privacy, statistics, cryptography]
---

{% include research-revision.html %}

## Follow one survey response

A transit agency asks 100 people which of two routes they prefer. Each respondent contributes one answer. The tally is 40 for the river route and 60 for the hill route. Imagine replacing one person's response while holding the other 99 fixed. The river count can change by at most one. Publishing both counts changes the calculation. Switching one preference from river to hill produces 39 and 61, a total absolute change of two across the two counts.

The paper calls the largest such change over all neighboring databases the query's *sensitivity*. To check a privacy claim, the reader needs the definition of neighbors and the specification of everything being released. In this example, adjacency means replacing one row in a database of fixed size. The sensitivity bound comes from the survey rules, even before the agency sees a response.[^sensitivity]

## What the privacy parameter buys

Take the single river count. The mechanism in Proposition 1 adds a fresh draw from a centered Laplace distribution. Its scale is the sensitivity divided by the privacy parameter, epsilon. At epsilon 0.5 the scale for this query is two respondents. The expected absolute error is two. An individual draw can produce a larger error, even when all the assumptions hold.[^laplace]

Consider the event “the released count falls between 38 and 42.” On neighboring databases the probability of that event can differ by at most a factor of about 1.65, the exponential of 0.5. The same bound holds for every choice of output event and in both directions. It says something about the evidence supplied by observing the release. It leaves the observer free to arrive with prior knowledge about a respondent.[^laplace]

## What else does the agency publish?

The paper assumes the server holding the raw responses is trusted. Its mechanism protects a statistical release. Access to the original response sheet calls for different controls. Releasing additional statistics with fresh randomness also changes the reader’s evidence. Section 3.1 studies successive answers through the whole interaction. A privacy statement for one count cannot automatically cover a dashboard that repeats the query every hour.[^laplace]

For a different question about privacy, read the [interactive proofs guide]({{ '/papers/the-knowledge-complexity-of-interactive-proof-systems/' | relative_url }}). There, a verifier examines evidence for a particular claim. Here, a curator releases approximate information about a population.

[^sensitivity]: Cynthia Dwork, Frank McSherry, Kobbi Nissim, and Adam Smith, [2006 conference paper](https://www.microsoft.com/en-us/research/wp-content/uploads/2006/03/dmns06.pdf), section 3, including the histogram example. The transit survey is an illustration.
[^laplace]: Dwork and colleagues, [“Calibrating Noise According to S(f)”](https://www.microsoft.com/en-us/research/wp-content/uploads/2006/03/dmns06.pdf#page=8), Proposition 1 and the subsequent interactive analysis. The numerical scale follows the Laplace parameter in the proposition.
