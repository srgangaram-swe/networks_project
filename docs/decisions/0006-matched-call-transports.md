# 0006: Matched application calls over TCP and UDP

The owner requested a separate TCP comparison against Chris's existing UDP RPC workload. Experiment C implements that request without changing the original Experiment A foreground contract or Chris's default UDP behavior.

Both paths use the existing call encoding, echo state machine and bounded 32-worker scheduler. A call owns a new socket in either path. TCP includes connection setup, retains normal kernel control and adds no application retries. UDP retains its retry budget. The maximum duration matches, while UDP may exhaust its retry count sooner. This remaining difference is part of the result's interpretation.

Ten counterbalanced blocks cross two transports with unloaded and 110 Mb/s reverse background settings. The comparison guide records the exact workload. Completion uses scheduled calls, capacity omissions remain visible and latency describes successful calls only. Ten paired differences support exploratory intervals, not a general transport ranking.

The initial physical collection stopped at phase 11 when iperf3 interval totals disagreed with the final receiver summary. Ten validated phases remain intact. This exposed a retention-order bug: the bulk parser could raise before the raw report was written. We now write the raw report first and test that failure path. The consistency rule remains unchanged.

Explicit continuation requires a fresh output directory. It validates and copies the completed prefix byte for byte, retains the prior ledger and source identities, and runs only unfinished phases. The stopped campaign remains untouched. Source changes and an interruption within a block must be disclosed in the analysis. No automatic retries or selective deletion of unfavorable call outcomes are allowed.

See [the comparison guide](../tcp-rpc-comparison.md) for commands, outputs and limitations. The original controlled queue-policy study remains a separate question.
