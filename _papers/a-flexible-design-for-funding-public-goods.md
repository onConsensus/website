---
title: "A Flexible Design for Funding Public Goods"
slug: a-flexible-design-for-funding-public-goods
paper_authors: ["Vitalik Buterin", "Zoë Hitzig", "E. Glen Weyl"]
venue: "Management Science 65(11), pp. 5171–5187"
year: 2019
paper_url: "https://pubsonline.informs.org/doi/10.1287/mnsc.2019.3337"
pdf_url: "https://arxiv.org/pdf/1809.06421"
doi: "10.1287/mnsc.2019.3337"
arxiv: "1809.06421"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "Four people giving one dollar each can draw a larger match than one person giving four dollars. The difference is the organizing idea of quadratic funding."
key_results:
  - "The basic rule squares the sum of the square roots of individual contributions to determine total project funding."
  - "The paper derives efficient provision in an idealized model with independent, self-interested contributors and a subsidy sufficient to fund the match."
  - "A capital-constrained version scales the subsidy to fit a finite budget. Contributor identity and coordination affect how a real funding round behaves."
tags: [governance, market-design, coordination]
math: true
---

{% include research-revision.html %}

## One project, two ways to raise four dollars

Imagine a library of open test cases used by dozens of software teams. Each team can download it even if it gives nothing. A sponsor wants to support maintenance and lets users direct part of the grant through their own donations. A dollar-for-dollar match would pay the same subsidy whenever a project received four dollars. The authors ask whether the number of distinct contributors should also change the amount.

For one project, write $$c_i$$ for the total contribution of person $$i$$ in the round. The basic rule sets the funding target to

$$
F = \left(\sum_i \sqrt{c_i}\right)^2 .
$$

The sponsor supplies the difference between this target and the money already donated. Here are three hypothetical ways to raise the same amount, assuming the full match is available.[^paper]

| Donations from distinct people | Direct donations | Total funding target | Sponsor's share |
| --- | ---: | ---: | ---: |
| One gives 4 dollars | 4 | 4 | 0 |
| Two each give 2 dollars | 4 | 8 | 4 |
| Four each give 1 dollar | 4 | 16 | 12 |

Expanding the square explains the change. Each person's own contribution appears once. Every pair of distinct contributors also creates a term equal to twice the square root of the product of their contributions. Those pair terms make up the subsidy. A payment processor could split one person's gift into four installments while processing it. Adding those installments under that person's identity keeps the project's entitlement unchanged.

## Why the extra money might be warranted

If an improvement is worth a little to each of many users, a lone donor weighs the cost against only their own benefit. The authors show how a match tied to other people's contributions can change the return on the donor's next dollar. In their benchmark, people act independently, weigh benefits against private monetary costs, and take the financing of the subsidy as given. Under the model's assumptions, the resulting funding can reflect the combined marginal benefit of the project. The argument establishes a property of the mechanism in that environment. Measuring the value created by an actual grant calls for evidence about what the funded work delivered.[^paper]

## What a finite grant budget changes

Suppose the only eligible project attracts the four one-dollar donors above and the sponsor has just six dollars available. Its nominal subsidy is twelve. At half the full match, the project receives four dollars from donors plus six from the sponsor, for ten dollars total. Across several projects, the paper's capital-constrained version can apply a common fraction to the subsidies. Applying that fraction to each project's *total* would also reduce its donors' own money, producing a different rule.[^limits]

Another operational question is who counts as a separate contributor. Four distinct account names provide too little evidence by themselves to establish four independent people. Even legitimate participants can coordinate. A funding round therefore depends on the rules for recognizing contributors as well as its arithmetic. [John Douceur's paper on the Sybil attack](/papers/the-sybil-attack/) explains why the identity assumption matters across decentralized systems.

Read the funding rule in section 4 of the authors' open version, then read the capital and collusion constraints in section 5. When reviewing a published round, try reconstructing the donor total, nominal subsidy, and actual payout for one project. Those quantities reveal which version of the rule the sponsor actually used.

[^paper]: Vitalik Buterin, Zoë Hitzig, and E. Glen Weyl, [journal article](https://pubsonline.informs.org/doi/10.1287/mnsc.2019.3337), 2019, and the authors' [open manuscript](https://arxiv.org/abs/1809.06421), section 4.
[^limits]: Buterin, Hitzig, and Weyl, [open manuscript, sections 5.1–5.2](https://arxiv.org/pdf/1809.06421), on the capital-constrained rule, collusion, and fraud.
