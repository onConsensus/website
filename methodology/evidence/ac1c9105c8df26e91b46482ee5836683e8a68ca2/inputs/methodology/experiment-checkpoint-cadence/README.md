# Checkpoint publication cadence (#132)

When a client catches up from one verified checkpoint to a newer one, does verifying every checkpoint
the log published along the way ever cost fewer consistency-proof hashes than one direct proof? And
are power-of-two publication periods cheaper than their neighbours? This folder implements the
confirmatory protocol in [`protocol/v1.json`](protocol/v1.json) (SHA-256
`3b0d49709ef9bd1693375cab8197d95279a118bce6986cbe4e83fb33db7eb7a5`). The protocol was registered on its
own, before any of this code existed, in 26c8f22 (#216). It holds the definitions, both hypotheses, the
nine controls and the limits. Read it first. This README only explains how to run and check the
implementation.

The grid is partly scored. The parent study,
[`experiment-checkpoint-consistency`](../experiment-checkpoint-consistency/experiment.py), already
published every proof length for size pairs up to 128. 171 of the 406 traces here lie in that range. The
protocol records this as `data_exposure: partly_scored`, and every total in `result.json` is also given
without those traces (`without_retrospective`).

## What runs

**Log.** One synthetic RFC 9162 log of 1,025 entries, ASCII `release-0000` to `release-1024`, SHA-256.
Nodes are hashed with `leaf_hash()` and `parent_hash()` of
[`experiment-merkle-inclusion`](../experiment-merkle-inclusion/experiment.py). Proofs are the node
ranges of the parent's `proof_ranges()`.

**Grid.** The 29 sizes at or next to a power of two, from 1 to 1,025. Each pair `a < b` is a trace
(406). Each trace is served under 27 policies: `direct`, and `periodic-k` for the 26 sizes `k ≤ 513`.
Under `periodic-k` the client verifies one proof to every multiple of `k` strictly between `a` and `b`,
then one to `b`. That gives 10,962 routes, 381,750 hops and 3,641 distinct hops. Route IDs look like
`a65-b1025-periodic-64`.

**Outcomes per route.**

- `H`: proof hashes; bytes are 32 × H.
- `C`: checkpoints verified, one per hop.
- `V`: hash invocations made by [`verifier.py`](verifier.py) while following the RFC 9162 section
  2.1.4.2 steps.

**Oracles.** Each of the 3,641 distinct hops and the 16 fixtures goes to two verifiers, which must agree
case by case:

- `proof.VerifyConsistency` of `github.com/transparency-dev/merkle` v0.0.2, through the parent's
  `verify()`. It runs `go run` in the parent's folder with that folder's `main.go`, `go.mod` and `go.sum`.
- `verifier.py`, written from the RFC steps.

`V` has one implementation only. It is bounded by control `v_bound` and anchored by the hand-worked
counts in control `rfc_examples`.

**Recount.** Control `reported_recomputed` rebuilds `reported` from the CSV route table in three ways, each
over all traces and without the retrospective ones:

- It runs `summarise()` on the parsed rows and compares every section `summarise()` produces: `grid`, `h1`,
  `h2`, `totals`, `alignment`, `direct` and `break_even`. It leaves out `grid.distinct_hops`, which needs the
  checkpoint lists that the table does not carry; control `accounting` checks it.
- `table_totals()`, a separate single pass over the table, recomputes each periodic policy's stratum totals and
  trace counts and the H1 counts. The control then checks that the aligned and unaligned totals add up to each
  policy's total.
- `table_comparisons()`, written apart from both, recomputes the 406 per-trace direct lengths
  (`reported.direct`), the direct policy's totals, every H2 block (periods, hash sums, trace counts,
  verdicts and empty markers, overall and in both stratum splits) and the break-even rows and column
  labels: the outcome and M\* on totals, and the per-trace outcome counts. The break-even `basis` text is
  compared by the first path only.
  It takes the hash size from `hashlib`, not from `DIGEST_BYTES`.

So a fault shared by `summarise()` and `reported` fails the second or third path in every section except
`grid` and `alignment`, which control `accounting` checks against the protocol's planned counts, and the
break-even `basis` text. `route_table` and `vectors` hold the SHA-256 of the emitted table and fixture; the
run recomputes them from the bytes it writes, and no second path checks them.

One test changes, in turn, every value the third path compares (each per-trace direct length, each direct
total, every leaf of every H2 block, every break-even column label and every break-even cell), calls
`table_comparisons_match()` and checks that each change fails. Integers go up and down by one, M\* also moves
by 1/7 and keeps its numerator over a larger denominator, and absent values and present ones swap.
Another appends or removes a direct length, a column label, a break-even row and an H2 block. Others inject
whole faults, such as equal and trade-off swapped in one scope, finer and coarser dominance swapped, M\* at 33
bytes per hash and direct lengths moved between traces.

It runs in the `reproduce` job of every relevant pull request and of the main push. A pass takes about
1 s on a laptop. No bounded dispatch is needed.

## Files

| File | Role |
|---|---|
| `experiment.py` | The method. `--output` writes `result.json` and runs both verifiers. `--emit-routes PATH` writes the 10,962-row route table as CSV. `--emit-vectors PATH` writes the consistency fixture. It loads the parents' `experiment.py` by path. Before running, it checks every parent file the protocol pins against its SHA-256. |
| `verifier.py` | RFC 9162 section 2.1.4.2 verification with a hash count. Shares no code with the generator or with the Go verifier. |
| `result.json` | The digest-checked result. `reported.grid` holds the counts. `reported.h1` holds the primary metric: informative periodic routes cheaper than, equal to and dearer than direct, and again `without_retrospective`. `reported.h2.j1` to `j9` hold the nine paired comparisons, by stratum and `without_retrospective`. `reported.totals` holds H, C and V per policy, overall, by alignment stratum, and each of these again `without_retrospective`. `reported.alignment` holds the informative and aligned trace counts per period. `reported.direct` holds the 406 direct lengths. `reported.break_even` holds the break-even table: outcome and M\* on totals in both scopes, and the per-trace outcome counts in both scopes. `reported.route_table` holds the route table's SHA-256. `reported.vectors` holds the fixture's SHA-256. `fixtures` names, for each vector, the parent study's fixture of the same kind (`parent_fixture`). |
| `claims.json` | `bound` to the draft `_drafts/experiment-checkpoint-cadence.md` (D6). It defines the protocol's primary claim, `cheaper-than-direct`, the article's result markers and three bound tables: per-period totals (`periods`), the H2 comparisons (`h2`) and the break-even trade-offs on totals (`break_even`). |

The fixture [`consistency-vectors.json`](../../scripts/experiment-tools/consistency-vectors.json) holds 16
accept and reject cases with hex fields:

- the three RFC example proofs, 3, 4 and 6 of 7;
- the valid hop 513 → 1,025;
- six negatives on each of 3 → 7 and 513 → 1,025: truncated path, extra node, two nodes swapped, wrong old
  root, wrong new root, and a history whose first leaf was replaced.

Control `negative_fixtures_rejected` reads the parent's fixtures. The RFC examples, the truncated path, the
extra node and the replaced first leaf must have the same expected verdict as the parent's fixture of that
kind. The swapped nodes, the wrong roots and the valid 513 → 1,025 hop have no parent counterpart. Their
expected verdicts follow RFC 9162 section 2.1.4.2 alone.

`go test` in
[`scripts/experiment-tools/go-example`](../../scripts/experiment-tools/go-example/consistency_test.go)
replays it against the upstream verifier. A developer can read the same JSON from any language.

## Reading the result

**Without the retrospective traces.** Every total, stratum, H2 block, the H1 counts, the break-even outcome on
totals and the per-trace break-even counts are also given `without_retrospective`. That leaves out the 171
traces with both sizes at or below 128, keeping 235. Without them, H1 counts 5,282 informative routes: 0
cheaper than direct, 309 equal and 4,973 dearer.

**H2 strata.** The protocol defines the alignment strata per period `k`. For H2 at a given `j`, both
strata use the centre period `2^j`: traces whose start is a multiple of `2^j`, and traces whose start is
not. The "unaligned" stratum still includes starts that are multiples of `2^j − 1` or `2^j + 1`. As a
robustness check, `strata_any_period` splits the same traces another way: a start that is a multiple of any
of the three periods, or of none. The verdicts do not change. H2 holds for `j` = 2 to 9 in both splits and
fails for `j` = 1. At `j` = 1 every start is a multiple of period 1, so the "none" side is empty. An empty
stratum has no verdict: it reports `"traces": 0`, `"holds": null` and `"empty": true`.

**Break-even table.** The protocol defines the break-even metadata size `M*` for two periods on one trace.
There are 351 pairs of policies, and over 406 traces that would mean 142,506 entries. So `result.json`
gives, for each pair:

- an added quantity, not defined by the protocol: the outcome and `M*` on the per-policy totals, over all 406
  traces and without the retrospective ones. `M*` is an exact fraction, given only for a trade-off;
- the per-trace outcome counts over the 406 traces, which follow the protocol's definition, and the same counts
  over the 235 traces without the retrospective ones (columns ending `_without_retrospective`).

The per-trace outcomes are:

- finer dominates;
- equal;
- coarser dominates;
- `trade_off`: the registered case, where the finer period needs fewer hashes and more checkpoints;
- `reverse_trade_off`: the finer period needs more hashes and fewer checkpoints. The protocol does not define
  this case. It is counted separately and has no `M*`.

`direct` is treated as the coarsest policy. The per-trace `H` and `C` behind every pair are in the route
table, so any per-trace `M*` can be recomputed from it.

## Run it

```sh
python3 scripts/run_experiments.py --study experiment-checkpoint-cadence --output-dir /tmp/cadence
python3 methodology/experiment-checkpoint-cadence/experiment.py --emit-routes /tmp/cadence/routes.csv
python3 scripts/experiment-tools/checkpoint_route.py --start 65 --end 1025 --period 64
```

The first command needs Go and the module of the parent's folder. In CI the module comes from the
staged copy in `_third_party/go-modules` (`GOPROXY=file://…`). The other two need only Python.

A single-study receipt (`--study`) does not record Go, because the oracle runs in the parent's folder.
The full-suite receipt records the Go version and that folder's module checksums.
