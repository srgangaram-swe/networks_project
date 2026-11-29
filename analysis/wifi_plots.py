"""Native Wi-Fi figures with load labels and a separate caption band."""

import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.lines import Line2D

from analysis.plots.style import cluster_palette, condition, figure_grid, footer, save_figure


def save(fig, output, name, report):
    return save_figure(
        fig, output / name, measurement_kind="macos_wifi", transport=report["transport"]
    )


def load_plot(frame, effects, output, report):
    fig, axes, key = figure_grid(1, 2, "Wi-Fi: latency cost and delivered background traffic")
    for flow, color, marker in ((1, "#0072B2", "o"), (8, "#D89000", "s")):
        rows = effects[effects.flows == flow]
        for row in rows.itertuples():
            if pd.notna(row.mean_added_p99_ms):
                axes[0].scatter(
                    row.requested_mbps, row.mean_added_p99_ms, color=color, marker=marker, s=65
                )
            if pd.notna(row.lower_95_ms):
                axes[0].vlines(row.requested_mbps, row.lower_95_ms, row.upper_95_ms, color=color)
        loaded = frame[frame.flows == flow]
        axes[1].scatter(
            loaded.requested_mbps, loaded.goodput_mbps, color=color, marker=marker, alpha=0.65, s=45
        )
    axes[0].axhline(0, color="#818A96", linewidth=1)
    axes[0].set(xlabel="Requested background rate (Mb/s)", ylabel="Mean added p99 RTT (ms)")
    if effects.mean_added_p99_ms.isna().all():
        axes[0].set_axis_off()
        axes[0].text(
            0.5,
            0.5,
            "Paired p99 estimates unavailable\nMissing or censored response tails",
            ha="center",
            transform=axes[0].transAxes,
            fontsize=11,
        )
    axes[1].set(xlabel="Requested background rate (Mb/s)", ylabel="Delivered goodput (Mb/s)")
    handles = [
        Line2D([], [], marker=marker, color=color, linestyle="", label=f"{flow} TCP flow(s)")
        for flow, color, marker in ((1, "#0072B2", "o"), (8, "#D89000", "s"))
    ]
    footer(
        key,
        f"{len(frame)} runs in {report['blocks']} blocks; router policies unchanged.\n"
        "Intervals resample paired run differences and require six complete blocks.\n"
        "Missing or censored tails have no mean marker. Requested rate is not link capacity.",
        handles,
    )
    return save(fig, output, "load_response", report)


def outcomes_plot(frame, output, report):
    data = frame.assign(trial=range(1, len(frame) + 1))
    fig, axes, key = figure_grid(1, 2, "Wi-Fi: every scheduled slot and on-time RTT tails")
    fields = ("on_time", "timeout_count", "not_sent")
    bottom = np.zeros(len(data))
    handles = []
    for name, color in zip(fields, ("#0072B2", "#BA0C2F", "#D89000"), strict=True):
        bars = axes[0].bar(
            data.trial,
            data[name] / data.scheduled,
            bottom=bottom,
            color=color,
            label=name.replace("_", " "),
        )
        handles.append(bars)
        bottom += data[name].to_numpy() / data.scheduled.to_numpy()
    for field, color in (("p50_ms", "#0072B2"), ("p99_ms", "#BA0C2F"), ("p999_ms", "#8B5FA8")):
        axes[1].plot(
            data.trial,
            data[field],
            marker=".",
            color=color,
            label={"p50_ms": "p50", "p99_ms": "p99", "p999_ms": "p99.9"}[field],
        )
    axes[0].set(xlabel="Trial in recorded order", ylabel="Fraction of scheduled slots", ylim=(0, 1))
    axes[1].set(xlabel="Trial in recorded order", ylabel="On-time reply RTT (ms)")
    footer(
        key,
        "Timeout counts include late replies. Unsent slots remain separate.\n"
        "RTT percentiles describe on-time replies; failures can censor the tail.\n"
        "Trial order is randomized within blocks; the table retains every load condition.",
        [*handles, *axes[1].get_lines()],
    )
    return save(fig, output, "outcomes_and_tails", report)


def cluster_plot(assignments, model, output, report, name, label, x, y):
    groups = model["groups"]
    rows = max(1, (len(groups) + 1) // 2)
    title = {"KMeans": "K-means", "tSNE": "t-SNE", "Agglomerative": "Ward clustering"}.get(
        name, name
    )
    fig, axes, key = figure_grid(rows, 2, f"Wi-Fi run profiles: {title}", height=3)
    labels = sorted(set(assignments[label])) if len(assignments) else []
    colors = cluster_palette(labels)
    for axis, group in zip(axes, groups, strict=False):
        axis.set_title(condition(group["requested_mbps"], group["flows"]))
        points = assignments[
            (assignments.requested_mbps == group["requested_mbps"])
            & (assignments.flows == group["flows"])
        ]
        if points.empty:
            axis.set_axis_off()
            axis.text(
                0.5,
                0.5,
                group["status"].replace("unavailable_", "").replace("_", " "),
                ha="center",
                transform=axis.transAxes,
                fontsize=10,
            )
        else:
            sns.scatterplot(
                data=points, x=x, y=y, hue=label, palette=colors, s=75, legend=False, ax=axis
            )
            axis.set(
                xlabel="t-SNE 1" if x == "tsne1" else "Principal component 1",
                ylabel="t-SNE 2" if y == "tsne2" else "Principal component 2",
            )
    for axis in axes[len(groups) :]:
        axis.set_visible(False)
    handles = [
        Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            color=colors[value],
            label="Noise" if value == -1 else f"Cluster {value}",
        )
        for value in labels
    ]
    footer(
        key,
        "Separate standardized fits within each load and flow-count condition.\n"
        "At least eight runs and two distinct feature rows are required. No run is excluded.\n"
        "Clusters are exploratory; t-SNE distances do not establish separation or causation.",
        handles,
    )
    return save(fig, output, f"clusters_{name.lower().replace(' ', '_')}", report)


def regression_plot(predictions, model, output, report, *, coefficients=False):
    title = (
        "Wi-Fi: descriptive load coefficients"
        if coefficients
        else "Wi-Fi: held-out load predictions"
    )
    fig, axes, key = figure_grid(1, 2, title)
    for axis, name in zip(axes, ("ridge", "lasso"), strict=True):
        axis.set_title(name.title())
        if model["status"] != "exploratory_fit":
            axis.set_axis_off()
            reason = model["status"].removeprefix("unavailable_").replace("_", " ")
            axis.text(
                0.5,
                0.5,
                "Fit unavailable\n" + reason,
                ha="center",
                transform=axis.transAxes,
                fontsize=10,
            )
        elif coefficients:
            values = model["models"][name]["full_data_coefficients_per_feature_sd"]
            axis.barh(
                [
                    {"requested_mbps": "Requested rate", "flows": "Flow count"}[
                        key.replace("numeric__", "")
                    ]
                    for key in values
                ],
                list(values.values()),
                color="#0072B2",
            )
            axis.axvline(0, color="#818A96", linewidth=1)
            axis.set_xlabel("Added-p99 coefficient per feature SD (ms)")
        else:
            data = predictions[predictions.model == name]
            sns.scatterplot(
                data=data, x="observed_ms", y="predicted_ms", ax=axis, color="#0072B2", s=50
            )
            lower = min(data.observed_ms.min(), data.predicted_ms.min())
            upper = max(data.observed_ms.max(), data.predicted_ms.max())
            axis.plot([lower, upper], [lower, upper], linestyle="--", color="#818A96")
            axis.set(xlabel="Observed added p99 (ms)", ylabel="Held-out prediction (ms)")
    footer(
        key,
        f"{model['blocks']} recorded blocks; at least six required.\n"
        "Features: requested background rate and flow count. Router policy is not a feature.\n"
        "Coefficients describe full-data fits. Tuning and scaling use training blocks only.",
    )
    return save(
        fig, output, "regression_coefficients" if coefficients else "regression_predictions", report
    )


def render_wifi(frame, effects, assignments, predictions, report, output):
    plots = output / "plots"
    plots.mkdir()
    layouts = {
        "load_response": load_plot(frame, effects, plots, report),
        "outcomes": outcomes_plot(frame, plots, report),
    }
    for name, label, x, y in (
        ("KMeans", "cluster", "pc1", "pc2"),
        ("tSNE", "cluster", "tsne1", "tsne2"),
        ("Agglomerative", "agglomerative_cluster", "pc1", "pc2"),
        ("DBSCAN", "dbscan_cluster", "pc1", "pc2"),
    ):
        layouts[name] = cluster_plot(
            assignments, report["clustering"], plots, report, name, label, x, y
        )
    for coefficients in (False, True):
        layouts[f"regression_{coefficients}"] = regression_plot(
            predictions, report["regression"], plots, report, coefficients=coefficients
        )
    return layouts
