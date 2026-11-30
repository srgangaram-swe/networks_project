import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis import call_comparison as report
from src.artifacts import atomic_json, digest, read_json
from src.call_comparison import comparison_plan
from src.trial import TrialConfig
from tests.comparison_support import sample_raw, source


class ComparisonAnalysisTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def rows(self, blocks=10):
        rows = []
        for block in range(1, blocks + 1):
            for rate in (0, 110):
                for transport in ("udp", "tcp"):
                    config = TrialConfig(
                        mode="loopback",
                        rpc_diagnostics=True,
                        aggregate_bps=rate * 1000000,
                        flows=int(rate > 0),
                        transport=transport,
                    )
                    artifacts = {
                        "rpc.json": sample_raw(transport),
                        "rpc-bulk.json": {"goodput_mbps": rate},
                    }
                    row = report._row(len(rows) + 1, block, config, artifacts)
                    row["successful_p99_ms"] = block + (2 if transport == "tcp" else 0)
                    rows.append(row)
        return rows

    def test_paired_bootstrap_uses_blocks_and_has_known_constant_difference(self):
        rows = self.rows()
        result = report.paired_results(rows, 561)
        self.assertEqual(result, report.paired_results(rows, 561))
        for row in result:
            expected = 2 if row["metric"] == "successful_p99_ms" else 0
            self.assertEqual(row["mean_difference"], expected)
            self.assertEqual(row["lower_95"], expected)
            self.assertEqual(row["upper_95"], expected)
            self.assertEqual(row["paired_blocks"], 10)
        for row in report.paired_results(self.rows(2), 1):
            self.assertIsNone(row["lower_95"])
        for row in rows:
            row["successful_p99_ms"] = None
        tails = [r for r in report.paired_results(rows, 1) if r["metric"] == "successful_p99_ms"]
        self.assertTrue(
            all(r["paired_blocks"] == 0 and r["mean_difference"] is None for r in tails)
        )
        with self.assertRaises(ValueError):
            report.paired_results([], 1)
        with self.assertRaises(ValueError):
            report.paired_results(self.rows()[:-1], 1)
        rows = self.rows()
        rows[0]["block"] = 20
        with self.assertRaises(ValueError):
            report.paired_results(rows, 1)

    def campaign(self):
        with patch("src.call_comparison.source_identity", return_value=source()):
            plan = comparison_plan("loopback", blocks=2, seconds=1)
        atomic_json(self.root / "plan.json", plan)
        collection = self.root / "collection"
        collection.mkdir()
        attempts, answers = [], {}
        for i, cell in enumerate(plan["cells"], 1):
            name = f"trial-{i:03d}"
            directory = collection / name
            directory.mkdir()
            manifest = {"state": "completed", "source": source(), "artifacts": {}}
            atomic_json(directory / "manifest.json", manifest)
            attempts.append(
                {
                    **cell,
                    "directory": name,
                    "state": "completed",
                    "manifest_sha256": digest(directory / "manifest.json"),
                }
            )
            config = TrialConfig(**cell["configuration"])
            answers[name] = (
                manifest,
                config,
                {
                    "rpc.json": sample_raw(config.transport),
                    "rpc-bulk.json": {"goodput_mbps": config.aggregate_bps / 1e6},
                },
            )
        atomic_json(collection / "progress.json", {"attempts": attempts})
        return plan, attempts, answers

    def test_report_outputs_and_input_bindings_reject_relabelled_or_incomplete_records(self):
        plan, attempts, answers = self.campaign()

        def validate(path, expected):
            self.assertEqual(expected, attempts[int(path.name[-3:]) - 1]["configuration"])
            return answers[path.name]

        with patch.object(report, "validate_trial", side_effect=validate):
            result = report.analyze_comparison(self.root, self.root / "analysis")
            self.assertEqual(result["phases"], 8)
            self.assertEqual(result["totals"]["tcp"]["scheduled"], 2000)
            self.assertEqual(result["totals"]["udp"]["capacity_omissions"], 1988)
            manifest = read_json(self.root / "analysis/manifest.json")
            for name, sha in manifest["artifacts"].items():
                self.assertEqual(digest(self.root / "analysis" / name), sha)
            with self.assertRaises(FileExistsError):
                report.analyze_comparison(self.root, self.root / "analysis")
            for mutation in ("missing", "directory", "hash", "source", "state", "configuration"):
                mutated = copy.deepcopy(attempts)
                if mutation == "missing":
                    mutated.pop()
                elif mutation == "directory":
                    mutated[0]["directory"] = "../escape"
                elif mutation == "hash":
                    mutated[0]["manifest_sha256"] = "0" * 64
                elif mutation == "configuration":
                    mutated[0]["configuration"]["flows"] = 8
                elif mutation == "source":
                    answers["trial-001"][0]["source"] = {**source(), "dirty": True}
                else:
                    answers["trial-001"][0]["state"] = "failed"
                atomic_json(self.root / "collection/progress.json", {"attempts": mutated})
                with self.assertRaises(ValueError):
                    report._rows(self.root)
                answers["trial-001"][0].update(state="completed", source=source())
        plan["kind"] = "wrong"
        atomic_json(self.root / "plan.json", plan)
        with self.assertRaises(ValueError):
            report._rows(self.root)


class ContinuationTests(unittest.TestCase):
    def test_receipt_hash_prefix_count_and_sources_are_checked(self):
        from analysis.call_comparison import _validate_continuation
        from src.artifacts import atomic_json, digest

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = {"cells": [{"retained_source": {}}, {}]}
            inputs = [{"manifest_sha256": "a"}, {"manifest_sha256": "b"}]
            with self.assertRaises(ValueError):
                _validate_continuation(root, plan, inputs)
            atomic_json(
                root / "continuation.json",
                {
                    "retained_phases": 1,
                    "previous_progress": {"attempts": [{"manifest_sha256": "a"}]},
                },
            )
            plan["continuation"] = {
                "retained_phases": 1,
                "receipt_sha256": digest(root / "continuation.json"),
            }
            _validate_continuation(root, plan, inputs)
            for key, value in [("retained_phases", 0), ("receipt_sha256", "x")]:
                old = plan["continuation"][key]
                plan["continuation"][key] = value
                with self.assertRaises(ValueError):
                    _validate_continuation(root, plan, inputs)
                plan["continuation"][key] = old
            inputs[0]["manifest_sha256"] = "changed"
            with self.assertRaises(ValueError):
                _validate_continuation(root, plan, inputs)
            inputs[0]["manifest_sha256"] = "a"
            plan["cells"][1]["retained_source"] = {}
            with self.assertRaises(ValueError):
                _validate_continuation(root, plan, inputs)
