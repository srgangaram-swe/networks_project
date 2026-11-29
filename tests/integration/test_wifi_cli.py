"""Real shell, subprocess and socket checks; these are not two-host Wi-Fi evidence."""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from src import wifi_endpoint
from src.artifacts import read_json
from tests.integration.test_trial import unused_port
from tests.wifi_support import ROOT, TOKEN, evidence, profile


class WifiCLITests(unittest.TestCase):
    def test_shell_plans_both_sizes_and_refuses_unapproved_network_traffic(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "must-not-exist"
            base = [
                "sh",
                "scripts/run_pipeline.sh",
                "--topology",
                "wifi",
                "--profile",
                "configs/wifi-profile.example.json",
            ]
            for extra, count in (([], 14), (["--diagnostic-matrix"], 70)):
                result = subprocess.run(
                    [*base, "--plan", "--rpc-diagnostics", *extra],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                plan = json.loads(result.stdout)
                self.assertEqual(len(plan["cells"]), count)
                self.assertFalse(plan["queue_policy_controlled"])
            result = subprocess.run(
                [*base, "--output", str(output)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(result.returncode, 2)
            self.assertFalse(output.exists())
            for request in ("[]", "{}"):
                result = subprocess.run(
                    [sys.executable, "scripts/wifi_host.py", "inspect", "--request", request],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 2)

    @unittest.skipUnless(shutil.which("iperf3"), "iperf3 is required; see issue #45")
    def test_endpoint_lease_executes_real_udp_tcp_and_rpc_children(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            value = profile(root)
            item = value["roles"]["client"]
            item["iperf3"] = shutil.which("iperf3")
            request = {"item": item, "role": "client", "token": TOKEN}
            item["repository"] = str(ROOT)

            # Only interface inspection and lease storage use fixtures. The
            # child processes, loopback sockets and cleanup are real.
            def paths(_item, token):
                return root, root / f"wifi-{token}", root / "active.json"

            with (
                patch.object(wifi_endpoint, "paths", side_effect=paths),
                patch.object(wifi_endpoint, "inspect", return_value=evidence(item, "client")),
                patch("src.physical_worker._forward"),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                wifi_endpoint.act("prepare", request, Event())
                for transport in ("udp", "tcp"):
                    port = unused_port()
                    destination = root / f"{transport}.json"
                    args = [
                        str(ROOT / ".venv/bin/python"),
                        str(ROOT / "scripts/foreground.py"),
                        "client",
                        "--transport",
                        transport,
                        "--bind",
                        "127.0.0.1",
                        "--port",
                        "0",
                        "--peer",
                        "127.0.0.1",
                        "--peer-port",
                        str(port),
                        "--warmup-ms",
                        "0",
                        "--measurement-ms",
                        "200",
                        "--drain-ms",
                        "1001",
                        "--output",
                        str(destination),
                    ]
                    from src.services import Service

                    server = (
                        sys.executable,
                        str(ROOT / "scripts/foreground.py"),
                        "responder",
                        "--transport",
                        transport,
                        "--bind",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--peer",
                        "127.0.0.1",
                        "--duration-ms",
                        "3000",
                    )
                    with Service(server, b'"ready":', timeout=5):
                        self.assertEqual(
                            wifi_endpoint.act("exec", {**request, "args": args}, Event()), 0
                        )
                    capture = read_json(destination)
                    self.assertEqual(sum(capture["counts"]["measurement"].values()), 100)
                    self.assertGreater(capture["counts"]["measurement"]["on_time"], 0)
                port = unused_port()
                server = (
                    sys.executable,
                    str(ROOT / "scripts/rpc.py"),
                    "server",
                    "--bind",
                    "127.0.0.1",
                    "--peer",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--seconds",
                    "3",
                )
                with Service(server, b'"ready":', timeout=5):
                    args = [
                        str(ROOT / ".venv/bin/python"),
                        str(ROOT / "scripts/rpc.py"),
                        "client",
                        "--bind",
                        "127.0.0.1",
                        "--peer",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--seconds",
                        "1",
                        "--output",
                        str(root / "rpc.json"),
                    ]
                    self.assertEqual(
                        wifi_endpoint.act("exec", {**request, "args": args}, Event()), 0
                    )
                self.assertEqual(read_json(root / "rpc.json")["scheduled_calls"], 500)
                wifi_endpoint.act("cleanup", request, Event())
                self.assertFalse((root / "active.json").exists())

    def test_cleanup_refuses_a_busy_owned_worker_until_it_exits(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            item = profile(root)["roles"]["client"]
            with patch.object(wifi_endpoint, "inspect", return_value=evidence(item, "client")):
                wifi_endpoint.prepare(item, "client", TOKEN)
            # Use a real child flock to exercise the process boundary.
            script = (
                "import fcntl,sys,time; f=open(sys.argv[1],'a'); "
                "fcntl.flock(f,fcntl.LOCK_SH); print('ready',flush=True); time.sleep(20)"
            )
            from src.services import Service

            with Service(
                (sys.executable, "-c", script, str(root / ".local" / f"wifi-{TOKEN}" / "lock")),
                b"ready",
                timeout=25,
            ):
                with self.assertRaises(TimeoutError):
                    wifi_endpoint.cleanup(item, "client", TOKEN)
            self.assertEqual(wifi_endpoint.cleanup(item, "client", TOKEN)["state"], "closed")
