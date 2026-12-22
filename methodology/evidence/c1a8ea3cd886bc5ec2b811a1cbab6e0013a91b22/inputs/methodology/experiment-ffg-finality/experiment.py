"""Replay v1.5.0 FFG routines on synthetic flag sets, one canonical chain and fixed balances."""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
from collections import Counter
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path

# The fixture has 96 unslashed validators, each with 32 ETH effective balance.
Gwei = int
ETH = 10**9  # gwei
BALANCES = (32 * ETH,) * 96
GENESIS_EPOCH = 0
JUSTIFICATION_BITS_LENGTH = 4
TIMELY_TARGET_FLAG_INDEX = 1
SUPPORTED = {"early": (64, 64), "later": (63, 64), "short": (63, 63)}
START_EPOCH = 5
WINDOW = 5


@dataclass(frozen=True)
class Checkpoint:
    epoch: int
    root: bytes


def checkpoint(epoch):
    return Checkpoint(epoch, hashlib.sha256(f"canonical-checkpoint-{epoch}".encode()).digest())


@dataclass
class BeaconState:
    epoch: int = START_EPOCH
    previous_justified_checkpoint: Checkpoint = checkpoint(3)
    current_justified_checkpoint: Checkpoint = checkpoint(4)
    finalized_checkpoint: Checkpoint = checkpoint(3)
    justification_bits: list = field(default_factory=lambda: [1, 1, 1, 1])
    flags: dict = field(default_factory=dict)


def get_current_epoch(state):
    return state.epoch


def get_previous_epoch(state):
    return max(GENESIS_EPOCH, state.epoch - 1)


def get_unslashed_participating_indices(state, flag_index, epoch):
    if flag_index != TIMELY_TARGET_FLAG_INDEX:
        raise ValueError("Only target flags are modeled")
    return state.flags[epoch]


def get_total_balance(state, indices):
    return max(ETH, sum(BALANCES[index] for index in indices))


def get_total_active_balance(state):
    return sum(BALANCES)


def get_block_root(state, epoch):
    return checkpoint(epoch).root


# These two functions are verbatim CC0 excerpts from ethereum/consensus-specs
# v1.5.0, specs/altair/beacon-chain.md and specs/phase0/beacon-chain.md,
# respectively. The surrounding fixture supplies the accessors and state.
def process_justification_and_finalization(state: BeaconState) -> None:
    # Initial FFG checkpoint values have a `0x00` stub for `root`.
    # Skip FFG updates in the first two epochs to avoid corner cases that might result in modifying this stub.
    if get_current_epoch(state) <= GENESIS_EPOCH + 1:
        return
    previous_indices = get_unslashed_participating_indices(state, TIMELY_TARGET_FLAG_INDEX, get_previous_epoch(state))
    current_indices = get_unslashed_participating_indices(state, TIMELY_TARGET_FLAG_INDEX, get_current_epoch(state))
    total_active_balance = get_total_active_balance(state)
    previous_target_balance = get_total_balance(state, previous_indices)
    current_target_balance = get_total_balance(state, current_indices)
    weigh_justification_and_finalization(state, total_active_balance, previous_target_balance, current_target_balance)


def weigh_justification_and_finalization(state: BeaconState,
                                         total_active_balance: Gwei,
                                         previous_epoch_target_balance: Gwei,
                                         current_epoch_target_balance: Gwei) -> None:
    previous_epoch = get_previous_epoch(state)
    current_epoch = get_current_epoch(state)
    old_previous_justified_checkpoint = state.previous_justified_checkpoint
    old_current_justified_checkpoint = state.current_justified_checkpoint

    # Process justifications
    state.previous_justified_checkpoint = state.current_justified_checkpoint
    state.justification_bits[1:] = state.justification_bits[:JUSTIFICATION_BITS_LENGTH - 1]
    state.justification_bits[0] = 0b0
    if previous_epoch_target_balance * 3 >= total_active_balance * 2:
        state.current_justified_checkpoint = Checkpoint(epoch=previous_epoch,
                                                        root=get_block_root(state, previous_epoch))
        state.justification_bits[1] = 0b1
    if current_epoch_target_balance * 3 >= total_active_balance * 2:
        state.current_justified_checkpoint = Checkpoint(epoch=current_epoch,
                                                        root=get_block_root(state, current_epoch))
        state.justification_bits[0] = 0b1

    # Process finalizations
    bits = state.justification_bits
    # The 2nd/3rd/4th most recent epochs are justified, the 2nd using the 4th as source
    if all(bits[1:4]) and old_previous_justified_checkpoint.epoch + 3 == current_epoch:
        state.finalized_checkpoint = old_previous_justified_checkpoint
    # The 2nd/3rd most recent epochs are justified, the 2nd using the 3rd as source
    if all(bits[1:3]) and old_previous_justified_checkpoint.epoch + 2 == current_epoch:
        state.finalized_checkpoint = old_previous_justified_checkpoint
    # The 1st/2nd/3rd most recent epochs are justified, the 1st using the 3rd as source
    if all(bits[0:3]) and old_current_justified_checkpoint.epoch + 2 == current_epoch:
        state.finalized_checkpoint = old_current_justified_checkpoint
    # The 1st/2nd most recent epochs are justified, the 1st using the 2nd as source
    if all(bits[0:2]) and old_current_justified_checkpoint.epoch + 1 == current_epoch:
        state.finalized_checkpoint = old_current_justified_checkpoint


def replay(modes):
    state = BeaconState()
    # The second implementation stores justified epoch numbers and the source
    # for each vote, independently of the spec routine's rolling bit vector.
    known = set(range(1, START_EPOCH))
    reference_previous, reference_current, reference_final = 3, 4, 3
    previous_mode = "early"
    trace = []
    for epoch, mode in enumerate(modes, START_EPOCH):
        previous_count = SUPPORTED[previous_mode][1]
        current_count = SUPPORTED[mode][0]
        state.epoch = epoch
        state.flags = {epoch - 1: range(previous_count), epoch: range(current_count)}
        process_justification_and_finalization(state)

        links = []
        if previous_count >= 64:
            links.append((reference_previous, epoch - 1))
        if current_count >= 64:
            links.append((reference_current, epoch))
        known.update(target for _, target in links)
        for source, target in links:
            if 1 <= target - source <= 2 and all(e in known for e in range(source, target + 1)):
                reference_final = max(reference_final, source)
        reference_previous, reference_current = reference_current, max(known)
        actual = (state.previous_justified_checkpoint, state.current_justified_checkpoint,
                  state.finalized_checkpoint, list(state.justification_bits))
        expected = (checkpoint(reference_previous), checkpoint(reference_current),
                    checkpoint(reference_final), [int(epoch - d in known) for d in range(4)])
        if actual != expected:
            raise ValueError(f"Checkpoint-link model disagreed at epoch {epoch} for {modes}")
        trace.append({"epoch": epoch, "previous_target_validators": previous_count,
                      "current_target_validators": current_count,
                      "justification_bits_newest_first": "".join(map(str, state.justification_bits)),
                      "previous_justified": reference_previous, "current_justified": reference_current,
                      "finalized": reference_final})
        previous_mode = mode
    return trace


def source_matches(function, expected):
    source = inspect.getsource(function).strip().encode()
    return hashlib.sha256(source).hexdigest() == expected


def study():
    all_final = Counter()
    eventually_enough = Counter()
    both_threshold = Counter()
    for modes in product(SUPPORTED, repeat=WINDOW):
        last = replay(modes)[-1]
        final_epoch = last["finalized"]
        all_final[final_epoch] += 1
        if "short" not in modes:
            eventually_enough[final_epoch] += 1
        if last["previous_target_validators"] == last["current_target_validators"] == 64:
            both_threshold[final_epoch] += 1
    examples = {mode: replay([mode] * WINDOW) for mode in SUPPORTED}
    examples["recovery"] = replay(["short", "short", "short", "early", "early"])
    examples["delayed_recovery"] = replay(["short", "short", "short", "later", "early"])
    state = BeaconState(epoch=1)
    before = (state.current_justified_checkpoint, state.finalized_checkpoint, list(state.justification_bits))
    process_justification_and_finalization(state)
    checks = {
        "upstream_altair_entrypoint_matches_pinned_excerpt": source_matches(
            process_justification_and_finalization, "1abbff4b809ff0b16639ca02dd8e1f77811ec38bb2c892fd6843aa7e5cb34d2f"),
        "upstream_phase0_weighting_matches_pinned_excerpt": source_matches(
            weigh_justification_and_finalization, "30bf9f54fb9b35c179e467b5d5aeba2a8aeb61166d5e5e527d10a5d21cac4913"),
        "every_transition_matches_independent_checkpoint_link_model": sum(all_final.values()) == 3**WINDOW,
        "same_eventual_weight_population_complete": sum(eventually_enough.values()) == 2**WINDOW,
        "matched_final_tallies_cover_all_expected_schedules": sum(both_threshold.values()) == 3**3 * 2,
        "changing_only_epoch_eight_arrival_changes_finalized_checkpoint": (
            examples["recovery"][-1]["finalized"] == 8 and examples["delayed_recovery"][-1]["finalized"] == 3
            and all(examples[key][-1]["previous_target_validators"] == examples[key][-1]["current_target_validators"] == 64
                    for key in ["recovery", "delayed_recovery"])),
        "all_early_finalizes_immediate_predecessor": all(row["finalized"] == row["epoch"] - 1
                                                        for row in examples["early"]),
        "all_short_keeps_baseline_finalized": all(row["finalized"] == 3 for row in examples["short"]),
        "initial_epochs_skip_ffg": before == (state.current_justified_checkpoint, state.finalized_checkpoint,
                                               state.justification_bits),
    }
    if not all(checks.values()):
        raise ValueError(checks)
    return {"first_epoch": START_EPOCH, "last_epoch": START_EPOCH + WINDOW - 1,
            "validator_count": len(BALANCES), "effective_eth_per_validator": 32,
            "modes_by_target_counts_first_and_second_assessment": SUPPORTED,
            "initial_state": {"previous_justified": 3, "current_justified": 4, "finalized": 3,
                              "bits_newest_first": "1111", "previous_epoch_mode": "early"},
            "scenarios": sum(all_final.values()), "transitions": sum(all_final.values()) * WINDOW,
            "same_eventual_weight_scenarios": sum(eventually_enough.values()),
            "both_threshold_scenarios": sum(both_threshold.values()), "finalized_epoch_counts": all_final,
            "distinct_finalized_with_both_threshold": len(both_threshold),
            "same_eventual_weight_finalized_epoch_counts": eventually_enough,
            "both_threshold_finalized_epoch_counts": both_threshold, "example_traces": examples, "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--schedule", nargs=WINDOW, choices=SUPPORTED,
                        help="Replay a single sequence of five target-participation modes")
    args = parser.parse_args()
    result = {"schedule": args.schedule, "trace": replay(args.schedule)} if args.schedule else study()
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
