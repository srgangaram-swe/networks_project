"""Topology selection and automatic collection, export, analysis, and findings."""

import logging
from pathlib import Path
from threading import Event

from src.artifacts import atomic_json, read_json
from src.experiment_config import bounded_integer
from src.physical_campaign import collect_physical, physical_plan, preflight
from src.physical_profile import profile_mode, validate_profile
from src.run_bundle import source_identity
from src.simulation import ROOT, collect_simulation, simulation_plan
from src.table_export import export_run_tables
from src.telemetry import Telemetry


def plan(
    topology: str,
    multiplier=3,
    seed=561,
    profile=None,
    diagnostic_matrix=False,
    *,
    transport="udp",
    shadow_forecast=False,
    rpc_diagnostics=False,
    measurement_seconds=None,
    protocol_comparison=False,
    comparison_blocks=10,
):
    if protocol_comparison:
        from src.call_comparison import comparison_plan

        _comparison_options(diagnostic_matrix, shadow_forecast, rpc_diagnostics, transport)
        return comparison_plan(
            topology,
            profile,
            seed=seed,
            seconds=_comparison_seconds(measurement_seconds),
            blocks=comparison_blocks,
        )
    if measurement_seconds is not None and topology != "wifi":
        raise ValueError("--measurement-seconds is supported only for native Wi-Fi")
    if topology == "loopback":
        from src.loopback_campaign import loopback_plan

        if diagnostic_matrix or shadow_forecast:
            raise ValueError("loopback uses its four-run diagnostic plan without live forecasts")
        return loopback_plan(transport, rpc_diagnostics, seed)
    if topology == "wifi":
        from src.wifi_campaign import wifi_plan

        return wifi_plan(
            profile,
            diagnostic_matrix,
            transport=transport,
            rpc_diagnostics=rpc_diagnostics,
            shadow_forecast=shadow_forecast,
            seed=seed,
            measurement_seconds=measurement_seconds,
        )
    if topology == "local":
        if shadow_forecast or rpc_diagnostics:
            raise ValueError("live diagnostics require a measured topology, not simulation")
        if diagnostic_matrix:
            raise ValueError("local mode uses its explicit simulation multiplier")
        return simulation_plan(multiplier, seed, transport=transport)
    if topology == "namespace":
        from scripts.nucbox_experiment import plan as namespace_plan

        return namespace_plan(
            diagnostic_matrix,
            transport=transport,
            shadow_forecast=shadow_forecast,
            rpc_diagnostics=rpc_diagnostics,
        )
    return _physical_plan(
        topology, profile, diagnostic_matrix, transport, shadow_forecast, rpc_diagnostics
    )


def _comparison_options(matrix, shadow, rpc, transport):
    if matrix or shadow or rpc or transport != "udp":
        raise ValueError("comparison selects both call transports and cannot mix other diagnostics")


def _comparison_seconds(seconds):
    return 10 if seconds is None else seconds


def _physical_plan(
    topology, profile, diagnostic_matrix, transport, shadow_forecast, rpc_diagnostics
):
    """Bind the selected physical design to the validated host-platform profile."""
    if topology not in {"physical", "macos"} or profile is None:
        raise ValueError("physical mode requires an explicit private --profile")
    validate_profile(profile)
    if profile_mode(profile) != topology:
        raise ValueError("profile platforms differ from the selected topology")
    raw = read_json(ROOT / "configs" / ("primary.json" if diagnostic_matrix else "pilot.json"))
    return physical_plan(
        raw,
        source_identity(ROOT),
        transport=transport,
        shadow_forecast=shadow_forecast,
        rpc_diagnostics=rpc_diagnostics,
        mode=topology,
    )


def run(
    output: Path,
    topology: str,
    *,
    workers=4,
    multiplier=3,
    seed=561,
    profile=None,
    authorized=False,
    diagnostic_matrix=False,
    cancel=None,
    transport="udp",
    shadow_forecast=False,
    rpc_diagnostics=False,
    measurement_seconds=None,
    protocol_comparison=False,
    comparison_blocks=10,
    resume_comparison=None,
):
    if resume_comparison is not None and not protocol_comparison:
        raise ValueError("resume requires --protocol-comparison")
    bounded_integer(workers, "workers", 1, 8)
    resolved = plan(
        topology,
        multiplier,
        seed,
        profile,
        diagnostic_matrix,
        transport=transport,
        shadow_forecast=shadow_forecast,
        rpc_diagnostics=rpc_diagnostics,
        measurement_seconds=measurement_seconds,
        protocol_comparison=protocol_comparison,
        comparison_blocks=comparison_blocks,
    )
    if topology not in {"local", "loopback"} and not authorized:
        raise PermissionError(
            "testbed collection requires --authorized-isolated-host "
            "(or --authorized-local-network for home Wi-Fi)"
        )
    cancel = cancel if cancel is not None else Event()
    if cancel.is_set():
        raise InterruptedError("pipeline cancelled before creating output")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    output.mkdir(mode=0o700)
    trace = Telemetry(output)
    status = {"state": "running", "topology": topology, "eligible_for_primary": False}
    atomic_json(output / "status.json", status)
    atomic_json(output / "plan.json", resolved)
    try:
        _execute(
            output,
            topology,
            resolved,
            profile,
            workers,
            authorized,
            diagnostic_matrix,
            cancel,
            trace,
            resume_comparison,
        )
        if cancel.is_set():
            raise InterruptedError("pipeline cancelled after its last completed stage")
        status["state"] = "completed"
        trace.event("pipeline_completed", topology=topology)
        atomic_json(output / "status.json", status)
    except BaseException as error:
        status.update(
            state="cancelled"
            if isinstance(error, (InterruptedError, KeyboardInterrupt))
            else "failed",
            error_type=type(error).__name__,
            error=str(error)[:1024],
        )
        try:
            atomic_json(output / "status.json", status)
            trace.event("pipeline_failed", **status)
        except (OSError, ValueError) as persistence:
            error.add_note(f"retaining pipeline failure also failed: {persistence}")
        raise
    return status


def _execute(
    output,
    topology,
    resolved,
    profile,
    workers,
    authorized,
    matrix,
    cancel,
    trace,
    resume_comparison=None,
):
    if resolved.get("kind") == "tcp_rpc_comparison":
        from src.call_comparison import collect_comparison

        collect_comparison(output, resolved, profile, cancel, trace, previous=resume_comparison)
        return
    if topology == "wifi":
        from src.wifi_campaign import collect_wifi

        collect_wifi(output, resolved, profile, cancel, trace)
        return
    if topology == "loopback":
        from src.loopback_campaign import collect_loopback

        collect_loopback(output, resolved, cancel, trace)
        return
    if topology == "namespace":
        from scripts.nucbox_experiment import run as namespace_run

        namespace_run(
            output / "namespace",
            authorized,
            cancel,
            diagnostic_matrix=matrix,
            telemetry=trace,
            transport=resolved["transport"],
            shadow_forecast=resolved["shadow_forecast"],
            rpc_diagnostics=resolved.get("rpc_diagnostics", False),
        )
        return
    if topology in {"physical", "macos"}:
        with trace.stage("physical_preflight"):
            identities = preflight(profile)
            resolved["source"] = identities["client"]
            atomic_json(output / "host-sources.json", identities)
            atomic_json(output / "plan.json", resolved)
        with trace.stage("physical_collection"):
            trials = collect_physical(output / "collection", resolved, profile, cancel, trace.event)
    else:
        with trace.stage("simulation"):
            trials = collect_simulation(output / "collection", resolved, workers, cancel)
        atomic_json(
            output / "worker-timings.json",
            {
                "workers": workers,
                "trials": trials,
                "worker_cpu_seconds": sum(t["process_cpu_seconds"] for t in trials),
            },
        )
    if cancel.is_set():
        raise InterruptedError("pipeline cancelled before export")
    with trace.stage("export"):
        export_run_tables(output / "export", output / "collection", resolved, trials)
    from analysis.policy_comparison import analyze

    with trace.stage("analysis"):
        analyze([output / "export"], output / "analysis", allow_simulated=topology == "local")
    if resolved.get("rpc_diagnostics"):
        from analysis.diagnostic_report import analyze_rpc

        with trace.stage("rpc_analysis"):
            analyze_rpc(
                [output / "collection" / t["directory"] for t in trials], output / "rpc-analysis"
            )


def configure_logging(verbose=False):
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("matplotlib").setLevel(logging.WARNING)
