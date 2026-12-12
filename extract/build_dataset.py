"""Extract structural features from every Verilog design and label Trojan nets.

    python extract/build_dataset.py

Non-Trojan netlists -> ``data/features/non_trojan/<design>_structural.csv``.
Trojan netlists     -> ``data/features/trojan/<design>_features.csv`` with a
``Trojan`` column derived from ``data/verilog/trojan/Trojan_info_<design>.txt``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from extract import SECURITY_COLUMNS, feature_frame, parse_verilog_netlist  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STRUCTURAL = [
    "immediate_fanout",
    "immediate_fanin",
    "Level_2_Fanout",
    "Level_2_Fanin",
    "Nearest_PI_Dist",
    "Nearest_PO_Dist",
    "Max_Logic_Depth",
    "Rare_Gate_Context",
]
SECURITY = list(SECURITY_COLUMNS)


def parse_trojan_gates(info_path: Path) -> list[str]:
    """Read gate names between ``TROJAN_GATES`` and ``END_TROJAN_GATES``."""
    gates: list[str] = []
    inside = False
    for raw in info_path.read_text().splitlines():
        line = raw.strip()
        if line == "TROJAN_GATES":
            inside = True
            continue
        if line == "END_TROJAN_GATES":
            break
        if inside and line:
            gates.append(line)
    if not gates:
        raise ValueError(f"no Trojan gates found in {info_path}")
    return gates


def trojan_nets(graph, gates: list[str]) -> tuple[set[str], list[str]]:
    """Return the output nets of Trojan gates plus any gates absent from the graph."""
    nets: set[str] = set()
    missing: list[str] = []
    for gate in gates:
        if gate not in graph:
            missing.append(gate)
            continue
        for successor in graph.successors(gate):
            if graph.nodes[successor].get("kind") == "net":
                nets.add(successor)
    return nets, missing


def extract_design(
    verilog_path: Path,
    info_path: Path | None = None,
) -> pd.DataFrame:
    """Extract structural + Person 2 security features and optionally label Trojan nets."""
    frame = feature_frame(verilog_path)
    if info_path is not None:
        graph = parse_verilog_netlist(str(verilog_path))
        nets, missing = trojan_nets(graph, parse_trojan_gates(info_path))
        if missing:
            raise ValueError(f"{verilog_path.name}: gates not found: {missing}")
        if not nets:
            raise ValueError(f"{verilog_path.name}: Trojan gates drive no nets")
        frame["Trojan"] = frame["Net_Name"].isin(nets).astype(int)

    ordered = ["Net_Name", *STRUCTURAL, *SECURITY]
    if "Trojan" in frame.columns:
        ordered.append("Trojan")
    return frame[ordered]


def build(verilog_root: Path, features_root: Path) -> list[dict]:
    """Regenerate every non-Trojan and Trojan feature CSV."""
    reports: list[dict] = []
    for split in ("non_trojan", "trojan"):
        source_dir = verilog_root / split
        target_dir = features_root / split
        target_dir.mkdir(parents=True, exist_ok=True)
        for verilog_path in sorted(source_dir.glob("*.v")):
            if "testbench" in verilog_path.stem.lower():
                continue
            info_path = None
            suffix = "_structural"
            if split == "trojan":
                info_path = source_dir / f"Trojan_info_{verilog_path.stem}.txt"
                suffix = "_features"
                if not info_path.exists():
                    raise FileNotFoundError(
                        f"{verilog_path.name}: missing {info_path.name}"
                    )
            frame = extract_design(verilog_path, info_path)
            target = target_dir / f"{verilog_path.stem}{suffix}.csv"
            frame.to_csv(target, index=False)
            reports.append(
                {
                    "split": split,
                    "design": verilog_path.stem,
                    "nets": len(frame),
                    "trojan": int(frame["Trojan"].sum()) if "Trojan" in frame else 0,
                    "path": target,
                }
            )
    return reports


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verilog-root", type=Path, default=ROOT / "data/verilog")
    p.add_argument("--features-root", type=Path, default=ROOT / "data/features")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    reports = build(args.verilog_root, args.features_root)
    for row in reports:
        extra = f"  Trojan={row['trojan']}" if row["split"] == "trojan" else ""
        print(
            f"{row['split']:<10} {row['design']:<18} "
            f"nets={row['nets']:<4}{extra}  -> {row['path']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
