# Experiment C: matched TCP and UDP RPC calls

This experiment compares Chris's existing RPC-over-UDP implementation with the same application messages carried over TCP. It does not change the UDP algorithm. The comparison is separate from Experiment A, the 70-trial UDP request study, and Experiment B, the Linux queue-policy pilot.

Each block contains four phases. We run UDP RPC and TCP calls without background traffic, then both with one reverse TCP flow requesting 110 Mb/s. The recorded schedule randomizes the condition order and counterbalances which transport runs first within each condition. Ten blocks produce 40 phases and 20 matched pairs. The requested background rate is not an estimate of Wi-Fi capacity.

| Setting | Both transports |
| --- | --- |
| Measurement | 10 seconds per phase by default |
| Offered calls | 500 per second, 5,000 scheduled per phase |
| Application bytes | 482-byte payload, 512-byte CALL and RESULT, 30-byte ACK |
| Concurrency | 32 workers, one outstanding call per worker |
| Socket lifecycle | Fresh socket for each call |
| Maximum call duration | Two seconds |
| Warmup | None |

UDP RPC retains its 250 ms retry interval and maximum of three retransmissions. It can exhaust that budget before the two-second ceiling. TCP uses the operating system's normal flow control, congestion control and retransmissions, without application retries. The TCP adapter enables TCP_NODELAY and includes connection establishment in call duration. This is a connection-per-call application comparison. A persistent TCP connection would answer a different question.

The worker limit bounds application admission. It is not a congestion-control algorithm. Calls omitted because every worker is busy remain in the scheduled denominator. Successful-call p99 excludes omissions and failed calls, so read it alongside completion and capacity-omission rates. Application retries cannot be compared directly with TCP segment retransmissions, which this experiment does not observe.

## Running the experiment

Use the existing private Wi-Fi profile, with both repository paths pointing to the same clean commit. Keep both Macs plugged in, awake and on the same network. The endpoint helper prevents idle sleep during its owned session. Run these commands from the repository root. Use a new output directory for every collection.

    sh scripts/run_pipeline.sh --topology wifi --profile .local/wifi-profile.json --protocol-comparison --preflight

    sh scripts/run_pipeline.sh --topology wifi --profile .local/wifi-profile.json --protocol-comparison --comparison-blocks 10 --measurement-seconds 10 --authorized-local-network --output runs/tcp-rpc-wifi

A short real-socket check on one computer uses:

    sh scripts/run_pipeline.sh --topology loopback --protocol-comparison --comparison-blocks 2 --measurement-seconds 1 --output runs/tcp-rpc-loopback

The comparison supports Wi-Fi and loopback. Do not combine it with the ordinary transport selector, diagnostic matrix, RPC companion or shadow-forecast flags. It chooses both transports itself. Two to ten blocks and one to thirty measurement seconds are supported. The other pipeline modes retain their existing behavior.

## Evidence and analysis

The output contains the plan, source identity, host checks, attempt ledger and a manifest for every phase. Each phase retains per-call durations and outcomes, omissions, retry counts, RPC responder statistics, queue snapshots and background throughput. A failed phase stops collection and keeps its partial evidence. This mode does not automatically rerun failed phases. After reviewing the failure, explicitly continue into a fresh directory with --resume-comparison pointing to the stopped campaign. The design and schedule must remain identical. Completed phases are copied byte for byte, and the continuation receipt binds their original source and manifest hashes. The failed attempt remains in the original directory. A source change is recorded for later phases and must be considered when interpreting the results.

The analysis directory contains runs.csv, paired-comparisons.csv, report.json, findings.txt and readable comparison plots in PNG, PDF and SVG. Analysis verifies the recorded plan, attempt order, artifact hashes and the call contract before computing results. report.json records the software versions and analysis source hashes. Differences are TCP minus UDP RPC within the same block and load. Completion and omission differences use percentage points, latency uses milliseconds, and bulk goodput uses Mb/s.

With at least six valid pairs, the analyzer resamples whole paired blocks 2,000 times to give exploratory 95% intervals. It never treats individual calls as independent trials. These intervals describe this session, are not corrected for multiple comparisons, and do not establish performance on another network or day. Background and call windows are separately timed. The 32-worker cap, fresh connections and retry policy are part of the measured workload.

## Implementation and checks

Both transports share the bounded scheduler, packet encoding, echo state machine and outcome accounting. The TCP server uses one selector loop with at most 64 live connections, a three-second connection lifetime and a 200,000-frame ceiling. Stream reads and writes handle partial frames. Client I/O checks cancellation and deadlines. The server rejects oversized frames and unexpected peers, closes owned sockets and records errors.

Frame memory is bounded by the 512-byte packet budget per connection. Scheduling retains O(n) call records for n offered calls. The comparison plan and paired statistics use O(b) storage for at most ten blocks, apart from the fixed 2,000 bootstrap draws. Tests cover real sockets, fragmented results, mismatched replies, early closure, deadlines, capacity omissions, cancellation, cleanup, corrupt artifacts and incomplete ledgers.

TCP behavior follows [RFC 9293](https://www.rfc-editor.org/rfc/rfc9293.html). Queue-policy definitions belong to Experiment B and follow [RFC 8290](https://www.rfc-editor.org/rfc/rfc8290.html) and the [CAKE paper](https://doi.org/10.1109/LANMAN.2018.8475045).

For example, after fixing a stopped collection:

    sh scripts/run_pipeline.sh --topology wifi --profile .local/wifi-profile.json --protocol-comparison --comparison-blocks 10 --measurement-seconds 10 --authorized-local-network --resume-comparison runs/tcp-rpc-wifi --output runs/tcp-rpc-wifi-continued

A rejected bulk report is saved before validation so its original interval and end totals remain available for diagnosis. No inconsistent report is accepted or rewritten.

## Rebuild the analysis

After a complete collection, rerun validation and analysis into a new directory:

    .venv/bin/python - <<'PY'
    from pathlib import Path
    from analysis.call_comparison import analyze_comparison
    analyze_comparison(Path('runs/tcp-rpc-next'), Path('runs/tcp-rpc-next/analysis-rebuilt'))
    PY

If a stopped connection retains an endpoint lease, follow the recorded cleanup in section 8 of docs/wifi-setup.txt before continuing. Confirm the previous workload has exited; never delete lease files to force a new attempt.
