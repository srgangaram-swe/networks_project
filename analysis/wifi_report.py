"""Paired load effects and exploratory models for two native Wi-Fi endpoints."""

import argparse
import importlib.metadata
import platform
import re
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.regression import regress_runs
from analysis.run_clustering import cluster_runs
from src.artifacts import atomic_json, digest, json_bytes, read_json
from src.diagnostics import summarize
from src.experiment_config import bounded_integer
from src.run_bundle import source_identity
from src.telemetry import Telemetry

ROOT = Path(__file__).resolve().parents[1]


def load_runs(directories, attempts):
    if not 1 <= len(directories) <= 70 or len(directories) != len(attempts):
        raise ValueError("Wi-Fi analysis needs matching runs and attempts, at most 70")
    rows, designs = [], set()
    for directory, attempt in zip(directories, attempts, strict=True):
        if attempt["state"] != "completed" or attempt["directory"] != directory.name:
            raise ValueError("Wi-Fi attempt is incomplete or names another bundle")
        if attempt["manifest_sha256"] != digest(directory / "manifest.json"):
            raise ValueError("Wi-Fi attempt manifest hash differs from its retained bundle")
        if attempt["configuration"] != read_json(directory / "configuration.json", 65536):
            raise ValueError("Wi-Fi attempt configuration differs from its retained bundle")
        designs.add(
            json_bytes(
                {
                    key: value
                    for key, value in attempt["configuration"].items()
                    if key not in {"aggregate_bps", "flows"}
                }
            )
        )
        row, _ = summarize(directory)
        validate_row(row)
        rows.append({**row, "block": bounded_integer(attempt["block"], "block", 1, 10)})
    frame = pd.DataFrame(rows)
    if len(designs) != 1:
        raise ValueError("Wi-Fi analysis cannot pool different durations or workload settings")
    if frame.run_id.duplicated().any():
        raise ValueError("Wi-Fi analysis cannot count a run twice")
    for name in ("source_commit", "source_tree_sha256", "transport"):
        if frame[name].nunique() != 1:
            raise ValueError("Wi-Fi analysis cannot pool different sources or transports")
    return frame


def validate_row(row):
    if row["measurement_kind"] != "macos_wifi" or row["policy"] != "none":
        raise ValueError("Wi-Fi analysis accepts only unshaped native Wi-Fi measurements")
    if row["source_dirty"]:
        raise ValueError("Wi-Fi analysis needs a clean recorded source")


def match_baselines(frame):
    if frame.duplicated(["block", "requested_mbps", "flows"]).any():
        raise ValueError("each Wi-Fi condition needs one run per block")
    baselines = frame[frame.flows == 0]
    if baselines.block.duplicated().any() or set(baselines.block) != set(frame.block):
        raise ValueError("each Wi-Fi block needs exactly one unloaded baseline")
    conditions = frame.groupby("block").apply(
        lambda group: frozenset(zip(group.requested_mbps, group.flows, strict=True)),
        include_groups=False,
    )
    if len(set(conditions)) != 1 or len(conditions.iloc[0]) < 2:
        raise ValueError("Wi-Fi blocks must retain the same loaded and unloaded conditions")
    loaded = frame[frame.flows > 0].copy()
    base = baselines.set_index("block")
    loaded["baseline_p99_ms"] = loaded.block.map(base.p99_ms)
    loaded["added_p99_ms"] = loaded.p99_ms - loaded.baseline_p99_ms
    censored = loaded.p99_censored | loaded.block.map(base.p99_censored)
    loaded.loc[censored, "added_p99_ms"] = np.nan
    return loaded


def comparisons(matched, seed):
    randomizer = np.random.default_rng(seed)
    rows = []
    for (load, flows), group in matched.groupby(["requested_mbps", "flows"], sort=True):
        values = group.added_p99_ms.to_numpy(float)
        complete = bool(np.isfinite(values).all())
        mean = float(values.mean()) if complete else None
        lower = upper = None
        status = "unavailable_missing_or_censored_tail"
        if complete:
            status = "unavailable_fewer_than_six_blocks"
            if len(values) >= 6:
                draws = randomizer.choice(values, size=(2000, len(values)), replace=True).mean(
                    axis=1
                )
                lower, upper = map(float, np.quantile(draws, [0.025, 0.975]))
                status = "paired_block_percentile_bootstrap"
        rows.append(
            {
                "requested_mbps": float(load),
                "flows": int(flows),
                "blocks": len(values),
                "mean_added_p99_ms": mean,
                "lower_95_ms": lower,
                "upper_95_ms": upper,
                "interval_status": status,
                "mean_goodput_mbps": float(group.goodput_mbps.mean()),
                "mean_not_sent_rate": float(group.not_sent_rate.mean()),
                "mean_timeout_rate": (
                    float(group.timeout_rate.mean()) if group.timeout_rate.notna().all() else None
                ),
            }
        )
    return pd.DataFrame(rows)


def analyze_wifi(directories, attempts, output, *, seed=561, plots=True):
    """Bounded run-level analysis: R <= 70; clustering O(R²), bootstrap O(2000 R)."""
    bounded_integer(seed, "seed", 0, 2**32 - 1)
    if output.exists() or output.is_symlink():
        raise FileExistsError("choose an unused Wi-Fi analysis output directory")
    timing = Telemetry(None)
    with timing.stage("load_and_validate"):
        frame = load_runs(directories, attempts)
    with timing.stage("paired_load_effects"):
        matched = match_baselines(frame)
        effects = comparisons(matched, seed)
    with timing.stage("clustering"):
        assignments, clusters = cluster_runs(frame, seed)
    with timing.stage("regression"):
        predictions, regression = regress_runs(matched, include_policy=False)
    output.mkdir(mode=0o700)
    for name, data in (
        ("runs", frame),
        ("matched_baselines", matched),
        ("load_comparisons", effects),
        ("run_clusters", assignments),
        ("regression_predictions", predictions),
    ):
        data.to_csv(output / f"{name}.csv", index=False, lineterminator="\n")
    report = {
        "schema_version": 1,
        "measurement_kind": "macos_wifi",
        "seed": seed,
        "transport": str(frame.transport.iloc[0]),
        "blocks": int(frame.block.nunique()),
        "measurement_seconds": int(frame.scheduled.iloc[0] // 500),
        "requests_per_second": 500,
        "queue_policy_controlled": False,
        "eligible_for_primary": False,
        "uncertainty": "paired run differences; 2000 block bootstrap draws; minimum six blocks",
        "clustering": clusters,
        "regression": regression,
        "runtime": {
            "python": platform.python_version(),
            "system": platform.system(),
            "machine": platform.machine(),
        },
        "analysis_source": {
            **source_identity(ROOT),
            "module_sha256": {
                str(path.relative_to(ROOT)): digest(path)
                for path in sorted((ROOT / "analysis").rglob("*.py"))
            },
        },
        "versions": {
            name: importlib.metadata.version(name)
            for name in ("numpy", "pandas", "scikit-learn", "scipy", "matplotlib", "seaborn")
        },
        "limitations": [
            "shared_home_wifi",
            "wireless_capacity_not_assumed",
            "bulk_window_alignment_pending",
            "no_router_cpu_or_queue_counters",
            "application_timeouts_are_not_packet_loss",
            "exploratory_models",
        ],
        "inputs": [
            {"run_id": row.run_id, "manifest_sha256": row.manifest_sha256}
            for row in frame.itertuples()
        ],
    }
    (output / "insights.txt").write_text(findings(frame, effects, report), encoding="utf-8")
    if plots:
        from analysis.wifi_plots import render_wifi

        with timing.stage("plots"):
            report["plot_layout"] = render_wifi(
                frame, effects, assignments, predictions, report, output
            )
    report["stage_timings"] = timing.stages
    atomic_json(output / "report.json", report)
    atomic_json(
        output / "manifest.json",
        {
            "schema_version": 1,
            "measurement_kind": "macos_wifi",
            "inputs": report["inputs"],
            "outputs": {
                str(path.relative_to(output)): digest(path)
                for path in sorted(output.rglob("*"))
                if path.is_file()
            },
        },
    )
    return report


def findings(frame, effects, report):
    lines = [
        f"We collected {len(frame)} runs in {report['blocks']} randomized blocks between two "
        "MacBooks on the local Wi-Fi network.",
        f"Of {int(frame.scheduled.sum()):,} scheduled foreground slots, "
        f"{int(frame.on_time.sum()):,} returned on time, "
        f"{int(frame.timeout_count.sum()):,} missed the deadline, and "
        f"{int(frame.not_sent.sum()):,} were not sent.",
        "We varied requested background traffic and flow count. The home router's existing "
        "queue settings were unchanged; these results do not compare FIFO, FQ-CoDel or CAKE.",
    ]
    for row in effects.itertuples():
        effect = (
            f"{row.mean_added_p99_ms:.3f} ms"
            if pd.notna(row.mean_added_p99_ms)
            else "unavailable because a paired tail estimate was missing or censored"
        )
        lines.append(
            f"At {row.requested_mbps:g} Mb/s requested with {row.flows} flow(s), "
            f"mean added p99 was {effect}. Mean delivered background goodput was "
            f"{row.mean_goodput_mbps:.3f} Mb/s. Interval status: {row.interval_status}."
        )
    lines.extend(
        [
            "Requested traffic is not delivered throughput or a measured fraction of wireless "
            "capacity. Low requested loads may leave the link uncongested. Signal conditions, "
            "other users, power management and shared airtime can change the observations.",
            "We pair each loaded run with its block's unloaded baseline. Runs are the units of "
            "replication. Clusters describe observed run profiles; t-SNE is a visualization, "
            "and DBSCAN noise points remain in the data.",
            f"Ridge/Lasso status: {report['regression']['status']}. "
            "Held-out blocks prevent sharing "
            "a baseline between training and evaluation. These models do not establish causation.",
            "Keep these results separate from simulations, loopback and the controlled Linux "
            "testbed. Review delivered load, omissions, timeouts and intervals before drawing "
            "a conclusion about performance under contention.",
        ]
    )
    return "\n\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read_json(args.run / "plan.json")
    if plan["kind"] != "macos_wifi_diagnostics":
        raise ValueError("choose a native Wi-Fi campaign")
    attempts = read_json(args.run / "collection/progress.json")["attempts"]
    # Only direct trial directory names may be resolved from a retained ledger.
    for attempt in attempts:
        if not isinstance(attempt["directory"], str) or not re.fullmatch(
            r"trial-\d{3}", attempt["directory"]
        ):
            raise ValueError("invalid trial directory in Wi-Fi ledger")
    analyze_wifi(
        [args.run / "collection" / item["directory"] for item in attempts],
        attempts,
        args.output,
        seed=plan["seed"],
    )


if __name__ == "__main__":
    main()
