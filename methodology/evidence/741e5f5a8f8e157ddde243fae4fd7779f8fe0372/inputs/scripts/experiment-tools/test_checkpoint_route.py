import copy
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import checkpoint_route

HERE = Path(__file__).resolve().parent
METHOD = checkpoint_route.METHOD
RESULT = json.loads((HERE.parents[1] / "methodology/experiment-checkpoint-cadence/result.json").read_text())
VECTORS = HERE / "consistency-vectors.json"


def python_mismatches(document):
    """IDs whose verdict from the study's RFC verifier differs from the vector's expected verdict."""
    wrong = []
    for v in document["vectors"]:
        accepted, _ = METHOD.VERIFIER.verify_consistency(
            v["old_size"], v["new_size"], bytes.fromhex(v["old_root_hex"]), bytes.fromhex(v["new_root_hex"]),
            [bytes.fromhex(value) for value in v["path_hex"]])
        if accepted != v["expected"]:
            wrong.append(v["id"])
    return wrong


class CheckpointRouteTests(unittest.TestCase):
    def test_vectors_regenerate_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "vectors.json"
            subprocess.run([sys.executable, "-I", str(METHOD.HERE / "experiment.py"), "--emit-vectors", str(output)],
                           check=True)
            self.assertEqual(output.read_bytes(), VECTORS.read_bytes())

    def test_python_verifier_agrees_with_every_labelled_vector(self):
        document = json.loads(VECTORS.read_text())
        self.assertEqual(len(document["vectors"]), 16)
        self.assertEqual(python_mismatches(document), [])

    def test_a_flipped_verdict_fails_the_python_check(self):
        document = json.loads(VECTORS.read_text())
        document["vectors"][0]["expected"] = not document["vectors"][0]["expected"]
        self.assertEqual(python_mismatches(document), [document["vectors"][0]["id"]])

    @unittest.skipUnless(shutil.which("go"), "go is not installed")
    def test_a_flipped_verdict_fails_the_go_replay(self):
        document = json.loads(VECTORS.read_text())
        flipped = document["vectors"][-1]
        flipped["expected"] = not flipped["expected"]
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "flipped.json"
            path.write_text(json.dumps(document))
            observed = subprocess.run(["go", "test", "-mod=readonly", "-count=1", "-run", "TestConsistencyVectors",
                                       "./..."], cwd=HERE / "go-example", capture_output=True, text=True,
                                      env={**os.environ, "CONSISTENCY_VECTORS": str(path)})
        self.assertNotEqual(observed.returncode, 0)
        self.assertIn(flipped["id"], observed.stdout)

    def test_tool_matches_the_published_example_and_the_parent(self):
        report = checkpoint_route.report(65, 1025, 64)["policies"]
        direct = {(a, b): hashes for a, b, hashes in RESULT["reported"]["direct"]}
        self.assertEqual(report["direct"]["hashes"], direct[65, 1025])
        self.assertEqual(report["direct"]["checkpoints"], 1)
        self.assertEqual(report["periodic-64"]["checkpoints"], 16)
        self.assertEqual(report["every-update"]["checkpoints"], 960)
        for row in report.values():
            self.assertEqual(row["proof_bytes"], 32 * row["hashes"])
        parent = checkpoint_route.report(64, 128, 32)["policies"]
        self.assertEqual([parent["direct"]["hashes"], parent["periodic-32"]["hashes"],
                          parent["every-update"]["hashes"]], [1, 4, 319])

    def test_tool_rows_sum_to_the_published_totals(self):
        traces = [(a, b) for a, b, _ in RESULT["reported"]["direct"]]
        for policy, period in (("periodic-64", 64), ("periodic-513", 513)):
            rows = [checkpoint_route.report(a, b, period)["policies"][policy] for a, b in traces]
            totals = RESULT["reported"]["totals"]
            self.assertEqual(sum(r["hashes"] for r in rows), totals["hashes"][policy]["all"])
            self.assertEqual(sum(r["checkpoints"] for r in rows), totals["checkpoints"][policy]["all"])
            self.assertEqual(sum(r["verifier_hashes"] for r in rows), totals["verifier_hashes"][policy]["all"])

    def test_a_route_that_skips_a_published_size_fails_accounting(self):
        sizes = METHOD.route_sizes(65, 1025, 64)
        self.assertTrue(METHOD.route_is_complete(65, 1025, 64, sizes))
        self.assertFalse(METHOD.route_is_complete(65, 1025, 64, sizes[:3] + sizes[4:]))
        self.assertFalse(METHOD.route_is_complete(65, 1025, 64, sizes + [1024]))

    @unittest.skipUnless(shutil.which("go"), "go is not installed")
    def test_a_proof_generator_that_drops_a_node_is_rejected_by_both_verifiers(self):
        original = METHOD.PARENT.proof_ranges
        try:
            METHOD.PARENT.proof_ranges = lambda old, new, *rest: original(old, new, *rest)[:-1]
            cases = [METHOD.make_case(old, new) for old, new in ((3, 7), (65, 128), (513, 1025))]
        finally:
            METHOD.PARENT.proof_ranges = original
        self.assertEqual(METHOD.PARENT.verify(cases), [False, False, False])
        self.assertEqual(METHOD.python_verdicts(cases), [False, False, False])

    def test_a_changed_reported_number_fails_the_recount(self):
        routes = [METHOD.route(a, b, policy) for a, b, _ in RESULT["reported"]["direct"] for policy in METHOD.POLICIES]
        table = METHOD.route_table(routes)
        reported = copy.deepcopy(RESULT["reported"])
        self.assertTrue(METHOD.recount(reported, table))
        reported["h1"]["equal_to_direct"] += 1
        self.assertFalse(METHOD.recount(reported, table))

    def test_stratum_totals_and_h1_are_checked_apart_from_summarise(self):
        routes = [METHOD.route(a, b, policy) for a, b, _ in RESULT["reported"]["direct"] for policy in METHOD.POLICIES]
        table = METHOD.route_table(routes)
        reported = copy.deepcopy(RESULT["reported"])
        self.assertTrue(METHOD.table_totals_match(reported, table))
        mutations = {
            "aligned total": lambda r: r["totals"]["hashes"]["periodic-16"]["aligned"].__setitem__(
                "total", r["totals"]["hashes"]["periodic-16"]["aligned"]["total"] + 1),
            "unaligned total, without retrospective": lambda r: r["totals"]["verifier_hashes"]["periodic-9"][
                "unaligned"]["without_retrospective"].__setitem__(
                "total", r["totals"]["verifier_hashes"]["periodic-9"]["unaligned"]["without_retrospective"]["total"] + 1),
            "aligned total, without retrospective": lambda r: r["totals"]["checkpoints"]["periodic-513"]["aligned"][
                "without_retrospective"].__setitem__(
                "total", r["totals"]["checkpoints"]["periodic-513"]["aligned"]["without_retrospective"]["total"] + 1),
            "h1 without retrospective": lambda r: r["h1"]["without_retrospective"].__setitem__("equal_to_direct", 310),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                changed = copy.deepcopy(reported)
                mutate(changed)
                self.assertFalse(METHOD.table_totals_match(changed, table))
                # A summarise() with the same fault passes the first recount path; the table path still fails.
                faulty = copy.deepcopy(changed)
                del faulty["grid"]["distinct_hops"]
                with mock.patch.object(METHOD, "summarise", lambda rows, faulty=faulty: copy.deepcopy(faulty)):
                    with mock.patch.object(METHOD, "table_totals_match", lambda *args: True):
                        self.assertTrue(METHOD.recount(changed, table))
                    self.assertFalse(METHOD.recount(changed, table))

    def test_direct_totals_h2_and_break_even_are_checked_apart_from_summarise(self):
        routes = [METHOD.route(a, b, policy) for a, b, _ in RESULT["reported"]["direct"] for policy in METHOD.POLICIES]
        table = METHOD.route_table(routes)
        reported = copy.deepcopy(RESULT["reported"])
        self.assertTrue(METHOD.table_comparisons_match(reported, table))
        columns = reported["break_even"]["columns"]
        rows = reported["break_even"]["rows"]
        trade = next(i for i, row in enumerate(rows) if row[columns.index("outcome_on_totals")] == "trade_off")
        mixed = next(i for i, row in enumerate(rows)
                     if row[columns.index("traces_equal_without_retrospective")]
                     and row[columns.index("traces_trade_off_without_retrospective")])
        dominated = next(i for i, row in enumerate(rows)
                         if row[columns.index("traces_finer_dominates")] != row[columns.index("traces_coarser_dominates")])

        def swap(row, left, right):
            row[columns.index(left)], row[columns.index(right)] = row[columns.index(right)], row[columns.index(left)]

        mutations = {
            # The faults the review of #254 injected into summarise(), which all 9 controls passed.
            "equal and trade_off swapped, one scope": lambda r: swap(
                r["break_even"]["rows"][mixed], "traces_equal_without_retrospective",
                "traces_trade_off_without_retrospective"),
            "finer and coarser dominance swapped": lambda r: swap(
                r["break_even"]["rows"][dominated], "traces_finer_dominates", "traces_coarser_dominates"),
            "M* at 33 bytes per hash": lambda r: r["break_even"]["rows"][trade].__setitem__(
                columns.index("break_even_metadata_bytes"), METHOD.ratio(
                    METHOD.Fraction(r["break_even"]["rows"][trade][columns.index("break_even_metadata_bytes")])
                    * 33 / 32)),
            "direct total": lambda r: r["totals"]["hashes"]["direct"].__setitem__(
                "all", r["totals"]["hashes"]["direct"]["all"] + 1),
            "direct total, without retrospective": lambda r: r["totals"]["verifier_hashes"]["direct"].__setitem__(
                "without_retrospective", r["totals"]["verifier_hashes"]["direct"]["without_retrospective"] + 1),
            "h2 stratum hashes": lambda r: r["h2"]["j4"]["strata"]["aligned"]["hashes"].__setitem__(
                0, r["h2"]["j4"]["strata"]["aligned"]["hashes"][0] + 1),
            "h2 verdict, without retrospective": lambda r: r["h2"]["j1"]["without_retrospective"].__setitem__(
                "holds", True),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                changed = copy.deepcopy(reported)
                mutate(changed)
                self.assertNotEqual(changed, reported)
                self.assertFalse(METHOD.table_comparisons_match(changed, table))
                # A summarise() with the same fault passes the first two paths; the third still fails.
                faulty = copy.deepcopy(changed)
                del faulty["grid"]["distinct_hops"]
                with mock.patch.object(METHOD, "summarise", lambda rows, faulty=faulty: copy.deepcopy(faulty)):
                    self.assertTrue(METHOD.table_totals_match(changed, table))
                    with mock.patch.object(METHOD, "table_comparisons_match", lambda *args: True):
                        self.assertTrue(METHOD.recount(changed, table))
                    self.assertFalse(METHOD.recount(changed, table))

    def test_every_section_of_the_third_path_is_compared(self):
        routes = [METHOD.route(a, b, policy) for a, b, _ in RESULT["reported"]["direct"] for policy in METHOD.POLICIES]
        table = METHOD.route_table(routes)
        reported = copy.deepcopy(RESULT["reported"])
        self.assertTrue(METHOD.table_comparisons_match(reported, table))
        direct = reported["direct"]
        first, second, third = (direct.index([a, b, h]) for a, b, h in direct if (a, b) in ((1, 2), (1, 3), (1, 4)))
        nine = next(i for i, (a, b, _) in enumerate(direct) if (a, b) == (3, 9))
        columns = reported["break_even"]["columns"]
        trade = next(i for i, row in enumerate(reported["break_even"]["rows"])
                     if row[columns.index("outcome_on_totals_without_retrospective")] == "trade_off"
                     and row[columns.index("outcome_on_totals")] == "trade_off")

        def rotate(r):
            # Per-trace direct lengths moved between traces: every sum is unchanged.
            rows = r["direct"]
            rows[first][2], rows[second][2], rows[third][2] = rows[second][2], rows[third][2], rows[first][2]

        def set_cell(path, value):
            def mutate(r):
                target = r
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value(target[path[-1]])
            return mutate

        mutations = {
            "direct lengths rotated over three traces": rotate,
            "one direct length": set_cell(["direct", nine, 2], lambda v: v + 1),
            "direct hash total": set_cell(["totals", "hashes", "direct", "all"], lambda v: v + 1),
            "direct checkpoint total, without retrospective": set_cell(
                ["totals", "checkpoints", "direct", "without_retrospective"], lambda v: v + 1),
            "h2 block removed": lambda r: r["h2"].pop("j9"),
            "h2 trace count, any-period split": set_cell(
                ["h2", "j3", "strata_any_period", "any_aligned", "traces"], lambda v: v + 1),
            "h2 empty marker dropped": lambda r: r["h2"]["j1"]["strata_any_period"]["none_aligned"].pop("empty"),
            "break-even column labels swapped": set_cell(
                ["break_even", "columns"], lambda v: [v[1], v[0], *v[2:]]),
            "break-even row dropped": lambda r: r["break_even"]["rows"].pop(),
            "break-even pair names": set_cell(["break_even", "rows", 0, 0], lambda v: "periodic-0"),
            "break-even outcome on totals": set_cell(
                ["break_even", "rows", 0, columns.index("outcome_on_totals")], lambda v: "equal"),
            "break-even last per-trace count": set_cell(["break_even", "rows", -1, len(columns) - 1],
                                                        lambda v: v + 1),
            "break-even outcome on totals, without retrospective": set_cell(
                ["break_even", "rows", trade, columns.index("outcome_on_totals_without_retrospective")],
                lambda v: "equal"),
            "break-even M*": set_cell(
                ["break_even", "rows", trade, columns.index("break_even_metadata_bytes")],
                lambda v: METHOD.ratio(METHOD.Fraction(v) + 1)),
            "break-even M*, without retrospective": set_cell(
                ["break_even", "rows", trade, columns.index("break_even_metadata_bytes_without_retrospective")],
                lambda v: METHOD.ratio(METHOD.Fraction(v) + 1)),
            "h2 periods": set_cell(["h2", "j5", "periods"], lambda v: [v[0], v[1] + 2, v[2]]),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                changed = copy.deepcopy(reported)
                mutate(changed)
                self.assertNotEqual(changed, reported)
                self.assertFalse(METHOD.table_comparisons_match(changed, table))
                if name.startswith("direct lengths rotated"):
                    for metric in ("hashes", "checkpoints", "verifier_hashes"):
                        self.assertEqual(changed["totals"][metric], reported["totals"][metric])

    def _through_the_entry_point(self):
        """The route table, its third-path recount and a function that runs table_comparisons_match, the entry
        point recount() calls, with that recount reused (patched in) so each call is cheap."""
        routes = [METHOD.route(a, b, policy) for a, b, _ in RESULT["reported"]["direct"] for policy in METHOD.POLICIES]
        table = METHOD.route_table(routes)
        expected = METHOD.table_comparisons(table)
        self.assertTrue(METHOD.table_comparisons_match(RESULT["reported"], table))

        def matches(reported):
            with mock.patch.object(METHOD, "table_comparisons", lambda given: expected if given is table else None):
                return METHOD.table_comparisons_match(reported, table)
        return matches

    def test_every_value_the_third_path_compares_is_checked(self):
        """Change each compared leaf in turn, through table_comparisons_match: the per-trace direct lengths, the
        direct totals, every leaf of every H2 block, every break-even column label and every break-even cell.

        Each leaf gets every change that applies to it, and each change must fail the match:
        - an integer goes up by one and down by one;
        - a boolean is negated;
        - a text value gets a suffix;
        - an M* cell (an exact fraction as text) goes up by one, down by one and up by 1/7, keeps its numerator
          over a denominator one larger (a comparison that reads only the numerator is caught), and moves by
          1/(10^9 d) and by 1/(10^40 d) for a value n/d (the smallest such step is about 1.635e-44), so a
          comparison that converts M* to a float, uses math.isclose, or accepts a tolerance or rounding coarser
          than that smallest step is caught;
        - None and a value swap places: an absent M* becomes "1", an absent H2 verdict becomes True, and a present
          M* or H2 verdict becomes None, so a comparison that treats None as a wildcard is caught.
        """
        matches = self._through_the_entry_point()
        reported = copy.deepcopy(RESULT["reported"])
        self.assertTrue(matches(reported))

        def leaves(value, path):
            if isinstance(value, dict):
                for key, child in value.items():
                    yield from leaves(child, path + [key])
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    yield from leaves(child, path + [index])
            else:
                yield path

        def is_m_star(path):
            return path[:2] == ["break_even", "rows"] and path[-1] in (3, 5)

        def changes(value, path):
            nullable = is_m_star(path) or path[-1] == "holds"
            if value is None:
                return [True if path[-1] == "holds" else "1"]
            if isinstance(value, bool):
                return [not value] + ([None] if nullable else [])
            if isinstance(value, int):
                return [value + 1, value - 1]
            if is_m_star(path):
                fraction = METHOD.Fraction(value)
                same_numerator = METHOD.Fraction(fraction.numerator, fraction.denominator + 1)
                tiny = [METHOD.Fraction(1, fraction.denominator * 10 ** k) for k in (9, 40)]
                return [METHOD.ratio(fraction + step) for step in (1, -1, METHOD.Fraction(1, 7), *tiny)] + [
                    METHOD.ratio(same_numerator), None]
            return [value + "-changed"]

        paths = list(leaves(reported["direct"], ["direct"]))
        paths += [["totals", metric, "direct", scope] for metric in ("hashes", "checkpoints", "verifier_hashes")
                  for scope in ("all", "without_retrospective")]
        paths += list(leaves(reported["h2"], ["h2"]))
        paths += list(leaves(reported["break_even"]["columns"], ["break_even", "columns"]))
        paths += list(leaves(reported["break_even"]["rows"], ["break_even", "rows"]))
        rows, columns = reported["break_even"]["rows"], reported["break_even"]["columns"]
        self.assertEqual(sum(path[:2] == ["break_even", "rows"] for path in paths), len(rows) * len(columns))

        missed, kinds = [], Counter()
        for path in paths:
            parent = reported
            for key in path[:-1]:
                parent = parent[key]
            original = parent[path[-1]]
            for value in changes(original, path):
                kinds["to None" if value is None else "from None" if original is None else type(original).__name__] += 1
                parent[path[-1]] = value
                if matches(reported):
                    missed.append((path, value))
            parent[path[-1]] = original
        self.assertTrue(matches(reported))
        self.assertEqual(missed, [])
        # Every kind of change was exercised.
        self.assertTrue(all(kinds[kind] for kind in ("int", "bool", "str", "to None", "from None")), kinds)

    def test_an_extra_entry_in_any_compared_list_or_h2_fails(self):
        """Appended entries: a direct length, a column label, a break-even row and an H2 block. A comparison that
        zips two lists, or only walks the expected H2 blocks, would accept each of these."""
        matches = self._through_the_entry_point()
        reported = RESULT["reported"]
        self.assertTrue(matches(copy.deepcopy(reported)))
        additions = {
            "direct length": lambda r: r["direct"].append(list(r["direct"][-1])),
            "column label": lambda r: r["break_even"]["columns"].append("extra"),
            "break-even row": lambda r: r["break_even"]["rows"].append(list(r["break_even"]["rows"][-1])),
            "h2 block": lambda r: r["h2"].__setitem__("j10", copy.deepcopy(r["h2"]["j9"])),
            "key in an h2 block": lambda r: r["h2"]["j4"].__setitem__("extra", 0),
            "key in an h2 stratum": lambda r: r["h2"]["j4"]["strata"]["aligned"].__setitem__("extra", 0),
            "key in an h2 block without retrospective": lambda r: r["h2"]["j4"]["without_retrospective"]
            .__setitem__("extra", 0),
        }
        for name, add in additions.items():
            with self.subTest(name):
                changed = copy.deepcopy(reported)
                add(changed)
                self.assertFalse(matches(changed))
        # Fewer entries fail too.
        removals = {
            "direct length": lambda r: r["direct"].pop(),
            "column label": lambda r: r["break_even"]["columns"].pop(),
            "break-even row": lambda r: r["break_even"]["rows"].pop(),
            "h2 block": lambda r: r["h2"].pop("j9"),
        }
        for name, remove in removals.items():
            with self.subTest(f"removed {name}"):
                changed = copy.deepcopy(reported)
                remove(changed)
                self.assertFalse(matches(changed))

    def test_inner_lists_and_order_are_compared(self):
        """One entry more or fewer inside an inner list (a break-even row, a direct [a, b, H] entry, an H2
        block's hashes and periods), and two entries swapped, both in the outer ordered lists and inside an inner
        list (the first direct entry; j4's hashes and periods; j4's aligned-stratum hashes and its hashes without
        the retrospective traces). A comparison that zips the inner lists, or that sorts the outer lists or any of
        those inner lists on either side first, would accept at least one of these."""
        matches = self._through_the_entry_point()
        reported = RESULT["reported"]
        rows = reported["break_even"]["rows"]
        trade = next(i for i, row in enumerate(rows) if "trade_off" in row)
        changes = {
            "cell appended to a break-even row": lambda r: r["break_even"]["rows"][trade].append(0),
            "last cell of a break-even row dropped": lambda r: r["break_even"]["rows"][trade].pop(),
            "value appended to a direct entry": lambda r: r["direct"][0].append(0),
            "length dropped from a direct entry": lambda r: r["direct"][0].pop(),
            "value appended to h2 hashes": lambda r: r["h2"]["j4"]["hashes"].append(0),
            "last h2 hash dropped": lambda r: r["h2"]["j4"]["hashes"].pop(),
            "value appended to h2 hashes, one stratum": lambda r: r["h2"]["j2"]["strata"]["unaligned"]["hashes"]
            .append(0),
            "value appended to h2 periods": lambda r: r["h2"]["j4"]["periods"].append(0),
            "last h2 period dropped": lambda r: r["h2"]["j4"]["periods"].pop(),
            "two direct entries swapped": lambda r: r["direct"].insert(0, r["direct"].pop(1)),
            "two break-even rows swapped": lambda r: r["break_even"]["rows"].insert(0, r["break_even"]["rows"].pop(1)),
            "a and b swapped inside a direct entry": lambda r: r["direct"][0].insert(0, r["direct"][0].pop(1)),
            "two h2 hashes swapped": lambda r: r["h2"]["j4"]["hashes"].insert(0, r["h2"]["j4"]["hashes"].pop(1)),
            "two h2 periods swapped": lambda r: r["h2"]["j4"]["periods"].insert(0, r["h2"]["j4"]["periods"].pop(1)),
            "two h2 hashes swapped, one stratum": lambda r: r["h2"]["j4"]["strata"]["aligned"]["hashes"]
            .insert(0, r["h2"]["j4"]["strata"]["aligned"]["hashes"].pop(1)),
            "two h2 hashes swapped, without retrospective": lambda r: r["h2"]["j4"]["without_retrospective"]
            ["hashes"].insert(0, r["h2"]["j4"]["without_retrospective"]["hashes"].pop(1)),
        }
        for name, change in changes.items():
            with self.subTest(name):
                changed = copy.deepcopy(reported)
                change(changed)
                self.assertNotEqual(changed, reported)
                self.assertFalse(matches(changed))

    def test_a_missing_or_malformed_compared_entry_is_not_a_match(self):
        """Remove the "all" and "without_retrospective" direct hash totals, the whole direct block of the
        checkpoints and verifier_hashes totals, h2, the break-even columns and rows, or the direct lengths; set
        the checkpoints totals or break_even to None; or make one M* cell non-numeric. The check may fail with an
        exception or return False, but must not report a match. A handler around the whole comparison that reads
        a KeyError, TypeError or ValueError as agreement is caught, and so is a comparison that skips or defaults
        either missing direct hash total or a missing checkpoints or verifier_hashes direct block."""
        matches = self._through_the_entry_point()
        reported = RESULT["reported"]
        removals = {
            "direct total": lambda r: r["totals"]["hashes"]["direct"].pop("all"),
            "direct total without retrospective": lambda r: r["totals"]["hashes"]["direct"].pop(
                "without_retrospective"),
            "direct totals of one metric": lambda r: r["totals"]["checkpoints"].pop("direct"),
            "direct verifier totals": lambda r: r["totals"]["verifier_hashes"].pop("direct"),
            "totals of one metric set to None": lambda r: r["totals"].__setitem__("checkpoints", None),
            "break_even set to None": lambda r: r.__setitem__("break_even", None),
            "non-numeric M* cell": lambda r: r["break_even"]["rows"][next(
                i for i, row in enumerate(r["break_even"]["rows"]) if row[3] is not None)].__setitem__(3, "x"),
            "h2": lambda r: r.pop("h2"),
            "break-even columns": lambda r: r["break_even"].pop("columns"),
            "break-even rows": lambda r: r["break_even"].pop("rows"),
            "direct lengths": lambda r: r.pop("direct"),
        }
        for name, remove in removals.items():
            with self.subTest(name):
                changed = copy.deepcopy(reported)
                remove(changed)
                try:
                    matched = matches(changed)
                except (KeyError, IndexError, TypeError, ValueError):
                    matched = False
                self.assertIs(matched, False)

    def test_each_call_recounts_its_own_table(self):
        """table_comparisons_match recounts the table it is given on every call: after a match against the real
        table, a table with one direct length changed must fail, and the real table must match again."""
        routes = [METHOD.route(a, b, policy) for a, b, _ in RESULT["reported"]["direct"] for policy in METHOD.POLICIES]
        table = METHOD.route_table(routes)
        changed = copy.deepcopy(routes)
        one = next(r for r in changed if (r["a"], r["b"], r["policy"]) == (3, 9, "direct"))
        one["H"] += 1
        other = METHOD.route_table(changed)
        self.assertNotEqual(other, table)
        self.assertTrue(METHOD.table_comparisons_match(RESULT["reported"], table))
        self.assertFalse(METHOD.table_comparisons_match(RESULT["reported"], other))
        self.assertTrue(METHOD.table_comparisons_match(RESULT["reported"], table))

    def test_h2_verdicts_on_a_constructed_table(self):
        """On the real routes, H2's verdict "the middle period has strictly fewer hashes than both neighbours"
        gives the same output as "<=" against either neighbour, or as a comparison with the 2^j + 1 neighbour
        only. A one-trace table with set hash counts separates them: j1 ties on the left (5, 5, 7), j5 ties on
        the right (9, 5, 5), j3 beats only the 2^j + 1 neighbour (3, 5, 7), j4 holds (9, 8, 9). Both scopes hold
        the trace, since b > 128."""
        hashes = {1: 5, 2: 5, 3: 7, 7: 3, 8: 5, 9: 7, 15: 9, 16: 8, 17: 9, 31: 9, 32: 5, 33: 5}
        routes = [{"id": f"a200-b1000-{policy}", "a": 200, "b": 1000, "policy": policy,
                   "H": 10 if policy == "direct" else hashes.get(int(policy.split("-")[1]), 10), "C": 2, "V": 0}
                  for policy in METHOD.POLICIES]
        _, h2, _, _, _ = METHOD.table_comparisons(METHOD.route_table(routes))
        expected = {"j1": ([5, 5, 7], False), "j3": ([3, 5, 7], False), "j4": ([9, 8, 9], True),
                    "j5": ([9, 5, 5], False)}
        for block, (counts, holds) in expected.items():
            for scope in (h2[block], h2[block]["without_retrospective"]):
                with self.subTest(block):
                    self.assertEqual((scope["traces"], scope["hashes"], scope["holds"]), (1, counts, holds))

    def test_the_third_recount_path_takes_the_hash_size_from_hashlib(self):
        routes = [METHOD.route(a, b, policy) for a, b, _ in RESULT["reported"]["direct"] for policy in METHOD.POLICIES]
        table = METHOD.route_table(routes)
        with mock.patch.object(METHOD, "DIGEST_BYTES", 33):
            result = METHOD.summarise([{"a": r["a"], "b": r["b"], "policy": r["policy"], "H": r["H"], "C": r["C"],
                                        "V": r["V"]} for r in routes])
            faulty = copy.deepcopy(RESULT["reported"])
            faulty["break_even"] = result["break_even"]
            self.assertNotEqual(faulty["break_even"], RESULT["reported"]["break_even"])
            self.assertFalse(METHOD.table_comparisons_match(faulty, table))

    def test_every_stratum_denominator_matches_the_definitions(self):
        reported = copy.deepcopy(RESULT["reported"])
        self.assertTrue(METHOD.strata_match(reported))
        for mutate in (lambda r: r["alignment"]["periodic-64"].__setitem__("informative_traces", 0),
                       lambda r: r["totals"]["hashes"]["periodic-2"]["aligned"].__setitem__("traces", 0),
                       lambda r: r["totals"]["verifier_hashes"]["periodic-9"]["unaligned"]["without_retrospective"]
                       .__setitem__("traces", 0),
                       lambda r: r["h2"]["j5"]["strata"]["aligned"].__setitem__("traces", 0),
                       lambda r: r["h2"]["j3"]["without_retrospective"]["strata_any_period"]["none_aligned"]
                       .__setitem__("traces", 0)):
            changed = copy.deepcopy(reported)
            mutate(changed)
            self.assertFalse(METHOD.strata_match(changed))

    def test_every_total_is_also_reported_without_the_retrospective_traces(self):
        reported = RESULT["reported"]
        self.assertEqual(reported["grid"]["retrospective_traces"], 171)
        for metric in reported["totals"].values():
            for policy, entry in metric.items():
                self.assertIn("without_retrospective", entry)
                if policy != "direct":
                    for name in ("aligned", "unaligned"):
                        self.assertIn("without_retrospective", entry[name])
        for block in reported["h2"].values():
            self.assertIn("without_retrospective", block)
            self.assertIn("strata", block["without_retrospective"])
        columns = reported["break_even"]["columns"]
        self.assertIn("outcome_on_totals_without_retrospective", columns)
        self.assertTrue(all(len(row) == len(columns) for row in reported["break_even"]["rows"]))

    def test_fixtures_map_to_the_parent_kinds(self):
        parent = {f["id"]: f["expected"] for f in json.loads(
            (HERE.parents[1] / "methodology/experiment-checkpoint-consistency/result.json").read_text())["fixtures"]}
        mapped = {f["id"]: f["parent_fixture"] for f in RESULT["fixtures"]}
        self.assertEqual(mapped["small-truncated-path"], "truncated-path")
        self.assertEqual(mapped["large-first-leaf-replaced"], "later-history-replaced-first-leaf")
        self.assertIsNone(mapped["large-two-nodes-swapped"])
        self.assertIsNone(mapped["large-valid"])
        for fixture in RESULT["fixtures"]:
            if fixture["parent_fixture"]:
                self.assertEqual(fixture["expected"], parent[fixture["parent_fixture"]])

    def test_break_even_trade_offs_follow_the_registered_direction(self):
        columns = RESULT["reported"]["break_even"]["columns"]
        rows = RESULT["reported"]["break_even"]["rows"]
        totals = RESULT["reported"]["totals"]
        for scope, outcome, metadata in (
                ("all", "outcome_on_totals", "break_even_metadata_bytes"),
                ("without_retrospective", "outcome_on_totals_without_retrospective",
                 "break_even_metadata_bytes_without_retrospective")):
            trade = [row for row in rows if row[columns.index(outcome)] == "trade_off"]
            self.assertTrue(trade, scope)
            for row in rows:
                with self.subTest(scope=scope, pair=row[:2]):
                    finer, coarser = row[:2]
                    if row[columns.index(outcome)] == "trade_off":
                        self.assertLess(totals["hashes"][finer][scope], totals["hashes"][coarser][scope])
                        self.assertGreater(totals["checkpoints"][finer][scope], totals["checkpoints"][coarser][scope])
                        self.assertIsNotNone(row[columns.index(metadata)])
                    else:
                        self.assertIsNone(row[columns.index(metadata)])

    def test_per_trace_break_even_counts_cover_each_scope(self):
        columns = RESULT["reported"]["break_even"]["columns"]
        names = ["finer_dominates", "equal", "coarser_dominates", "trade_off", "reverse_trade_off"]
        for row in RESULT["reported"]["break_even"]["rows"]:
            self.assertEqual(sum(row[columns.index(f"traces_{n}")] for n in names), 406)
            self.assertEqual(sum(row[columns.index(f"traces_{n}_without_retrospective")] for n in names), 235)

    def test_h1_without_the_retrospective_traces(self):
        h1 = RESULT["reported"]["h1"]
        self.assertEqual(h1["without_retrospective"], {"informative_routes": 5282, "cheaper_than_direct": 0,
                                                       "equal_to_direct": 309, "more_than_direct": 4973})
        for block in (h1, h1["without_retrospective"]):
            self.assertEqual(block["cheaper_than_direct"] + block["equal_to_direct"] + block["more_than_direct"],
                             block["informative_routes"])

    def test_an_empty_h2_stratum_has_no_verdict(self):
        empty = []
        for key, block in RESULT["reported"]["h2"].items():
            for scope, part in (("all", block), ("without_retrospective", block["without_retrospective"])):
                for split in ("strata", "strata_any_period"):
                    for name, stratum in part[split].items():
                        if stratum["traces"] == 0:
                            empty.append((key, scope, split, name))
                            self.assertIsNone(stratum["holds"])
                            self.assertIs(stratum["empty"], True)
                        else:
                            self.assertIsInstance(stratum["holds"], bool)
                            self.assertNotIn("empty", stratum)
        self.assertEqual(empty, [("j1", "all", "strata_any_period", "none_aligned"),
                                 ("j1", "without_retrospective", "strata_any_period", "none_aligned")])

    def test_cli_prints_json(self):
        output = subprocess.run([sys.executable, str(HERE / "checkpoint_route.py"), "--start", "65", "--end", "1025",
                                 "--period", "64"], check=True, capture_output=True, text=True).stdout
        self.assertEqual(json.loads(output)["policies"]["periodic-64"]["checkpoints"], 16)
        bad = subprocess.run([sys.executable, str(HERE / "checkpoint_route.py"), "--start", "9", "--end", "9",
                              "--period", "4"], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
