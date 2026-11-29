# Measured traffic between two Macs over Wi-Fi

On November 28 we completed 70 trials through the home Wi-Fi router at clean
source c2247fad73d1b385c21dc541f642eaf93ef35e5a. Ten randomized blocks each
contain an unloaded baseline and 10, 50 and 110 Mb/s requested background TCP
with one and eight flows. Both endpoints used native macOS. The router and
network configuration stayed unchanged.

The client restarted during trial 66 warmup. We validated and preserved the
first 65 completed bundles byte for byte, kept the interrupted attempt, and
collected only the five missing trials. Block 10 spans the restart. A separate
sensitivity analysis uses the 63 trials in nine uninterrupted blocks and still
withholds paired-tail estimates and regression because of censoring. Absolute
monotonic timestamps from the two client boots must not be compared.

Each trial has two warmup seconds, ten measured seconds and two drain seconds.
The foreground schedules 500 UDP requests per second with a one-second reply
deadline. All 350,000 measured slots are retained: 341,749 on time,
7,848 deadline misses including late replies, and
403 unsent slots. Miss rate below uses sent requests as its
denominator; unsent count refers to scheduled work.

| Requested Mb/s | TCP flows | Mean goodput Mb/s | Mean on-time p99 ms | Deadline miss rate | Unsent slots | Censored runs |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0.000 | 153.756 | 3.779% | 65 | 9/10 |
| 10 | 1 | 9.910 | 305.721 | 4.113% | 41 | 10/10 |
| 10 | 8 | 10.068 | 191.842 | 4.309% | 13 | 10/10 |
| 50 | 1 | 49.940 | 76.342 | 0.923% | 48 | 3/10 |
| 50 | 8 | 50.311 | 104.177 | 0.987% | 55 | 5/10 |
| 110 | 1 | 110.001 | 58.547 | 0.694% | 156 | 0/10 |
| 110 | 8 | 110.048 | 82.893 | 0.904% | 25 | 3/10 |

Goodput and p99 are means of per-run values. The p99 column includes only
on-time replies and is conditional on completion. 40 runs
have more than 1% deadline misses. All six complete paired added-p99 estimates
are unavailable because at least one loaded run or its matching baseline is
censored. The analysis also withholds Ridge/Lasso fits with missing targets.
No block or noise point is silently discarded.

Requested traffic is a pacing target, not measured link capacity. The two Macs
share wireless airtime. Household activity, radio scheduling and endpoint
scheduling are possible influences, but these records do not isolate them.
Bulk receiver and foreground accounting windows are separately measured.
There are no controlled FIFO/FQ-CoDel/CAKE treatments or router queue counters.

## Figures

Each point or trial-level statistic comes from the retained export. K-means,
Ward and DBSCAN fit six standardized features separately within each loaded
condition, with ten runs per fit. t-SNE is a visualization. These small
exploratory fits do not establish distinct network regimes or causal effects.

![Recorded outcomes and conditional on-time tails](analysis/plots/outcomes_and_tails.png)

![Paired tail availability and delivered background traffic](analysis/plots/load_response.png)

![K-means groups in PCA space for every loaded condition](analysis/plots/clusters_kmeans.png)

![The same runs in seeded t-SNE space](analysis/plots/clusters_tsne.png)

![Ward agglomerative groups for every loaded condition](analysis/plots/clusters_agglomerative.png)

![DBSCAN groups with noise points retained](analysis/plots/clusters_dbscan.png)

![Ridge and Lasso availability on the measured data](analysis/plots/regression_predictions.png)

![Coefficient availability when paired targets are missing](analysis/plots/regression_coefficients.png)

## Retained evidence and reproducibility

- export contains six bounded batches, the 70 completed attempts and all
  350,000 request rows. recovery-info.json separately records the interrupted
  attempt. Each requests.csv.gz decompresses to the exact original
  CSV bytes whose SHA-256 appears in the batch's provenance.json. Summary CSV
  and provenance files retain their original bytes.
- analysis contains every run summary, matched baseline, condition result,
  cluster coordinate, figure and model status. Its manifest hashes
  every output, and report.json records analysis source, module hashes, versions,
  settings and stage timings.
- review.json records independent count, nearest-rank p99, source, endpoint
  separation, artifact-hash and forecast-timestamp checks. published-files.json
  hashes the public reference after review.
- Original raw bundles remain in the local run directory. The public reference
  omits private endpoint snapshots, profiles and SSH material. Exported request
  rows are synthetic workload timing and outcomes, without addresses or payloads.

The request CSV files allow an independent recount and percentile calculation.
Full bundle validation needs the retained private raw directory. To rerun its
analysis into a new output, from the matching checkout:

    .venv/bin/python -m analysis.wifi_report RUN_DIRECTORY \
      --output RUN_DIRECTORY/analysis-review

For a new collection, follow [the complete plaintext guide](../../../docs/wifi-setup.txt).
New measurements will differ. Keep new sources, transports and durations in
separate campaigns, and preserve their failed attempts.

## Earlier unsuccessful starts

The first Wi-Fi pilot at source 63a9a74 completed four trials before a forecast
service failed during the fifth. Its raw timestamps exposed 501 sends within
one observed second, a valid consequence of jitter crossing a window boundary.
The nominal-500 assumption was corrected, regression tests cover 501 and 502,
and bounded service stderr is now retained. The original failure did not
retain that stderr, so the boundary defect is consistent with the failure
rather than a recovered original error trace.

A later launch stopped at preflight because the server was asleep. It generated
no trial traffic. Both campaign directories remain local and separate from
this complete 70-trial matrix. The four completed pilot trials also retain
separate RPC call evidence. They are not pooled with this dataset or used as
replacement observations.

## Restart recovery and sensitivity check

recovery-info.json binds the original plan and progress ledger to the preserved
65 bundles and the five new completions. There were 71 attempted trial executions
for 70 completed design cells, including the interrupted warmup. The original
partial directory remains local. Recovery used the existing checked trial
runner with a recorded local recovery driver; the standard launcher does not
claim automatic resume support.

analysis-uninterrupted-blocks contains the separate 63-trial sensitivity result.
The full matrix remains the main descriptive dataset. review.json records the
independent outcome calculation and byte-for-byte preservation checks.

pilot-rpc contains a separately labeled analysis of the four completed RPC
phases from the earlier partial pilot at source 63a9a74. It retains 20,000
scheduled calls, 19,528 completions, 472 worker-capacity omissions and 51 client
retransmissions. No call timed out. These records do not replace foreground
observations or enter the 70-trial comparisons.

The published plots were regenerated at clean analysis source 0533016 to explain
unavailable estimates more clearly. All numerical CSV tables match the original
c2247fa analysis byte for byte. The original analysis remains in the local run.
