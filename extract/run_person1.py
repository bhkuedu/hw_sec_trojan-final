import argparse
import csv
import time
from pathlib import Path

from . import feature_frame
from .netlist_graph import parse_verilog_netlist

CSV_COLUMNS = [
    "Net_Name",
    "immediate_fanout",
    "immediate_fanin",
    "Level_2_Fanout",
    "Level_2_Fanin",
    "Nearest_PI_Dist",
    "Nearest_PO_Dist",
    "Max_Logic_Depth",
    "Rare_Gate_Context",
    "CC0",
    "CC1",
    "CO",
]


def process_single_netlist(v_path: Path, out_csv_path: Path) -> dict:
    t0 = time.perf_counter()
    G = parse_verilog_netlist(str(v_path))
    rows = feature_frame(v_path).to_dict("records")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    out_csv_path.parent.mkdir(parents=True, exist_ok=True)
    with out_csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    return {
        "benchmark": v_path.name,
        "pis": len(G.graph["pis"]),
        "pos": len(G.graph["pos"]),
        "gates": len(G.graph["gates"]),
        "dffs": len(G.graph["dffs"]),
        "nets": len(G.graph["nets"]),
        "runtime_ms": round(elapsed_ms, 2),
        "csv_path": str(out_csv_path),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Person 1: Gate-Level Structural Verilog Feature Extractor"
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        help="Path to a .v file or a directory containing .v benchmark files",
    )
    parser.add_argument(
        "--output",
        "-o",
        required=True,
        help="Path to output .csv file (if single input) or output directory (if batch input)",
    )
    args = parser.parse_args()

    in_path = Path(args.input)
    out_path = Path(args.output)

    if in_path.is_file():
        target_csv = (
            out_path
            if out_path.suffix.lower() == ".csv"
            else out_path / f"{in_path.stem}_structural.csv"
        )
        stats = [process_single_netlist(in_path, target_csv)]
    elif in_path.is_dir():
        v_files = sorted(in_path.glob("*.v"))
        if not v_files:
            raise FileNotFoundError(f"No .v files found in {in_path}")
        stats = []
        for vf in v_files:
            target_csv = out_path / f"{vf.stem}_structural.csv"
            stats.append(process_single_netlist(vf, target_csv))
    else:
        raise FileNotFoundError(f"Input path does not exist: {in_path}")

    print(
        f"{'Benchmark':<18} {'PIs':>5} {'POs':>5} {'Gates':>7} {'DFFs':>6} {'Nets':>7} {'Time(ms)':>10}"
    )
    print("-" * 64)
    for s in stats:
        print(
            f"{s['benchmark']:<18} {s['pis']:>5} {s['pos']:>5} "
            f"{s['gates']:>7} {s['dffs']:>6} {s['nets']:>7} {s['runtime_ms']:>10.2f}"
        )


if __name__ == "__main__":
    main()
