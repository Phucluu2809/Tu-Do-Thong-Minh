"""Compatibility imports for the V2 capture service."""

from ai.camera.capture import CAMERA_LOCK, PiCameraPreview
from ai.ocr.qr import LocalQRScanner

__all__ = ["CAMERA_LOCK", "LocalQRScanner", "PiCameraPreview"]
