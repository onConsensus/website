---
title: "On the Rationale of Group Decision-making"
slug: on-the-rationale-of-group-decision-making
paper_authors: ["Duncan Black"]
venue: "Journal of Political Economy 56(1), pp. 23–34"
year: 1948
doi: "10.1086/256633"
paper_url: "https://www.journals.uchicago.edu/doi/10.1086/256633"
pdf_url: "https://datalaundering.com/download/JofPE-1948-56-23-34.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "Five committee members favor five different waiting periods. One proposal can still defeat every rival in a head-to-head vote."
key_results:
  - "With an odd number of equally weighted voters and strict, single-peaked preferences along a common ordering, the median favorite defeats every alternative by majority vote."
  - "The argument uses how each voter ranks proposals on either side of their favorite. It requires no common measure of how strongly voters feel."
  - "With an even number of voters, ties can make the rule for casting a deciding vote consequential."
tags: [governance, voting, social-choice]
---

{% include research-revision.html %}

## How long should a proposal stay open?

A council must set the number of days between announcing a proposal and voting on it. Its five members favor 2, 4, 7, 11 and 20 days respectively. Each member has one favorite. Starting from that favorite, moving farther in either direction makes the option worse for that member. Everyone uses the same ordering of alternatives, from the shortest wait to the longest. Black calls preference curves with this shape *single-peaked*.[^black]

Only one member gives seven days a first-place vote. Put seven against four, however, and the members whose favorites are 7, 11 and 20 all prefer seven. For each of them, moving from four to seven moves toward their favorite. Put seven against eleven and the members favoring 2, 4 and 7 form a different coalition for seven.

## Why the middle option survives

Try any rival shorter than seven. The same three members with favorites at seven or higher prefer seven. Against any longer rival, the three members with favorites at seven or lower prefer seven. These groups overlap in one person, but their other members change with the rival. Seven can win every pairwise contest without three people sharing a favorite or belonging to a permanent coalition.[^median]

This reasoning also shows what information the chair can leave out. Someone who favors seven might find six much better than eight, or prefer eight to six. Single-peakedness permits either ranking across the two sides. The proof only compares options on the same side of each coalition member’s favorite.

## What goes on the ballot?

Suppose a council member likes two days for urgent decisions and twenty days for a full public consultation, and dislikes every intermediate compromise. That ranking breaks the assumption on the waiting-period scale. The committee can still hold votes, but the sorted list of favorites alone no longer proves which proposal will prevail.

When reading a governance charter, check which options reach a vote and whether other terms are bundled with them. A seven-day wait with a veto and a seven-day wait without one occupy the same point on the calendar while posing different choices. For an example of a majority cycle when arbitrary rankings are allowed, read the [guide to Arrow’s social welfare paper](/papers/a-difficulty-in-the-concept-of-social-welfare/).

[^black]: Duncan Black, [published article](https://www.journals.uchicago.edu/doi/10.1086/256633), 1948, pp. 23–26. The council and waiting periods are an illustrative example.
[^median]: Black, [full text](https://datalaundering.com/download/JofPE-1948-56-23-34.pdf), pp. 27–29, including Figure 3 and the treatment of tied votes.
