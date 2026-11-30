# Project completion checklist

Repository review: November 29, 2026. The two-Mac Wi-Fi matrix completed
70 trials in ten blocks. The report and presentation now include that measured
evidence. The NucBox and dedicated Ethernet setup remain unverified, so the
original physical Linux policy comparison is still open.

## Completed Wi-Fi collection

The [Wi-Fi reference](../data/reference/mac-wifi-2026-11-28/README.md) records
350,000 measured slots at clean source c2247fa, independent outcome and hash
checks, all eight figure pairs, and unavailable paired-tail estimates where
deadline misses censor the comparison. The full raw bundles remain local.
The earlier partial pilot and sleeping-server preflight failure are retained
separately. No router, route, interface or firewall configuration changed.

The client restarted during trial 66 warmup. We validated and preserved the
first 65 completed bundles byte for byte, kept the interrupted attempt, and
collected only the five missing trials. Block 10 spans the restart. A separate
sensitivity analysis uses the 63 trials in nine uninterrupted blocks and still
withholds paired-tail estimates and regression because of censoring. Absolute
monotonic timestamps from the two client boots must not be compared.

Use [the complete plaintext guide](wifi-setup.txt) to prepare two Macs and repeat
the collection. The ten-second matrix is the roughly 30-minute option. RPC is
available as a separate optional phase. Both the original Linux modes and
the wired MacBook mode remain available.

## Executable paths

The integration preserves the pilot implementation and Jonathan Lloyd's
original analysis commit. Teammate histories remain intact.
Chris Ong's RPC workload now runs through an optional phase in the trial runner.
Its call records and analysis stay separate from foreground RTT. His C++ TCP
prototype is also retained with its original history. Its
build, exact-frame validation, loopback binding, bounded harness, sanitizer
checks, and real-socket regressions are documented in
[the prototype guide](../experiments/cpp_network_testing/README.md).

| Stage | Code and current scope |
|---|---|
| Install | scripts/setup_nucbox.sh installs Ubuntu tools, the local environment, analysis dependencies, and runs checks |
| Inspect | scripts/inspect_hardware.py reads versions, drivers, link state, and module evidence |
| Isolate | src/topology_runtime.py journals owned client/router/server namespaces and cleans them up |
| RPC diagnostics | src/basic_rpc_protocol/rpc_workload.py runs bounded calls through the main trial adapters; src/rpc_validation.py checks their retained records |
| Generate traffic | src/foreground_io.py, src/foreground_tcp.py and src/bulk.py run paced UDP or framed TCP requests and reverse bulk TCP demand |
| Collect | scripts/campaign.py executes the recorded diagnostic schedule with retained attempts and manifests |
| Check and export | scripts/validate_bundle.py and scripts/export_pilot.py verify observations and export outcomes with hashes |
| Analyze | analysis/policy_comparison.py matches block baselines, bootstraps policy comparisons, and reports missing or censored quantities |
| Explore ML | Standardized K-means, Ward and DBSCAN retain PCA/t-SNE views and geometry scores; Ridge/Lasso use nested held-out blocks when at least six blocks exist |
| Observe TCP | src/tcp_observation.py and src/transport.py keep passive ACK candidates and Linux socket counters separate from application outcomes |
| Forecast | Optional shadow ridge models predict future application RTT/timeout cohorts using past events and delayed labels, without changing policy |
| Run together | scripts/run_pipeline.sh selects local simulation, real loopback, namespaces, physical Linux roles, two MacBooks with a Linux router, or native two-Mac Wi-Fi, then runs checked export and analysis |

Use the [NucBox guide](nucbox-setup.md) after first boot. The Mac or the NucBox can launch a configured physical campaign. No physical NIC is selected or reconfigured
by the namespace backend. The namespace option runs a virtual testbed on the NucBox and does not measure
the adapters or cables. The MacBook option needs the dedicated wired links.

The [topology guide](topology-pipeline.md) describes the physical profile,
dedicated-interface guards and rollback. Hosted SSH/veth checks exercise that
code on one disposable Linux kernel. They do not validate the actual equipment.
Local mode produces 48 toy trials and 240,000 slots; those results test software
and remain separate from measured evidence.

## Before the original Linux primary comparison

1. Complete #2 and #3: verify the actual NucBox model, Linux, kernel, qdiscs,
   drivers, access, booking, and inventory. Review the candidate protocol with
   the team and record accepted tool versions and numerical tolerances. For a
   physical three-machine layout, configure the two MacBooks' wired adapters and
   verify physical-interface ownership and rollback on the chosen hardware. The two received
   cables cover the active links; the third requested cable was a spare.
2. Finish #9's measurement timing. The iperf reporting workaround preserves
   warmup and checked receiver totals, but the bulk and foreground windows are
   still separate. Measure and reconcile actual boundaries before using the
   values as synchronized primary comparisons. Do not split bytes proportionally
   across overlapping intervals or relabel these windows as aligned.
3. Finish #6 and #11 calibration on the actual testbed. Verify the effective
   bottleneck, delay placement, offloads, CUBIC/ECN, queue counters, sender
   overhead, and bounded-priority behavior. Hosted run
   [43108538117](https://github.com/srgangaram-swe/networks_project/actions/runs/43108538117)
   retained 2,900 of 80,000 slots as unsent and CAKE goodput below the 90%
   retention target. Investigate and retain these
   results; they cannot be turned into passing targets by selective exclusion.
4. Review readiness for #12 and #13 before primary collection. The explicit
   diagnostic-matrix mode can execute the 280 planned cells, retains up to three
   attempts per cell, and exports bounded batches with a full attempt ledger.
   The matrix is 40 unloaded and 240 loaded runs, with ten paired blocks and
   sixty measured seconds per run. Its 8.4 million measurement slots produce
   47 bounded export batches. This execution support does not resolve timing,
   calibration, or protocol acceptance. All manifests remain diagnostic.
5. Independently review the estimator and plots when the primary schema and
   dataset are frozen. The #14 statistical implementation and exploratory ML
   workflow are tested on diagnostic inputs, including a complete temporary
   280-cell analysis fixture. Clusters or t-SNE separation do not approve the
   dataset, establish causality, or replace the planned policy comparison.

## Finish the course deliverables

The supplied course instructions set presentation submission to December 1,
10:59am, talks on December 1 or 3, and the report to December 8, 11:59pm.
The [deliverables](../deliverables/README.md) include the compiled final report, its TeX
sources and an editable presentation with measured Wi-Fi results and separately
labeled earlier examples. Team review, confirmation of personal details and
rehearsal remain outstanding. The controlled Linux physical comparison remains
separate from the completed Wi-Fi collection. Complete the sensitivity
checks, priority-abuse validation, and independent replication in #15 through
#17. Freeze the dataset and audit claims for #18, including unfavorable outcomes,
timeouts, omitted send slots, and every failed attempt.

Write and review methods, results, and limitations for #19; prepare and rehearse
the presentation and safe demo for #20. Reproduce from a clean checkout and
finish the release/submission checklist for #21 through #23. Integration into
dev, then validated promotions to prod and main, should preserve the source and
evidence ancestry. A failed feasibility target is still a reportable result.

All diagnostic manifests and analysis reports remain ineligible for primary
collection. No issue is complete merely because its code has been pushed.

## Matched call comparison

Experiment C adds 40 accepted physical Wi-Fi phases and 200,000 scheduled calls. It compares TCP carriage with Chris's existing UDP RPC workload at two background settings. The first ten phases were retained unchanged after an iperf3 consistency failure; explicit continuation collected unfinished phases. The failed traffic attempt and a subsequent setup stop remain local, with the interruption disclosed. The revised report and 15-slide talk use the same Experiment A through F labels. The original controlled physical Linux-policy question remains open.
