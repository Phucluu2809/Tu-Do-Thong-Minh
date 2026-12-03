"""Compatibility imports for the V2 hardware controller."""

from hardware.controllers.gpio import PiHardware, SimulatedHardware

__all__ = ["PiHardware", "SimulatedHardware"]
