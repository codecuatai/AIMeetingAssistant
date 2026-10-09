"""Backward-compatible import path for the intelligence module."""

from app.modules.intelligence.evidence import RejectedEvidence, ValidationResult, validate_summary_with

__all__ = ["RejectedEvidence", "ValidationResult", "validate_summary_with"]
