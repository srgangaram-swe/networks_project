import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

from src.basic_rpc_protocol.rpc_client import RpcClient
from src.basic_rpc_protocol.rpc_packet_protocol import Packet, PacketKind, encode_packet
from src.basic_rpc_protocol.rpc_server import RpcServer
from src.basic_rpc_protocol.rpc_workload import RpcWorkloadConfig, run_rpc_workload
from src.call_comparison import run_comparison_trial, validate_trial
from src.rpc_tcp import run_client
from src.rpc_tcp_server import run_server
from src.rpc_validation import validate_rpc
from src.testbed_backend import Backend
from src.trial import TrialConfig


class TcpCallIntegrationTests(unittest.TestCase):
    def test_concurrent_calls_share_the_rpc_scheduler_and_record_no_application_retries(self):
        ready, stop, address = Event(), Event(), []

        def listening(value):
            address.append(value)
            ready.set()

        with ThreadPoolExecutor(max_workers=1) as pool:
            server = pool.submit(
                run_server,
                RpcServer(bytes),
                ("127.0.0.1", 0),
                "127.0.0.1",
                duration_ms=5000,
                stop=stop,
                ready=listening,
            )
            try:
                self.assertTrue(ready.wait(2))
                raw = run_rpc_workload(
                    RpcWorkloadConfig(
                        peer=address[0],
                        requests_per_second=100,
                        measurement_seconds=1,
                        workers=4,
                    ),
                    transport="tcp",
                )
                checked = validate_rpc(raw)
                self.assertEqual(checked["counts"]["completed"], raw["admitted_calls"])
                self.assertGreater(raw["admitted_calls"], 0)
                self.assertEqual(raw["admitted_calls"] + raw["skipped_capacity"], 100)
                self.assertEqual(checked["retransmissions"], 0)
            finally:
                stop.set()
            evidence = server.result(timeout=2)
        self.assertEqual(evidence["counts"]["connections"], raw["admitted_calls"])
        self.assertEqual(evidence["protocol_counts"]["calls_executed"], raw["admitted_calls"])

    def _peer(self, behavior):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(2)
        self.addCleanup(listener.close)
        pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(pool.shutdown)

        def serve():
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(2)
                behavior(connection)

        return listener.getsockname(), pool.submit(serve)

    def test_fragmented_result_is_reassembled_and_acknowledged(self):
        response = encode_packet(Packet(PacketKind.RESULT, 7, 8, 1, b"hello"))

        def behavior(connection):
            connection.recv(512)
            for byte in response:
                connection.sendall(bytes([byte]))
            self.assertTrue(connection.recv(512))

        address, future = self._peer(behavior)
        self.assertEqual(run_client(RpcClient(7, 8), b"hello", ("127.0.0.1", 0), address), b"hello")
        future.result(timeout=2)

    def test_mismatched_result_and_premature_eof_fail_instead_of_completing(self):
        for response in [b"short", encode_packet(Packet(PacketKind.RESULT, 9, 8, 1, b"hello"))]:
            with self.subTest(response=response):

                def behavior(connection, response=response):
                    connection.recv(512)
                    connection.sendall(response)

                address, future = self._peer(behavior)
                with self.assertRaises(OSError):
                    run_client(RpcClient(7, 8), b"hello", ("127.0.0.1", 0), address)
                future.result(timeout=2)

    def test_blackhole_deadline_and_worker_capacity_are_retained(self):
        stop, ready, address = Event(), Event(), []

        def blackhole():
            connections = []
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(8)
                listener.settimeout(0.05)
                address.append(listener.getsockname())
                ready.set()
                try:
                    while not stop.is_set():
                        try:
                            connection, _ = listener.accept()
                            connections.append(connection)
                        except TimeoutError:
                            continue
                finally:
                    for connection in connections:
                        connection.close()

        with ThreadPoolExecutor(max_workers=1) as pool:
            server = pool.submit(blackhole)
            try:
                self.assertTrue(ready.wait(2))
                config = RpcWorkloadConfig(
                    peer=address[0],
                    requests_per_second=50,
                    measurement_seconds=1,
                    workers=1,
                    retry_timeout_ms=10,
                    max_retries=1,
                    total_timeout_ms=80,
                )
                raw = run_rpc_workload(config, transport="tcp")
            finally:
                stop.set()
            server.result(timeout=2)
        summary = validate_rpc(raw)
        self.assertGreater(raw["skipped_capacity"], 0)
        self.assertEqual(summary["counts"]["timeout"], raw["admitted_calls"])
        self.assertEqual(summary["retransmissions"], 0)

    def test_real_unloaded_and_loaded_comparison_phases_validate_and_preserve_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for transport, flows in [("udp", 0), ("tcp", 1)]:
                directory = root / transport
                config = TrialConfig(
                    measurement_seconds=1,
                    flows=flows,
                    aggregate_bps=8000000 if flows else 0,
                    rpc_diagnostics=True,
                    transport=transport,
                )
                run_comparison_trial(
                    directory, config, Backend("loopback", "none", directory), Event()
                )
                manifest, actual, artifacts = validate_trial(directory)
                self.assertEqual(manifest["state"], "completed")
                self.assertEqual(actual, config)
                self.assertEqual(artifacts["rpc.json"]["scheduled_calls"], 500)
                self.assertFalse((directory / "foreground.json").exists())
                self.assertEqual(artifacts["rpc-bulk.json"]["actual_flows"], flows)


class RawBulkRetentionTests(unittest.TestCase):
    def test_invalid_bulk_report_is_retained_before_validation_rejects_it(self):
        from unittest.mock import patch

        from src.artifacts import digest, read_json

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "failed"
            config = TrialConfig(
                measurement_seconds=1,
                flows=1,
                aggregate_bps=8000000,
                rpc_diagnostics=True,
                transport="tcp",
            )
            with patch("src.bulk.summarize_bulk", side_effect=ValueError("bad totals")):
                with self.assertRaisesRegex(ValueError, "bad totals"):
                    run_comparison_trial(
                        directory, config, Backend("loopback", "none", directory), Event()
                    )
            manifest = read_json(directory / "manifest.json")
            self.assertEqual(manifest["state"], "failed")
            raw = directory / "rpc-bulk-raw.json"
            self.assertIn("end", read_json(raw))
            self.assertEqual(manifest["artifacts"][raw.name], digest(raw))


if __name__ == "__main__":
    unittest.main()
