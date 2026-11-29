"""Invented run summaries test arithmetic and layouts, not wireless performance."""

import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis import wifi_report as report
from src.artifacts import atomic_json, digest, read_json


def fixtures(blocks=10):
    rows = []
    for block in range(1, blocks + 1):
        for rate, flows in [(0, 0)] + [(rate, flows) for rate in (10, 50, 110) for flows in (1, 8)]:
            index = len(rows) + 1
            base = 2 + 0.01 * block
            tail = base + rate * 0.02 + flows * 0.03 + (block % 3) * 0.005 * flows
            rows.append(
                {
                    "run_id": f"fixture-{index}",
                    "block": block,
                    "policy": "none",
                    "measurement_kind": "macos_wifi",
                    "transport": "udp",
                    "source_dirty": False,
                    "source_commit": "a" * 40,
                    "source_tree_sha256": "b" * 64,
                    "manifest_sha256": "c" * 64,
                    "flows": flows,
                    "requested_mbps": rate,
                    "scheduled": 500,
                    "sent": 499,
                    "on_time": 498,
                    "timeout_count": 1,
                    "not_sent": 1,
                    "p50_ms": base,
                    "p99_ms": tail,
                    "p999_ms": tail * 1.2,
                    "goodput_mbps": rate * (0.8 + 0.002 * block),
                    "jitter_ms": 0.02 * block,
                    "send_lag_p99_ms": 0.01 * block,
                    "timeout_rate": 1 / 499,
                    "not_sent_rate": 1 / 500,
                    "p99_censored": False,
                }
            )
    return pd.DataFrame(rows)


class WifiAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_baseline_pairing_uncertainty_and_missing_tail(self):
        frame = fixtures()
        matched = report.match_baselines(frame)
        self.assertEqual(len(matched), 60)
        row = matched.iloc[0]
        self.assertAlmostEqual(row.added_p99_ms, 0.2 + 0.03 + 0.005)
        effects = report.comparisons(matched, 561)
        self.assertTrue((effects.interval_status == "paired_block_percentile_bootstrap").all())
        for row in effects.itertuples():
            self.assertLessEqual(row.lower_95_ms, row.mean_added_p99_ms)
            self.assertGreaterEqual(row.upper_95_ms, row.mean_added_p99_ms)
        frame.loc[frame.block == 1, "p99_censored"] = True
        matched = report.match_baselines(frame)
        self.assertTrue(matched[matched.block == 1].added_p99_ms.isna().all())
        self.assertTrue(report.comparisons(matched, 561).mean_added_p99_ms.isna().all())
        for bad in (
            pd.concat([frame, frame.iloc[[0]]]),
            frame[frame.flows > 0],
            frame.drop(frame.index[-1]),
            frame[frame.flows == 0],
        ):
            with self.assertRaises(ValueError):
                report.match_baselines(bad)
        two = report.comparisons(report.match_baselines(fixtures(2)), 561)
        self.assertTrue(two.lower_95_ms.isna().all())

    def test_evidence_ledger_requires_matching_configuration_hash_and_source(self):
        frame = fixtures(2)
        paths, attempts = [], []
        for index, row in enumerate(frame.to_dict("records"), 1):
            directory = self.root / f"trial-{index:03d}"
            directory.mkdir()
            atomic_json(directory / "manifest.json", {"fixture": True})
            atomic_json(directory / "configuration.json", {"fixture": True})
            paths.append(directory)
            attempts.append(
                {
                    "directory": directory.name,
                    "block": row["block"],
                    "state": "completed",
                    "configuration": {"fixture": True},
                    "manifest_sha256": digest(directory / "manifest.json"),
                }
            )

        def summary(path):
            row = frame.iloc[paths.index(path)].to_dict()
            return row, []

        with patch.object(report, "summarize", side_effect=summary):
            self.assertEqual(len(report.load_runs(paths, attempts)), 14)
            for field, value in (
                ("state", "failed"),
                ("directory", "wrong"),
                ("configuration", {}),
                ("manifest_sha256", "0" * 64),
            ):
                bad = copy.deepcopy(attempts)
                bad[0][field] = value
                with self.assertRaises(ValueError):
                    report.load_runs(paths, bad)
            frame.loc[1, "source_commit"] = "f" * 40
            with self.assertRaises(ValueError):
                report.load_runs(paths, attempts)
            frame.loc[1, "source_commit"] = "a" * 40
            changed = copy.deepcopy(attempts)
            changed[1]["configuration"]["measurement_seconds"] = 30
            atomic_json(paths[1] / "configuration.json", changed[1]["configuration"])
            with self.assertRaisesRegex(ValueError, "durations"):
                report.load_runs(paths, changed)
            atomic_json(paths[1] / "configuration.json", attempts[1]["configuration"])
            frame.loc[1, "run_id"] = frame.loc[0, "run_id"]
            with self.assertRaises(ValueError):
                report.load_runs(paths, attempts)
        with self.assertRaises(ValueError):
            report.load_runs([], [])
        for field, value in (
            ("measurement_kind", "simulation"),
            ("policy", "fifo"),
            ("source_dirty", True),
        ):
            with self.assertRaises(ValueError):
                report.validate_row({**frame.iloc[0].to_dict(), field: value})

    def test_complete_and_pilot_reports_retain_models_and_all_plot_hashes(self):
        for blocks in (2, 10):
            frame = fixtures(blocks)
            output = self.root / str(blocks)
            with patch.object(report, "load_runs", return_value=frame):
                result = report.analyze_wifi([], [], output)
            expected = "exploratory_fit" if blocks == 10 else "unavailable_fewer_than_six_blocks"
            self.assertEqual(result["regression"]["status"], expected)
            self.assertEqual(result["regression"]["features"], ["requested_mbps", "flows"])
            self.assertFalse(result["queue_policy_controlled"])
            self.assertIn("analysis/wifi_report.py", result["analysis_source"]["module_sha256"])
            self.assertIn("seaborn", result["versions"])
            self.assertEqual(len(result["stage_timings"]), 5)
            self.assertEqual(len(list((output / "plots").glob("*.png"))), 8)
            for layout in result["plot_layout"].values():
                self.assertEqual(layout["text_overflow_count"], 0)
                self.assertEqual(layout["legend_overlap_count"], 0)
            for name, checksum in read_json(output / "manifest.json")["outputs"].items():
                self.assertEqual(digest(output / name), checksum)
            if blocks == 10:
                for model in result["regression"]["models"].values():
                    for fold in model["outer_folds"]:
                        self.assertFalse(set(fold["train_blocks"]) & set(fold["test_blocks"]))
            self.assertIn("do not compare FIFO", (output / "insights.txt").read_text())
            with self.assertRaises(FileExistsError):
                report.analyze_wifi([], [], output)
        censored = fixtures(2)
        censored.loc[censored.flows > 0, "p99_censored"] = True
        censored.loc[censored.flows > 0, "timeout_rate"] = np.nan
        with patch.object(report, "load_runs", return_value=censored):
            result = report.analyze_wifi([], [], self.root / "missing")
        self.assertIn("unavailable", (self.root / "missing/insights.txt").read_text())
        missing_plot = (self.root / "missing/plots/load_response.svg").read_text()
        self.assertIn("Paired p99 estimates unavailable", missing_plot)
        self.assertIn("Missing or censored response tails", missing_plot)

    def test_reanalysis_cli_rejects_other_topology_and_path_escape(self):
        atomic_json(self.root / "plan.json", {"kind": "simulation", "seed": 561})
        argv = ["wifi-report", str(self.root), "--output", str(self.root / "analysis")]
        with patch.object(sys, "argv", argv), self.assertRaises(ValueError):
            report.main()
        atomic_json(self.root / "plan.json", {"kind": "macos_wifi_diagnostics", "seed": 561})
        (self.root / "collection").mkdir()
        atomic_json(
            self.root / "collection/progress.json", {"attempts": [{"directory": "../escape"}]}
        )
        with patch.object(sys, "argv", argv), self.assertRaises(ValueError):
            report.main()
        atomic_json(
            self.root / "collection/progress.json", {"attempts": [{"directory": "trial-001"}]}
        )
        with patch.object(sys, "argv", argv), patch.object(report, "analyze_wifi") as analyze:
            report.main()
            self.assertEqual(analyze.call_count, 1)
