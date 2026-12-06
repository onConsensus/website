---
title: "Which Proposal Goes to a Vote Last?"
subtitle: "Seventeen ballots give a council three different winners. The missing detail in the minutes is the order of the motions."
author: guillaume-lauzier
date: 2026-12-07 00:01:00 +0300
section: governance
tags: [governance, voting, social-choice]
excerpt: "Seventeen council members rank three projects. Run all six agenda orders to see why each project can win and which numbers the minutes need to record."
license: CC-BY-SA-4.0
---

> **Research draft for Guillaume Lauzier.** AI prepared this manuscript for a human-written edition and independent review under the publication’s [editorial standards](https://onconsensus.com/standards/#ai).

The minutes say a community software council voted 10 to 7 to fund a support clinic. A maintainer who wanted a build farm asks how the clinic won. She counts twelve ballots that put the build farm ahead of the clinic. Both counts are correct. The build farm lost the opening vote to a third proposal, a release archive. By the time the clinic came up for a decision, the archive was its only opponent.

The council and its ballots are invented. They illustrate a question a maintainer can ask of a real voting tool. If two installations read the same signed rankings but load the proposals in a different order, should they announce the same winner?

## Read each ballot three ways

The council has a grant large enough for one project. The archive would preserve old releases and their dependencies. The build farm would run tests on hardware contributors lack. The clinic would pay maintainers to help users migrate. Each of seventeen members ranks all three proposals, with equal voting weight and no ties. Read each row from the member’s favorite to their last choice.

| Members | First | Second | Third |
| ---: | --- | --- | --- |
| 7 | Archive | Build farm | Clinic |
| 5 | Build farm | Clinic | Archive |
| 4 | Clinic | Archive | Build farm |
| 1 | Clinic | Build farm | Archive |

To compare the archive and the build farm, read just those two names on every ballot. The seven archive supporters and four clinic supporters put the archive higher. The other clinic supporter joins the five build farm supporters on the opposite side. A voter checking the minutes can count all three pairs, including the one the meeting never reached.

| Head-to-head comparison | Votes for first | Votes for second | Margin |
| --- | ---: | ---: | --- |
| Archive over build farm | 11 | 6 | Archive by 5 |
| Build farm over clinic | 12 | 5 | Build farm by 7 |
| Clinic over archive | 10 | 7 | Clinic by 3 |

Follow the winners down the table. The archive beats the build farm, which beats the clinic, which beats the archive. This is a **Condorcet cycle**. Each member supplies a consistent ranking. The council’s majority changes membership from one comparison to the next, so the three victories cannot all fit into one ranking. A proposal that defeated every rival head to head would be a Condorcet winner. All three proposals here lose once.[^cycle]

## Move one item to the end

The council’s amendment procedure takes the first two proposals on its agenda, keeps the majority winner and compares it with the next proposal. In this example the software reads the original ballots at each step. In a live meeting the same arithmetic would follow if everyone attended both votes and always voted for the proposal they ranked higher in the pair before them.[^agenda]

| Opening pair | Opening winner | Final vote | Grant awarded to |
| --- | --- | --- | --- |
| Archive and build farm | Archive, 11–6 | Clinic over archive, 10–7 | Clinic |
| Build farm and clinic | Build farm, 12–5 | Archive over build farm, 11–6 | Archive |
| Clinic and archive | Clinic, 10–7 | Build farm over clinic, 12–5 | Build farm |

In each row the proposal held back until the final vote wins. The survivor of the opening round has already eliminated the one rival that could have beaten the late entrant. Reversing the names within the opening pair changes none of the counts. The three rows therefore cover all six possible orders. If the charter reserves the last position for a particular option, the chair’s discretion shrinks accordingly. A rule that sets the agenda before ballots arrive lets members know which contest they are entering.

## What Arrow’s theorem adds

These ballots show how pairwise majority voting can produce a cycle. Arrow asked a broader question about rules that take individual rankings and produce a complete, transitive social ranking. In the standard formulation with at least three alternatives, a rule that handles every possible profile, respects unanimous strict preferences and satisfies independence of irrelevant alternatives must be dictatorial. Here independence means that if each person keeps the same relative ranking of two options, the group’s comparison of those two must also stay the same. Dictatorship means that one fixed person’s strict preferences always prevail.[^arrow]

The council’s program returns a single project after two votes. Its output supplies no full social ranking. Running it successfully on these ballots therefore settles a narrower question than Arrow’s. Nor do seventeen invented ballots tell us how frequently a real council will face a cycle. Members voting in separate rounds might also anticipate the final contest and change an opening vote. Replaying fixed rankings cannot predict that behavior.[^agenda]

## Give the maintainer a test she can rerun

Store the ordered proposal identifiers alongside the voting rule and the result. A program that silently treats alphabetical display order as the agenda turns a label edit into a possible budget decision. For this fixture, reordering the **ballot rows** must leave every head-to-head count unchanged. Changing the **agenda** must produce the three award decisions above. Publishing the pair totals and the two comparisons actually used gives the maintainer enough information to explain the clinic’s win.

A second fixture checks where that sensitivity ends. Move the archive above the clinic on two of the four ballots that rank the clinic first and the archive second. Those two members now rank archive, clinic, build farm. The archive’s 7–10 loss to the clinic becomes a 9–8 win. Both other comparisons stay the same. The archive now beats both rivals and must win under every agenda. A program that still awards the grant to whichever proposal appears last passes the first fixture by accident. It fails the second for a reason a reader can find on two ballots.

[^cycle]: Hannu Nurmi, [“Aspects of Power Overlooked by Power Indices,” pp. 6–7](https://www.lse.ac.uk/cpnss/assets/documents/voting-power-and-procedures/workshops/2011/Nurmi.pdf#page=6), on cycles, agenda sensitivity and sincere voting.
[^agenda]: Robert Bredereck, Jiehua Chen, Rolf Niedermeier and Toby Walsh, [“Parliamentary Voting Procedures,” §§2–3](https://ijcai.org/proceedings/2015/30), IJCAI 2015. The authors define the amendment procedure and distinguish changing the agenda from changing voters’ reports.
[^arrow]: Kenneth J. Arrow’s [1972 Nobel lecture on economic equilibrium and collective choice, pp. 129–130](https://www.nobelprize.org/uploads/2018/06/arrow-lecture.pdf#page=21). The publication’s [annotated guide to Arrow’s 1950 paper](https://onconsensus.com/papers/a-difficulty-in-the-concept-of-social-welfare/) traces the original theorem and its later formulation.
