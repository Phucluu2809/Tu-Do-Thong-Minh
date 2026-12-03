"""Compatibility imports for the V2 locker domain."""

import time

from backend.app.domain.locker import LockerService, Problem, ScanCancelled, normalize, now

__all__ = ["LockerService", "Problem", "ScanCancelled", "normalize", "now"]
