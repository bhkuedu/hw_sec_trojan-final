# SCOAP & security features

## API

```python
from extract import feature_frame, structural_frame

struct = structural_frame("data/verilog/non_trojan/s27.v")   # 8 structural columns
full = feature_frame("data/verilog/non_trojan/s27.v")        # 8 + 9 Person 2 columns
```

Person 2 columns:

| Column                | Meaning                                                  |
| --------------------- | -------------------------------------------------------- |
| `CC0`, `CC1`          | SCOAP cost to force the net to 0 / 1                     |
| `CO`                  | SCOAP cost to observe the net; `9999` means unobservable |
| `CO_Unobservable`     | 1 when no path to a PO / DFF D exists                    |
| `Signal_Prob_1`       | P(net = 1) under uniform random PIs and DFF states       |
| `Rarity_Score`        | `-log2` of the rarer value's probability                 |
| `Rare_Fanin_Count`    | rare inputs on the driving gate                          |
| `Reconvergence_Index` | shared fraction of the driver gate's input cones         |
| `CC_Skew`             | `log2((CC1+1)/(CC0+1))`                                  |

`CO` uses `9999` instead of infinity so CSVs stay numeric. Use
`CO_Unobservable` for the clean signal, or clip/log `CO` before scaling.

## Regeneration

```bash
python extract/build_dataset.py
```

Trojan designs also get a `Trojan` column from
`data/verilog/trojan/Trojan_info_<design>.txt`.
