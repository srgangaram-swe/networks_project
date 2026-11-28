# Engineering standards

Keep the system small enough that another team member can inspect and reproduce it.

## Code and interfaces

Use narrow, typed interfaces with explicit units and bounded inputs. Separate
parsing, validation, process control, measurement, and analysis. Validate before
opening sockets, allocating large buffers, or changing host state. Errors should
identify the failed operation and preserve useful context without exposing secrets.

Comments explain invariants and non-obvious choices. Avoid silent fallbacks,
unbounded retries, global mutable state, and unnecessary abstractions.
Record protocol and toolchain decisions before they affect multiple components.

Ruff enforces a maximum McCabe complexity of 10; aim for 5 where the function's
responsibility permits it. Split functions around real responsibilities rather
than adding indirection only to reduce a score. The metric describes control
flow, not overall design quality. See the
[Ruff rule](https://docs.astral.sh/ruff/rules/complex-structure/).

## Failure behavior and resource ownership

Validate before mutation. Catch errors at the boundary that can report or
recover from them. Preserve the cause and failed operation. An expected input
error should produce a useful CLI message; an unexpected programming error
should remain visible during development.

Commands use argument arrays without a shell, separate stdout and stderr,
bounded output, and a deadline. Cancellation targets only the launched process
session. Reap children before removing their resources. Keep cleanup failures
in the manifest without erasing the original failure. Never retry a failed
measurement silently.

Run directories are exclusive. Artifact publication uses a temporary file,
fsync, and atomic replacement inside that run's directory. Another run cannot
overwrite existing observations. JSON readers reject duplicate keys, non-finite
values, oversized files, final-component symlinks, and special files. Check
versions, units, schemas, and cross-record invariants separately.

Namespace ownership uses recorded device and inode identities in a private
locked journal. Names alone are not proof of ownership. Cleanup refuses live
processes and replaced resources, preserves the journal on failure, and can be
retried. Host routes and management interfaces are outside the adapter's scope.

## Time and space bounds

These are implementation bounds. Operating-system suspension can delay
scheduling and cleanup, so they are not real-time guarantees.

| Component | Time | Additional memory and limits |
|---|---|---|
| Foreground accounting | O(N log W) deadline maintenance for N requests and W retained deadline entries; O(1) indexed reply lookup | O(N + W + E); at most 90,000 records, 1,024 active requests, 4,096 detailed events, and bounded rate and duration |
| Command output | O(B) for B output bytes | O(B), with a 1 MiB default combined-output cap and 32 MiB absolute cap; every command has a deadline |
| Topology and policy planning | O(1) for the fixed three-role topology | Fixed commands and resources; no arbitrary host-interface input |
| Trial schedule | O(C) for C cells | O(C), at most 10,000 configured cells |
| Candidate command verification | O(C + B) for C fixed planned command bytes and B recorded bytes | O(C + B), with a 64 KiB contract file limit; runs before namespace mutation |
| Hardware inspection | O(N log N) for deterministic ordering of N interfaces, with O(N) reads and 13 bounded command probes | At most 32 interfaces, 256 bytes per sysfs attribute, and 16 KiB per command; each command has a three-second deadline |
| Unloaded hardware setup check | Four sequential bounded namespace trials | Four summary entries; existing workload and subprocess limits apply; no automatic retries |
| Bulk receiver parsing | O(F + I) for F streams and I receiver intervals | At most eight streams and 400 intervals; timestamps, declared durations, and end totals must agree |
| Bundle validation | O(N + E + B) for records, events, and artifact bytes | O(N + E + B); each JSON artifact is at most 32 MiB, with smaller manifest and configuration limits |
| Per-run diagnostic statistics | O(N log N) | O(N); each metric is sorted once within a run |
| Diagnostic export | Sum of per-run validation and summary costs | At most 20 runs and 200,000 exported request rows |
| Diagnostic campaign | O(C + A N) validation and O(C A) scheduling/ledger writes for C cells, A attempts, and N records per attempt | Default 40-cell bound; explicit matrix at most 280 cells and three attempts per cell; 256 KiB plan and 32 MiB progress limits, including escaped diagnostic notes |
| Paired analysis | O(N log N + B R C) for requests N, bootstrap draws B, run rows R, and conditions C | One export's requests at a time; 128 export batches, 400 run rows, 10,000 resamples; missing blocks and invalid ratios never silently removed |
| Exploratory ML | Bounded K-means iterations plus PCA, t-SNE, and O(R^2) silhouette distances | Six features, at most 400 runs, two clusters, ten starts, 100 K-means iterations, 1,000 t-SNE iterations, one numerical thread |
| RPC diagnostics | O(N log N) for bounded call accounting and quantiles | At most 100,000 scheduled library calls, 256 workers, 4,096 server activities and 200,000 received packets; the runner uses 32 workers, 1,024 activities and at most 30,000 calls per phase |
| Local simulation | O(N + R log R) for N generated request slots and bounded per-run sorting | At most eight spawned workers, 160 trials, 120-second collection deadline; default 48 trials and 240,000 slots |
| Passive TCP observation | O(P) for observed packets P | Two million packets, 64 bidirectional flows, 191 aggregate windows; only 160 header bytes read per packet |
| Shadow forecasting | O(W^2 D^2 + N log N) with W bounded windows, D fixed features and bounded cohort RTT sorting | 191 windows, nine features, 1,024 pending requests, 501 RTT values per observed cohort, 300,000 events; separate process and nonblocking 512-byte FIFO records |
| Physical collection | Serial trials with bounded per-command deadlines and O(A) artifact retrieval | At most 280 trial cells, 256 retained workers per role lease, five-second lock deadline, exact interface and namespace ownership checks |
| Extended offline models | O(R^2) distances for Ward/DBSCAN; bounded grouped Ridge/Lasso fits | At most 400 rows, fixed alpha grid, at most five outer and three inner folds, one numerical thread |

Do not substitute offered demand for achieved throughput or an asymptotic bound
for a measurement. Profile before optimizing, state the input size and workload,
and preserve correctness and failure behavior in the comparison.

macOS endpoint checks scan at most 16 KiB per command in O(B) time and auxiliary
space for B output bytes. Each probe has a five-second deadline. Trial and
worker locks wait at most five seconds; workloads have a 180-second deadline,
one MiB output cap, 64 arguments and 8,192 argument bytes. Parallel simulation
does not parallelize traffic on the shared physical bottleneck.

Native Wi-Fi campaigns run serially, with at most 70 trials and exports of at
most 12 trials or 180,000 measured request rows per batch. Endpoint inspection
uses the same bounded probes and workload deadlines as the macOS adapter.
Paired Wi-Fi analysis has at most 70 run summaries, 2,000 bootstrap resamples
per condition, O(R squared) clustering distance costs for R runs, and bounded
grouped regression fits. It retains per-stage wall and process CPU times.

## Verification

The baseline check runs formatting, lint, unit tests, CLI integration tests,
branch coverage, and repository hygiene. Branch coverage must remain at least
95% for both Python core and analysis. A separate check enforces that floor
independently on statements and branches, so a high statement count cannot hide
untested decisions. Coverage is a
floor, not evidence that every case is correct.

Add corruption, timeout, malformed-input, cleanup, and partial-output cases where
they apply. Network integration tests must exercise real sockets or isolated
namespaces and carry hard deadlines. A skipped hardware test must state the
missing resource and link its tracking issue. CI must not relabel that skip as a
successful performance experiment.

Each fixed defect needs a regression case for the behavior that failed. Current
cases include corrupted receiver intervals, duplicate identifiers, child
cancellation after pipe closure, namespace replacement, and partial setup with
cleanup failure. Keep tests bounded and assert outcomes, not only that a function
was called. Do not suppress checks or weaken thresholds to accommodate a change.

Changes involving Rust require formatting, Clippy with warnings denied, and
locked dependency tests. C++ changes require warnings, sanitizer runs where
supported, and a reproducible build. Bash changes require ShellCheck. Introduce
these checks in the same MR as the corresponding component.

## Evidence

Keep raw observations immutable. Include source SHA, resolved configuration,
kernel and tool versions, topology, qdisc statistics, workload seed, timestamps,
units, and run validity. Never overwrite an existing run directory.
Retain failed runs and explain exclusions before interpreting the results.

Generate plots through Seaborn using recorded inputs, with readable units,
sample counts, uncertainty, and an accessible palette. Review rendered figures.
Do not hand-edit plotted values. Fixtures and dry runs must be labeled as such.

A milestone that collects measurements must include a reproducible evidence
figure or table. A setup-only milestone reports verified configuration and test
outcomes, not invented performance data.

## Security and review

Use synthetic traffic only and equipment the team controls. Follow
[the testbed safety rules](security.md). Pin external CI actions by full commit
SHA and give jobs only the permissions they need. Do not expose secrets to MR
code or run untrusted jobs on a lab machine with privileged network access.

Document dependency purpose and licenses; commit lock files. Review advisories
when dependencies change and before release. A clean dependency resolver is not
a vulnerability audit. Keep private notes and credentials outside tracked files.

The optional plotting environment is pinned in requirements-plots.txt from
requirements-plots.in. The core runtime uses the standard library; iperf3 is an
external tool whose version is retained in each bulk report. Review Python
advisories with pip-audit against both requirements files and record the date and
outcome in the MR. Distribution and kernel packages need their own host-specific
review before collection. A successful Python audit does not audit those tools.

The direct tools use MIT (Ruff), Apache-2.0 (coverage.py), and BSD (Seaborn)
licenses. Matplotlib uses its PSF-based license; NumPy and pandas include BSD
terms. Dependencies are installed from their distributions rather than vendored;
preserve their packaged notices when redistributing an environment.

Documentation should describe current behavior, usable commands, errors, and
limits in plain language. Use descriptive names and comments about invariants
or intent rather than narrating obvious statements. Review every figure against
its data and make the environment, units, sample counts, and exclusions visible.
