# Experiment C: matched TCP and UDP RPC calls

This reference contains 40 accepted physical Wi-Fi phases in ten paired blocks. Each block has TCP calls and Chris's UDP RPC calls at unloaded and 110 Mb/s background demand with one flow. Each ten-second phase schedules 5,000 calls. Completion includes capacity omissions in its denominator. Successful-call latency excludes failed and omitted calls.

Both implementations use the same 482-byte payload, CALL/RESULT/ACK messages and 32-worker scheduler. Both create a socket per call. TCP includes connection setup and uses its normal kernel control. UDP retains its 250 ms retry interval and maximum of three retransmissions. The two-second ceiling matches, but UDP can exhaust its retry budget sooner. This is an application comparison on one network session.

## Files

- runs.csv contains every accepted phase summary and its recorded block.
- admitted-calls.csv.gz contains the admitted calls, including unsuccessful outcomes. Omitted slots are retained as counts in runs.csv because the scheduler does not keep per-slot identifiers for them.
- paired-comparisons.csv gives TCP minus UDP RPC by load, with exploratory block-bootstrap intervals. Completion and capacity differences use percentage points; latency uses milliseconds and bulk goodput uses Mb/s.
- without-interrupted-block.csv repeats the mean differences after excluding block 3.
- failed-attempts.csv accounts for the rejected traffic attempt and a later setup stop. Neither contributes to the valid pairs.
- report.json records input hashes, source identities, settings, paired results and analysis versions. protocol-comparison files plot every accepted phase.
- analysis-manifest.json retains the original analyzer's output hashes. publication-manifest.json covers the published files, including the compressed call table and failure ledger.

## Interruption and provenance

The first ten accepted phases used source 08fbb66. At phase 11, iperf3 interval totals disagreed with its final receiver summary, and collection stopped. The runner retained the call records and error but had not yet written the raw bulk report. Source 00de18f fixes that retention order and adds explicit continuation; it does not change the call workload or bulk consistency rule.

A first continuation stopped during setup because the old server lease remained active. After verifying that its workload had exited, we closed that exact lease through the cleanup helper. A second continuation copied the ten validated phases byte for byte and collected phases 11 through 40. The original failed directories remain intact. Block 3 spans the interruption, which is why the nine-block sensitivity is supplied.

The completed campaign is runs/tcp-rpc-wifi-20261129-continued-02 in the collection checkout. The two earlier directories retain failed evidence. Complete raw bundles include private endpoint details and stay local. This publication omits addresses, account names and host identifiers.

## Interpretation and reproduction

The comparison guide at docs/tcp-rpc-comparison.md documents collection and raw-bundle reanalysis. That path verifies the attempt ledger, manifests and contract before computing results. With the retained raw campaign available, use a fresh analysis directory. The published phase table also lets a reader recompute paired differences without private endpoint information.

Ten blocks from one session do not establish behavior on another day or network. The background and call windows are separately timed. Bootstrap intervals resample paired blocks, use 2,000 draws and are not adjusted for multiple comparisons. TCP application retries are zero by design; segment retransmissions were not observed. Persistent TCP sessions and a different offered rate would be separate experiments.
