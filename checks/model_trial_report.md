# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 20603 / 67 | 6.522 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 18910 / 4320 | 91.03 s | edited 3 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 20123 / 63 | 6.099 s | edited 0 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 18668 / 1446 | 33.774 s | edited 3 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 45.273 s | exit 1; Ran 74 tests in 3.108s / FAILED (failures=3, errors=8) |

## Calibration Summary

- Total API-metered tokens consumed: `78304` input tokens, `5896` output tokens.
- Distinct files modified autonomously by the blind model: `6` (`app/gridguard/canonical.py, app/gridguard/engine.py, app/gridguard/redaction.py, app/gridguard/state.py, app/gridguard/synthetic.py, app/gridguard/validation.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`20939` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 74 tests in 3.108s | FAILED (failures=3, errors=8)`).
