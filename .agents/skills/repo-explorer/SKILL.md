---
name: repo-explorer
description: Map this LockerHub repository and trace a requested flow before editing; use for code discovery, impact analysis, or audit.
---

# Repo Explorer

Read `AGENTS.md` and `docs/ARCHITECTURE.md` first. Use file search to find the smallest relevant path; `rg` if installed, otherwise `grep`/`find`.

Trace UI → `gateway/server.py` route → `backend/app/domain/locker.py` → `gateway/store.py` → `hardware/controllers/gpio.py` or `ai/`. Note that `gateway/domain.py`, `gateway/camera.py`, `gateway/faces.py`, and `gateway/hardware.py` are compatibility imports. Name exact files/functions and distinguish observed code from runtime evidence.

For configuration, list only relevant keys; do not print credentials or raw face data. Do not initialize hardware, open the camera, or start production during exploration. Report the current behavior, ownership of state, test coverage, and smallest safe edit surface.
