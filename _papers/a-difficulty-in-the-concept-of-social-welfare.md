---
title: "A Difficulty in the Concept of Social Welfare"
slug: a-difficulty-in-the-concept-of-social-welfare
paper_authors: ["Kenneth J. Arrow"]
venue: "Journal of Political Economy 58(4), pp. 328–346"
year: 1950
paper_url: "https://www.journals.uchicago.edu/doi/10.1086/256963"
pdf_url: "https://www.stat.uchicago.edu/~lekheng/meetings/mathofranking/ref/arrow.pdf"
doi: "10.1086/256963"
annotator: guillaume-lauzier
annotated: 2026-12-06
deck: "Three voters can each rank three proposals consistently and still produce a majority cycle. Arrow asks which promises a collective ranking can keep."
key_results:
  - "Pairwise majority comparisons can form a cycle even when each person's preferences are transitive."
  - "Arrow's framework exposes a conflict between allowing unrestricted preferences and demanding several properties of the collective ordering at once."
  - "A voting rule's input, the kind of answer it returns, and the conditions it promises together determine whether the theorem applies."
tags: [governance, coordination]
---

{% include research-revision.html %}

## Which proposal has majority support?

Three maintainers must choose one use for a grant. They can commission an audit, improve the documentation, or build a test suite. Each maintainer ranks all three. Everyone submits a complete ballot and nobody changes their mind.

| Maintainer | First choice | Second choice | Third choice |
| --- | --- | --- | --- |
| Noor | Audit | Documentation | Tests |
| Inez | Documentation | Tests | Audit |
| Alex | Tests | Audit | Documentation |

Audit beats documentation by two votes to one. Documentation beats tests by the same margin. Yet tests beat audit. If the chair holds a runoff between audit and documentation first, tests win the final round. If documentation faces tests first, audit wins. The choice of agenda changes the winner with exactly the same ballots. This is a version of the majority cycle with which Arrow opens the paper.[^original]

## From a cycle to an impossibility theorem

The example identifies a weakness in one familiar procedure. Arrow asks a harder question. Could *any* procedure turn individual rankings into a complete, transitive social ranking while preserving a set of conditions on how it treats the ballots?

In the standard later formulation, every profile of individual rankings is admissible. If everyone strictly prefers one option to another, the social order must respect that preference. The social comparison of two options must depend only on how individuals rank that pair. Finally, no single voter may always dictate the social order. With at least three options and a finite electorate of two or more voters, these requirements are jointly incompatible. The 1950 article develops the problem using conditions on positive response and on whether any comparison is imposed in advance. Later formulations refined the assumptions. The example above illustrates the problem without proving the general theorem.[^original][^formulation]

Independence has a precise consequence. Suppose everyone leaves their relative ranking of audit and tests untouched but some voters move documentation up their ballots. A procedure satisfying independence must leave the social comparison of audit and tests unchanged. A procedure that awards points by position can instead treat the changed points as relevant information. Choosing such a rule amounts to deciding which information the group wants to use.

## What a governance charter should specify

A binary ratification vote answers a narrower question than a ranking of three grants. Its agenda has already established which proposal gets compared with the status quo. In the grant example, a charter could publish the order of runoffs in advance, permit amendments, or collect judgments about the intensity of preferences. Each choice changes something identifiable about the procedure. Recording the ballots on a replicated ledger would preserve the count for later inspection. The charter still determines the question that count answers.

Start with the cycle on pp. 328–329, read the conditions in Part III, and then return to the possibility theorem in Part IV. For a complementary question about who gets to devise and revise the rules, read [Elinor Ostrom on polycentric governance](/papers/beyond-markets-and-states/).

[^original]: Kenneth J. Arrow, [journal article](https://www.journals.uchicago.edu/doi/10.1086/256963) and [full text](https://www.stat.uchicago.edu/~lekheng/meetings/mathofranking/ref/arrow.pdf), 1950, Parts I, III, and IV.
[^formulation]: The [Stanford Encyclopedia of Philosophy, “Arrow's Theorem,” §§3–4](https://plato.stanford.edu/entries/arrows-theorem/) explains the standard conditions. Susumu Cato traces the revision of the original axioms in [“Alternative proofs of Arrow's general possibility theorem”](https://doi.org/10.1007/s40505-013-0012-6), 2013.
