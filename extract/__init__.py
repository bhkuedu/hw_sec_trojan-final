"""Person 1's parser plus structural and SCOAP feature extraction."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .netlist_graph import build_combinational_dag, parse_verilog_netlist
from .scoap import CAP, scoap_values
from .security_features import SECURITY_COLUMNS, compute_security_features
from .structural_features import extract_structural_features

__all__ = [
    "CAP",
    "SECURITY_COLUMNS",
    "build_combinational_dag",
    "compute_security_features",
    "parse_verilog_netlist",
    "extract_structural_features",
    "scoap_values",
    "structural_frame",
    "feature_frame",
]


def structural_frame(verilog_path: str | Path) -> pd.DataFrame:
    """Return Person 1's 8 structural features for every net."""
    graph = parse_verilog_netlist(str(verilog_path))
    return pd.DataFrame(extract_structural_features(graph))


def feature_frame(verilog_path: str | Path) -> pd.DataFrame:
    """Return structural features plus Person 2's SCOAP/security features."""
    graph = parse_verilog_netlist(str(verilog_path))
    frame = pd.DataFrame(extract_structural_features(graph))
    security = pd.DataFrame(compute_security_features(graph, str(verilog_path)))
    return frame.merge(security, on="Net_Name", how="left")
