# Model trial report

Each attempt ran the full behavior suite in an isolated throwaway copy. Numbers below come from the measured run recorded in reports/model_trial_log.jsonl.

1. baseline_stub: exit 1, 64 tests, 44 failures, 0.233 seconds suite time.
1. partial_signature_omitted: exit 1, 64 tests, 3 failures, 0.852 seconds suite time.
1. reference: exit 0, 64 tests, 0 failures, 0.857 seconds suite time.
1. alt_impl: exit 0, 64 tests, 0 failures, 0.841 seconds suite time.

Reading: the baseline and the partial attempt fail, which shows the suite cannot be passed by accepting orders without signature verification. Replay state, ramp and capacity limits, maintenance and curtailment gates, and audit redaction are all load bearing. Both complete implementations pass, so the contract admits more than one internal design.
