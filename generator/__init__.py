"""Synthetic Arabic invoice generator (PDF + ground truth JSON)."""

from .make_dataset import build_invoice, generate_dataset

__all__ = ["build_invoice", "generate_dataset"]
