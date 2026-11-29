# Native Wi-Fi collection between two Macs

Status: implemented diagnostic path for [issue 45](https://github.com/srgangaram-swe/networks_project/issues/45).

The available equipment is two MacBooks and a home Wi-Fi router. A Linux router
and dedicated Ethernet connections are unavailable for this collection. The
owner selected native macOS so the team can collect real traffic with that
equipment.

## Decision

Add --topology wifi. The client coordinates both endpoints through unprivileged
helpers, with SSH to the server. Helpers inspect the selected Wi-Fi interface
and private peer route, check matching clean source revisions, acquire owned
leases, and run only the existing bounded workloads. They do not change network
configuration. Each native worker prevents idle sleep during its workload.

The design varies requested background demand and TCP flow count. Each block
contains one unloaded baseline and 10, 50 and 110 Mb/s with one and eight flows.
The seeded pilot has two blocks and ten measured seconds per trial. The longer
diagnostic matrix has ten blocks and 30 measured seconds. Foreground UDP/TCP,
the separate RPC phase and application-event shadow forecasts remain available.

An explicit --measurement-seconds option accepts 5 to 30 seconds for a separate
recorded Wi-Fi campaign. Ten seconds per trial without the optional RPC phase
keeps the 70-trial schedule within an approximate 30-minute collection window.
Duration changes retain all ten randomized blocks and require a separate output
directory; they do not replace observations in an earlier campaign.

The measurement kind is macos_wifi and the only policy label is none. The
analyzer validates raw bundles and retained attempt hashes, pairs within blocks,
and reports absolute added p99, delivered goodput, omissions and timeouts.
Intervals require six complete paired blocks. Exploratory clustering and grouped
Ridge/Lasso validation keep their existing sample and leakage checks.

## Consequences and alternatives

This path changes the available research question: it measures contention on
the existing Wi-Fi network. It cannot reproduce Linux FIFO, FQ-CoDel or CAKE
treatments, fixed link capacity, router CPU counters or the planned delay path.
Requested traffic is a pacing target, not delivered throughput. Both endpoints
share wireless airtime with other activity. Bulk and foreground accounting
windows retain the existing alignment limitation.

The wired MacBook/Linux-router and all-Linux paths remain available for the
policy comparison. Loopback still checks real sockets on one computer, and local
mode still tests the analysis with explicitly simulated data. This decision
adds a separate diagnostic design and does not revise those measurement kinds
or approve primary collection under the original protocol.

## Verification and limits

Unit checks cover malformed profiles, peer routes, source mismatch, leases,
partial failure, cancellation and independently validated evidence. Integration
checks use real helper subprocesses, locks, UDP/TCP sockets and RPC calls.
Those loopback checks are labeled software checks. Physical Wi-Fi evidence must
come from two separate Macs, with the endpoint snapshots retained in each run.
Linux and macOS CI run the portable suites and enforce 95% statement and branch
coverage. Analysis checks cover pairing, unavailable estimates, model grouping,
artifact hashes and plot layout. Use the [single-file guide](../wifi-setup.txt)
for setup, collection, backup and recovery.
