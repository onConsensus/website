---
title: "Which Ballots Made Up the Majority in Maine’s Second District?"
subtitle: "Replaying the certified 2018 count shows how one candidate’s 142,440 votes produce three percentages, and how to check which one belongs on a results screen."
author: guillaume-lauzier
slug: experiment-maine-ranked-choice
date: 2026-12-06 00:00:00 +0000
section: governance
tags: [ranked-choice-voting, election-audits, governance, experiments]
excerpt: "Maine’s 2018 count retained <span data-result='maine-ranked-choice:all-ballots-excerpt'>all 296,077 ballots</span> in its accounts across <span data-result='maine-ranked-choice:rounds'>two rounds</span>. The pool still expressing a candidate preference fell by <span data-result='maine-ranked-choice:newly-inactive-excerpt'>8,253</span>. A small audit fixture reconciles the difference."
---

> **Research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

Jared Golden won Maine’s second congressional district in 2018 with <span data-result="maine-ranked-choice:golden-final">142,440 votes</span> in the final round. Put that count into a dashboard alongside the <span data-result="maine-ranked-choice:all-ballots">296,077 ballots</span> recorded for the contest and it displays <span data-result="maine-ranked-choice:all-share-short">48.11%</span>. Maine’s certified result gives him <span data-result="maine-ranked-choice:final-share-short">50.62%</span>. Both divisions are arithmetically correct. Only the second uses the ballots that still expressed a countable preference between the finalists. A reader who sees the percentage without its denominator has to guess which question the software answered.[^certified]

The official summary fits on one worksheet. It gives the counts before and after elimination, the changes between rounds, three categories of inactive ballots and the number of ballots still counting for candidates. That is enough information to account for every ballot, calculate the victory margin and test the percentage shown to a reader. It also puts a limit on what a developer can reconstruct from aggregate data.[^report]

## Follow the 23,427 votes

Bruce Poliquin led Golden by 2,171 votes in the first round. The two remaining candidates, Tiffany Bond and William Hoar, had <span data-result="maine-ranked-choice:released">23,427 votes</span> between them. Even if either had received every one of those votes, that candidate would still have trailed both leaders. The Secretary of State eliminated Bond and Hoar together and examined the ballots counting for them to determine which could continue.[^decision]

| Candidate | First round | Change | Final round |
| --- | ---: | ---: | ---: |
| Tiffany Bond | 16,552 | −16,552 | 0 |
| Jared Golden | 132,013 | +10,427 | 142,440 |
| William Hoar | 6,875 | −6,875 | 0 |
| Bruce Poliquin | 134,184 | +4,747 | 138,931 |
{: data-result-table="maine-ranked-choice:rounds"}

The two finalists gained 15,174 votes between them. Golden’s gain exceeded Poliquin’s by 5,680, enough to erase the opening deficit and give him a final lead of <span data-result="maine-ranked-choice:margin">3,509</span>. Another <span data-result="maine-ranked-choice:newly-inactive">8,253 ballots</span> ceased to count for a candidate. Adding <span data-result="maine-ranked-choice:golden-gain">10,427</span>, <span data-result="maine-ranked-choice:poliquin-gain">4,747</span> and <span data-result="maine-ranked-choice:newly-inactive-sum">8,253</span> accounts for all <span data-result="maine-ranked-choice:released-pool">23,427 ballots</span> in the transfer pool.[^report]

One tempting chart would draw separate arrows from Bond and Hoar to each finalist. The summary supplies the total leaving each eliminated candidate and the total arriving at each destination. It leaves open how those two sets of totals connect. A chart based on this worksheet can honestly show a pooled transfer. A claim about how many Bond voters ranked Golden next needs additional evidence from the rankings.[^certified]

## Account for inactive ballots in each round

The worksheet already placed 6,453 ballots in inactive categories in the first round, comprising 435 overvotes and 6,018 undervotes. By the final round those categories stood at 533 and 13,838. A third category, exhausted choices, grew from zero to 335. The changes were therefore 98, 7,820 and 335. They sum to exactly the 8,253 missing from the candidate totals. Adding all <span data-result="maine-ranked-choice:inactive-final">14,706 final inactive ballots</span> to the <span data-result="maine-ranked-choice:continuing-final">281,371 continuing ballots</span> restores the original <span data-result="maine-ranked-choice:all-ballots-restored">296,077</span>.[^report]

These categories describe how the tabulator treated a ranking. They establish little about why someone marked the ballot that way. The court’s account gives a concrete 2018 example. Two successive blank rankings before the next finalist could exhaust a ballot. A parser that simply deletes all blanks before interpreting the rankings can change the result. Anyone adapting this fixture to another jurisdiction or election year must supply the rules in force there for skipped ranks, tied ranks and elimination.[^decision]

## Put the denominator in the data

The final numerator stays at <span data-result="maine-ranked-choice:numerator">142,440</span> throughout. It is **<span data-result="maine-ranked-choice:final-share">50.62% of 281,371 final continuing ballots</span>**, **<span data-result="maine-ranked-choice:first-share">49.18% of 289,624 first-round continuing ballots</span>**, and **<span data-result="maine-ranked-choice:all-share">48.11% of all 296,077 ballots in the report</span>**. The printed final-round majority threshold was 140,686. A results screen can show any of the three shares if the label identifies its population. The certified final candidate share uses the first.[^report]

The accompanying Python replay reads an aggregate fixture extracted from the certified workbook. <span data-result="maine-ranked-choice:checks">Six checks</span> compare the reported candidate sums, category changes, total population, newly inactive ballots, outgoing transfers and thresholds. A developer can use the result as a fixture for an election dashboard. A developer testing the display can deliberately swap the two rounds’ denominator fields. The final share should fail its <span data-result="maine-ranked-choice:final-share-short">50.62%</span> expectation even though the winner and every candidate’s vote count still look right.

The source revision matters here. Maine’s archive distinguishes the November 15 uncertified output from the result certified November 26. It also identifies an updated file covering six towns whose cast-vote records had initially failed to upload. The fixture records the certified workbook’s checksum, worksheet and row numbers. That makes a discrepancy traceable to a particular input. Establishing that the paper ballots were interpreted correctly would require separate evidence. The calculation here checks the public arithmetic, the part a results publisher can repeat before displaying a single percentage.[^certified]

## Reproduce the result

The recorded run uses revision `2e9b9ed18411`. To repeat this study from that checkout, run the following command from the repository root.

```sh
python3 scripts/run_experiments.py --study experiment-maine-ranked-choice
```

[Study code](https://github.com/onConsensus/website/blob/2e9b9ed184116960e99ae1ec63919752f8a01259/methodology/experiment-maine-ranked-choice/experiment.py) · [Recorded result data](https://github.com/onConsensus/website/blob/2e9b9ed184116960e99ae1ec63919752f8a01259/methodology/experiment-maine-ranked-choice/result.json) · [GitHub Actions run](https://github.com/onConsensus/website/actions/runs/47656333102)

[^certified]: Maine Secretary of State, [2018 election results and revision notes](https://www3.maine.gov/sos/elections-voting/election-results-data/election-results-2018), including the [certified district summary workbook](https://www3.maine.gov/sos/sites/maine.gov.sos/files/content/assets/updated-summary-report-CD2.xls). The [Maine Legislature’s timeline](https://legis.maine.gov/doc/6098#page=4) confirms the certification date and final counts.
[^report]: Maine Secretary of State, *Summary Report, Congressional District 2*, generated November 21, 2018. The report is reproduced in [Exhibit A, Maine Attorney General’s filing](https://courts.maine.gov/news/question/OJ-26-1%20Brief%20of%20Atty%20Gen%202026-03-06.pdf#page=33). The accompanying fixture uses rows 9–12 and 14–19 of the certified workbook’s “RCV Report” worksheet.
[^decision]: U.S. District Court for the District of Maine, [*Baber v. Dunlap*, findings of fact, pages 4–5](https://www.courthousenews.com/wp-content/uploads/2018/12/maine-ranked-choice.pdf#page=4), December 13, 2018, describing batch elimination, redistribution and handling of blank ranks in this contest.
