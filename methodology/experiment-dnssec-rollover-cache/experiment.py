"""Enumerate cache-compatible DNSSEC key and signer versions for a ZSK rollover."""

import argparse
import json
from pathlib import Path

KEY_TTL = 300
SERVERS = {"primary": 0, "secondary": 120}
PROFILES = {
    "long_ttl_signed_last": {"short": (180, 0), "long": (600, 90)},
    "long_ttl_signed_first": {"short": (180, 90), "long": (600, 0)},
}
PLANS = {
    "ttls_only": (300, 600),
    "propagation_at_both_ends": (420, 720),
    "global_maxima": (420, 810),
    "one_second_early_at_both_ends": (419, 809),
}


def dnskeys(zone_time, remove):
    if zone_time < 0:
        return "old_only"
    return "both" if zone_time < remove else "new_only"


def intervals(times):
    spans = []
    for t in times:
        if spans and spans[-1][1] == t:
            spans[-1][1] += 1
        else:
            spans.append([t, t + 1])
    return spans


def remember(cache, version, source, fetched_tick, ttl):
    # A later fill of the same version subsumes earlier fills for future observations.
    cache[version] = {"source": source, "fetch_tick": fetched_tick,
                      "expiry_tick": fetched_tick + 2 * ttl}


def replay(ttl, resign_delay, activate, retain):
    remove = activate + retain
    cutoff = remove + max(SERVERS.values()) + max(KEY_TTL, ttl)
    key_cache, data_cache = {}, {}
    pair_names = (("old_only", "new"), ("new_only", "old"))
    ticks = {pair: [] for pair in pair_names}
    witnesses = {}
    # Each tick lasts half a second. A query can use any independently fetched
    # key and data response that is still live. Only whole seconds are reported.
    for tick in range(-2 * max(ttl, KEY_TTL), 2 * cutoff + 1):
        for server, lag in SERVERS.items():
            zone_tick = tick - 2 * lag
            keys = dnskeys(zone_tick, 2 * remove)
            signer = "new" if zone_tick >= 2 * (activate + resign_delay) else "old"
            remember(key_cache, keys, server, tick, KEY_TTL)
            remember(data_cache, signer, server, tick, ttl)
        if tick < 0 or tick % 2:
            continue
        for pair in pair_names:
            key = key_cache.get(pair[0])
            data = data_cache.get(pair[1])
            if not key or not data or min(key["expiry_tick"], data["expiry_tick"]) <= tick:
                continue
            ticks[pair].append(tick // 2)
            if pair not in witnesses:
                witnesses[pair] = {"query_tick": tick, "dnskey": key, "signed_rrset": data}
    conditions = {}
    for pair in pair_names:
        conditions["_".join(pair)] = {"query_intervals_seconds": intervals(ticks[pair]),
                                      "query_seconds": len(ticks[pair]),
                                      "first_witness": witnesses.get(pair)}
    return conditions


def study():
    max_lag = max(SERVERS.values())
    cases = []
    analytic_agreement = []
    formulas = []
    for profile, records in PROFILES.items():
        formulas.append({"profile": profile,
                         "publication_wait_seconds": max_lag + KEY_TTL,
                         "retention_seconds_for_listed_records": max(
                             resign + max_lag + ttl for ttl, resign in records.values())})
        for plan, (activate, retain) in PLANS.items():
            for record, (ttl, resign) in records.items():
                outcomes = replay(ttl, resign, activate, retain)
                expectations = {
                    "old_only_new": (activate + resign, max_lag + KEY_TTL),
                    "new_only_old": (activate + retain, activate + resign + max_lag + ttl)}
                analytic_agreement.extend(
                    outcomes[k]["query_intervals_seconds"] == ([[start, end]] if end > start else [])
                    for k, (start, end) in expectations.items())
                cases.append({"profile": profile, "plan": plan, "record": record,
                              "signed_data_ttl_seconds": ttl, "resign_delay_seconds": resign,
                              "activate_second": activate, "remove_second": activate + retain,
                              "mismatches": outcomes})
    checks = {
        "all_enumerated_intervals_match_independent_endpoint_formulas": all(analytic_agreement),
        "all_sixteen_plan_profile_record_combinations_present": len({
            (c["profile"], c["plan"], c["record"]) for c in cases}) == 16,
        "safe_plan_has_no_mismatch_for_either_record_in_either_profile": all(
            not x["query_seconds"] for c in cases if c["plan"] == "global_maxima"
            for x in c["mismatches"].values()),
        "one_second_early_exposes_both_boundaries_in_long_late_profile": all(
            x["query_seconds"] == 1 for c in cases if c["plan"] == "one_second_early_at_both_ends"
            and c["profile"] == "long_ttl_signed_last"
            for x in [c["mismatches"]["old_only_new" if c["record"] == "short" else "new_only_old"]]),
        "witness_fetches_precede_or_equal_query_and_query_precedes_expiry": all(
            sample["fetch_tick"] <= w["query_tick"] < sample["expiry_tick"]
            for c in cases for x in c["mismatches"].values() if (w := x["first_witness"])
            for sample in [w["dnskey"], w["signed_rrset"]]),
    }
    # Article figures with no field of their own: each plan's key-retention time after activation.
    reported = {"retention_after_activation_seconds": {plan: retain for plan, (_, retain) in PLANS.items()}}
    checks["reported_values_match_rows"] = all(
        c["remove_second"] - c["activate_second"] == reported["retention_after_activation_seconds"][c["plan"]]
        for c in cases)
    if not all(checks.values()):
        raise ValueError(checks)
    return {"study": "experiment-dnssec-rollover-cache", "reported": reported, "key_ttl_seconds": KEY_TTL,
            "authority_delays_seconds": SERVERS, "ticks_per_second": 2,
            "observation": "Integer seconds; intervals [start, end); independent unexpired fills.",
            "mismatch_labels": {"old_only_new": "old-only DNSKEY set with a new-key signature",
                                "new_only_old": "new-only DNSKEY set with an old-key signature"},
            "per_record_bounds": formulas, "cases": cases, "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(study(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
