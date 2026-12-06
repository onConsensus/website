---
title: "Manipulation of Voting Schemes: A General Result"
slug: manipulation-of-voting-schemes
paper_authors: ["Allan Gibbard"]
venue: "Econometrica 41(4), pp. 587–601"
year: 1973
doi: "10.2307/1914083"
paper_url: "https://www.jstor.org/stable/1914083"
pdf_url: "https://www.eecs.harvard.edu/cs286r/courses/fall11/papers/Gibbard73.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "A ballot can be counted exactly as cast while giving its voter a reason to report a different ranking. Which voting rules can always reward candor?"
key_results:
  - "With unrestricted rankings and at least three attainable winners, every deterministic, nondictatorial single-winner rule admits a case where one voter benefits from misreporting."
  - "The profitable change is measured against the voter’s own preferences while all the other ballots are held fixed."
  - "The theorem establishes that such a case exists. Its frequency and practical importance depend on how an electorate votes."
tags: [governance, voting, social-choice]
---

{% include research-revision.html %}

## One ballot, two winners

Five reviewers must award one grant. They rank four proposals, A through D. A first-place ranking earns three points, second place earns two, third place earns one and fourth place earns zero. Highest score wins, with a fixed order to break ties. The chair has already received four ballots, ranked BACD, BADC, CABD and DBAC. Asha, the fifth reviewer, prefers A, then B, then C, then D.

| Points by proposal | A | B | C | D | Winner |
| --- | ---: | ---: | ---: | ---: | --- |
| Four ballots already received | 7 | 9 | 4 | 4 | |
| Final totals if Asha reports ABCD | 10 | 11 | 5 | 4 | B |
| Final totals if Asha reports ACDB | 10 | 9 | 6 | 5 | A |

With either ballot Asha gives A three points. The difference comes from where she puts B. Reporting her true ranking awards two points to the closest competitor. Moving B to last place makes A the winner. Both results are decisive before the tie rule comes into play. This is an illustrative instance of the kind of incentive Gibbard defines.[^gibbard]

## What would truthful voting have to guarantee?

A rule is strategy-proof if, for every voter and every set of other ballots, reporting that voter’s true preferences is at least as good for them as any alternative report. One example settles whether this particular points rule meets the guarantee. Gibbard’s theorem covers an entire family of rules.[^theorem]

Suppose a rule accepts every possible combination of rankings and chooses one winner deterministically. At least three different candidates must be capable of winning across the possible ballots. Under those conditions, guaranteeing truthful reporting as a dominant strategy gives one voter decisive power. For a nondictatorial rule, some combination of preferences and ballots must instead permit a profitable change. The proof supplies no estimate of how often such a combination occurs or whether a voter has enough information to recognize it.[^theorem]

Read section 1 for the motivating example and section 3 for the general result. A governance charter can narrow the agenda to two options or restrict the rankings it admits. Those choices change which theorem applies and who controls the matters brought to a vote. [Arrow’s paper on social welfare]({{ '/papers/a-difficulty-in-the-concept-of-social-welfare/' | relative_url }}) asks a neighboring question about the collective ordering a procedure produces from individual preferences.

[^gibbard]: Allan Gibbard, [published article](https://www.jstor.org/stable/1914083), 1973, pp. 587–590. The grant ballots and totals here are a separate worked example.
[^theorem]: Gibbard, [full text](https://www.eecs.harvard.edu/cs286r/courses/fall11/papers/Gibbard73.pdf), sections 2 and 3, including the corollary for voting schemes.
