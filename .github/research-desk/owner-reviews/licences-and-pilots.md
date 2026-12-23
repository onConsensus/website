# Licences and pilot records (#128, #129): review pack

**Status on 23 December 2026: prepared, not reviewed.**

## Five Go modules (#128)

`confirmed_by` in `_third_party/licenses.json` is empty for all five. It names the person who read each licence.

| Module | Licence found by text | Other files in the module |
| --- | --- | --- |
| `github.com/gogo/protobuf` v1.3.2 | BSD-3-Clause | AUTHORS, CONTRIBUTORS |
| `github.com/golang/protobuf` v1.5.4 | BSD-3-Clause | AUTHORS, CONTRIBUTORS |
| `github.com/transparency-dev/merkle` v0.0.2 | Apache-2.0 | none |
| `go.etcd.io/raft/v3` v3.6.0 | Apache-2.0 | none |
| `google.golang.org/protobuf` v1.33.0 | BSD-3-Clause | PATENTS, a grant from Google |

Checked: every licence file's digest equals the record, and all module hashes equal every `go.sum`. Neither Apache
module has a NOTICE file. `PATENTS` is recorded.

To confirm, read the five `LICENSE` files and the `PATENTS` file on the `upstream` pages. Then post on #128:

> I read the five licence files and the PATENTS file listed in `_third_party/licenses.json`. The licences are as
> recorded. Record me in `confirmed_by`.

**RFC 8032 test vectors.** The RFC carries the 2017 IETF Trust notice (BCP 78). I found no wording in it that marks the
vectors as code components, and could not fetch the Trust's terms from here. Please read
<https://trustee.ietf.org/license-info>, then decide whether to keep the vectors with their attribution.

## The Codespace replay (#128, R1)

The research image is still private: a pull without sign-in was refused (401) on 23 December. Make
`website-research` public in its package settings, or open the Codespace with an account that can read it. In a new
Codespace on `main`:

```bash
python3 scripts/cold_replay.py methodology/evidence/b0793b176de256fcb0af801e039b94c5cb1ab76d --offline --netns auto --receipt-out replay-receipt.json
```

Expect "Cold replay match". `isolation` says `netns` when the network was really off for the process, and `env` when
only Go was told not to use it. R1 needs `netns`. Post the last line and attach `replay-receipt.json`.

## Three pilot records (#129)

All are exploratory, and all say `pending_review`.

| Record | Checked again on 23 December, offline |
| --- | --- |
| `council-pilot-47662885144` | ZIP digest equal to the record; 30 of 30 cases |
| `council-pilot-47663300311` | ZIP digest equal to the record; 30 of 30 cases |
| `dispatch-pilot-47810571904` | 33 cases, accounting complete |

The 135 intake tests pass, among them the refusals of duplicate, missing, failed and incomplete cases. Exploratory
means these runs support no claim, whatever the review says.

> Reviewed by the owner; no second editor exists. I approve the intake records council-pilot-47662885144,
> council-pilot-47663300311 and dispatch-pilot-47810571904 as exploratory records.
