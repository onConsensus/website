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

It runs in the `reproduce` job of every relevant pull request and of the main push. A pass takes about
1 s on a laptop. No bounded dispatch is needed.

## Files

| File | Role |
|---|---|
| `experiment.py` | The method. `--output` writes `result.json` and runs both verifiers. `--emit-routes PATH` writes the 10,962-row route table as CSV. `--emit-vectors PATH` writes the consistency fixture. It loads the parents' `experiment.py` by path. Before running, it checks every parent file the protocol pins against its SHA-256. |
| `verifier.py` | RFC 9162 section 2.1.4.2 verification with a hash count. Shares no code with the generator or with the Go verifier. |
| `result.json` | The digest-checked result. `reported.grid` holds the counts. `reported.h1` holds the primary metric: informative periodic routes cheaper than, equal to and dearer than direct. `reported.h2.j1` to `j9` hold the nine paired comparisons. `reported.totals` holds H, C and V per policy, overall, without the retrospective traces and by alignment stratum. `reported.direct` holds the 406 direct lengths. `reported.break_even` holds the break-even table. `reported.route_table` holds the route table's SHA-256. `reported.vectors` holds the fixture's SHA-256. |
| `claims.json` | `no_article`: no article is bound yet (D6). It defines the protocol's primary claim, `cheaper-than-direct`. |

The fixture [`consistency-vectors.json`](../../scripts/experiment-tools/consistency-vectors.json) holds 16
accept and reject cases with hex fields. There are three RFC example proofs, two valid hops, and six
negatives on each of 3 → 7 and 513 → 1,025: truncated path, extra node, two nodes swapped, wrong old root,
wrong new root, and a history whose first leaf was replaced. `go test` in
[`scripts/experiment-tools/go-example`](../../scripts/experiment-tools/go-example/consistency_test.go)
replays it against the upstream verifier. A developer can read the same JSON from any language.

## Reading the result

**H2 strata.** The protocol defines the alignment strata per period `k`. For H2 at a given `j`, both
strata use the centre period `2^j`: traces whose start is a multiple of `2^j`, and traces whose start is
not.

**Break-even table.** The protocol defines the break-even metadata size `M*` for two periods on one trace.
There are 351 pairs of policies, and over 406 traces that would mean 142,506 entries. So `result.json`
gives, for each pair:

- the outcome on the per-policy totals over all 406 traces, with `M*` as an exact fraction when it is a
  trade-off;
- how many traces fall into each outcome: finer dominates, equal, coarser dominates, or trade-off.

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
