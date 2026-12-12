# Person 1 Deliverable: Gate-Level Netlist Parser & Structural Feature Extractor

## Role Overview

**Person 1** implements the front-end parsing engine and topological feature extraction pipeline for **Step 1 (25%)** of the EECS 683/783 Gate-Level Security Analysis project:

- Parses arbitrary gate-level structural Verilog (`.v`) netlists with zero hard-coded net names or benchmark assumptions.
- Constructs a bipartite `networkx.DiGraph` cleanly separating **Net nodes** and **Gate nodes**.
- Slices sequential D flip-flop (`dff`) boundaries so combinational depth and PI/PO distance metrics terminate properly at pseudo-primary I/Os and handle global clock trees (`Nearest_PO_Dist = -1`).
- Computes **8 structural features** per net and exports standardized CSV matrices across **7 benchmark netlists** (`validation_10net.v` + 6 ISCAS89 circuits: `s27.v`, `s298.v`, `s382.v`, `s526.v`, `s820.v`, `s1488.v`).

## Directory Structure

```text
person1_package/
├── netlist_graph.py          # Bipartite DiGraph Verilog parser (shared interface for Person 2)
├── structural_features.py    # 8 structural & topological feature algorithms
├── run_person1.py            # CLI batch runner for single files or benchmark folders
├── test_person1.py           # Automated unit test suite against manual ground truth
├── README_Person1.md         # Architecture, edge cases, and team integration guide
├── benchmarks/               # 7 structural Verilog netlists (>= 6 required)
│   ├── validation_10net.v
│   ├── s27.v
│   ├── s298.v
│   ├── s382.v
│   ├── s526.v
│   ├── s820.v
│   └── s1488.v
└── outputs/                  # Generated structural feature CSVs for all 7 benchmarks
    ├── validation_10net_structural.csv
    ├── s27_structural.csv
    ├── s298_structural.csv
    ├── s382_structural.csv
    ├── s526_structural.csv
    ├── s820_structural.csv
    └── s1488_structural.csv
```

## Structural Feature Definitions (8 Features)

1. **`immediate_fanout`**: Out-degree of the net node (`len(G.successors(net))`), representing the number of gate inputs driven by the net.
2. **`immediate_fanin`**: In-degree of the gate driving the net (`0` if the net is a Primary Input or DFF `Q` output).
3. **`Level_2_Fanout`**: Sum of `immediate_fanout` across all nets driven by the immediate load gates of the target net.
4. **`Level_2_Fanin`**: Sum of `immediate_fanin` across all input nets feeding the target net's driver gate.
5. **`Nearest_PI_Dist`**: Shortest directed gate-level distance from any Primary Input or DFF `Q` pseudo-input (`0` for PIs/PPIs).
6. **`Nearest_PO_Dist`**: Shortest directed gate-level distance to any Primary Output or DFF `D` pseudo-output (`0` for POs/PPOs; `-1` for global clock trees).
7. **`Max_Logic_Depth`**: Longest combinational gate path from any PI or DFF `Q` output to the target net (captures deep Trojan trigger trees).
8. **`Rare_Gate_Context`**: Number of trigger-prone gates (`and`, `nand`, `nor`, `xor`) directly driving or loading the net.

## Integration Interface for Person 2 (SCOAP & Custom Features)

Person 2 imports `parse_verilog_netlist` and `build_combinational_dag` directly from `netlist_graph.py` without re-parsing Verilog:

```python
from netlist_graph import parse_verilog_netlist, build_combinational_dag
from structural_features import extract_structural_features

G = parse_verilog_netlist("benchmarks/s382.v")
comb_G, pseudo_pis, pseudo_pos = build_combinational_dag(G)
struct_rows = extract_structural_features(G)
```

## Quick Start Commands

```bash
# Run across all benchmarks in a folder
python run_person1.py --input benchmarks/ --output outputs/

# Run on a single netlist
python run_person1.py --input benchmarks/s27.v --output outputs/s27_structural.csv

# Verify unit tests against manual ground truth
python test_person1.py
```
