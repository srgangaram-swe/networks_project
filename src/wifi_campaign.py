"""Randomized load conditions on two native MacBooks, with retained block identities."""

import random
import uuid
from dataclasses import asdict

from src.artifacts import atomic_json, digest
from src.diagnostics import export_diagnostics
from src.experiment_config import bounded_integer
from src.run_bundle import source_identity
from src.trial import ROOT, TrialConfig, run_trial
from src.wifi_backend import WifiBackend, preflight
from src.wifi_profile import validate_profile


def wifi_plan(
    profile,
    matrix=False,
    *,
    transport="udp",
    rpc_diagnostics=False,
    shadow_forecast=False,
    seed=561,
    measurement_seconds=None,
):
    validate_profile(profile)
    bounded_integer(seed, "seed", 0, 2**32 - 1)
    seconds = (30 if matrix else 10) if measurement_seconds is None else measurement_seconds
    bounded_integer(seconds, "measurement_seconds", 5, 30)
    base = TrialConfig(
        mode="wifi",
        measurement_seconds=seconds,
        warmup_seconds=2,
        transport=transport,
        rpc_diagnostics=rpc_diagnostics,
        shadow_forecast=shadow_forecast,
    )
    cells, randomizer = [], random.Random(seed)
    conditions = [(0, 0)] + [
        (rate * 1_000_000, flows) for rate in (10, 50, 110) for flows in (1, 8)
    ]
    for block in range(1, (10 if matrix else 2) + 1):
        order = conditions.copy()
        randomizer.shuffle(order)
        for rate, flows in order:
            cells.append(
                {
                    "block": block,
                    "configuration": {
                        **asdict(base),
                        "aggregate_bps": rate,
                        "flows": flows,
                    },
                }
            )
    return {
        "kind": "macos_wifi_diagnostics",
        "source": source_identity(ROOT),
        "transport": transport,
        "rpc_diagnostics": rpc_diagnostics,
        "shadow_forecast": shadow_forecast,
        "seed": seed,
        "measurement_seconds": seconds,
        "cells": cells,
        "queue_policy_controlled": False,
        "eligible_for_primary": False,
    }


def collect_wifi(output, plan, profile, cancel, trace):
    with trace.stage("wifi_preflight"):
        atomic_json(output / "host-sources.json", preflight(profile))
    directory = output / "collection"
    directory.mkdir(mode=0o700)
    runs, attempts = [], []
    for index, cell in enumerate(plan["cells"], 1):
        if cancel.is_set():
            raise InterruptedError("Wi-Fi campaign cancelled before the next trial")
        target = directory / f"trial-{index:03d}"
        token = uuid.uuid4().hex[:12]
        attempt = {
            "directory": target.name,
            "block": cell["block"],
            "token": token,
            "state": "running",
            "configuration": cell["configuration"],
        }
        attempts.append(attempt)
        atomic_json(directory / "progress.json", {"attempts": attempts})
        atomic_json(directory / "recovery.json", {"profile": profile, "token": token})
        try:
            with trace.stage(f"wifi_trial_{index}"):
                run_trial(
                    target,
                    TrialConfig(**cell["configuration"]),
                    cancel,
                    backend=WifiBackend(profile, token),
                )
        except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as error:
            attempt.update(state="failed", error=str(error)[:1024])
            try:
                atomic_json(directory / "progress.json", {"attempts": attempts})
            except (OSError, ValueError) as persistence:
                error.add_note(f"retaining the failed Wi-Fi attempt also failed: {persistence}")
            raise
        attempt.update(state="completed", manifest_sha256=digest(target / "manifest.json"))
        atomic_json(directory / "progress.json", {"attempts": attempts})
        runs.append(target)
    with trace.stage("wifi_export"):
        export_wifi(runs, attempts, output / "export")
    with trace.stage("wifi_analysis"):
        from analysis.wifi_report import analyze_wifi

        analyze_wifi(runs, attempts, output / "analysis", seed=plan["seed"])
    if plan["rpc_diagnostics"]:
        from analysis.diagnostic_report import analyze_rpc

        with trace.stage("rpc_analysis"):
            analyze_rpc(runs, output / "rpc-analysis")


def export_wifi(runs, attempts, output):
    """Export at most 70 runs in batches capped at 180,000 measured request rows."""
    if not 1 <= len(runs) <= 70 or len(runs) != len(attempts):
        raise ValueError("Wi-Fi export requires one retained attempt per run, at most 70")
    output.mkdir(mode=0o700)
    batches = []
    for start in range(0, len(runs), 12):
        name = f"batch-{start // 12 + 1:03d}"
        export_diagnostics(runs[start : start + 12], output / name)
        batches.append(
            {"directory": name, "provenance_sha256": digest(output / name / "provenance.json")}
        )
    atomic_json(
        output / "index.json",
        {"schema_version": 1, "kind": "macos_wifi", "batches": batches, "attempts": attempts},
    )
