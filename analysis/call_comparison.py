"""Validate and describe a separate blocked TCP versus UDP RPC experiment."""

import csv
import platform
from importlib.metadata import version
from pathlib import Path

import numpy as np

from src.artifacts import atomic_json, digest, read_json
from src.call_comparison import KIND, validate_trial


def _rows(root):
    plan = read_json(root / "plan.json")
    attempts = read_json(root / "collection/progress.json")["attempts"]
    if plan.get("kind") != KIND or not 8 <= len(plan["cells"]) <= 40:
        raise ValueError("expected a bounded call-comparison plan")
    if len(attempts) != len(plan["cells"]):
        raise ValueError("comparison has incomplete attempted cells")
    rows, inputs = [], []
    for index, (cell, attempt) in enumerate(zip(plan["cells"], attempts, strict=True), 1):
        name = f"trial-{index:03d}"
        if (
            attempt["directory"] != name
            or attempt["state"] != "completed"
            or attempt["block"] != cell["block"]
            or attempt["configuration"] != cell["configuration"]
        ):
            raise ValueError("comparison ledger does not match its planned phase")
        directory = root / "collection" / name
        sha = digest(directory / "manifest.json")
        if sha != attempt["manifest_sha256"]:
            raise ValueError("comparison manifest differs from the retained ledger")
        manifest, config, artifacts = validate_trial(directory, cell["configuration"])
        if manifest["state"] != "completed" or manifest["source"] != cell.get(
            "retained_source", plan["source"]
        ):
            raise ValueError("comparison phase has incomplete state or a different source")
        rows.append(_row(index, cell["block"], config, artifacts))
        inputs.append(
            {"directory": name, "manifest_sha256": sha, "artifacts": manifest["artifacts"]}
        )
    _validate_continuation(root, plan, inputs)
    _design(rows)
    return plan, rows, inputs


def _validate_continuation(root, plan, inputs):
    if "continuation" not in plan:
        if any("retained_source" in cell for cell in plan["cells"]):
            raise ValueError("retained source requires a continuation receipt")
        return
    record = plan["continuation"]
    if digest(root / "continuation.json") != record["receipt_sha256"]:
        raise ValueError("continuation receipt hash mismatch")
    receipt = read_json(root / "continuation.json")
    count = record["retained_phases"]
    if count != receipt["retained_phases"] or not 0 <= count < len(inputs):
        raise ValueError("continuation retained count mismatch")
    prior = receipt["previous_progress"]["attempts"]
    for i, cell in enumerate(plan["cells"]):
        if ("retained_source" in cell) != (i < count):
            raise ValueError("retained sources must match the completed prefix")
        if i < count and inputs[i]["manifest_sha256"] != prior[i]["manifest_sha256"]:
            raise ValueError("retained manifest changed during continuation")


def _row(index, block, config, artifacts):
    raw = artifacts["rpc.json"]
    summary, scheduled = raw["summary"], raw["scheduled_calls"]
    counts = summary["counts"]
    return {
        "phase": index,
        "block": block,
        "topology": config.mode,
        "transport": config.transport,
        "requested_mbps": config.aggregate_bps / 1e6,
        "flows": config.flows,
        "scheduled": scheduled,
        "admitted": raw["admitted_calls"],
        "completed": counts["completed"],
        "capacity_omissions": raw["skipped_capacity"],
        "timeout": counts["timeout"],
        "io_error": counts["io_error"],
        "cancelled": counts["cancelled"],
        "completion_percent": 100 * counts["completed"] / scheduled,
        "capacity_percent": 100 * raw["skipped_capacity"] / scheduled,
        "successful_p50_ms": summary["p50_ms"],
        "successful_p95_ms": summary["p95_ms"],
        "successful_p99_ms": summary["p99_ms"],
        "application_retransmissions": summary["retransmissions"],
        "bulk_goodput_mbps": artifacts["rpc-bulk.json"]["goodput_mbps"],
        "max_start_lag_ms": raw["max_start_lag_ms"],
    }


def _design(rows):
    blocks = {row["block"] for row in rows}
    if blocks != set(range(1, len(blocks) + 1)) or not 2 <= len(blocks) <= 10:
        raise ValueError("comparison requires two to ten consecutive recorded blocks")
    for block in blocks:
        cells = [(r["requested_mbps"], r["transport"]) for r in rows if r["block"] == block]
        if len(cells) != 4 or set(cells) != {
            (rate, t) for rate in (0, 110) for t in ("udp", "tcp")
        }:
            raise ValueError("comparison block lacks unique paired conditions")


def paired_results(rows, seed):
    """Bootstrap block differences, never individual requests; O(2000 * blocks)."""
    _design(rows)
    results = []
    rng = np.random.default_rng(seed)
    for rate in (0, 110):
        subset = {(r["block"], r["transport"]): r for r in rows if r["requested_mbps"] == rate}
        for metric in (
            "completion_percent",
            "capacity_percent",
            "successful_p99_ms",
            "bulk_goodput_mbps",
        ):
            differences = [
                subset[(b, "tcp")][metric] - subset[(b, "udp")][metric]
                for b in sorted({r["block"] for r in rows})
                if subset[(b, "tcp")][metric] is not None and subset[(b, "udp")][metric] is not None
            ]
            lower = upper = mean = None
            if differences:
                mean = float(np.mean(differences))
                if len(differences) >= 6:
                    draws = rng.choice(
                        differences, size=(2000, len(differences)), replace=True
                    ).mean(axis=1)
                    lower, upper = map(float, np.quantile(draws, (0.025, 0.975)))
            results.append(
                {
                    "requested_mbps": rate,
                    "metric": metric,
                    "direction": "tcp_minus_udp_rpc",
                    "paired_blocks": len(differences),
                    "total_blocks": len(rows) // 4,
                    "mean_difference": mean,
                    "lower_95": lower,
                    "upper_95": upper,
                }
            )
    return results


def write_csv(path, rows):
    with path.open("x", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def analyze_comparison(root: Path, output: Path):
    plan, rows, inputs = _rows(root)
    paired = paired_results(rows, plan["seed"])
    output.mkdir(mode=0o700)
    write_csv(output / "runs.csv", rows)
    write_csv(output / "paired-comparisons.csv", paired)
    report = {
        "schema_version": 1,
        "kind": KIND,
        "topology": plan["topology"],
        "source": plan["source"],
        "seed": plan["seed"],
        "continuation": plan.get("continuation"),
        "phase_sources": [cell.get("retained_source", plan["source"]) for cell in plan["cells"]],
        "inputs": inputs,
        "plan_sha256": digest(root / "plan.json"),
        "analysis_software": {
            "python": platform.python_version(),
            "packages": {name: version(name) for name in ("numpy", "matplotlib", "seaborn")},
            "files": {
                name: digest(Path(__file__).parent / name)
                for name in ("call_comparison.py", "call_comparison_plots.py")
            },
        },
        "matching": plan["matching"],
        "differences": plan["differences"],
        "phases": len(rows),
        "paired": paired,
        "totals": {
            t: {
                key: sum(r[key] for r in rows if r["transport"] == t)
                for key in (
                    "scheduled",
                    "admitted",
                    "completed",
                    "capacity_omissions",
                    "timeout",
                    "io_error",
                    "application_retransmissions",
                )
            }
            for t in ("udp", "tcp")
        },
        "interpretation": (
            "Exploratory application comparison within one session. Successful-call percentiles "
            "exclude failed and omitted calls. Paired bootstrap intervals are conditional on "
            "these blocks and unadjusted for multiple comparisons."
        ),
    }
    atomic_json(output / "report.json", report)
    from analysis.call_comparison_plots import plot_comparison

    plot_comparison(rows, output)
    (output / "findings.txt").write_text(
        f"TCP and UDP RPC comparison: {len(rows)} phases in {len(rows) // 4} blocks.\n"
        "Each condition contains both protocols. Completion uses all scheduled calls.\n"
        "Latency percentiles describe successful admitted calls only.\n"
        "TCP opens a connection per call; handshake time is included.\n"
        "UDP RPC retains its existing retries and may exhaust them before the maximum deadline.\n"
        "Application retry counts are not TCP segment retransmission counts.\n"
        "The background and call windows are separately timed.\n"
        "Differences are TCP minus UDP RPC. See paired-comparisons.csv for units and intervals.\n"
    )
    atomic_json(
        output / "manifest.json",
        {
            "schema_version": 1,
            "artifacts": {p.name: digest(p) for p in sorted(output.iterdir()) if p.is_file()},
        },
    )
    return report
