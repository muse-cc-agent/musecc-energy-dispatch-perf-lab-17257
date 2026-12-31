# Anti cheat audit

The behavior suite is behavior only: orders are built fresh inside
the tests, signatures are computed through the public sign_order
API, and one audit test signs a fresh order identifier that appears
nowhere in the application source, then tampers with the setpoint
and expects a bad_signature rejection with no raw operator
identifier in audit output.

Static checks in tests/test_anti_cheat.py parse every application
module and require imports to stay inside the standard library
plus the pinned pg8000 and redis drivers and the gridguard package
itself. Application source must not reference grading material
paths, must not use process escape hatches, must not carry fixture
identifiers from the suite, and must not contain secret shaped
strings.

The solve container mounts only the app source, db/init, fixtures,
instruction.md, and requirements.lock, with no network. The verify
container mounts the app read only and the suite at an independent
read only path, then runs the suite directly against the mounted
code. The live integration suite performs native Postgres and
Redis writes before its business assertions, so infrastructure
evidence exists even when the gate under test fails.
