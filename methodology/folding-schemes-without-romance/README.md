# Folding Schemes Without Romance — legacy artifacts

## Status: unverified, retained for the record

The 3 December 2026 research revision withdrew the earlier performance
comparison. This directory preserves its CSV and aggregation script; their
presence does not establish that the measurements were actually performed
or that the implementations were comparable.

The repository does not supply the supporting working paper, complete
upstream repository URLs and commit identifiers, raw logs, hardware and
software environment, circuit definitions, or harness modifications needed
to substantiate the claimed comparison. The short identifiers in the CSV
are not enough to reconstruct those missing inputs.

Do not use these values to rank folding schemes, estimate proving costs,
or describe a measured result. The revised [learning guide](/feed/folding-schemes-without-romance/)
explains the algorithms and proposes a properly specified benchmarking
method without relying on this dataset.

## Preserved files

- `measurements.csv` is the earlier, unverified table. Its labels and numbers
  are preserved as historical material, not endorsed as measurements.
- `run.rb` parses a particular text format into CSV. It performs no
  cryptographic work and cannot reproduce or validate a benchmark.

A SHA-256 listed on the site establishes file identity only. It does not
validate the origin, accuracy, or scientific meaning of the contents.

## What would be needed for a new comparison

A new study should identify exact source revisions, the complete execution
environment, equivalent computations, security parameters, timing boundaries,
raw trial data, variance, memory usage, and the commands needed to reproduce
the experiment. It should separate witness generation, folding, optional
compression, and verification costs rather than compare incompatible totals.

Any future substantiated dataset should be published as a new, versioned
study with its own methods and review record. The old table should not be
silently relabeled as evidence for that study.
