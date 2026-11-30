"""Trial points and pairing make success-conditioned latency visible beside completion."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


def plot_comparison(rows, output):
    data = pd.DataFrame(rows)
    sns.set_theme(style="whitegrid", context="talk")
    colors = {"udp": "#007C83", "tcp": "#BA0C2F"}
    metrics = [
        ("completion_percent", "Completed / scheduled (%)"),
        ("capacity_percent", "Omitted for worker capacity (%)"),
        ("successful_p99_ms", "Successful-call p99 (ms)"),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(15, 8), layout="constrained")
    for row_index, rate in enumerate((0, 110)):
        subset = data[data.requested_mbps == rate]
        for col, (metric, label) in enumerate(metrics):
            ax = axes[row_index, col]
            for block, pair in subset.groupby("block"):
                pair = pair.set_index("transport").reindex(["udp", "tcp"])
                offset = (block - (len(subset) / 4 + 0.5)) * 0.012
                ax.plot([offset, 1 + offset], pair[metric], color="#969696", alpha=0.5, lw=1)
                for x, transport in enumerate(("udp", "tcp")):
                    ax.scatter(
                        x + offset,
                        pair.loc[transport, metric],
                        color=colors[transport],
                        s=45,
                        zorder=3,
                    )
            ax.set_xticks([0, 1], ["UDP RPC", "TCP calls"])
            ax.set_ylabel(label)
            ax.set_xlim(-0.3, 1.3)
            ax.set_title("Unloaded" if rate == 0 else "110 Mb/s background, one flow")
            if metric == "completion_percent":
                ax.set_ylim(0, 103)
            else:
                ax.set_ylim(bottom=0)
    fig.suptitle(
        f"Experiment C: matched application calls ({rows[0]['topology']})\n"
        "Each point is one phase; connecting lines identify the same recorded block.",
        fontsize=19,
    )
    for extension in ("png", "pdf", "svg"):
        fig.savefig(output / f"protocol-comparison.{extension}", dpi=180)
    plt.close(fig)
