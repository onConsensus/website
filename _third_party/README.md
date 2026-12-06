# Staged third-party bytes

`go-modules/` holds the unmodified `.zip`, `.mod` and `.info` files of every
Go module the studies build with, in the layout the Go tool reads through
`GOPROXY=file://`. They come from the Go module proxy and are kept here so
an archived result can be replayed with the network off, after temporary
Actions artifacts and upstream hosts are gone (#128).

`licenses.json` lists each module with its version, its `h1:` hash, the
SHA-256 and size of each staged file, the licence file inside the zip, an
SPDX identifier matched from its text, other notice files (such as `PATENTS`)
and the date the bytes were retrieved. `confirmed_by` records the person who
read each licence file; it stays `null` until a reviewer has done so.

## Replay offline

```bash
export GOPROXY=file://$PWD/_third_party/go-modules GOSUMDB=off GOTOOLCHAIN=local GOFLAGS=-mod=readonly
```

Start from an empty `GOMODCACHE` to prove nothing else is used.

## Check

```bash
python3 scripts/stage_go_modules.py verify
```

`verify` needs neither Go nor network. It recomputes each zip's and
`go.mod`'s `h1:` hash in Python, compares them with every `go.sum` in the
repository, and fails, naming the module, when a byte differs, a staged file
is unlisted, or a module some `go.mod` requires is absent. The
`staged_modules` job of `.github/workflows/cold-replay.yml` runs it on any
pull request that touches this folder, a `go.mod`, a `go.sum` or the script.

## Restage

When a study adds or changes a Go module, the `staged_modules` job fails
until the replay maintainer restages on a networked machine with Go:

```bash
python3 scripts/stage_go_modules.py stage
python3 scripts/stage_go_modules.py verify
```

`stage` starts from an empty module cache, runs the commands the suite runs
(`go list -deps` and `go build` in each module, `go test` in
`scripts/experiment-tools/go-example`) and copies what Go downloaded. Read
every new licence file and record yourself in `confirmed_by` before merging.

Jekyll does not serve folders whose names start with an underscore.
