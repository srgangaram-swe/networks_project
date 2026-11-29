"""Readable measured-data prediction figures; never mix these with toy errors."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

LABELS = {
    "on_time_p99_ms": "On-time p99 (ms)",
    "capped_p99_ms": "Deadline-capped p99 (ms)",
    "miss_percent": "Deadline misses (%)",
}
MODELS = ["global_mean", "condition_mean", "ridge", "lasso"]
NAMES = ["Global mean", "Condition mean", "Ridge", "Lasso"]


def save(fig, output, name):
    for suffix in ("pdf", "png"):
        fig.savefig(output / f"{name}.{suffix}", dpi=180, bbox_inches="tight")
    plt.close(fig)


def render(output):
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.25)
    predictions = pd.read_csv(output / "all_blocks-predictions.csv")
    metrics = pd.read_csv(output / "all_blocks-metrics.csv")
    fig, axes = plt.subplots(1, 3, figsize=(11.6, 3.5), layout="constrained")
    for ax, (target, label) in zip(axes, LABELS.items(), strict=True):
        rows = metrics[metrics.target == target].set_index("model").loc[MODELS]
        sns.scatterplot(x=rows.mae, y=NAMES, ax=ax, s=80, color="#007A86", zorder=3)
        ax.set(
            title=label,
            xlabel="Mean absolute error"
            + (" (percentage points)" if target == "miss_percent" else " (ms)"),
            ylabel="",
        )
        ax.set_xlim(0, rows.mae.max() * 1.3)
        for y, value in enumerate(rows.mae):
            ax.annotate(
                f"{value:.2f}",
                (value, y),
                xytext=(7, 0),
                textcoords="offset points",
                va="center",
                fontsize=10,
            )
    fig.suptitle(
        "Measured Wi-Fi: each of 70 trials predicted outside its training blocks", fontsize=14
    )
    save(fig, output, "prediction-errors")
    prediction_scatter(predictions, output)
    trial_grid(pd.read_csv(output / "targets.csv"), output)


def prediction_scatter(predictions, output):
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 6.5), layout="constrained")
    for row, target in enumerate(("on_time_p99_ms", "capped_p99_ms")):
        for col, model in enumerate(("ridge", "lasso")):
            ax = axes[row, col]
            group = predictions[(predictions.target == target) & (predictions.model == model)]
            sns.scatterplot(
                data=group,
                x="observed",
                y="predicted",
                hue=group.block.eq(10),
                palette={False: "#007A86", True: "#BA0C2F"},
                legend=False,
                ax=ax,
                alpha=0.7,
                s=48,
            )
            limit = 1050 if row else max(group.observed.max(), group.predicted.max()) * 1.06
            ax.plot([0, limit], [0, limit], ":", color="#63666A", zorder=0)
            ax.set(
                xlim=(0, limit),
                ylim=(0, limit),
                title=f"{model.title()}: {LABELS[target]}",
                xlabel="Observed (ms)",
                ylabel="Held-out prediction (ms)",
            )
    fig.suptitle("All 70 measured trials\nRed points: block 10 spans the restart", fontsize=12)
    save(fig, output, "measured-predictions")


def trial_grid(runs, output):
    runs = runs.copy()
    runs["condition"] = [
        "Unloaded" if f == 0 else f"{r:g} Mb/s, {f} flow" + ("s" if f != 1 else "")
        for r, f in zip(runs.requested_mbps, runs.flows, strict=True)
    ]
    order = runs.sort_values(["requested_mbps", "flows"]).condition.drop_duplicates().tolist()
    fig, axes = plt.subplots(3, 1, figsize=(7.4, 8), layout="constrained")
    for ax, (target, label) in zip(axes, LABELS.items(), strict=True):
        pivot = runs.pivot(index="condition", columns="block", values=target).loc[order]
        sns.heatmap(
            pivot,
            ax=ax,
            annot=True,
            fmt=".1f" if target == "miss_percent" else ".0f",
            cmap="YlGnBu",
            vmin=0,
            linewidths=0.6,
            cbar_kws={"label": label},
            annot_kws={"fontsize": 8},
        )
        ax.set(title=label, xlabel="Recorded block (block 10 spans restart)", ylabel="")
        ax.set_yticklabels(ax.get_yticklabels(), rotation=0)
        ax.tick_params(labelsize=9)
        ax.set_xlabel("Recorded block (10 spans restart)", fontsize=10)
    fig.suptitle("Every measured trial: seven conditions by ten blocks", fontsize=12)
    save(fig, output, "all-trial-targets")
