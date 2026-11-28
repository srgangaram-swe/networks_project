import contextlib
import copy
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts import wifi_host
from src import pipeline, pipeline_cli, wifi_backend, wifi_campaign, wifi_endpoint, wifi_profile
from src.artifacts import atomic_json, digest, read_json
from src.bundle_validation import validate_bundle
from src.processes import CommandResult
from src.telemetry import Telemetry
from src.trial import TrialConfig
from src.wifi_validation import validate_snapshot, validate_source_snapshots
from tests.fixtures import valid_bundle
from tests.wifi_support import SOURCE, TOKEN, evidence, profile, snapshot


class WifiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.profile = profile(self.root)
        self.item = self.profile["roles"]["client"]
        self.request = {"item": self.item, "role": "client", "token": TOKEN}
        self.evidence = evidence(self.item, "client")

    def test_profile_rejects_ambiguous_public_and_mismatched_hosts(self):
        self.assertEqual(wifi_profile.validate_profile(self.profile), self.profile)
        for key, value in (
            ("schema_version", True),
            ("schema_version", 2),
            ("roles", []),
            ("roles", {}),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                wifi_profile.validate_profile({**self.profile, key: value})
        for bad in (None, [], {}, {**self.profile, "extra": 1}):
            with self.assertRaises(ValueError):
                wifi_profile.validate_profile(bad)
        for field, value in (
            ("address", "8.8.8.8"),
            ("address", "127.0.0.1"),
            ("peer", "192.168.1.10"),
            ("peer", "192.168.1.12"),
            ("host", "remote"),
            ("interface", "lo0"),
            ("iperf3", "relative"),
        ):
            bad = copy.deepcopy(self.profile)
            bad["roles"]["client"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                wifi_profile.validate_profile(bad)
        bad = copy.deepcopy(self.profile)
        bad["roles"]["server"]["host"] = "local"
        with self.assertRaises(ValueError):
            wifi_profile.validate_profile(bad)
        for role, item in (
            ("router", self.item),
            ("client", []),
            ("client", {}),
            ("client", {**self.item, "extra": 0}),
        ):
            with self.assertRaises(ValueError):
                wifi_profile.validate_item(role, item)
        self.item["ssh_config"] = "/tmp/private config"
        command = wifi_profile.worker_command(self.profile, "server", "inspect", TOKEN)
        self.assertEqual(command[0], "ssh")
        self.assertIn("StrictHostKeyChecking=yes", command)
        local = wifi_profile.worker_command(self.profile, "client", "inspect", TOKEN)
        self.assertEqual(json.loads(local[-1])["item"]["ssh_config"], "/tmp/private config")

    def test_wifi_link_and_route_evidence(self):
        hardware = "Hardware Port: Wi-Fi\nDevice: en0\nEthernet Address: aa\n"
        text = (
            "en0: flags=8863<UP,RUNNING> mtu 1500\n"
            "\tinet 192.168.1.10 netmask 0xffffff00\nstatus: active\n"
        )
        self.assertEqual(wifi_endpoint.check_link(text, hardware, self.item), "192.168.1.0/24")
        for changed, ports, item in (
            (text, hardware.replace("Wi-Fi", "Ethernet"), self.item),
            (text, hardware + "\n" + hardware, self.item),
            (text.replace("UP,", ""), hardware, self.item),
            (text.replace("active", "inactive"), hardware, self.item),
            (text.replace("192.168.1.10", "192.168.1.20"), hardware, self.item),
            (text, hardware, {**self.item, "peer": "192.168.2.1"}),
            (text, hardware, {**self.item, "peer": "192.168.1.255"}),
        ):
            with self.assertRaises(PermissionError):
                wifi_endpoint.check_link(changed, ports, item)
        with (
            patch.object(wifi_endpoint, "ROOT", self.root),
            patch.object(wifi_endpoint.platform, "system", return_value="Darwin"),
            patch.object(wifi_endpoint, "source_identity", return_value=SOURCE),
            patch.object(
                wifi_endpoint,
                "_text",
                side_effect=["interface: en0", text, hardware, "iperf 3.20\n"],
            ),
        ):
            result = wifi_endpoint.inspect(self.item, "client")
            self.assertFalse(result["network_changes"])
            self.assertEqual(result["source"], SOURCE)
        with patch.object(wifi_endpoint.platform, "system", return_value="Linux"):
            with self.assertRaises(PermissionError):
                wifi_endpoint.inspect(self.item, "client")
        with (
            patch.object(wifi_endpoint, "ROOT", self.root),
            patch.object(wifi_endpoint.platform, "system", return_value="Darwin"),
            patch.object(wifi_endpoint, "_text", return_value="interface: utun0"),
        ):
            with self.assertRaisesRegex(PermissionError, "peer"):
                wifi_endpoint.inspect(self.item, "client")

    def test_owned_leases_reject_overlap_drift_and_foreign_cleanup(self):
        with (
            patch.object(wifi_endpoint, "ROOT", self.root),
            patch.object(wifi_endpoint, "inspect", return_value=self.evidence),
        ):
            self.assertEqual(wifi_endpoint.act("inspect", self.request, Event()), self.evidence)
            wifi_endpoint.act("prepare", self.request, Event())
            with self.assertRaises(FileExistsError):
                wifi_endpoint.prepare(self.item, "client", "b" * 12)
            command = [self.item["iperf3"], "--version"]
            with patch.object(
                wifi_endpoint, "run_command", return_value=CommandResult(7, b"", b"")
            ):
                self.assertEqual(
                    wifi_endpoint.act("exec", {**self.request, "args": command}, Event()), 7
                )
            with patch.object(wifi_endpoint, "inspect", return_value={}):
                with self.assertRaisesRegex(PermissionError, "changed"):
                    wifi_endpoint.act("exec", {**self.request, "args": command}, Event())
            with self.assertRaises(ValueError):
                wifi_endpoint.act("unknown", self.request, Event())
            parent, directory, active = wifi_endpoint.paths(self.item, TOKEN)
            atomic_json(active, {"token": "f" * 12})
            with self.assertRaises(PermissionError):
                wifi_endpoint.cleanup(self.item, "client", TOKEN)
            atomic_json(active, {"token": TOKEN})
            self.assertEqual(wifi_endpoint.act("cleanup", self.request, Event())["state"], "closed")
            self.assertEqual(wifi_endpoint.cleanup(self.item, "client", TOKEN)["state"], "closed")
            self.assertEqual(
                wifi_endpoint.cleanup(self.item, "client", "f" * 12)["state"], "absent"
            )
            with self.assertRaises(PermissionError):
                wifi_endpoint.act("exec", {**self.request, "args": command}, Event())
            with self.assertRaises(PermissionError):
                wifi_endpoint.retained(self.item, "server", TOKEN)
            directory.chmod(0o755)
            with self.assertRaises(PermissionError):
                wifi_endpoint.retained(self.item, "client", TOKEN)
            directory.chmod(0o700)
            with patch.object(wifi_endpoint.os, "geteuid", return_value=os.geteuid() + 1):
                with self.assertRaises(PermissionError):
                    wifi_endpoint.retained(self.item, "client", TOKEN)
        with self.assertRaises(PermissionError):
            wifi_endpoint.act("cleanup", self.request, Event())

    def test_backend_commands_preflight_failure_and_cleanup(self):
        snapshots = snapshot(self.profile)["endpoints"]
        with (
            patch.object(wifi_backend, "source_identity", return_value=SOURCE),
            patch.object(wifi_backend, "inspections", return_value=snapshots),
        ):
            self.assertEqual(wifi_backend.preflight(self.profile), snapshots)
            for role, field, value in (
                ("client", "source", {**SOURCE, "dirty": True}),
                ("server", "network_host", "c" * 64),
                ("server", "subnet", "192.168.2.0/24"),
            ):
                bad = copy.deepcopy(snapshots)
                bad[role][field] = value
                with patch.object(wifi_backend, "inspections", return_value=bad):
                    with self.assertRaises(ValueError):
                        wifi_backend.preflight(self.profile)
            with patch.object(
                wifi_backend, "source_identity", return_value={**SOURCE, "dirty": True}
            ):
                with self.assertRaises(ValueError):
                    wifi_backend.preflight(self.profile)

        def run(command, **kwargs):
            words = shlex.split(command[-1]) if command[0] == "ssh" else command
            request = json.loads(words[-1])
            return CommandResult(
                0, json.dumps(evidence(request["item"], request["role"])).encode(), b""
            )

        backend = wifi_backend.WifiBackend(self.profile, TOKEN)
        with self.assertRaises(RuntimeError):
            backend.command("server", ("true",))
        with (
            patch.object(wifi_backend, "preflight"),
            patch.object(wifi_backend, "run_command", side_effect=run),
        ):
            backend.setup()
            for args in (
                (sys.executable, "/old/scripts/foreground.py", "responder"),
                ("iperf3", "--version"),
            ):
                command = backend.command("server", args)
                request = json.loads(shlex.split(command[-1])[-1])
                self.assertTrue(request["args"][0].startswith("/"))
            self.assertEqual(backend.snapshot()["kind"], "macos_wifi")
            backend.close()
            backend.close()
        backend.prepared = ["client", "server"]
        with patch.object(wifi_backend, "run_command", side_effect=OSError("offline")) as run:
            with self.assertRaisesRegex(RuntimeError, "cleanup incomplete"):
                backend.close()
            self.assertEqual(run.call_count, 2)

    def test_snapshot_rejects_false_queue_claims_and_source_changes(self):
        original = snapshot(self.profile)
        capture = {"bind": [self.item["address"], 42001], "peer": [self.item["peer"], 42000]}
        validate_snapshot(original, capture)
        for bad in (
            None,
            {},
            {**original, "queue_verified": True},
            {**original, "network_changes": 0},
            {**original, "endpoints": []},
            {**original, "endpoints": {}},
        ):
            with self.assertRaises(ValueError):
                validate_snapshot(bad, capture)
        for field, value in (
            ("address", "127.0.0.1"),
            ("address", "192.168.1.99"),
            ("platform", "Linux"),
            ("network_changes", True),
            ("peer_route", {"interface": "utun0"}),
            ("network_host", 3),
            ("network_host", "bad"),
            ("subnet", "192.168.2.0/24"),
            ("subnet", "192.168.1.10/32"),
        ):
            bad = copy.deepcopy(original)
            bad["endpoints"]["client"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_snapshot(bad, capture)
        bad = copy.deepcopy(original)
        bad["endpoints"]["server"]["network_host"] = "c" * 64
        with self.assertRaises(ValueError):
            validate_snapshot(bad, capture)
        bad = copy.deepcopy(original)
        bad["endpoints"]["server"]["subnet"] = "192.168.0.0/16"
        with self.assertRaisesRegex(ValueError, "different subnets"):
            validate_snapshot(bad, capture)
        with self.assertRaises(ValueError):
            validate_snapshot(original, {**capture, "bind": [self.item["address"], 1]})
        artifacts = {"queues-before.json": original, "queues-after.json": copy.deepcopy(original)}
        validate_source_snapshots(artifacts, {"source": SOURCE})
        artifacts["queues-after.json"]["endpoints"]["client"]["kernel"] = "changed"
        with self.assertRaises(ValueError):
            validate_source_snapshots(artifacts, {"source": SOURCE})
        artifacts["queues-after.json"] = original
        with self.assertRaises(ValueError):
            validate_source_snapshots(artifacts, {"source": {**SOURCE, "dirty": True}})

    def test_complete_fixture_requires_wifi_evidence_even_after_rehash(self):
        bundle = valid_bundle(self.root / "wifi-fixture")

        def replace(name, value):
            atomic_json(bundle.directory / name, value)
            bundle.manifest["artifacts"][name] = digest(bundle.directory / name)
            bundle.save()

        config = read_json(bundle.directory / "configuration.json")
        config["mode"] = "wifi"
        replace("configuration.json", config)
        bundle.manifest["mode"] = "wifi"
        capture = read_json(bundle.directory / "foreground.json")
        capture.update(bind=[self.item["address"], 42001], peer=[self.item["peer"], 42000])
        replace("foreground.json", capture)
        retained = snapshot(self.profile)
        for name in ("queues-before.json", "queues-after.json"):
            replace(name, retained)
        bundle.save()
        self.assertTrue(validate_bundle(bundle.directory)["integrity_valid"])
        environment = read_json(bundle.directory / "environment.json")
        self.assertEqual(environment["measurement_kind"], "synthetic_fixture")
        retained["endpoints"]["server"]["source"]["commit"] = "f" * 40
        replace("queues-after.json", retained)
        with self.assertRaisesRegex(ValueError, "changed"):
            validate_bundle(bundle.directory)

    def test_plan_and_cli_keep_conditions_and_modes_separate(self):
        for full, count in ((False, 14), (True, 70)):
            plan = pipeline.plan(
                "wifi",
                profile=self.profile,
                diagnostic_matrix=full,
                transport="tcp",
                rpc_diagnostics=True,
                shadow_forecast=True,
            )
            self.assertEqual(len(plan["cells"]), count)
            self.assertFalse(plan["queue_policy_controlled"])
            self.assertTrue(all(c["configuration"]["policy"] == "none" for c in plan["cells"]))
        for mode in ("loopback", "wifi"):
            with self.assertRaises(ValueError):
                TrialConfig(mode=mode, policy="fifo")
        short = pipeline.plan(
            "wifi", profile=self.profile, diagnostic_matrix=True, measurement_seconds=10
        )
        self.assertEqual(len(short["cells"]), 70)
        self.assertEqual(short["measurement_seconds"], 10)
        self.assertTrue(
            all(c["configuration"]["measurement_seconds"] == 10 for c in short["cells"])
        )
        for seconds in (4, 31, True):
            with self.assertRaises(ValueError):
                pipeline.plan("wifi", profile=self.profile, measurement_seconds=seconds)
        with self.assertRaisesRegex(ValueError, "only for native Wi-Fi"):
            pipeline.plan("local", measurement_seconds=10)
        path = self.root / "profile.json"
        atomic_json(path, self.profile)
        with (
            patch.object(
                sys,
                "argv",
                ["pipeline", "--topology", "wifi", "--preflight", "--profile", str(path)],
            ),
            patch.object(wifi_backend, "preflight", return_value={}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(pipeline_cli.main(), 0)
        with patch.object(wifi_campaign, "collect_wifi") as collect:
            pipeline.run(self.root / "run", "wifi", profile=self.profile, authorized=True)
            self.assertEqual(collect.call_count, 1)
        with (
            patch.object(
                sys,
                "argv",
                [
                    "pipeline",
                    "--topology",
                    "wifi",
                    "--profile",
                    str(path),
                    "--authorized-local-network",
                    "--output",
                    str(self.root / "authorized"),
                ],
            ),
            patch.object(pipeline_cli, "run", return_value={"state": "completed"}) as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(pipeline_cli.main(), 0)
            self.assertTrue(run.call_args.kwargs["authorized"])
        for action, result, status in (("inspect", {}, 0), ("exec", 7, 7)):
            with (
                patch.object(sys, "argv", ["worker", action, "--request", "{}"]),
                patch.object(wifi_host, "act", return_value=result),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(wifi_host.main(), status)
        with (
            patch.object(sys, "argv", ["worker", "inspect", "--request", "[]"]),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(wifi_host.main(), 2)

    def test_campaign_persists_attempts_and_never_analyzes_failed_runs(self):
        plan = wifi_campaign.wifi_plan(self.profile, rpc_diagnostics=True)
        plan["cells"] = plan["cells"][:1]

        def trial(target, *args, **kwargs):
            target.mkdir()
            atomic_json(target / "manifest.json", {})

        analyze = Mock()
        with (
            patch.object(wifi_campaign, "preflight", return_value={}),
            patch.object(wifi_campaign, "run_trial", side_effect=trial),
            patch.object(wifi_campaign, "export_wifi"),
            patch.dict(
                sys.modules,
                {
                    "analysis.wifi_report": SimpleNamespace(analyze_wifi=analyze),
                    "analysis.diagnostic_report": SimpleNamespace(analyze_rpc=Mock()),
                },
            ),
        ):
            wifi_campaign.collect_wifi(self.root, plan, self.profile, Event(), Telemetry(None))
            self.assertEqual(analyze.call_count, 1)
        ledger = read_json(self.root / "collection/progress.json")
        self.assertEqual(ledger["attempts"][0]["state"], "completed")
        for name, cancelled in (("cancel", True), ("fail", False)):
            path = self.root / name
            path.mkdir()
            cancel = Event()
            if cancelled:
                cancel.set()
            with (
                patch.object(wifi_campaign, "preflight", return_value={}),
                patch.object(wifi_campaign, "run_trial", side_effect=OSError("workload failed")),
                self.assertRaises((InterruptedError, OSError)),
            ):
                wifi_campaign.collect_wifi(path, plan, self.profile, cancel, Telemetry(None))
            if not cancelled:
                self.assertEqual(
                    read_json(path / "collection/progress.json")["attempts"][0]["state"], "failed"
                )
        with self.assertRaises(ValueError):
            wifi_campaign.export_wifi([], [], self.root / "invalid")

        def export(runs, output):
            output.mkdir()
            atomic_json(output / "provenance.json", {"count": len(runs)})

        with patch.object(wifi_campaign, "export_diagnostics", side_effect=export):
            wifi_campaign.export_wifi([self.root] * 13, [{}] * 13, self.root / "export")
        self.assertEqual(len(read_json(self.root / "export/index.json")["batches"]), 2)
