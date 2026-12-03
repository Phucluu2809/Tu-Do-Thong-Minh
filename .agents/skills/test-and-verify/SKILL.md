---
name: test-and-verify
description: Verify a LockerHub change with the relevant software tests and report exactly what was and was not exercised.
---

# Test and Verify

Start with the smallest test covering the changed behavior. The software suite is `.venv/bin/python -m pytest -q tests`; `pytest.ini` excludes interactive scripts in `tools/`. Set `APP_MODE=demo` for any demo server run because the local `.env` can select production.

Check success and failure paths relevant to the patch: duplicate/invalid orders, held ngăn, sensor unknown, failed face match, command failure, or restart as applicable. Avoid running `tools/test_*.py`, `APP_MODE=hardware`/`production`, or opening the USB camera without the operator at the tủ.

Report command, exit status, pass/fail count, warnings, and whether GPIO/camera/Firestore were mocked or real. A stored XML log or earlier run is historical evidence, not a fresh PASS. Update `docs/TASK_STATE.md` only with results actually observed.
