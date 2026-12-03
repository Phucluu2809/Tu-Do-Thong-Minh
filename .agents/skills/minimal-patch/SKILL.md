---
name: minimal-patch
description: Make a focused LockerHub code or documentation change while preserving current API, calibrated hardware settings, and production data.
---

# Minimal Patch

Read `AGENTS.md`, the relevant section of the master spec, and affected code/tests. State the intended behavior and files before editing. Preserve compatibility imports and existing API unless the task explicitly changes them.

Keep state transitions in the service/domain path; keep GPIO calls in the hardware controller and AI inference out of actuation. Do not infer a closed door from a servo angle or use HC-SR04 alone as a close safety interlock. Do not change `.env`, GPIO pin mapping, servo angles, sensor thresholds, Firestore schema, or credentials as a side effect.

Apply the smallest reviewable patch, add a regression test when behavior or a failure mode changes, then run the narrow relevant tests. Update `docs/TASK_STATE.md` with the actual result and remaining risk. Hardware tests require a separate, intentional operator session.
