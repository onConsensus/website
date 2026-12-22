# Running onConsensus experiments

The studies use public fixtures, simulated scenarios, field measurements and published aggregate counts. Run the suite with Python, Git, Node and Go. The Go studies and the pilot build against the checksum-pinned modules staged in `_third_party/go-modules/`, so a replay needs no network once the toolchains are installed; see `.devcontainer/README.md`. GitHub Actions records the runtime versions. Each study has an executable method and an archived JSON result. The article slug matches the study directory so the site's methodology appendix can list its files and hashes.

- **[Signed council handover](experiment-council-handover/experiment.py)**. Check Ed25519-signed charter approvals on public test keys against a three-institution threshold, then pass every reply set of the seven validators to etcd Raft's joint-quorum function, comparing two retirement schedules across five maintenance cases. Retrospective ([protocol v1](experiment-council-handover/protocol/v1.json)); the committed/applied follow-up is the [pilot](experiment-council-handover/pilot/README.md).
- **[Quorum availability](experiment-quorum-availability/experiment.py)**. How does sharing a rack change the chance that a leader can reach a phase quorum? The study enumerates every live/down state, weights it by its exact probability and checks the totals against independent formulas.
- **[Federated training](experiment-federated-drift/experiment.py)**. How does a proximal penalty change the solution after 40 training rounds? The study runs twelve synthetic conditions with exact rational updates and checks each against an analytically derived endpoint.
- **[Fixed-point federated sums](experiment-federated-sum-encoding/experiment.py)**. Test how client-side clipping and rounding interact with the modulus chosen for a cohort.
- **[Randomized response](experiment-randomized-response/experiment.py)**. How often does a private estimate miss the fixed cohort's true rate by two percentage points? The study records histograms for all 60,000 trials across six seeded sampling distributions and calculates the analytic mean-square error.
- **[Randomized response under uneven participation](experiment-randomized-response-participation/experiment.py)**. When groups answer at different rates but the expected number of reports is held fixed, how far does the private estimate move from the whole cohort's rate? Seeded simulation of 21 cells (18 distinct participation patterns) in three cohorts, 32,768 trials each, checked against an analytic expectation, with a [sizing tool](../scripts/experiment-tools/participation.py) that gives the bias floor and the responses a 2-point target needs. Registered before any code ([protocol v1](experiment-randomized-response-participation/protocol/v1.json)); [how to run it](experiment-randomized-response-participation/README.md).
- **[Apportionment](experiment-apportionment/experiment.py)**. Can a group lose a representative when the council gains one seat? The study enumerates integer allocations on a specified grid and records the inputs and outcomes for every seat loss and quota violation.
- **[Apportionment tie rules](experiment-apportionment-ties/experiment.py)**. Does the tie rule change how often Hamilton's method takes a seat from a group when the council grows by one? Exact counts over every three- and four-group split of 30 or 31 weight units, checked against an independent oracle; the full grid runs once by bounded dispatch. Registered before any code ([protocol v1](experiment-apportionment-ties/protocol/v1.json)); [how to run it](experiment-apportionment-ties/README.md).
- **[Council voting power](experiment-council-voting-power/experiment.py)**. Enumerate the coalitions and joining orders under both qualified-majority rules in the 1957 EEC treaty.
- **[Merkle inclusion proofs](experiment-merkle-inclusion/experiment.py)**. How many hash bytes does a verifier need for one record as a log grows? The study checks every position at 73 tree sizes and records the distribution of path lengths.
- **[Merkle checkpoint consistency](experiment-checkpoint-consistency/experiment.py)**. Verify prefix relationships between log checkpoints and measure the proof material a client needs.
- **[Checkpoint publication cadence](experiment-checkpoint-cadence/experiment.py)**. Does verifying every checkpoint a log publishes every k entries ever cost a catching-up client fewer proof hashes than one direct consistency proof? Exact counts over 406 pairs of start and end sizes at or next to a power of two and 27 delivery policies in a 1,025-entry log, every proof checked by the upstream Go verifier and an RFC 9162 verifier, with a [portable consistency fixture](../scripts/experiment-tools/consistency-vectors.json). Registered before any code ([protocol v1](experiment-checkpoint-cadence/protocol/v1.json)); [how to run it](experiment-checkpoint-cadence/README.md).
- **[Key-wrap interoperability](experiment-wrapped-key-lengths/measure.mjs)**. Compare KW and KWP output lengths across forty public inputs, with three published known-answer tests.
- **[DNSSEC key rollover](experiment-dnssec-rollover-cache/experiment.py)**. Follow cached signing keys and signed data through a modeled zone-signing key rollover.
- **[Raft preliminary elections](experiment-raft-prevote/main.go)**. Replay a partitioned follower rejoining a three-member etcd Raft group with a stale or current log.
- **[Ethereum checkpoint finality](experiment-ffg-finality/experiment.py)**. Replay weighted target participation and inspect justified and finalized epochs at each transition.
- **[Raft membership transitions](experiment-raft-handover-trace/experiment.py)**. Follow a proposed validator retirement through committed entries and locally applied membership changes.
- **[Delayed validator return](experiment-validator-return/experiment.py)**. For each uniform message delay, find the latest return tick at which a retired outgoing validator still lets the exit from joint consensus apply by a fixed logical deadline. Registered before any code ([protocol v1](experiment-validator-return/protocol/v1.json)).
- **[Federated training on Palmer Penguins](experiment-penguin-islands/experiment.py)**. Compare six training runs on two later-season holdouts and inspect per-island confusion matrices. [Data credit](experiment-penguin-islands/DATA-SOURCE.md)
- **[Penguin model ranking under island and season shifts](experiment-penguin-shift-ranking/experiment.py)**. Choose among pooled and FedAvg schedules on validation rows and compare them on nine predetermined island and season splits, with exact paired record counts. Registered before any code ([protocol v1](experiment-penguin-shift-ranking/protocol/v1.json)); [data credit](experiment-penguin-shift-ranking/README.md#data-credit).
- **[Maine ranked-choice tally](experiment-maine-ranked-choice/experiment.py)**. Reconcile all 296,077 reported ballots in two rounds using aggregate counts from the certified 2018 district workbook.

## Study classes, protocols and editions

A study can register a protocol at `methodology/<study>/protocol/v<N>.json`, validated against [`schemas/protocol.schema.json`](schemas/protocol.schema.json). It is registered by being merged to main, and it never changes afterwards; an amendment is the next version, with `supersedes`. Each protocol declares one class:

- **exploratory**: no prior commitment. It supports no finding and is never released as an edition. Kept runs live in [`exploratory/`](exploratory/README.md).
- **retrospective**: registered after the result existed. It fixes the analysis, the denominator and the narrowest claim of a known result, and says so in `prior_exploration`. It is not a test of a new prediction.
- **confirmatory**: registered before the code and the result. The registering pull request adds the protocol and nothing else, and the outputs must not exist yet.
- **independent_replication**: re-runs a released edition, naming that edition's digest. A run under the original actor must record why in the edition's deviations.

A research edition pins one protocol version, one archived evidence package and the article bytes in it, as `editions/<study>/v<MAJOR>.<MINOR>/edition.json`. See [`editions/README.md`](editions/README.md) for the layout, the commands and what `verify` rejects. Pull requests that add or change a study use the research template described under "Research pull requests" in [`CONTRIBUTING.md`](../CONTRIBUTING.md).

## Use the experiments in development

The developer tools print JSON for a proposed configuration or check an implementation against reference cases. Run these commands from `scripts/experiment-tools/` in a checkout or Codespace. The Python programs use the standard library. The proof checker runs in Node. Each execution of the Scientific experiments workflow also includes a **Check developer scenarios and implementation fixtures** job with a decision summary and downloadable example outputs.

### Place a quorum across failure domains

```sh
python3 quorum.py --domains 2,2,1 \
  --domain-up 0.9 --phase1 4 --phase2 2
```

Repeat with `--domains 2,1,1,1` to evaluate a fourth rack. The chance of enough reachable acceptors for a replacement leader increases from 81% to 87.48% in this model. Each output lists the result of losing a specific domain with all others up. Decimal or fractional up probabilities can be supplied in domain order. All acceptors in a domain share its state, and domains fail independently. Intersecting quorums are one protocol condition. Scheduling, leader election and elapsed recovery time require observations from a running service. [Flexible Paxos](https://www.repository.cam.ac.uk/items/a5c0cc04-40dc-4744-9ba4-40217a4e708d)

### Size a private telemetry cohort

```sh
python3 privacy.py --flip 0.25 \
  --margin-pp 2 --confidence 0.95
```

For a fixed cohort sending one independently randomized bit each, 18,445 reports suffice for a 95% bound on absolute error within two percentage points. The guarantee holds for any composition of the fixed cohort. The two-sided Hoeffding bound can be conservative. A separate target of two percentage points of root mean squared error takes 1,875 reports. The output includes per-report epsilon. Selection bias, dropout, repeat contributors and privacy across releases require separate analysis. [Hoeffding’s probability bound](https://doi.org/10.1080/01621459.1963.10500830) · [Discrete distribution estimation under local privacy](https://proceedings.mlr.press/v48/kairouz16.html)

### Compare training schedules at a target loss

```sh
python3 federated.py --profile unequal \
  --target-loss .05 --max-rounds 40 \
  --max-gradients 120
```

For each of the six schedules the output gives the first round to meet the target, or the final affordable round and remaining error. In the published three-client model, one local FedAvg step reaches the target in eight rounds using 24 client gradient evaluations. Four local steps take four rounds and 48 evaluations. The target uses the sample-weighted excess objective. The reported loss is a decimal string, and the comparison uses exact arithmetic. Running the same schedules on a real model would also require validation error, bytes transferred and wall time. [Published federated experiment](experiment-federated-drift/experiment.py)

### Preview a governance rule change

```sh
python3 apportionment.py \
  --weights 2,6,22 --seats 7
```

The output compares a council of seven with a council of eight. It gives each group's allocation, lower and upper proportional quotas, Hamilton cutoff ties and losses for both rules. Input order breaks ties, and group indices start at zero. Check this tie convention and minimum-seat policy against the charter before using a result. For a second regression case, weights `1,1,28` with 14 starting seats expose a Jefferson upper-quota breach after the expansion. [Published allocation method](experiment-apportionment/experiment.py)

### Test a Merkle verifier from your codebase

```sh
node check-merkle.mjs
node check-merkle.mjs --verifier ./adapter.mjs
```

The first command runs the bundled Node verifier. For the second, export a `verifyInclusion({leaf, leafIndex, treeSize, siblings, root})` function from your adapter. Return a boolean or a promise resolving to a boolean. The harness supplies Node buffers for the leaf, sibling digests and expected root. Siblings are ordered from leaf to root. For a different language, read the UTF-8 JSON fixtures and hex-decode their byte fields. Each of the 18 cases has an expected verdict. A mismatch prints the case ID and fails CI. The vectors cover membership at a supplied root. Signed-head authentication, append-only consistency and transport encoding need additional tests. [Portable fixture file](../scripts/experiment-tools/merkle-vectors.json) · [RFC 9162 verification](https://www.rfc-editor.org/rfc/rfc9162.html#section-2.1.3.2)

Actions also replays the same fixtures through an external Go verifier. To exercise its public API locally, run the following from `scripts/experiment-tools/`. The module pins the upstream version and checksum. The Actions artifact includes each case verdict. [Upstream verifier source](https://github.com/transparency-dev/merkle/blob/v0.0.2/proof/verify.go)

```sh
cd go-example
go test -mod=readonly -count=1 -v ./...
cd ..
```

To generate all example JSON files, the Merkle fixture and the run summary together, run the following from the same directory.

```sh
python3 example_report.py \
  --output-dir /tmp/onconsensus-decisions
```

## Reproduce a result

Open a Codespace on the revision you want to investigate, or use a checkout. From the repository root, run:

```sh
python3 scripts/run_experiments.py
```

The recorded GitHub Actions job uses CPython 3.12.12 on Ubuntu 24.04. The command writes fresh JSON into `_experiment-results/`, checks each study's controls, and compares the files byte for byte with the archived outputs. The receipt identifies the Git commit, whether the method files were modified, runtime, input script hashes and output hashes. To reproduce a single study in a separate directory:

```sh
python3 scripts/run_experiments.py --study experiment-randomized-response --output-dir /tmp/onconsensus-privacy
```

## Test a different hypothesis

Write down the input change, expected direction of the effect, outcome measure and falsifying control before running the variant. For example, change the quorum experiment's failure domains while keeping the marginal availability of each acceptor fixed. Run the individual method with a scratch output file:

```sh
python3 methodology/experiment-quorum-availability/experiment.py --output /tmp/quorum-variant.json
```

An intentional change to a published result belongs in a reviewed PR that shows the method change, changed assumptions and new result together. Preserve the original evidence via its commit and run link. To add a study, register its slug in `scripts/run_experiments.py`, put the method and output in the matching directory, and provide at least one independent control. The full suite verifies all registered studies together.

## Cite the run

GitHub Actions runs the suite on PRs and main pushes that change the experiments or runner. Once the workflow is on the default branch, **Actions → Scientific experiments → Run workflow** starts an on-demand run. Each successful run logs the result hashes and uploads the JSON and receipt for 14 days. The checked-in method and result remain addressable by commit after the artifact expires. An article should link the particular run, commit, method and result, identify synthetic or observed data, report denominators and explain the scope of its claim. A byte match establishes repeatability for that input and implementation. Independent validation of the model is a separate editorial question.

[First four studies on GitHub Actions](https://github.com/onConsensus/website/actions/runs/47640405048) · [Archived run receipt](run-47640405048.json)

[Five-study GitHub Actions run](https://github.com/onConsensus/website/actions/runs/47640964469) · [Archived five-study receipt](run-47640964469.json)

[Four new studies and five earlier replications on GitHub Actions](https://github.com/onConsensus/website/actions/runs/47656333102) · [Archived nine-study receipt](run-47656333102.json)

## Verified article values and permanent evidence

The council-handover draft is the first article-value contract. Its `claims.json` binds named JSON fields to `data-result` spans in the excerpt, comparison and five-row table. Counts, denominator fields and unit labels are checked together. Editing the displayed **2 of 5** to **3 of 5**, changing a unit, deleting a marker or pointing at an absent field fails with the article path, location, field, expected display and observed text. The contract checks arithmetic and transcription; interpretation and assumptions still need editorial review. Moving the draft into `_posts/` keeps the same contract. The rendered check also refuses a table that is neither bound nor declared context, however it is written in the source (HTML, no leading pipes, or inside a blockquote).

`python3 scripts/run_experiments.py --study experiment-council-handover` reproduces the result and prints exactly which article fields were verified. The full suite still runs every registered study (the `STUDIES` list in `scripts/run_experiments.py`) on relevant PRs. `Scientific evidence` is emitted for every PR, including an explicit successful decision for unrelated edits. Changes to drafts, published research, inputs, Go/JS/Python methods, lockfiles, the runner and figure-related templates count as relevant. Failed or cancelled prerequisites fail the final status. The workflow checks the exact PR head and runs again on the actual merged research revision.

A version-2 receipt records the checked-out commit, workflow revision and digest, image, actual Python/Go/Node versions used, imported Go module versions/checksums, all input/dependency file digests, boolean control verdicts, output digests, article-value verdicts and replay command. Run IDs and attempts are receipt metadata; they never enter deterministic result JSON. The manifest covers Go and JavaScript sources, public fixtures and module lockfiles as well as Python entry points.

After successful trusted main-push checks, a separate job archives compact results, cited input snapshots, the fixed pilot trace, a receipt and a digest manifest under `methodology/evidence/<checked-source-commit>/`. Only that main-only job has contents-write permission. PR jobs retain read-only contents access and SHA-pinned actions. A reviewed PR run can be archived with the same command before merging:

```sh
python3 scripts/archive_experiment_evidence.py _experiment-results
```

The source commit must be clean, and each preserved input must match the bytes at that Git revision. A failed control, changed result digest or corrupted pilot trace is rejected. A package's receipt is immutable. `_data/experiment_evidence.json` tells the article appendix which reviewed package to link; rendered links use the site's build revision so they remain addressable by commit. Temporary diagnostics and larger manual runs remain in 14-day Actions artifacts.

A reader can replay the permanent input snapshot in a clean, disposable Git checkout without a temporary artifact or the original working directory:

```sh
python3 scripts/replay_experiment_evidence.py methodology/evidence/<checked-source-commit>
```

The command first checks every package byte against its manifest, reconstructs only its preserved input files, runs the original methods, and compares the reproduced result digests and control verdicts. The new local receipt honestly identifies the reconstructed checkout; the reviewed receipt retains the original checked-out source revision. To replay just the pilot article's first study, add `--study experiment-council-handover`. GitHub CI exercises this clean-checkout replay before accepting evidence.

## Council handover state-transition pilot

The [declared pilot protocol](experiment-council-handover/pilot/README.md) follows the five paired maintenance choices into upstream etcd Raft committed and applied configurations. Run it with:

```sh
python3 scripts/run_council_pilot.py
python3 scripts/run_council_pilot.py --case C --output-dir /tmp/council-C
```

The fixed C trace and invalid-authorization control gate relevant PRs. The full reference uses five paired cases, seed 0 and a 12-logical-tick stopping rule. Broader runs are manual: select `council-handover-pilot`, an allowlisted `reference` or `explore` profile, a first seed in 0–31, at most eight consecutive seeds, and a 1–40 logical-tick limit. Reference inputs stay fixed. Every run saves its inputs, actual deliveries, per-node committed/applied state, first policy divergence and incomplete outcomes. One case can be replayed using the same case/seed/tick arguments. These are semantic outcomes, not wall-clock measurements. No weekly schedule is enabled because the initial bounded schedules add no unexpected discrepancy requiring recurring exploration.
