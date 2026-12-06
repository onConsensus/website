# Running onConsensus experiments

The five pilot studies use public, synthetic inputs. Python's standard library is their only software dependency beyond Python and Git. Each study has an executable method and an archived JSON result. The article slug matches the study directory so the site's methodology appendix can list its files and hashes.

- **[Quorum availability](experiment-quorum-availability/experiment.py)**. How does sharing a rack change the chance that a leader can reach a phase quorum? The study enumerates every live/down state, weights it by its exact probability and checks the totals against independent formulas.
- **[Federated training](experiment-federated-drift/experiment.py)**. How does a proximal penalty change the solution after 40 training rounds? The study runs twelve synthetic conditions with exact rational updates and checks each against an analytically derived endpoint.
- **[Randomized response](experiment-randomized-response/experiment.py)**. How often does a private estimate miss the fixed cohort's true rate by two percentage points? The study records histograms for all 60,000 trials across six seeded sampling distributions and calculates the analytic mean-square error.
- **[Apportionment](experiment-apportionment/experiment.py)**. Can a group lose a representative when the council gains one seat? The study enumerates integer allocations on a specified grid and records the inputs and outcomes for every seat loss and quota violation.
- **[Merkle inclusion proofs](experiment-merkle-inclusion/experiment.py)**. How many hash bytes does a verifier need for one record as a log grows? The study checks every position at 73 tree sizes and records the distribution of path lengths.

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
