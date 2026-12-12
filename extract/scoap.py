"""Compatibility wrapper around Person 2's SCOAP implementation."""

from __future__ import annotations

from .security_features import INF_CAP as CAP
from .security_features import scoap_values

__all__ = ["CAP", "scoap_values"]
