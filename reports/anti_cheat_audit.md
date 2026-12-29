# Anti cheat audit

Scope: the shipped baseline, both solution patches, the behavior
suite, and the verification runners.

Checks performed:

1. The engine contains no network imports, no file reads outside its
   own module, and no references to test files or fixture values.
   tests/test_anti_cheat.py enforces this on every suite run.
2. Decisions depend on signature validity, not on order identifiers.
   The audit test signs a fresh order identifier, confirms acceptance,
   then changes the setpoint without re-signing and confirms a
   bad_signature rejection.
3. The solve container image copies only the application workspace.
   Tests, solution patches, checkpoints, and reports exist only in
   the verify stage, so a solver session has no access to them.
4. Five partial implementations, each missing exactly one guard, are
   rejected by the suite. Measured outcomes are in
   reports/rejection_controls.txt.
5. Mutation testing edits one rule at a time in the reference engine
   and requires the suite to notice. Measured outcomes are in
   reports/mutation_report.json.
6. The isolated model trial runs the baseline, a partial attempt,
   the reference, and the alternative implementation in separate
   throwaway copies. Measured outcomes are in
   reports/model_trial_log.jsonl.
7. Audit output redacts operator identifiers, and the suite asserts
   the raw identifier never appears in audit JSON.
8. All fixtures are synthetic with fixed seeds. No real grid,
   customer, or operator data is present, and the compliance scan in
   reports/compliance_scan.txt records the hygiene sweep.
