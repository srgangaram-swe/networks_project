import contextlib
import io
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src import call_comparison as cc
from src import pipeline, pipeline_cli, rpc_cli, rpc_trial
from src.artifacts import atomic_json, read_json
from src.basic_rpc_protocol.rpc_workload import RpcWorkloadConfig, run_rpc_workload
from src.telemetry import Telemetry
from src.trial import TrialConfig
from tests.comparison_support import bundle, rewrite, sample_raw, source
from tests.wifi_support import profile


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_plan_counterbalances_each_condition_and_preserves_fixed_workload(self):
        for mode in ("wifi", "loopback"):
            with patch.object(cc, "source_identity", return_value=source()):
                plan = cc.comparison_plan(mode, profile(self.root))
            self.assertEqual(len(plan["cells"]), 40)
            for rate in (0, 110000000):
                first = [
                    cell["configuration"]["transport"]
                    for i, cell in enumerate(plan["cells"])
                    if i % 2 == 0 and cell["configuration"]["aggregate_bps"] == rate
                ]
                self.assertEqual(first.count("udp"), 5)
                self.assertEqual(first.count("tcp"), 5)
            self.assertTrue(
                all(cell["configuration"]["warmup_seconds"] == 0 for cell in plan["cells"])
            )
        for kwargs in ({"seconds": 0}, {"blocks": 1}, {"blocks": 11}, {"seed": -1}):
            with self.assertRaises(ValueError):
                cc.comparison_plan("loopback", **kwargs)
        with self.assertRaises(ValueError):
            cc.comparison_plan("namespace")
        with self.assertRaises(ValueError):
            run_rpc_workload(RpcWorkloadConfig(), transport="other")

    def test_validation_rejects_corrupt_wrong_transport_and_unplanned_data(self):
        result = bundle(self.root / "run")
        _, config, _ = cc.validate_trial(result.directory)
        cases = [("workers", 31), ("transport", "tcp"), ("deadline_ms", 1000)]
        for key, value in cases:
            raw = sample_raw()
            raw[key] = value
            rewrite(result, "rpc.json", raw)
            with self.assertRaises(ValueError):
                cc.validate_trial(result.directory)
        rewrite(result, "rpc.json", sample_raw())
        with self.assertRaises(ValueError):
            cc.validate_trial(result.directory, {**asdict(config), "measurement_seconds": 2})
        for field, value in [
            ("warmup_seconds", 1),
            ("rpc_diagnostics", False),
            ("shadow_forecast", True),
        ]:
            rewrite(result, "configuration.json", {**asdict(config), field: value})
            with self.assertRaises(ValueError):
                cc.validate_trial(result.directory)
        rewrite(result, "configuration.json", asdict(config))
        result.manifest["artifacts"]["extra.json"] = "0" * 64
        result.save()
        with self.assertRaises(ValueError):
            cc.validate_trial(result.directory)
        del result.manifest["artifacts"]["extra.json"]
        result.manifest["artifacts"]["rpc.json"] = "0" * 64
        result.save()
        with self.assertRaises(ValueError):
            cc.validate_trial(result.directory)
        result.manifest["state"] = "failed"
        result.save()
        with self.assertRaises(ValueError):
            cc.validate_trial(result.directory)

    def test_tcp_application_retries_are_rejected(self):
        result = bundle(self.root / "tcp", "tcp")
        cc.validate_trial(result.directory)
        raw = sample_raw("tcp")
        raw["summary"]["retransmissions"] = 1
        rewrite(result, "rpc.json", raw)
        with patch.object(cc, "validate_rpc_artifacts"):
            with self.assertRaisesRegex(ValueError, "application retries"):
                cc.validate_trial(result.directory)

    def test_trial_failure_keeps_primary_error_and_cleanup_notes(self):
        backend = Mock()
        backend.setup.side_effect = ValueError("setup rejected")
        backend.close.side_effect = OSError("cleanup failed")
        with patch.object(cc, "source_identity", return_value=source()):
            with self.assertRaisesRegex(ValueError, "setup rejected") as caught:
                cc.run_comparison_trial(self.root / "failed", TrialConfig(), backend, Event())
        self.assertIn("cleanup", caught.exception.__notes__[0])
        self.assertEqual(read_json(self.root / "failed/manifest.json")["state"], "failed")
        backend.close.side_effect = None
        backend.setup.side_effect = ValueError("setup rejected")
        with patch.object(cc.RunBundle, "fail", side_effect=OSError("disk full")):
            with self.assertRaises(ValueError) as caught:
                cc.run_comparison_trial(self.root / "disk-full", TrialConfig(), backend, Event())
        self.assertIn("retaining", caught.exception.__notes__[0])

    def test_collection_retains_failed_phase_and_does_not_launch_following_cells(self):
        plan = cc.comparison_plan("loopback", blocks=2, seconds=1)
        output = self.root / "campaign"
        output.mkdir()
        with patch.object(cc, "run_comparison_trial", side_effect=ValueError("bad frame")) as run:
            with self.assertRaises(ValueError):
                cc.collect_comparison(output, plan, None, Event(), Telemetry(output))
        self.assertEqual(run.call_count, 1)
        ledger = read_json(output / "collection/progress.json")["attempts"]
        self.assertEqual(ledger[0]["state"], "failed")
        stop = Event()
        stop.set()
        output = self.root / "cancelled"
        output.mkdir()
        with self.assertRaises(InterruptedError):
            cc.collect_comparison(output, plan, None, stop, Telemetry(output))

    def test_pipeline_and_cli_route_the_new_mode_without_changing_ordinary_runs(self):
        for kwargs in [
            {"diagnostic_matrix": True},
            {"shadow_forecast": True},
            {"rpc_diagnostics": True},
            {"transport": "tcp"},
        ]:
            with self.assertRaises(ValueError):
                pipeline.plan("loopback", protocol_comparison=True, **kwargs)
        with patch.object(cc, "collect_comparison") as collect:
            result = pipeline.run(
                self.root / "pipeline",
                "loopback",
                protocol_comparison=True,
                measurement_seconds=1,
                comparison_blocks=2,
            )
        self.assertEqual(result["state"], "completed")
        self.assertEqual(len(collect.call_args.args[1]["cells"]), 8)
        for extra in (["--plan"], ["--output", str(self.root / "cli")]):
            with (
                patch.object(
                    sys,
                    "argv",
                    ["pipeline", "--topology", "loopback", "--protocol-comparison", *extra],
                ),
                patch.object(cc, "collect_comparison"),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(pipeline_cli.main(), 0)
        with self.assertRaises(ValueError):
            rpc_trial.collect_rpc(None, TrialConfig(), Mock(), Event(), transport="invalid")
        args = SimpleNamespace(
            action="server",
            transport="tcp",
            bind="127.0.0.1",
            peer="127.0.0.1",
            port=5300,
            seconds=1,
            allow_isolated=False,
        )
        with patch("src.rpc_tcp_server.run_server", return_value={"status": "completed"}) as serve:
            rpc_cli._execute(args, Event())
            self.assertTrue(serve.called)

    def test_complete_ledger_binds_all_phases_and_runs_analysis_once(self):
        def collect(directory, config, backend, cancel):
            directory.mkdir()
            atomic_json(directory / "manifest.json", {"state": "completed"})

        for mode in ("wifi", "loopback"):
            output = self.root / mode
            output.mkdir()
            plan = cc.comparison_plan(mode, profile(self.root), blocks=2, seconds=1)
            fake = SimpleNamespace(analyze_comparison=Mock())
            with (
                patch.object(cc, "preflight", return_value={}),
                patch.object(cc, "run_comparison_trial", side_effect=collect),
                patch.dict(sys.modules, {"analysis.call_comparison": fake}),
            ):
                cc.collect_comparison(output, plan, profile(self.root), Event(), Telemetry(output))
            attempts = read_json(output / "collection/progress.json")["attempts"]
            self.assertEqual(len(attempts), 8)
            self.assertTrue(
                all(a["state"] == "completed" and len(a["manifest_sha256"]) == 64 for a in attempts)
            )
            self.assertEqual(fake.analyze_comparison.call_count, 1)

    def test_progress_write_error_does_not_replace_collection_failure(self):
        output = self.root / "write-failure"
        output.mkdir()
        plan = cc.comparison_plan("loopback", blocks=2, seconds=1)
        with (
            patch.object(cc, "run_comparison_trial", side_effect=RuntimeError("network failed")),
            patch.object(cc, "atomic_json", side_effect=[None, None, OSError("disk full")]),
        ):
            with self.assertRaisesRegex(RuntimeError, "network failed") as caught:
                cc.collect_comparison(output, plan, None, Event(), Telemetry(output))
        self.assertIn("progress", caught.exception.__notes__[0])
