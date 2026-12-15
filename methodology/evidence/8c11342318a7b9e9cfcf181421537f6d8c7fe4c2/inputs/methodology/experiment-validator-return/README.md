# Delayed validator return (#130)

When an outgoing validator E is taken offline as soon as a joint configuration is
applied, and comes back at tick `r` while every message arrives `d` logical ticks
late, does the exit from joint consensus still get applied by tick 24? This
folder implements the confirmatory protocol registered in
[`protocol/v1.json`](protocol/v1.json) (SHA-256
`5c9b8ecffb4348d481ae56c6ea5ad718a22dbdb9df7d76e3758f0acefcb1d275`, merged in
#168 before any of this code existed). Read the protocol first. This README
only explains how to run and check the implementation.

## Model

The scenario is one seven-node handover on etcd Raft v3.6.0, from voters ABCDE to
ABCFG through an explicit joint configuration.

**Set-up** (identical for both arms):

1. Elect leader A, or B when A is the maintenance member.
2. Check the three-seat council authorization (keys A1, B1 and C1; the fixture
   is `../experiment-raft-handover-trace/council.json`).
3. Enter the joint configuration, with immediate delivery in canonical order
   and every member online. All seven members must have applied it (index 3);
   the harness panics otherwise.
4. Hash the starting state (`initial_state_sha256`).

**Tick 0:** D and the maintenance member `m` go offline for the run.

- Arm `ret`: E is offline from tick 0 and active again from the start of tick
  `r` (`never`: not within the horizon; `0`: the placebo, where E never leaves).
- Arm `keep`: E stays online.

The leader then proposes the exit (index 4) once.

**Delivery:** a message produced while processing tick `t` is delivered at tick
`t + d`. It is dropped if its receiver is offline then; inactive members produce
nothing. With `d = 0`, delivery happens inside the same drain.

- Canonical order (block `g`): sorted by sender, then receiver.
- A held-out block: the council pilot's seeded permutation of the 49 directed
  pairs, drawn afresh each tick.

**Ticks 1 to 24:** every active member ticks, due messages are delivered, and
the network drains. Raft runs with `ElectionTick 1000`, `HeartbeatTick 1`,
`CheckQuorum` off and `PreVote` on.

**Outcome:** the exit counts as applied by tick 24 when the leader has
committed index 4 and at least three incoming voters, the leader among them,
have applied it with voters ABCFG and no outgoing voters (the pilot's
completion rule). The first tick at which this holds is recorded.

## Files

| File | Role |
|---|---|
| `main.go`, `go.mod`, `go.sum` | Harness. Runs one case from flags, or many from a plan on stdin (`--batch`, one trace per line). Same modules as the council pilot, staged in `_third_party/go-modules`. |
| `cases.py` | The grid, case IDs, pairs and the freeze-commit and held-out seed rule. |
| `oracle.py` | Independent joint-majority oracle: hand-worked rows R1–R6, checks O1–O3. |
| `experiment.py` | Runs block `g` (544 runs), applies the ten registered controls, reports H0–H4 and the transition map, and verifies any `confirmation/<run_id>/` folder. Writes `result.json`. |
| `result.json` | Digest-checked result. `grid.runs` has one row per run; `reported` holds the counts, hypotheses, transition map and discordant pairs. |
| `claims.json` | `no_article` until the article exists (C10a). |
| `fixture/` | Single-case replay fixture, chosen by rule: `m = C`, `d = 1`, and the smallest `r` at which arm ret is not applied by tick 24. Also the expected status view for every tick of both arms. |
| `protocol/` | Registered protocol. Immutable; an amendment is `v2.json`. |

The downstream example is [`scripts/experiment-tools/handover_status.py`](../../scripts/experiment-tools/handover_status.py).
It prints what a controller's status view should show at each tick of a trace.
Its test regenerates the fixture traces and compares the expected status rows.

## Run

```sh
export GOPROXY=file://$PWD/_third_party/go-modules GOSUMDB=off GOTOOLCHAIN=local   # optional: offline, from the repository root
python3 -I methodology/experiment-validator-return/experiment.py --output /tmp/result.json
cmp /tmp/result.json methodology/experiment-validator-return/result.json

cd methodology/experiment-validator-return
go run -mod=readonly . --case C --policy ret --return-tick 19 --delay 1 --order canonical --ticks 24 | sha256sum
python3 ../../scripts/experiment-tools/handover_status.py <(go run -mod=readonly . --case C --policy keep --delay 1)
```

The last two commands are the fixture. The digest must equal `fixture/case.json`.

Tests: `python -m unittest discover -s scripts/experiment-tools`. These include
`test_validator_return.py` (oracle, plan, controls, held-out guard and a
synthetic confirmation folder) and `test_handover_status.py`.

## Held-out orders

Blocks `h1` and `h2` exist only after the implementation is frozen.

- **Freeze commit:** the output of `git rev-list -1 --first-parent <source> --`
  over `main.go`, `go.mod`, `go.sum`, `cases.py`, `oracle.py`, `experiment.py`
  and `protocol/`. It must be a `web-flow` merge with a verified signature.
- **Seeds:** `cases.confirm_plan()` derives them, and only with the protocol's
  digest and the main ref.
- **Guard:** the harness refuses a held-out seed unless `--confirmation` names a
  folder under `confirmation/` whose `receipt.json` records it.

The guard prevents accidents, not intent. Git history shows that the held-out
orders did not exist before the freeze. It cannot show what anyone ran locally.

### The owner's go-ahead for the confirm run (C9)

The `confirm` dispatch runs once, and only after the owner's go-ahead comment
on #130. Intake (`scripts/intake_run_artifact.py`, check D7) accepts the
comment only if all of these hold:

- the owner typed it on github.com as `guillaumelauzier`. A comment posted by a
  session or any GitHub App is refused, and so is one carrying the
  "Generated by [Claude Code]" footer: sessions post status reports under the
  owner's login, and those reports also quote both hashes;
- its first non-empty line begins with `C9 go-ahead`;
- it quotes both full hashes, the protocol digest
  `5c9b8ecffb4348d481ae56c6ea5ad718a22dbdb9df7d76e3758f0acefcb1d275` and the
  freeze commit `d9224619cba2c97393136c033e5b157cb2a72337`;
- it is on #130 and was posted before the run was created.

For example:

```text
C9 go-ahead: dispatch validator-return/confirm once, on main.
Protocol v1 digest 5c9b8ecffb4348d481ae56c6ea5ad718a22dbdb9df7d76e3758f0acefcb1d275
Freeze commit d9224619cba2c97393136c033e5b157cb2a72337
```

## Limits

Counts are cells of a chosen grid, not frequencies, and they do not measure
wall-clock availability. The protocol's `limits` list is authoritative.
