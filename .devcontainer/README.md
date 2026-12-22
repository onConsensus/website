# Replaying evidence in a Codespace

`devcontainer.json` opens a Codespace on the research toolchain image
(`.github/workflows/research-image.yml`), pinned by digest. It holds Python
3.12.12, Go 1.27.4, Node 24.22.3, Ruby 3.2 with Bundler 2.4.10 and the site's
gems; `/etc/onconsensus/image.json` lists the upstream image digests and
versions. The container's Go variables point at the staged modules in
`_third_party/go-modules/`, so nothing is downloaded after the Codespace
starts. Ask for a 2-core machine; the replay takes under a minute.

## Three commands

```bash
cat /etc/onconsensus/image.json
```

```bash
python3 scripts/cold_replay.py methodology/evidence/b0793b176de256fcb0af801e039b94c5cb1ab76d --offline --netns auto --receipt-out replay-receipt.json
```

```bash
python3 -c "import json; print(json.load(open('replay-receipt.json'))['disk'])"; echo "$CODESPACE_NAME"
```

`disk` gives the peak size of the replay's working folder, the size of the Go
caches, any file the replay left behind, and whether the scratch folder was
removed. The peak is sampled four times a second, so a shorter spike can be
missed. The receipt also says whether the network was off by kernel namespace
(`isolation: netns`) or only by configuration (`env`). The Codespace asks for
the capability a namespace needs; if Codespaces does not grant it, the run
records `env`, and the record must not call it network-disabled. Delete the
Codespace afterwards: the image counts toward Codespaces storage while it
exists.

To see a missing prerequisite fail, move the staged raft zip aside and run the
command again; it stops with one line naming the module and the fix.

## Bootstrap and scientific execution

Bootstrap is everything that uses the network: creating the Codespace, pulling
the image, or running the `setup-*` actions in a hosted job. Scientific
execution is the `cold_replay.py` call, which runs with the network off. In
`.github/workflows/cold-replay.yml`, `hosted_cold` replays with toolchains
from the pinned setup actions inside a network namespace, and `image_cold`
replays inside this image with `docker run --network none` and the checkout
mounted read-only.

## Every external download a replay needs

| Bytes | Fetched from | Pinned by | Needed for | Licence |
|---|---|---|---|---|
| The repository clone, including the package | github.com | commit SHA | everything | the repository's licences |
| Python 3.12.12 | the image, or `actions/setup-python` | image digest, or version | all studies and drivers | PSF-2.0 |
| Go 1.27.4 toolchain | the image, or `actions/setup-go` | image digest, or version | four studies and the pilot | BSD-3-Clause |
| Node 24.22.3 | the image, or `actions/setup-node` | image digest, or version | `experiment-wrapped-key-lengths` | MIT, with bundled components |
| Git | the image or the runner | none | `replay()` and the receipt | GPL-2.0, used as a tool |
| Go modules, below | this repository, `_third_party/go-modules/` | `go.sum` `h1:` hashes | Go studies and the pilot | as listed |

| Go module | Zip bytes | Licence |
|---|---|---|
| `github.com/gogo/protobuf` v1.3.2 | 2,700,673 | BSD-3-Clause (`LICENSE` read in the zip; —) |
| `github.com/golang/protobuf` v1.5.4 | 208,060 | BSD-3-Clause (`LICENSE` read in the zip; —) |
| `github.com/transparency-dev/merkle` v0.0.2 | 160,416 | Apache-2.0 (`LICENSE` read in the zip; —) |
| `go.etcd.io/raft/v3` v3.6.0 | 406,837 | Apache-2.0 (`LICENSE` read in the zip; —) |
| `google.golang.org/protobuf` v1.33.0 | 1,813,552 | BSD-3-Clause (`LICENSE` read in the zip; PATENTS) |

Each module's `.mod` and `.info` file is staged beside its zip. Licences were
matched from the licence file inside each staged zip, which was read when it
was staged; `confirmed_by` in `_third_party/licenses.json` records the reviewer
who confirms each one. Python code imports only the standard library and the
Node programs only `node:` built-ins, so nothing else is fetched. Ruby and its
gems, Playwright and the publication services are used only to render and
publish the site, never to compute a result.
