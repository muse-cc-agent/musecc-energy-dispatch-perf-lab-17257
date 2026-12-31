# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 20994 / 1302 | 32.394 s | edited 1 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 19173 / 3693 | 78.275 s | edited 3 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 20327 / 58 | 6.81 s | edited 0 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 18958 / 1357 | 31.94 s | edited 3 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 35.862 s | exit 1; Ran 74 tests in 1.829s / FAILED (errors=64) |

## Calibration Summary

- Total API-metered tokens consumed: `79452` input tokens, `6410` output tokens.
- Distinct files modified autonomously by the blind model: `7` (`app/gridguard/canonical.py, app/gridguard/engine.py, app/gridguard/gates.py, app/gridguard/redaction.py, app/gridguard/state.py, app/gridguard/synthetic.py, app/gridguard/validation.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`23744` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 74 tests in 1.829s | FAILED (errors=64)`).
