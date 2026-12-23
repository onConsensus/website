# Penguin schedules (#134): review pack

**Status on 23 December 2026: prepared, not reviewed.** Candidate v1.0 on `main` is stale: it pins the draft from
before its prose was written. Do not release it.

## What to decide

| # | Question | Evidence | Suggested answer |
| --- | --- | --- | --- |
| 1 | Do you accept, rewrite or discard the drafted prose? | The title, subtitle, excerpt, opening and four paragraphs were drafted by an AI session on 19 December and are marked as such in the draft | Yours alone |
| 2 | Is a band of three records right? | Protocol: a win needs three or more net records. On a 16-record block, two records are 12.5 points | Accept |
| 3 | Are the selection keys and their order right? | Validation recall first, then log loss, then a fixed order (pooled, FedAvg-32, -16, -4). Log loss decided all nine splits | Accept |
| 4 | Is the narrowest sentence right, with 9 of 9 and 24 of 27? | Recounted from the prediction letters, below | Accept |
| 5 | Is the exposure stated fairly? | 585 of 803 held-out evaluations are rows an earlier analysis had already scored; S4 is the unexposed season | Accept |
| 6 | Are the saturated splits stated? | S6 (44 rows) and S9 (16 rows): always answering Adelie is already perfect | Accept |
| 7 | Is it stated that six splits score one species? | S6 to S11 score Adelie only | Accept |
| 8 | Is the case where most comparisons tie worded fairly? | 24 of 27 tie. A tie means "within two records", not "equal" | Accept |
| 9 | Keep the 156 KB `claims.json`? | It binds 14 tables | Keep |

K14, the registration order, stays recorded as a deviation. Its condition, that the validator-return intake merges
first, has been met since 8 December.

## Checks run on 23 December 2026

`recount_penguin_shift_ranking.py` uses no study code. It rebuilds all nine splits and their validation rows from
`penguins.csv`, and counts all 36 results again from the prediction letters. H1 holds on 9 of 9 splits. H2: 24 of 27
tied; pooled is ahead by 3 on S3 (FedAvg-32) and by 7 and 10 on S4 (FedAvg-16 and FedAvg-32). It does not repeat the
training.

```bash
python3 -I .github/research-desk/owner-reviews/recount_penguin_shift_ranking.py
```

## After you accept the prose

1. The draft's comment and banner are settled and `date:` is set in the same edit.
2. The merge archives a new package.
3. The candidate is rebuilt with the K14 deviation. #299 planned it as v1.1, superseding v1.0. The rules also allow
   v1.0 to be rebuilt in place, because it was never released. **Suggested: rebuild v1.0**, so that readers never see a
   v1.1 without a v1.0.
