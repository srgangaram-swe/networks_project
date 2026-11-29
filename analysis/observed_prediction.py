"""Post hoc design-only prediction with whole blocks kept outside training."""

import warnings

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import LeaveOneGroupOut
from threadpoolctl import threadpool_limits

from analysis.observed_targets import TARGETS
from analysis.regression import _search

DESIGN = ["requested_mbps", "flows"]
MODELS = ["global_mean", "condition_mean", "ridge", "lasso"]


def partitions(frame, chronological=False):
    """Return index splits; the final block remains separate in prediction rows."""
    if chronological:
        return [(np.flatnonzero(frame.block <= 5), np.flatnonzero(frame.block > 5))]
    return list(LeaveOneGroupOut().split(frame, groups=frame.block))


def fold_predictions(train, test, target):
    """Fit scalers and penalties on training blocks only; never use outcome features."""
    means = train.groupby(DESIGN)[target].mean()
    condition = means.reindex(pd.MultiIndex.from_frame(test[DESIGN])).to_numpy()
    if not np.isfinite(condition).all():
        raise ValueError("held-out conditions must be present in training")
    predictions = {
        "global_mean": (np.full(len(test), train[target].mean()), None),
        "condition_mean": (condition, None),
    }
    for name in ("ridge", "lasso"):
        search = _search(name, train.block.nunique(), include_policy=False)
        search.fit(train[DESIGN], train[target], groups=train.block)
        predictions[name] = (
            np.clip(search.predict(test[DESIGN]), 0, TARGETS[target]),
            float(search.best_params_["model__alpha"]),
        )
    return predictions


def validate_design(frame):
    required = ["run_id", "block", *DESIGN, *TARGETS]
    if frame[required].isna().any().any() or frame.run_id.duplicated().any():
        raise ValueError("prediction requires unique runs and complete observable targets")
    numeric = frame[["block", *DESIGN, *TARGETS]].to_numpy(float)
    if not np.isfinite(numeric).all() or (numeric < 0).any():
        raise ValueError("prediction values must be finite and nonnegative")
    if frame.block.nunique() < 6 or frame.duplicated(["block", *DESIGN]).any():
        raise ValueError("prediction needs at least six distinct complete blocks")
    if any((frame[target] > cap).any() for target, cap in TARGETS.items()):
        raise ValueError("target exceeds its defined bound")


def evaluate(frame, *, chronological=False):
    """At most 70 runs, 10 outer folds, 3 inner folds and 4 candidate penalties.

    For fixed two-feature models, fitting is linear in training rows per iteration.
    Stored predictions require O(R T M) space. No packet is an independent fold.
    """
    validate_design(frame)
    frame = frame.sort_values(["block", *DESIGN]).reset_index(drop=True)
    results, splits = [], []
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        for fold, (train_index, test_index) in enumerate(partitions(frame, chronological)):
            train, test = frame.iloc[train_index], frame.iloc[test_index]
            split = {
                "train_blocks": sorted(train.block.unique().tolist()),
                "test_blocks": sorted(test.block.unique().tolist()),
            }
            if train.block.nunique() < 3 or test.empty:
                raise ValueError("split needs three training blocks and a nonempty test set")
            splits.append(split)
            for target in TARGETS:
                for name, (values, alpha) in fold_predictions(train, test, target).items():
                    for index, value in enumerate(values):
                        row = test.iloc[index]
                        results.append(
                            {
                                "run_id": row.run_id,
                                "block": int(row.block),
                                "requested_mbps": float(row.requested_mbps),
                                "flows": int(row.flows),
                                "target": target,
                                "model": name,
                                "observed": float(row[target]),
                                "predicted": float(value),
                                "fold": fold,
                                "alpha": alpha,
                            }
                        )
    return pd.DataFrame(results), splits


def summarize_predictions(predictions, seed=561):
    """Paired block-bootstrap MAE differences, conditional on fitted predictions.

    The 95% percentile intervals are exploratory and do not account for model
    selection across targets or the post hoc choice of this analysis.
    """
    rows = []
    for target, group in predictions.groupby("target"):
        pivot = group.pivot(index=["run_id", "block"], columns="model", values="predicted")
        observed = group.groupby(["run_id", "block"])["observed"].first()
        errors = pivot.sub(observed, axis=0).abs()
        block_errors = errors.groupby("block").mean()
        rng = np.random.default_rng(seed)
        indices = rng.integers(len(block_errors), size=(2000, len(block_errors)))
        for name in MODELS:
            delta = (block_errors[name] - block_errors.condition_mean).to_numpy()
            interval = np.quantile(delta[indices].mean(axis=1), [0.025, 0.975])
            rows.append(
                {
                    "target": target,
                    "model": name,
                    "runs": len(observed),
                    "blocks": len(block_errors),
                    "mae": float(mean_absolute_error(observed, pivot[name])),
                    "rmse": float(np.sqrt(mean_squared_error(observed, pivot[name]))),
                    "delta_mae_vs_condition_mean": float(delta.mean()),
                    "delta_lower_95": float(interval[0]),
                    "delta_upper_95": float(interval[1]),
                }
            )
    return pd.DataFrame(rows)
