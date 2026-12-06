---
title: "Counterspeculation, Auctions, and Competitive Sealed Tenders"
slug: counterspeculation-auctions-and-competitive-sealed-tenders
paper_authors: ["William Vickrey"]
venue: "The Journal of Finance 16(1), pp. 8–37"
year: 1961
doi: "10.1111/j.1540-6261.1961.tb02789.x"
paper_url: "https://doi.org/10.1111/j.1540-6261.1961.tb02789.x"
pdf_url: "https://cramton.umd.edu/market-design-papers/vickrey-counterspeculation-auctions-and-competitive-sealed-tenders.pdf"
annotator: guillaume-lauzier
annotated: 2026-12-07
deck: "The highest bidder wins, but the runner-up sets the price. Changing that one rule changes what a bidder gains from guessing a rival’s offer."
key_results:
  - "For one item with private values and a second-price payment rule, bidding one’s own value is a weakly dominant strategy."
  - "When bidders report their values, the item goes to a bidder who values it most. Revenue depends on the competing bids."
  - "Comparisons of expected revenue across auction formats require additional assumptions about bidders and their values."
tags: [governance, mechanism-design, auctions]
---

{% include research-revision.html %}

## One night at the telescope

A research cooperative auctions one night of telescope time. Each lab submits one sealed bid in credits. The highest bidder gets the night and pays the highest competing bid. The other labs pay nothing. Imagine one lab values the night at 50 credits. Its gain from winning is 50 minus its payment. What should it write on the form?

Hold the other bids fixed and compare three possible reports. Each row represents a different set of competitors. The cells show the lab’s gain after payment.

| Highest competing bid | Report 40 | Report 50 | Report 65 |
| ---: | ---: | ---: | ---: |
| 38 | 12 | 12 | 12 |
| 47 | 0 | 3 | 3 |
| 58 | 0 | 0 | −8 |

In the middle row a bid of 40 gives up an observation worth three credits of surplus. In the last row a bid of 65 earns the night, but buying it makes the lab eight credits worse off. In the first row all three bids win at the same price.[^auction]

## Why guessing the runner-up adds nothing

Call the highest competing bid the threshold. Below the lab’s value, winning at that threshold is profitable. Above its value, losing is preferable. When the threshold equals the value, the lab earns zero either way. A bid of 50 makes the preferred choice in every case. This is what *weakly dominant* means here. Another bid can do equally well for particular rival bids, and none can do better. Section III of Vickrey’s paper gives the argument and compares it with paying one’s own bid.[^auction]

## What if the lab’s value changes?

The example treats 50 as the lab’s own valuation, known before bidding. Suppose instead that the slot can be resold, and another lab has better information about the resale price. Seeing that lab’s willingness to pay could change the first lab’s estimate. The fixed-value calculation in the table then leaves out information relevant to the decision.

Allocation and revenue also answer separate questions. Truthful bids of 50, 47 and 38 award the night to the lab that values it at 50 and earn the cooperative 47. A claim about average revenue under another auction format needs a model of bidding under that format. Appendix I works through a symmetric case with values drawn uniformly from zero to one. The [guide to Gibbard’s voting paper](/papers/manipulation-of-voting-schemes/) examines truthful reporting when a rule chooses a collective outcome from rankings.[^revenue]

[^auction]: William Vickrey, [published article](https://doi.org/10.1111/j.1540-6261.1961.tb02789.x), 1961, especially pp. 20–21. The telescope and bid values illustrate the single-item payment rule.
[^revenue]: Vickrey, [full text](https://cramton.umd.edu/market-design-papers/vickrey-counterspeculation-auctions-and-competitive-sealed-tenders.pdf), pp. 15–21 and the single-prize calculation in Appendix I.
