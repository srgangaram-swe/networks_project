"""Separate blocked comparison of TCP carriage and the existing UDP RPC calls."""

import random
import uuid
from dataclasses import asdict

from src.artifacts import atomic_json, digest, read_json
from src.experiment_config import bounded_integer
from src.rpc_trial import collect_rpc
from src.rpc_validation import RPC_ARTIFACTS, validate_rpc_artifacts
from src.run_bundle import RunBundle, source_identity
from src.testbed_backend import Backend
from src.trial import ROOT, TrialConfig
from src.wifi_backend import WifiBackend, preflight
from src.wifi_profile import validate_profile

KIND = "tcp_rpc_comparison"


def comparison_plan(topology, profile=None, *, seed=561, seconds=10, blocks=10):
    """Four phases per block, at most 40 phases; O(blocks) schedule storage."""
    if topology not in {"wifi", "loopback"}:
        raise ValueError("call comparison supports only wifi and loopback")
    if topology == "wifi":
        validate_profile(profile)
    bounded_integer(seed, "seed", 0, 2**32 - 1)
    bounded_integer(seconds, "measurement_seconds", 1, 30)
    bounded_integer(blocks, "comparison_blocks", 2, 10)
    rng, cells = random.Random(seed), []
    # Counterbalance protocol order within each condition, then randomize the
    # order of the two conditions. Each block retains both matched pairs.
    orders = {rate: [i % 2 for i in range(blocks)] for rate in (0, 110000000)}
    for values in orders.values():
        rng.shuffle(values)
    for block in range(1, blocks + 1):
        rates = [0, 110000000]
        rng.shuffle(rates)
        for rate in rates:
            transports = ("udp", "tcp") if orders[rate][block - 1] == 0 else ("tcp", "udp")
            for transport in transports:
                config = TrialConfig(
                    mode=topology,
                    transport=transport,
                    rpc_diagnostics=True,
                    warmup_seconds=0,
                    measurement_seconds=seconds,
                    flows=int(rate != 0),
                    aggregate_bps=rate,
                )
                cells.append({"block": block, "configuration": asdict(config)})
    return {
        "schema_version": 1,
        "kind": KIND,
        "topology": topology,
        "source": source_identity(ROOT),
        "seed": seed,
        "cells": cells,
        "matching": {
            "requests_per_second": 500,
            "workers": 32,
            "payload_bytes": 482,
            "call_bytes": 512,
            "result_bytes": 512,
            "ack_bytes": 30,
            "total_timeout_ms": 2000,
            "warmup_seconds": 0,
            "socket_lifecycle": "one_socket_per_call",
        },
        "differences": [
            "TCP connection setup is timed and TCP_NODELAY is enabled",
            "UDP RPC retains 250 ms retries and at most three retransmissions",
            "UDP RPC may exhaust its retry budget before the two-second ceiling",
            "TCP uses kernel flow and congestion control with no application retries",
            "Bulk receiver and call windows are not exactly synchronized",
        ],
        "eligible_for_primary": False,
    }


def validate_trial(directory, expected=None):
    """Recompute call and bulk statistics before accepting a comparison phase."""
    manifest = read_json(directory / "manifest.json")
    if manifest.get("experiment") != KIND or manifest["state"] not in {"validation", "completed"}:
        raise ValueError("not a completed or validating call-comparison phase")
    artifacts = {}
    allowed = RPC_ARTIFACTS | {
        "configuration.json",
        "environment.json",
        "queues-before.json",
        "queues-after.json",
    }
    required = allowed - {"rpc-bulk-raw.json"}
    if not required <= set(manifest["artifacts"]) <= allowed:
        raise ValueError("missing or unexpected comparison artifact")
    for name, sha in manifest["artifacts"].items():
        if digest(directory / name) != sha:
            raise ValueError("comparison artifact hash mismatch")
        artifacts[name] = read_json(directory / name)
    config = TrialConfig(**artifacts["configuration.json"])
    if expected is not None and asdict(config) != expected:
        raise ValueError("comparison phase differs from the planned condition")
    if config.mode not in {"wifi", "loopback"} or config.warmup_seconds != 0:
        raise ValueError("comparison requires the recorded native topology and no warmup")
    if not config.rpc_diagnostics or config.shadow_forecast:
        raise ValueError("comparison cannot include another foreground workload")
    validate_rpc_artifacts(artifacts, config)
    _validate_call_contract(artifacts["rpc.json"], config)
    return manifest, config, artifacts


def _validate_call_contract(raw, config):
    if raw["workers"] != 32 or raw.get("transport") != config.transport:
        raise ValueError("comparison workers or transport differ from the contract")
    contract = (
        raw.get("deadline_ms"),
        raw.get("retry_interval_ms"),
        raw.get("max_application_retries"),
        raw.get("socket_lifecycle"),
    )
    expected_contract = (
        2000,
        250 if config.transport == "udp" else None,
        3 if config.transport == "udp" else 0,
        "one_socket_per_call",
    )
    if contract != expected_contract:
        raise ValueError("comparison call deadlines or socket lifecycle differ from the contract")
    if config.transport == "tcp" and raw["summary"]["retransmissions"]:
        raise ValueError("TCP call evidence must not contain application retries")


def run_comparison_trial(directory, config, backend, cancel):
    bundle = RunBundle(directory, asdict(config), source_identity(ROOT))
    bundle.manifest["experiment"] = KIND
    bundle.save()
    primary_error = None
    try:
        bundle.transition("preflight")
        bundle.transition("setup")
        backend.setup()
        bundle.artifact("queues-before.json", backend.snapshot())
        bundle.transition("warmup")
        bundle.transition("measurement")
        collect_rpc(bundle, config, backend, cancel, transport=config.transport)
        bundle.transition("drain")
        bundle.transition("collection")
        bundle.artifact("queues-after.json", backend.snapshot())
        bundle.transition("validation")
        validate_trial(directory, asdict(config))
        bundle.transition("teardown")
        backend.close()
        bundle.transition("completed")
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as error:
        primary_error = error
        try:
            bundle.fail(error, cancelled=isinstance(error, (InterruptedError, KeyboardInterrupt)))
        except (OSError, ValueError) as persistence:
            error.add_note(f"retaining the comparison failure also failed: {persistence}")
        raise
    finally:
        try:
            backend.close()
        except (OSError, RuntimeError) as cleanup:
            if primary_error is None:
                raise
            primary_error.add_note(f"comparison cleanup also failed: {cleanup}")


def collect_comparison(output, plan, profile, cancel, trace, *, previous=None):
    if plan["topology"] == "wifi":
        atomic_json(output / "host-sources.json", preflight(profile))
    collection = output / "collection"
    if previous is None:
        collection.mkdir(mode=0o700)
        attempts = []
    else:
        from src.call_comparison_resume import prepare_resume

        attempts = prepare_resume(previous, output, plan)
        atomic_json(output / "plan.json", plan)
    retained = len(attempts)
    for index, cell in enumerate(plan["cells"], 1):
        if index <= retained:
            continue
        if cancel.is_set():
            raise InterruptedError("comparison cancelled before its next phase")
        token = uuid.uuid4().hex[:12]
        target = collection / f"trial-{index:03d}"
        config = TrialConfig(**cell["configuration"])
        backend = (
            WifiBackend(profile, token)
            if config.mode == "wifi"
            else Backend("loopback", "none", target)
        )
        attempt = {**cell, "directory": target.name, "token": token, "state": "running"}
        attempts.append(attempt)
        atomic_json(collection / "progress.json", {"attempts": attempts})
        atomic_json(collection / "recovery.json", {"profile": profile, "token": token})
        try:
            with trace.stage(f"comparison_phase_{index}"):
                run_comparison_trial(target, config, backend, cancel)
        except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as error:
            attempt.update(state="failed", error=str(error)[:1024])
            try:
                atomic_json(collection / "progress.json", {"attempts": attempts})
            except (OSError, ValueError) as persistence:
                error.add_note(f"retaining comparison progress also failed: {persistence}")
            raise
        attempt.update(state="completed", manifest_sha256=digest(target / "manifest.json"))
        atomic_json(collection / "progress.json", {"attempts": attempts})
    from analysis.call_comparison import analyze_comparison

    with trace.stage("comparison_analysis"):
        analyze_comparison(output, output / "analysis")
