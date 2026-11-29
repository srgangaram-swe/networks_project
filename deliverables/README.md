# Course deliverables

The report and presentation include the November 28 measurements between two
MacBooks over home Wi-Fi. They keep the earlier namespace, loopback and toy
simulation results separate. The Wi-Fi run completed 70 trials and retained
350,000 measured foreground slots. Deadline misses leave the complete paired
p99 comparisons unavailable. A separate post hoc analysis predicts three
observable outcomes from all 70 trials. Ridge and Lasso beat the global mean,
but neither improves on the average for the same rate and flow condition.

The client restarted during trial 66 warmup. We validated and preserved the
first 65 completed bundles byte for byte, kept the interrupted attempt, and
collected only the five missing trials. Block 10 spans the restart. A separate
sensitivity analysis uses the 63 trials in nine uninterrupted blocks and still
withholds paired-tail estimates and regression because of censoring. Absolute
monotonic timestamps from the two client boots must not be compared.

- report.pdf is the compiled report. report.tex, sections, figures and
  references.bib are its sources. Figures show all 70 trial outcomes, measured
  prediction errors, four clustering views and separate toy-data checks.
  The [reference audit](reference-checks.md) checks ten scholarly publications.
- project-presentation-revised.pptx is the current presentation, with 13 main
  slides and eight hidden supporting slides. Main slides 7 through 9 explain
  prediction targets, measured Ridge/Lasso errors and all 70 held-out predictions.
  Slide 10 shows t-SNE and DBSCAN. K-means, Ward, the toy regression and complete
  trial tables remain in supporting slides.
- Native charts have editable embedded workbooks. Their snapshots use twelve
  significant digits; the source CSV tables retain full precision. Tables and
  the topology diagram are editable. Supporting slides retain exact accounting,
  clustering scores, RPC checks and sensitivity comparisons.
- The resources slide and report include a concise ChatGPT disclosure. The
  report has a four-part reflection on use, verification, limitations and
  responsibility. The supplied template refers to four questions but does not
  contain their wording; check any additional instructor guidance before submission.
- The separate user-edited Keynote file and slide PDF remain local and unchanged.
  Presentation builders and rendering files are not tracked. The older reviewed
  presentation in Git is retained for history; use the revised file for this version.

[Measured prediction methods](../docs/measured-prediction.md) give the exact
rebuild command. The [published results](../data/reference/mac-wifi-prediction-2026-11-29/README.md)
include every prediction, the full split membership, metrics and figures.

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
| On-time, missed-deadline and unsent counts | analysis/runs.csv | Introduction, findings, conclusion and slides 4, 5 and 15 |
| Clusters and projections | analysis/run_clusters.csv and report.json | Report model table and figure, slides 10, 16 and 18 |
| Model availability and held-out errors | analysis/report.json and regression_predictions.csv | Measured prediction findings and slides 7 through 9; toy check on slide 19 |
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

The suggested speaking plan totals ten minutes and ten seconds, leaving room under the
twelve-minute cap. Speaker notes include sources and timing.

| Speaker | Main slides | Suggested time |
|---|---|---|
| Saif Ryan Gangaram | 1 through 3 | 2 minutes 10 seconds |
| Christopher Ong | 4 through 6 | 2 minutes 40 seconds |
| Jonathan Lloyd | 7 through 9 | 2 minutes 35 seconds |
| Alejandro Magana Guillen | 10 through 13 | 2 minutes 45 seconds |

The cover retains the affiliations in the locally edited presentation, including
Jonathan's Scientist role at Sandia National Laboratories. All four members are
listed as Ph.D. students in Computer Science at UNM. Review the final documents
with the team. Slides are due
December 1 at 10:59am, with presentations December 1 or 3. The final report is
due December 8 at 11:59pm. Rehearsal and the instructor's complete submission
checklist remain team responsibilities.
