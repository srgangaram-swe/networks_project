# Course deliverables

Use report.pdf and project-presentation-revised.pptx. The report sources are report.tex, sections, figures and references.bib. The presentation script gives quoted lines, speaker assignments, handoffs and answers to likely questions.

The same experiment labels appear throughout the report and slides:

| ID | Evidence | Purpose |
| --- | --- | --- |
| A | 70 physical Wi-Fi trials | Delay, completion and measured prediction |
| B | 16 Linux namespace trials | FIFO, FQ-CoDel and CAKE policy pilot |
| C | 40 matched physical Wi-Fi call phases | TCP versus Chris's UDP RPC workload |
| D | Four Mac loopback trials | Real socket and RPC checks |
| E | 48 simulated trials | Software and model validation |
| F | Four completed earlier Wi-Fi pilot trials | RPC integration check |

Experiment A retains all 350,000 scheduled foreground slots. Deadline misses prevent a complete paired-tail claim. Its separate prediction study uses all 70 trials and observable targets. Ridge and Lasso beat the global mean but do not improve on the average for the same condition. The client restart affected block 10; the nine-block sensitivity remains separate.

Experiment C adds 200,000 scheduled calls in 40 accepted phases, with ten paired blocks at two background settings. Completion includes capacity omissions in its denominator; successful-call p99 excludes omitted and failed calls. TCP opens a new connection per call. UDP RPC retains Chris's existing retries. Read the comparison as a study of those application paths on this Wi-Fi session.

One inconsistent iperf3 report stopped C at phase 11. The first ten phases were preserved byte for byte, and the explicit continuation collected only unfinished phases. The failed traffic attempt remains in the original local directory. A later setup stop retained its own record; recorded cleanup closed the stale lease before collection continued. Block 3 spans the interruption. Both source revisions, the continuation receipt and the sensitivity calculation remain documented.

## Presentation and rehearsal

The deck has 15 main slides and ten hidden supporting slides. It uses editable charts with embedded numeric workbooks and native tables. The overview identifies each experiment; every slide has an evidence label. The main talk keeps the measured prediction results and the new matched transport comparison. Clustering, exact accounting and sensitivity tables are available during questions.

| Presenter | Main slides | Rehearsal target |
| --- | --- | --- |
| Saif Ryan Gangaram | 1 through 4 | 2 minutes 45 seconds |
| Christopher Ong | 5 through 8 | 3 minutes |
| Jonathan Lloyd | 9 through 11 | 2 minutes 35 seconds |
| Alejandro Magana Guillen | 12 through 15 | 2 minutes 50 seconds |

The total target is 11 minutes 10 seconds; allow about 20 seconds for transitions. Keep the talk within 12 minutes and leave three minutes for questions. Everyone speaks. The script follows this deck's numbering, not the older local slide PDF. A PDF viewer shows hidden supporting slides too, so stop after page 15 when presenting an exported PDF.

All four members are listed as Ph.D. students in Computer Science at UNM. The cover retains the supplied affiliations. The resources slide and report include a concise ChatGPT disclosure. Ten scholarly references remain checked in reference-checks.md; RFC 9293 is an additional technical standard for the transport discussion.

The user's separate Keynote and exported slide PDF remain local and unchanged. Presentation builders and rendering files are not tracked. Use the revised PPTX, not the older reviewed presentation retained in Git history.

## Reproduce and inspect

The [comparison guide](../docs/tcp-rpc-comparison.md) gives the commands for C, including preflight and explicit continuation. The [Wi-Fi setup instructions](../docs/wifi-setup.txt) cover preparing both Macs. [Measured prediction methods](../docs/measured-prediction.md) describe rebuilding A's models.

The reference directories retain reviewed exports, summaries, source identities and manifests. C also includes the admitted-call table and the result excluding interrupted block 3. Complete raw endpoint bundles stay local because they include private machine details. Preserve each collection directory and its backup before changing checkouts.

Compile the report with:

    sh scripts/build_report.sh

The build keeps auxiliary files in .local/report-build and rejects unresolved references or overflowing content. After changing text or figures, inspect the compiled pages. Native PowerPoint charts can be edited through Edit Data. Keep units, dataset labels and source notes with the numbers.

The report and deck are prepared for team review. Rehearse with the actual slides and check any additional instructor guidance before submission. Slides are due December 1 at 10:59am; the final report is due December 8 at 11:59pm.
