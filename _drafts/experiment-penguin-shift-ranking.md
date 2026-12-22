---
title: "Does the Schedule Chosen on Validation Rows Hold Up on Held-Out Islands and Seasons?"
subtitle: "Pooled and federated penguin classifiers, compared on predetermined island and season splits."
author: guillaume-lauzier
slug: experiment-penguin-shift-ranking
date: 2026-12-07 00:00:00 +0000
section: research
tags: [federated-learning, classification, experiments]
excerpt: "No schedule beat the schedule chosen on validation rows by three or more held-out penguins on <span data-result='penguin-shift-ranking:h1-excerpt'>9 of 9 island and season splits</span>, and pooled and federated fits tied in <span data-result='penguin-shift-ranking:h2-excerpt'>24 of 27 comparisons</span>."
---

> **Experimental research draft for Guillaume Lauzier.** Prepared with AI research and writing assistance. The [editorial standards](https://onconsensus.com/standards/#ai) require a human-written edition and independent review before publication.

<!--
D12 scaffold for #134. This file is a skeleton, not an edition: the analytical
prose is Guillaume's to write. Every number in a data-result span or a bound
table is checked against methodology/experiment-penguin-shift-ranking/result.json by
verify_article; edit the claims.json binding, never the number.
DRAFTED FOR THE AUTHOR: the title, subtitle, excerpt, opening, the exposure
paragraph, the model-selection paragraph, the paragraph on the three
comparisons that differ and the closing limits paragraph were drafted by a
Claude session on 19 December 2026, at the owner's request, for the author to
accept, rewrite or discard. They are not the author's text.
Review items for the editor (plan, D12): no "±", no "confidence interval" and
no percentage without its correct / support pair in the bound regions; the
narrowest sentence; the exposure labels; the saturated splits; the statement
that six splits score one species.
-->

A team that picks a training schedule on validation rows wants to know whether that choice still holds when the held-out records come from another island or another season. On the fixed splits tested here, it held: no other schedule got three or more held-out records right beyond the one chosen on validation rows. The splits are small and most of their records had already been scored by an earlier analysis, so this is a count for these records, not a rate for other data.

## Registered narrowest claim

Protocol v1 (`methodology/experiment-penguin-shift-ranking/protocol/v1.json`) fixed this sentence before any code existed. The values below are bound to `result.json`.

On nine predetermined island and season splits of <span data-result="penguin-shift-ranking:complete-rows">342 Palmer Archipelago penguin records</span>, no other training schedule beat the one chosen on validation rows by three or more held-out records on <span data-result="penguin-shift-ranking:selection-holds-splits">9 of 9 splits</span>, and pooled and federated fits were within two records in <span data-result="penguin-shift-ranking:pooled-federated-ties">24 of 27 comparisons</span>. Six splits could score Adelie penguins only, on <span data-result="penguin-shift-ranking:saturated">two of those</span> always answering Adelie was already perfect, and <span data-result="penguin-shift-ranking:absent-rows">258 held-out records</span> belonged to a species absent from training. These are counts for three islands and three seasons, most of them records an earlier analysis here had already scored; they do not estimate accuracy on other islands, seasons or datasets.

## Exposure

This study is confirmatory, but its data are not fresh: <span data-result="penguin-shift-ranking:exposed-rows">585 of 803 held-out row evaluations</span> are rows that the parent study, *Which Island Pays for Fewer Training Rounds?*, had already scored. The protocol labels the data `partly_scored`. Only S4, which holds out the 2007 season, has no previously scored record in its held-out set.

Because most held-out records had already been scored, these splits test the schedules on records whose difficulty was partly known in advance; they are not a fresh test. The one wholly unexposed split, S4, is also where pooled and federated schedules differed most. That is an observation about one split. It does not show that exposure narrowed the differences elsewhere.

## Model selection

Each split trains four schedules with the same budget: 32 full-batch gradient steps per site at rate 0.3, starting from zero weights, on the parent's 15-parameter softmax model. Within each island, season and species, every fifth training record in file order is a validation record. The schedule with the highest validation recall is selected; ties go to the lowest validation log loss, then to the order pooled, FedAvg-32, FedAvg-16, FedAvg-4.

| Split | Trained on | Held out | Scored held-out records | Selected | Decided by | Selected schedule correct | Majority baseline correct | No schedule ahead by three or more |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S3 | 2007 | 2009 | 119 of 119 | pooled | validation log loss | 116 of 119 | Adelie, 52 of 119 | yes |
| S4 | 2008 and 2009 | 2007 | 109 of 109 | pooled | validation log loss | 104 of 109 | Adelie, 49 of 109 | yes |
| S5 | 2007 and 2009 | 2008 | 114 of 114 | pooled | validation log loss | 111 of 114 | Adelie, 50 of 114 | yes |
| S6 | Dream and Torgersen | Biscoe | 44 of 167 | pooled | validation log loss | 44 of 44 | Adelie, 44 of 44 | yes |
| S7 | Biscoe and Torgersen | Dream | 56 of 124 | pooled | validation log loss | 56 of 56 | Gentoo, 0 of 56 | yes |
| S8 | Biscoe and Dream | Torgersen | 51 of 51 | pooled | validation log loss | 49 of 51 | Gentoo, 0 of 51 | yes |
| S9 | Dream and Torgersen, 2007 to 2008 | Biscoe, 2009 | 16 of 59 | pooled | validation log loss | 16 of 16 | Adelie, 16 of 16 | yes |
| S10 | Biscoe and Torgersen, 2007 to 2008 | Dream, 2009 | 20 of 44 | pooled | validation log loss | 20 of 20 | Gentoo, 0 of 20 | yes |
| S11 | Biscoe and Dream, 2007 to 2008 | Torgersen, 2009 | 16 of 16 | pooled | validation log loss | 16 of 16 | Gentoo, 0 of 16 | yes |
{: data-result-table="penguin-shift-ranking:selection"}

The selected schedule beat the majority baseline by three or more records on <span data-result="penguin-shift-ranking:baseline-beaten">7 of 9 splits</span>. On S6 and S9 the baseline already answers every scored record correctly, so no schedule can beat it there.

Validation rows never separated the schedules by recall: on every split at least two schedules tied at the top. The tie went to log loss, and log loss ranked the schedules the same way every time, from pooled to the schedule with the most local steps, so pooled was chosen on every split. The study therefore tests one choice, pooled, against three alternatives. It does not test how well validation rows rank schedules in general.

## Pooled against federated

Each cell is D: held-out records pooled gets right and the FedAvg schedule gets wrong, minus the reverse, over the same scored records. Two schedules differ when D is three or more records either way; on a 16-record block that band is two of 16 records.

| Split | Pooled minus FedAvg-4 | Pooled minus FedAvg-16 | Pooled minus FedAvg-32 |
| --- | --- | --- | --- |
| S3 | 0 (tied) | +1 (tied) | +3 (differ) |
| S4 | +1 (tied) | +7 (differ) | +10 (differ) |
| S5 | 0 (tied) | 0 (tied) | +2 (tied) |
| S6 | 0 (tied) | 0 (tied) | 0 (tied) |
| S7 | 0 (tied) | 0 (tied) | 0 (tied) |
| S8 | 0 (tied) | −2 (tied) | −2 (tied) |
| S9 | 0 (tied) | 0 (tied) | 0 (tied) |
| S10 | 0 (tied) | 0 (tied) | 0 (tied) |
| S11 | 0 (tied) | 0 (tied) | 0 (tied) |
{: data-result-table="penguin-shift-ranking:pooled-federated"}

The study publishes <span data-result="penguin-shift-ranking:pair-tables">54 paired tables</span>, each with the row IDs of its discordant records, in `result.json`. In <span data-result="penguin-shift-ranking:discordant-pairs">two pairs</span> the sign of the macro-recall difference disagrees with the sign of D; both are on S5.

Where schedules differed, pooled was ahead, and on every discordant record in those comparisons only pooled was right: by three records against FedAvg-32 when 2009 was held out (S3), and by seven and ten records against FedAvg-16 and FedAvg-32 when 2007 was held out (S4). Each is a single split; the count says what happened there, not how often it would happen.

## Every schedule on every split

Rounds and payload bytes follow the parent's accounting (15 parameters of 8 bytes, both directions, per site and round). Island splits have two training sites, season splits three.

### S3: trained on 2007, held out 2009

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.132 | Adelie 9 of 9; Chinstrap 5 of 5; Gentoo 6 of 6 | Adelie 51 of 52; Chinstrap 22 of 24; Gentoo 43 of 43 | 116 of 119 | selected |
| FedAvg, 4 local steps | 8 | 5,760 | 0.144 | Adelie 9 of 9; Chinstrap 5 of 5; Gentoo 6 of 6 | Adelie 51 of 52; Chinstrap 22 of 24; Gentoo 43 of 43 | 116 of 119 | 0 |
| FedAvg, 16 local steps | 2 | 1,440 | 0.186 | Adelie 9 of 9; Chinstrap 5 of 5; Gentoo 6 of 6 | Adelie 51 of 52; Chinstrap 21 of 24; Gentoo 43 of 43 | 115 of 119 | +1 |
| FedAvg, 32 local steps | 1 | 720 | 0.240 | Adelie 9 of 9; Chinstrap 4 of 5; Gentoo 6 of 6 | Adelie 51 of 52; Chinstrap 19 of 24; Gentoo 43 of 43 | 113 of 119 | +3 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Adelie | 52 of 119 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s3"}

### S4: trained on 2008 and 2009, held out 2007

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.135 | Adelie 19 of 19; Chinstrap 6 of 7; Gentoo 17 of 17 | Adelie 49 of 49; Chinstrap 21 of 26; Gentoo 34 of 34 | 104 of 109 | selected |
| FedAvg, 4 local steps | 8 | 5,760 | 0.145 | Adelie 19 of 19; Chinstrap 6 of 7; Gentoo 17 of 17 | Adelie 49 of 49; Chinstrap 20 of 26; Gentoo 34 of 34 | 103 of 109 | +1 |
| FedAvg, 16 local steps | 2 | 1,440 | 0.184 | Adelie 19 of 19; Chinstrap 6 of 7; Gentoo 17 of 17 | Adelie 49 of 49; Chinstrap 14 of 26; Gentoo 34 of 34 | 97 of 109 | +7 |
| FedAvg, 32 local steps | 1 | 720 | 0.235 | Adelie 19 of 19; Chinstrap 6 of 7; Gentoo 17 of 17 | Adelie 49 of 49; Chinstrap 11 of 26; Gentoo 34 of 34 | 94 of 109 | +10 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Adelie | 49 of 109 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s4"}

### S5: trained on 2007 and 2009, held out 2008

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.125 | Adelie 19 of 19; Chinstrap 9 of 9; Gentoo 14 of 14 | Adelie 49 of 50; Chinstrap 16 of 18; Gentoo 46 of 46 | 111 of 114 | selected |
| FedAvg, 4 local steps | 8 | 5,760 | 0.134 | Adelie 19 of 19; Chinstrap 9 of 9; Gentoo 14 of 14 | Adelie 49 of 50; Chinstrap 16 of 18; Gentoo 46 of 46 | 111 of 114 | 0 |
| FedAvg, 16 local steps | 2 | 1,440 | 0.172 | Adelie 19 of 19; Chinstrap 8 of 9; Gentoo 14 of 14 | Adelie 50 of 50; Chinstrap 15 of 18; Gentoo 46 of 46 | 111 of 114 | 0 |
| FedAvg, 32 local steps | 1 | 720 | 0.225 | Adelie 19 of 19; Chinstrap 7 of 9; Gentoo 14 of 14 | Adelie 50 of 50; Chinstrap 13 of 18; Gentoo 46 of 46 | 109 of 114 | +2 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Adelie | 50 of 114 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s5"}

### S6: trained on Dream and Torgersen, held out Biscoe

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.149 | Adelie 20 of 20; Chinstrap 11 of 12 | Adelie 44 of 44 | 44 of 44 | selected |
| FedAvg, 4 local steps | 8 | 3,840 | 0.153 | Adelie 20 of 20; Chinstrap 11 of 12 | Adelie 44 of 44 | 44 of 44 | 0 |
| FedAvg, 16 local steps | 2 | 960 | 0.167 | Adelie 20 of 20; Chinstrap 11 of 12 | Adelie 44 of 44 | 44 of 44 | 0 |
| FedAvg, 32 local steps | 1 | 480 | 0.184 | Adelie 20 of 20; Chinstrap 11 of 12 | Adelie 44 of 44 | 44 of 44 | 0 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Adelie | 44 of 44 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s6"}

### S7: trained on Biscoe and Torgersen, held out Dream

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.042 | Adelie 17 of 17; Gentoo 23 of 23 | Adelie 56 of 56 | 56 of 56 | selected |
| FedAvg, 4 local steps | 8 | 3,840 | 0.044 | Adelie 17 of 17; Gentoo 23 of 23 | Adelie 56 of 56 | 56 of 56 | 0 |
| FedAvg, 16 local steps | 2 | 960 | 0.051 | Adelie 17 of 17; Gentoo 23 of 23 | Adelie 56 of 56 | 56 of 56 | 0 |
| FedAvg, 32 local steps | 1 | 480 | 0.063 | Adelie 17 of 17; Gentoo 23 of 23 | Adelie 56 of 56 | 56 of 56 | 0 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Gentoo | 0 of 56 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s7"}

### S8: trained on Biscoe and Dream, held out Torgersen

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.137 | Adelie 19 of 19; Chinstrap 11 of 12; Gentoo 23 of 23 | Adelie 49 of 51 | 49 of 51 | selected |
| FedAvg, 4 local steps | 8 | 3,840 | 0.144 | Adelie 19 of 19; Chinstrap 11 of 12; Gentoo 23 of 23 | Adelie 49 of 51 | 49 of 51 | 0 |
| FedAvg, 16 local steps | 2 | 960 | 0.176 | Adelie 19 of 19; Chinstrap 11 of 12; Gentoo 23 of 23 | Adelie 51 of 51 | 51 of 51 | −2 |
| FedAvg, 32 local steps | 1 | 480 | 0.225 | Adelie 19 of 19; Chinstrap 9 of 12; Gentoo 23 of 23 | Adelie 51 of 51 | 51 of 51 | −2 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Gentoo | 0 of 51 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s8"}

### S9: trained on Dream and Torgersen, 2007 to 2008, held out Biscoe, 2009

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.153 | Adelie 13 of 13; Chinstrap 7 of 8 | Adelie 16 of 16 | 16 of 16 | selected |
| FedAvg, 4 local steps | 8 | 3,840 | 0.158 | Adelie 13 of 13; Chinstrap 7 of 8 | Adelie 16 of 16 | 16 of 16 | 0 |
| FedAvg, 16 local steps | 2 | 960 | 0.175 | Adelie 13 of 13; Chinstrap 7 of 8 | Adelie 16 of 16 | 16 of 16 | 0 |
| FedAvg, 32 local steps | 1 | 480 | 0.198 | Adelie 13 of 13; Chinstrap 7 of 8 | Adelie 16 of 16 | 16 of 16 | 0 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Adelie | 16 of 16 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s9"}

### S10: trained on Biscoe and Torgersen, 2007 to 2008, held out Dream, 2009

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.039 | Adelie 11 of 11; Gentoo 15 of 15 | Adelie 20 of 20 | 20 of 20 | selected |
| FedAvg, 4 local steps | 8 | 3,840 | 0.041 | Adelie 11 of 11; Gentoo 15 of 15 | Adelie 20 of 20 | 20 of 20 | 0 |
| FedAvg, 16 local steps | 2 | 960 | 0.048 | Adelie 11 of 11; Gentoo 15 of 15 | Adelie 20 of 20 | 20 of 20 | 0 |
| FedAvg, 32 local steps | 1 | 480 | 0.059 | Adelie 11 of 11; Gentoo 15 of 15 | Adelie 20 of 20 | 20 of 20 | 0 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Gentoo | 0 of 20 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s10"}

### S11: trained on Biscoe and Dream, 2007 to 2008, held out Torgersen, 2009

| Schedule | Rounds | Payload bytes | Validation log loss | Validation correct by species | Held-out correct by species | Held-out correct | Pooled minus this schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Pooled | not applicable | not applicable | 0.152 | Adelie 12 of 12; Chinstrap 7 of 8; Gentoo 15 of 15 | Adelie 16 of 16 | 16 of 16 | selected |
| FedAvg, 4 local steps | 8 | 3,840 | 0.160 | Adelie 12 of 12; Chinstrap 7 of 8; Gentoo 15 of 15 | Adelie 16 of 16 | 16 of 16 | 0 |
| FedAvg, 16 local steps | 2 | 960 | 0.198 | Adelie 12 of 12; Chinstrap 7 of 8; Gentoo 15 of 15 | Adelie 16 of 16 | 16 of 16 | 0 |
| FedAvg, 32 local steps | 1 | 480 | 0.250 | Adelie 12 of 12; Chinstrap 5 of 8; Gentoo 15 of 15 | Adelie 16 of 16 | 16 of 16 | 0 |
| Majority baseline | not applicable | not applicable | not applicable | not applicable | always Gentoo | 0 of 16 | not applicable |
{: data-result-table="penguin-shift-ranking:candidates-s11"}

## Species absent from training

A held-out record whose species has no training record cannot be classified correctly. These records are not scored; the table shows what each schedule labelled them.

| Split | Held-out records of a species absent from training | Labelled by pooled | Labelled by FedAvg-4 | Labelled by FedAvg-16 | Labelled by FedAvg-32 |
| --- | --- | --- | --- | --- | --- |
| S6 | 123 records, Gentoo | Adelie 3; Chinstrap 120; Gentoo 0 | Adelie 3; Chinstrap 120; Gentoo 0 | Adelie 3; Chinstrap 120; Gentoo 0 | Adelie 4; Chinstrap 119; Gentoo 0 |
| S7 | 68 records, Chinstrap | Adelie 68; Chinstrap 0; Gentoo 0 | Adelie 68; Chinstrap 0; Gentoo 0 | Adelie 68; Chinstrap 0; Gentoo 0 | Adelie 68; Chinstrap 0; Gentoo 0 |
| S9 | 43 records, Gentoo | Adelie 0; Chinstrap 43; Gentoo 0 | Adelie 0; Chinstrap 43; Gentoo 0 | Adelie 0; Chinstrap 43; Gentoo 0 | Adelie 1; Chinstrap 42; Gentoo 0 |
| S10 | 24 records, Chinstrap | Adelie 21; Chinstrap 0; Gentoo 3 | Adelie 21; Chinstrap 0; Gentoo 3 | Adelie 21; Chinstrap 0; Gentoo 3 | Adelie 21; Chinstrap 0; Gentoo 3 |
{: data-result-table="penguin-shift-ranking:absent-classes"}

## Worst island on the season splits

On the three season splits the held-out season spans all three islands. Each cell names the island with the lowest macro recall for that schedule and gives its per-species counts. On the six single-island splits the measure is undefined.

| Split | pooled | FedAvg-4 | FedAvg-16 | FedAvg-32 |
| --- | --- | --- | --- | --- |
| S3 | Torgersen: Adelie 15 of 16 | Torgersen: Adelie 15 of 16 | Dream: Adelie 20 of 20; Chinstrap 21 of 24 | Dream: Adelie 20 of 20; Chinstrap 19 of 24 |
| S4 | Dream: Adelie 20 of 20; Chinstrap 21 of 26 | Dream: Adelie 20 of 20; Chinstrap 20 of 26 | Dream: Adelie 20 of 20; Chinstrap 14 of 26 | Dream: Adelie 20 of 20; Chinstrap 11 of 26 |
| S5 | Torgersen: Adelie 15 of 16 | Torgersen: Adelie 15 of 16 | Dream: Adelie 16 of 16; Chinstrap 15 of 18 | Dream: Adelie 16 of 16; Chinstrap 13 of 18 |
{: data-result-table="penguin-shift-ranking:worst-island"}

## Checks against the parent study

The parent's two folds were rerun with the parent's rule as retrospective controls. They are not counted in the results above.

| Control | Held-out season | Schedule | Correct in this study | Correct in the parent study |
| --- | --- | --- | --- | --- |
| S1 | 2008 | FedAvg, 1 local step | 111 of 114 | 111 of 114 |
| S1 | 2008 | FedAvg, 4 local steps | 111 of 114 | 111 of 114 |
| S1 | 2008 | FedAvg, 16 local steps | 111 of 114 | 111 of 114 |
| S2 | 2009 | FedAvg, 1 local step | 117 of 119 | 117 of 119 |
| S2 | 2009 | FedAvg, 4 local steps | 117 of 119 | 117 of 119 |
| S2 | 2009 | FedAvg, 16 local steps | 114 of 119 | 114 of 119 |
{: data-result-table="penguin-shift-ranking:retrospective"}

## Limits

These are the limits registered in protocol v1.

- Three islands and three seasons are the whole set studied. No interval, p-value or population statement is made across islands, seasons or splits.
- In six of the nine splits (S6 to S11) the only scored species is Adelie, so macro recall there is Adelie recall on 16 to 56 records. On S6 and S9 the majority baseline already gets every scored record right.
- Held-out records of a species absent from training are tabulated, not compared.
- Most held-out records had already been scored by the parent study.
- Island splits have two training sites, season splits three; payload bytes follow the site count.
- The tie band is in records, not percentage points.
- No outside implementation checks the trained weights after 32 steps; the oracles are partial. Records may not be independent draws.

In plain terms: these counts describe these records only. Where only Adelie penguins can be scored, a schedule can at best tie a baseline that always answers Adelie, and on two splits that baseline is already perfect. Records of a species missing from training cannot be labelled correctly by any schedule, so they are listed and left out. Two schedules count as different only when one gets at least three more records right, which on the smallest splits is a large share of the records.

## Data credit

The records are the simplified Palmer Penguins dataset distributed by Allison Marie Horst, Alison Presmanes Hill and Kristen B. Gorman under CC0 1.0 Universal ([package](https://allisonhorst.github.io/palmerpenguins/), [data-use information](https://github.com/allisonhorst/palmerpenguins/blob/8957207b78d6ccd1b4654a9dd9c9041b657478ab/README.md#additional-data-use-information)). The field measurements were collected by Kristen Gorman and Palmer Station Antarctica Long Term Ecological Research ([Gorman, Williams and Fraser 2014](https://doi.org/10.1371/journal.pone.0090081)). The study reads the parent's unmodified copy, checked by SHA-256.

## Reproduce

```sh
python3 scripts/run_experiments.py --study experiment-penguin-shift-ranking
```

Audit the same splits on your own data:

```sh
python3 scripts/experiment-tools/split_audit.py --data methodology/experiment-penguin-islands/penguins.csv --splits methodology/experiment-penguin-shift-ranking/protocol/v1.json --label species --groups island,year
```
