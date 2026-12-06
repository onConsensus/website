# Council handover: committed and applied configuration

This follow-up uses etcd Raft v3.6.0 `RawNode`, `MemoryStorage`, persisted `Ready` batches and `ApplyConfChange`. The signing credentials come from the public fixtures in the parent study's `result.json`. The governance directory counts distinct institutions; it rejects A1/A2/B1 before calling `ProposeConfChange`. The in-process transport is not authenticated or encrypted. This protocol was defined for the pilot; it is not an externally registered study.

## Declared comparison

Every node starts from snapshot index 1, term 1, with old voters ABCDE and learners F/G. A forced campaign establishes the same live leader and committed no-op at index 2 before either policy changes availability. The candidate to lead is A, or B when A is the maintenance case. After the council gate accepts the signed motion, the harness proposes explicit joint configuration entry 3, removing D/E and promoting F/G. Only after the leader applies that committed entry and acknowledges its Ready batch does the application propose final configuration entry 4 to leave joint consensus. Both entries therefore pass through the upstream commit/application machinery.

D is unavailable under both policies. The same member of ABCFG is unavailable for maintenance. The treatment varies only E's retirement: retire D/E now, or keep E through the handover. Both policies receive the same seed and an ordering over all 49 directed sender/receiver pairs. Active endpoints deliver messages; an inactive endpoint drops them. Each `Ready` batch is persisted before its messages are delivered, committed configuration entries are applied, and then `Advance` is called. Responses already in flight from a removed peer are recorded and ignored only for the upstream `ErrStepPeerNotFound` condition.

The outcome is complete when the leader and at least three incoming voters apply final configuration index 4 with no outgoing voters. Otherwise the case remains waiting at its logical-tick limit. All cases, including incomplete ones, retain their actual starting snapshot, public-fixture digest, serialized message bytes and digests, delivery/application trace, commit indexes and applied memberships. A separate receipt records the actual job runtime, image, source revision, input digests and replay command; variable metadata does not enter the deterministic summary. Paired records include the first non-input trace divergence and the first committed/applied state divergence. A different active flag by itself is not counted as a state transition.

The leader remains healthy. `CheckQuorum` is disabled, and the election timeout exceeds the maximum tick bound. There is no later election, disk failure, arbitrary packet-loss process or elapsed-time outcome. Logical ticks are input events, not a latency measurement. Production latency claims would require paired, interleaved repetitions on an identified representative machine and raw timing samples across independent runs.

## Replay

From the repository root with Python and Go:

```sh
# All five paired cases and the invalid-authorization control.
python3 scripts/run_council_pilot.py

# One small regression, also required on relevant PRs.
python3 scripts/run_council_pilot.py --case C --output-dir /tmp/handover-C

# A bounded exploratory schedule range; use manual dispatch in Actions.
python3 scripts/run_council_pilot.py --profile explore --seed-start 1 --seeds 3 --ticks 16 --output-dir /tmp/handover-range
```

The reference profile fixes seed 0 and 12 logical ticks. `reference-C.json` and `reference-all.json` bind its semantic results and trace digests. Intentional fixture changes require inspecting the actual traces before using the development-only `--record-reference` switch. CI never sets that switch. Exploration allows seed IDs 0–31, at most eight consecutive seeds, and 1–40 logical ticks. Cases are allowlisted as A, B, C, F, G or `all`; policies are fixed. No shell command or arbitrary module can be selected through workflow inputs.

The observed fixed reference agrees with the parent snapshot comparison: early retirement completes for F/G maintenance, and retaining E completes in all five cases. Shared-voter maintenance under early retirement stays on the old committed membership: entry 3 is not committed or applied. The retaining policy applies both entries 3 and 4. This phase distinction is captured by the C regression. This extends coverage from a quorum predicate to the upstream committed/applied transition. The initial exploratory seeds add delivery orders but expose no new outcome discrepancy. We retain the C trace as a regression and keep broader runs manual rather than enabling a weekly schedule.

[etcd Raft v3.6.0 API and Ready/ApplyConfChange contract](https://pkg.go.dev/go.etcd.io/raft/v3@v3.6.0) · [FoundationDB deterministic simulation and replay](https://github.com/apple/foundationdb/blob/main/documentation/sphinx/source/client-testing.rst)
