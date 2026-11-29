import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis.observed_prediction import (
    evaluate,
    fold_predictions,
    summarize_predictions,
    validate_design,
)
from analysis.observed_report import build, main
from analysis.observed_targets import load_targets, target_row
from src.artifacts import digest, read_json

REFERENCE = Path(__file__).resolve().parents[2] / "data/reference/mac-wifi-2026-11-28"


def fixture():
    return pd.DataFrame(
        [
            {
                "run_id": f"{b}-{f}",
                "scheduled": 5000,
                "block": b,
                "requested_mbps": f * 10,
                "flows": f,
                "on_time_p99_ms": 10 + f * 5 + b / 10,
                "capped_p99_ms": 20 + f * 10 + b,
                "miss_percent": f + b / 100,
            }
            for b in range(1, 7)
            for f in (0, 1)
        ]
    )


class TargetTests(unittest.TestCase):
    def test_capped_target_counts_misses_but_excludes_unsent(self):
        rows = pd.DataFrame(
            {
                "request_id": range(102),
                "outcome": ["on_time"] * 99 + ["timeout", "late", "not_sent"],
                "rtt_ms": [12.0] * 99 + [np.nan, 1500.0, np.nan],
            }
        )
        result = target_row(rows)
        self.assertEqual(result["on_time_p99_ms"], 12)
        self.assertEqual(result["capped_p99_ms"], 1000)
        self.assertEqual(result["sent"], 101)
        self.assertAlmostEqual(result["miss_percent"], 200 / 101)
        exact_one_percent = target_row(rows.iloc[:100])
        self.assertEqual(exact_one_percent["capped_p99_ms"], 12)
        for bad in [
            rows.iloc[:0],
            pd.concat([rows, rows.iloc[:1]]),
            rows.assign(outcome="unknown"),
            rows.assign(outcome="timeout"),
            rows.assign(rtt_ms=-1),
            rows.assign(rtt_ms=np.inf),
            rows.assign(rtt_ms=1001),
        ]:
            with self.assertRaises(ValueError):
                target_row(bad)

    def test_real_export_reconciles_every_outcome_and_preserves_hashes(self):
        frame, hashes = load_targets(REFERENCE)
        self.assertEqual(len(frame), 70)
        self.assertEqual(frame.scheduled.sum(), 350000)
        self.assertEqual(frame.sent.sum(), 349597)
        self.assertEqual(frame.timeout_count.sum(), 7848)
        self.assertEqual(frame.not_sent.sum(), 403)
        self.assertEqual((frame.capped_p99_ms == 1000).sum(), 40)
        for name, expected in hashes.items():
            self.assertEqual(digest(REFERENCE / name), expected)
        with tempfile.TemporaryDirectory() as directory:
            with patch("analysis.observed_targets.read_json", return_value={"files": {}}):
                with self.assertRaisesRegex(ValueError, "six retained"):
                    load_targets(Path(directory))
        with patch("analysis.observed_targets.digest", return_value="wrong"):
            with self.assertRaisesRegex(ValueError, "hash differs"):
                load_targets(REFERENCE)

    def test_corrupt_summary_or_request_population_is_rejected(self):
        original = pd.read_csv

        def changed(path, **kwargs):
            result = original(path, **kwargs)
            if str(path).endswith("runs.csv"):
                result.loc[0, self.field] = self.value
            return result

        for field, value, message in [
            ("run_id", "missing", "population"),
            ("scheduled", 4999, "counts"),
            ("p99_ms", 12345, "quantiles"),
        ]:
            self.field, self.value = field, value
            with patch("analysis.observed_targets.pd.read_csv", side_effect=changed):
                with self.assertRaisesRegex(ValueError, message):
                    load_targets(REFERENCE)
        with patch("analysis.observed_targets.pd.read_csv", return_value=pd.DataFrame()):
            with self.assertRaisesRegex(ValueError, "70 unique"):
                load_targets(REFERENCE)


class PredictionTests(unittest.TestCase):
    def test_grouped_predictions_and_losses_have_independent_checks(self):
        frame = fixture()
        predictions, splits = evaluate(frame)
        self.assertEqual(len(predictions), 12 * 3 * 4)
        self.assertEqual(len(splits), 6)
        for split in splits:
            self.assertFalse(set(split["train_blocks"]) & set(split["test_blocks"]))
        for (target, model), group in predictions.groupby(["target", "model"]):
            self.assertEqual(group.run_id.nunique(), 12)
            if model == "condition_mean":
                for row in group.itertuples():
                    expected = frame[(frame.block != row.block) & (frame.flows == row.flows)][
                        target
                    ].mean()
                    self.assertAlmostEqual(row.predicted, expected)
        summary = summarize_predictions(predictions)
        group = predictions[
            (predictions.target == "on_time_p99_ms") & (predictions.model == "ridge")
        ]
        reported = summary[(summary.target == "on_time_p99_ms") & (summary.model == "ridge")].iloc[
            0
        ]
        self.assertAlmostEqual(reported.mae, np.mean(np.abs(group.observed - group.predicted)))
        self.assertAlmostEqual(
            reported.rmse, np.sqrt(np.mean((group.observed - group.predicted) ** 2))
        )
        pd.testing.assert_frame_equal(
            summary, summarize_predictions(predictions.sample(frac=1, random_state=1))
        )

    def test_chronology_and_same_trial_outcome_leakage(self):
        frame = fixture()
        first, splits = evaluate(frame, chronological=True)
        self.assertEqual(splits, [{"train_blocks": [1, 2, 3, 4, 5], "test_blocks": [6]}])
        frame.loc[frame.block == 6, ["on_time_p99_ms", "capped_p99_ms", "miss_percent"]] = 50
        frame["goodput_mbps"] = np.arange(len(frame)) * 1e8
        second, _ = evaluate(frame, chronological=True)
        np.testing.assert_array_equal(first.predicted, second.predicted)
        np.testing.assert_array_equal(first.alpha, second.alpha)

    def test_invalid_designs_and_unseen_conditions(self):
        frame = fixture()
        bad_frames = [
            frame.assign(on_time_p99_ms=np.nan),
            frame.assign(flows=np.inf),
            frame.assign(block=-1),
            frame.assign(capped_p99_ms=1001),
            frame[frame.block < 6],
            pd.concat([frame, frame.iloc[:1]]),
            frame.assign(run_id="duplicate"),
        ]
        for bad in bad_frames:
            with self.assertRaises(ValueError):
                validate_design(bad)
        with self.assertRaisesRegex(ValueError, "present in training"):
            fold_predictions(frame, frame.assign(flows=20), "capped_p99_ms")
        with self.assertRaisesRegex(ValueError, "nonempty test"):
            evaluate(frame.assign(block=frame.block + 10), chronological=True)

    def test_report_integration_writes_predictions_plots_and_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result"
            with patch("analysis.observed_report.load_targets", return_value=(fixture(), {})):
                result = build(REFERENCE, output)
            self.assertEqual(result["status"], "post_hoc_exploratory_prediction")
            for name, expected in read_json(output / "manifest.json")["files"].items():
                self.assertEqual(digest(output / name), expected)
            self.assertTrue((output / "measured-predictions.png").is_file())
            with self.assertRaises(FileExistsError):
                build(REFERENCE, output)
            with patch("analysis.observed_report.load_targets", return_value=(fixture(), {})):
                build(REFERENCE, Path(directory) / "without-plots", plots=False)
        with patch("analysis.observed_report.build") as run:
            main([str(REFERENCE), "--output", "example"])
            run.assert_called_once_with(REFERENCE, Path("example"))


if __name__ == "__main__":
    unittest.main()
