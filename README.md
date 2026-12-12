## DELIVERABLES:

- **Feature CSV files for the required baseline and Trojan-inserted designs**: `data/features/*`
- **Source code for the feature extraction tool**: `extract/`
- **Source code/scripts for the unsupervised detection method**: `detector`
- **Original and adversarially modified Trojan netlist(s)**: `data/evading/*` -> modified, `data/verilog/trojan` - Before/after adversarial feature and detection results**: it is in report, or run modified and non-modified trojans through

## Setup

For python stuff:

```sh
./setup_venv.sh
. .venv/bin/activate
```

## Run

```sh
# Extract a trojan's features
python cli.py data/verilog/non_trojan/s27.v --extract --out /tmp/s27.csv

# test a trojan (in this case design48)
python cli.py data/verilog/trojan/design48.v
```

## Expected results

Top-40% budget:

| Design | Nets | Trojan | Flags | TP | FP | FN | Precision | Recall | FPR | AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| design48 | 307 | 65 | 123 | 57 | 66 | 8 | 0.463 | 0.877 | 0.273 | 0.889 |
| design8 | 113 | 44 | 45 | 31 | 14 | 13 | 0.689 | 0.705 | 0.203 | 0.819 |

COTD baseline on the same SCOAP data: AUC 0.563 (design48), 0.470 (design8).
All 17 features: AUC 0.758 / 0.741.


## Nix (if you dont know what this is dont bother)

```sh
nix-shell --run 'python cli.py data/verilog/trojan/design48.v'
```
