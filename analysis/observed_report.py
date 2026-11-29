"""Reproduce the post hoc prediction study from the approved 70-trial export."""

import argparse
import importlib.metadata
from pathlib import Path

from analysis.observed_prediction import DESIGN, evaluate, summarize_predictions
from analysis.observed_targets import TARGETS, load_targets
from src.artifacts import atomic_json, digest


def build(reference, output, *, plots=True):
    """Write a separate result directory, preserving every published observation."""
    if output.exists() or output.is_symlink():
        raise FileExistsError("choose an unused prediction output directory")
    runs, hashes = load_targets(reference)
    output.mkdir(parents=True, mode=0o700)
    runs.to_csv(output / "targets.csv", index=False)
    designs = [
        ("all_blocks", runs, False),
        ("uninterrupted", runs[runs.block < 10], False),
        ("chronological", runs, True),
    ]
    splits = {}
    for name, frame, chronological in designs:
        predictions, splits[name] = evaluate(frame, chronological=chronological)
        predictions.to_csv(output / f"{name}-predictions.csv", index=False)
        summarize_predictions(predictions).to_csv(output / f"{name}-metrics.csv", index=False)
    report = {
        "status": "post_hoc_exploratory_prediction",
        "runs": len(runs),
        "scheduled": int(runs.scheduled.sum()),
        "features": DESIGN,
        "targets_and_upper_bounds": TARGETS,
        "seed": 561,
        "outer_validation": "leave_one_recorded_block_out",
        "inner_validation": "three_GroupKFold_training_splits",
        "alphas": [0.01, 0.1, 1.0, 10.0],
        "chronological": "fit blocks 1 through 5; test blocks 6 through 10",
        "interval": "2000 paired block bootstrap draws of held-out absolute-error differences",
        "input_sha256": hashes,
        "splits": splits,
        "module_sha256": {
            p.name: digest(p) for p in sorted(Path(__file__).parent.glob("observed_*.py"))
        },
        "versions": {
            n: importlib.metadata.version(n) for n in ("numpy", "pandas", "scikit-learn", "seaborn")
        },
        "limits": [
            "one_household_session",
            "ten_second_trials",
            "block_10_crosses_restart",
            "no_complete_tail_above_one_second",
            "no_causal_or_cross_network_validation",
            "post_hoc_targets_and_models",
            "intervals_not_adjusted_for_multiple_comparisons",
        ],
    }
    if plots:
        from analysis.observed_plots import render

        render(output)
    atomic_json(output / "report.json", report)
    atomic_json(
        output / "manifest.json",
        {"files": {p.name: digest(p) for p in sorted(output.iterdir()) if p.is_file()}},
    )
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    build(args.reference, args.output)


if __name__ == "__main__":
    main()
