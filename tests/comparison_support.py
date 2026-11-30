"""Small synthetic call records for corruption and accounting tests."""

from dataclasses import asdict

from src.artifacts import atomic_json, digest
from src.basic_rpc_protocol.rpc_metrics import RpcCallRecord, RpcMetrics
from src.run_bundle import RunBundle
from src.trial import TrialConfig, unloaded_summary


def source():
    return {"commit": "a" * 40, "tree_sha256": "b" * 64, "dirty": False}


def sample_raw(transport="udp"):
    metrics, rows = RpcMetrics(max_records=500), []
    for index in range(3):
        record = RpcCallRecord(
            7,
            1,
            index + 1,
            index * 10000000,
            index * 10000000 + (index + 1) * 1000000,
            "completed",
            0,
        )
        metrics.add(record)
        rows.append({**asdict(record), "duration_ms": index + 1.0, "start_lag_ms": 0.0})
    return {
        "schema_version": 1,
        "purpose": "rpc_development_diagnostics",
        "eligible_for_primary": False,
        "status": "completed",
        "machine_id": 7,
        "requests_per_second": 500,
        "measurement_seconds": 1,
        "workers": 32,
        "payload_bytes": 482,
        "scheduled_calls": 500,
        "admitted_calls": 3,
        "skipped_capacity": 497,
        "cancelled_before_admission": 0,
        "max_start_lag_ms": 0.0,
        "summary": metrics.summarize(client_counts={}),
        "requests": rows,
        "transport": transport,
        "deadline_ms": 2000,
        "retry_interval_ms": 250 if transport == "udp" else None,
        "max_application_retries": 3 if transport == "udp" else 0,
        "socket_lifecycle": "one_socket_per_call",
    }


def bundle(directory, transport="udp"):
    config = TrialConfig(
        measurement_seconds=1, flows=0, aggregate_bps=0, transport=transport, rpc_diagnostics=True
    )
    result = RunBundle(directory, asdict(config), source())
    result.manifest.update(experiment="tcp_rpc_comparison", state="completed")
    result.artifact("rpc.json", sample_raw(transport))
    result.artifact("rpc-server.json", {"status": "completed", "socket_error_errno": None})
    result.artifact("rpc-bulk.json", unloaded_summary(config))
    result.artifact("queues-before.json", {})
    result.artifact("queues-after.json", {})
    result.save()
    return result


def rewrite(result, name, value):
    atomic_json(result.directory / name, value)
    result.manifest["artifacts"][name] = digest(result.directory / name)
    result.save()
