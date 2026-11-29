"""Observable run targets from retained Wi-Fi request outcomes.

The capped target is a defined deadline cost, not an imputed response time.
Unsent requests have no network RTT and remain in separate accounting.
"""

import numpy as np
import pandas as pd

from src.artifacts import digest, read_json

DEADLINE_MS = 1000.0
TARGETS = {"on_time_p99_ms": 1000.0, "capped_p99_ms": 1000.0, "miss_percent": 100.0}


def target_row(requests):
    """O(N log N) time and O(N) memory for one run's two nearest-rank quantiles."""
    if requests.empty or requests.request_id.duplicated().any():
        raise ValueError("request rows must be nonempty and unique within a run")
    if not set(requests.outcome) <= {"on_time", "timeout", "late", "not_sent"}:
        raise ValueError("unknown request outcome")
    sent = requests[requests.outcome != "not_sent"]
    good = sent.loc[sent.outcome == "on_time", "rtt_ms"].to_numpy(float)
    if not len(good) or not np.isfinite(good).all() or (good < 0).any():
        raise ValueError("conditional p99 requires finite nonnegative observed RTTs")
    if (good > DEADLINE_MS).any():
        raise ValueError("on-time response exceeds the recorded deadline")
    missed = len(sent) - len(good)
    capped = np.concatenate([good, np.full(missed, DEADLINE_MS)])
    return {
        "scheduled": len(requests),
        "sent": len(sent),
        "on_time": len(good),
        "timeout_count": missed,
        "not_sent": len(requests) - len(sent),
        "on_time_p99_ms": float(np.quantile(good, 0.99, method="inverted_cdf")),
        "capped_p99_ms": float(np.quantile(capped, 0.99, method="inverted_cdf")),
        "miss_percent": 100 * missed / len(sent),
    }


def load_targets(reference):
    """Verify the published inputs, then reconcile every request with its run.

    This entry point accepts the fixed 70-trial campaign, at most 350,000 rows.
    Memory is O(N); quantile sorting is O(sum N_run log N_run).
    """
    manifest = read_json(reference / "published-files.json")
    paths = [reference / "analysis/runs.csv", *sorted(reference.glob("export/*/requests.csv.gz"))]
    if len(paths) != 7:
        raise ValueError("expected six retained request batches and one run table")
    hashes = {}
    for path in paths:
        name = path.relative_to(reference).as_posix()
        hashes[name] = digest(path)
        if hashes[name] != manifest["files"].get(name):
            raise ValueError(f"published input hash differs: {name}")
    runs = pd.read_csv(paths[0])
    if len(runs) != 70 or runs.run_id.duplicated().any():
        raise ValueError("expected 70 unique measured runs")
    requests = pd.concat([pd.read_csv(path, nrows=350001) for path in paths[1:]])
    if len(requests) != 350000 or set(requests.run_id) != set(runs.run_id):
        raise ValueError("request population differs from the 70-run campaign")
    targets = pd.DataFrame(
        [{"run_id": name, **target_row(group)} for name, group in requests.groupby("run_id")]
    ).set_index("run_id")
    runs = runs.set_index("run_id").sort_index()
    for field in ("scheduled", "sent", "on_time", "timeout_count", "not_sent"):
        if not runs[field].equals(targets[field]):
            raise ValueError(f"request counts disagree with retained summaries: {field}")
    if not np.allclose(runs.p99_ms, targets.on_time_p99_ms, rtol=0, atol=1e-9):
        raise ValueError("conditional quantiles disagree with retained summaries")
    for target in TARGETS:
        runs[target] = targets[target]
    return runs.reset_index(), hashes
