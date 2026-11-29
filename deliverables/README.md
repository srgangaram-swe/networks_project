# Course deliverables

The report and presentation include the November 28 measurements between two
MacBooks over home Wi-Fi. They keep the earlier namespace, loopback and toy
simulation results separate. The Wi-Fi run completed 70 trials and retained
350,000 measured foreground slots. Deadline misses leave the complete paired
p99 comparisons and Ridge/Lasso fits unavailable; the documents state that
limit alongside the observed counts and goodput.

The client restarted during trial 66 warmup. We validated and preserved the
first 65 completed bundles byte for byte, kept the interrupted attempt, and
collected only the five missing trials. Block 10 spans the restart. A separate
sensitivity analysis uses the 63 trials in nine uninterrupted blocks and still
withholds paired-tail estimates and regression because of censoring. Absolute
monotonic timestamps from the two client boots must not be compared.

- report.pdf is the compiled report. report.tex, sections and references.bib
  are its sources. Its measured figure comes from the reviewed Wi-Fi reference.
  The [reference audit](reference-checks.md) checks all eight publications,
  their DOI destinations and the claims they support.
- project-presentation-reviewed.pptx has 12 main slides and five hidden appendix
  slides. Charts, the evidence table and the topology diagram are editable.
  Slides 5 and 7 show measured Wi-Fi results. Slide 6 retains the separate Linux
  namespace comparison, and slide 9 retains the separate loopback/RPC check.
- Appendix slides 13 through 16 show the ten measured runs at 110 Mb/s with
  eight flows, using K-means, t-SNE, Ward and DBSCAN. All six conditions appear
  in the repository gallery. Slide 17 remains a labeled simulation example
  because the measured Wi-Fi regression target is incomplete.
- The eight native charts have embedded editable workbooks. The unchanged
  namespace, loopback and simulation charts retain their original workbook
  bytes. New Wi-Fi workbooks contain the reviewed values, with delay rounded to
  0.001 ms and projection coordinates to six decimal places. Exact analysis
  values remain in the reference CSV tables.
- Presentation builders and rendering files remain local and are not tracked.

## Repeat collection

Follow [the complete plaintext instructions](../docs/wifi-setup.txt). Both Macs
need the same clean revision, a private profile and authenticated SSH. Keep them
plugged in with their lids open. After preflight, the approximately 30-minute
matrix command is:

    caffeinate -i sh scripts/run_pipeline.sh --topology wifi \
      --profile .local/wifi-profile.json --transport udp \
      --shadow-forecast --authorized-local-network --diagnostic-matrix \
      --measurement-seconds 10 --output runs/wifi-next-01

The pipeline retains raw records, validates each bundle, exports the data and
runs the analysis automatically. Use a new output name each time. Add RPC in
a separate pilot if time is limited. Keep UDP/TCP, durations and software
revisions in separate campaigns. No Linux router is needed for Wi-Fi mode.

The [Wi-Fi reference](../data/reference/mac-wifi-2026-11-28/README.md) includes
reviewed exports, figures, exact source and hashes. Raw endpoint bundles stay
local. Back up the complete run directory before moving or changing a checkout.
The [wired MacBook guide](../docs/macos-testbed.md) still documents the optional
Linux-router experiment; its queue-policy claims do not apply to Wi-Fi.

## Update after another experiment

Read status.json, analysis/report.json and analysis/insights.txt. Reconcile the
attempt ledger and outcome counts before changing the documents. Review every
plot at full size. Preserve failures, unavailable estimates and older evidence.

| Content | Pipeline source | Document location |
|---|---|---|
| Condition-level load effects and goodput | analysis/load_comparisons.csv and runs.csv | Report findings and slide 5 |
| On-time, missed-deadline and unsent counts | analysis/runs.csv | Introduction, findings, conclusion and slide 7 |
| Clusters and projections | analysis/run_clusters.csv and report.json | Report model table and slides 13 through 16 |
| Model availability and held-out errors | analysis/report.json and regression_predictions.csv | Findings, slide 8 and the labeled appendix |
| Source, design and versions | plan.json, retained bundles and report.json | Methods, captions and speaker notes |
| Separate RPC outcomes | rpc-analysis/rpc-summary.csv | Companion-workload discussion |

Use PowerPoint's Edit Data command to update the corresponding chart workbook.
Preserve units and series order. Change the evidence label and notes together
with the values. Never relabel a simulated chart as measured. Update the
introduction and conclusion whenever the findings change. Verify any new
references against their published versions.

## Compile and rehearse

With a TeX distribution and the packages listed in report.tex installed, run:

    sh scripts/build_report.sh

Auxiliary files stay in .local/report-build. The script rejects unresolved
citations and overfull content, and CI compiles the same source. Inspect the
resulting PDF after changing text, numbers or figures.

The suggested speaking plan totals ten minutes, leaving room under the
twelve-minute cap. Speaker notes include sources and timing.

| Speaker | Main slides | Suggested time |
|---|---|---|
| Saif Ryan Gangaram | 1 through 3 | 2 minutes 30 seconds |
| Christopher Ong | 4 through 6 | 2 minutes 30 seconds |
| Jonathan Lloyd | 7 through 9 | 2 minutes 30 seconds |
| Alejandro Magana Guillen | 10 through 12 | 2 minutes 30 seconds |

Jonathan's employer is Sandia National Laboratories; his title remains pending
confirmation. Confirm everyone's
program of study and review the final documents with the team. Slides are due
December 1 at 10:59am, with presentations December 1 or 3. The final report is
due December 8 at 11:59pm. Rehearsal and the instructor's complete submission
checklist remain team responsibilities.
