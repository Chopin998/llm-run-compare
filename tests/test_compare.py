import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from llm_run_compare import Run, compare, compare_groups, load, load_groups, main, p95


class CompareTests(unittest.TestCase):
    def test_pairing_is_order_independent_and_excludes_unmatched(self):
        report = compare(
            {"a": Run(.4, 100), "b": Run(.8, 1000), "old": Run(1, 867)},
            {"b": Run(.7, 500), "a": Run(.5, 300), "new": Run(0, 1)},
        )
        self.assertEqual(report["baseline_only"], ["old"])
        self.assertEqual(report["candidate_only"], ["new"])
        self.assertEqual(report["paired"], 2)
        self.assertAlmostEqual(report["score"]["mean_delta"], 0)
        self.assertEqual(report["latency_ms"]["p95_delta"], -500)
        self.assertEqual(report["latency_ms"]["median_paired_delta"], -150)
        self.assertEqual(report["tradeoff"]["quality_up_latency_up"], 1)
        self.assertEqual(report["tradeoff"]["quality_down_latency_down"], 1)

    def test_nearest_rank_p95(self):
        self.assertEqual(p95(list(range(1, 21))), 19)
        self.assertEqual(p95([9]), 9)

    def test_no_intersection_has_no_metrics(self):
        result = compare({}, {})
        self.assertEqual(result["paired"], 0)
        self.assertIsNone(result["score"])
        self.assertIsNone(result["latency_ms"])

    def test_rejects_duplicates_unsafe_schema_and_bad_values(self):
        tests = [
            ('{"case_id":"a","case_id":"b","score":1,"latency_ms":1}', "duplicate JSON key"),
            ('{"case_id":"a","score":NaN,"latency_ms":1}', "score must be"),
            ('{"case_id":"a","score":true,"latency_ms":1}', "score must be"),
            ('{"case_id":"a","score":1,"latency_ms":1e200}', "latency_ms must be"),
            ('{"case_id":"a","score":1,"latency_ms":1,"prompt":"never echo"}', "expected exactly"),
            ('{"case_id":"email@example.com","score":1,"latency_ms":1}', "opaque identifier"),
            ('{"case_id":"a","score":1,"latency_ms":1}\n{"case_id":"a","score":1,"latency_ms":1}', "repeated"),
            ('{"case_id":}', "invalid JSON"),
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td, "bad.jsonl")
            for source, message in tests:
                with self.subTest(message=message):
                    path.write_text(source, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, message) as failure:
                        load(path)
                    self.assertNotIn("never echo", str(failure.exception))

    def test_unmatched_and_latency_thresholds(self):
        std = io.StringIO()
        with contextlib.redirect_stdout(std):
            result = main(["examples/baseline.jsonl", "examples/candidate.jsonl", "--strict-coverage", "--max-p95-increase-ms", "100", "--json"])
        self.assertEqual(result, 1)
        payload = json.loads(std.getvalue())
        self.assertEqual(payload["violations"], ["fixture coverage differs", "p95 latency increase exceeded 100 ms"])
        self.assertEqual(payload["score"]["wins"], 1)
        self.assertEqual(payload["score"]["ties"], 1)
        self.assertEqual(payload["score"]["losses"], 1)

    def test_min_paired_gate_at_boundary(self):
        cli = ["examples/baseline.jsonl", "examples/candidate.jsonl", "--min-paired"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([*cli, "3"]), 0)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main([*cli, "4", "--json"]), 1)
        self.assertEqual(json.loads(output.getvalue())["violations"], ["paired fixture count below 4"])

    def test_grouped_metrics_preserve_pairing_and_show_mapping_gaps(self):
        global_baseline = {"a": Run(.5, 20), "b": Run(.8, 35), "shared": Run(.5, 20)}
        global_candidate = {"a": Run(.7, 25), "new": Run(.7, 40), "shared": Run(.4, 30)}
        mapping = {"a": "reasoning", "b": "baseline", "new": "candidate", "neither": "unused"}
        groups = compare_groups(global_baseline, global_candidate, mapping)
        self.assertEqual(groups["unmapped_ids"], ["shared"])
        self.assertEqual(groups["unused_mapping_ids"], ["neither"])
        self.assertEqual(list(groups["summaries"]), ["baseline", "candidate", "reasoning"])
        self.assertIsNone(groups["summaries"]["baseline"]["score"])
        self.assertEqual(groups["summaries"]["baseline"]["baseline_only"], ["b"])
        self.assertEqual(groups["summaries"]["candidate"]["candidate_only"], ["new"])
        self.assertAlmostEqual(groups["summaries"]["reasoning"]["score"]["mean_delta"], .2)
        self.assertEqual(groups["summaries"]["reasoning"]["latency_ms"]["p95_delta"], 5)

    def test_group_cli_gate_and_overall_metrics(self):
        command = ["examples/baseline.jsonl", "examples/candidate.jsonl", "--groups",
                   "examples/groups.jsonl", "--min-group-paired", "2", "--json"]
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(command), 1)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["paired"], 3)
        self.assertEqual(payload["groups"]["summaries"]["reasoning"]["paired"], 2)
        self.assertEqual(payload["violations"], ["group extraction: paired fixture count below 2"])
        with contextlib.redirect_stdout(io.StringIO()):
            command[-2] = "1"
            self.assertEqual(main(command), 0)

    def test_group_mapping_blocks_unmapped_and_rejects_unsafe_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "groups.jsonl")
            path.write_text('{"case_id":"synthetic-01","group":"pass"}', encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["examples/baseline.jsonl", "examples/candidate.jsonl", "--groups",
                                      str(path), "--min-group-paired", "1", "--json"]), 1)
            self.assertEqual(json.loads(output.getvalue())["violations"], ["group map is missing observed fixture IDs"])
            path.write_text('{"case_id":"synthetic-01","group":"names@example.invalid"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "opaque label"):
                load_groups(path)

    def test_input_error_exit_code(self):
        with contextlib.redirect_stderr(io.StringIO()) as error:
            result = main(["examples/baseline.jsonl", "does-not-exist.jsonl"])
        self.assertEqual(result, 2)
        self.assertIn("Input error", error.getvalue())


if __name__ == "__main__":
    unittest.main()
