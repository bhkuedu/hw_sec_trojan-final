from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.preprocessing import RobustScaler, StandardScaler

NET = "Net_Name"

FEATURES: tuple[str, ...] = (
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
    "CO_Unobservable",
    "Signal_Prob_1",
    "Rarity_Score",
    "Rare_Fanin_Count",
    "Reconvergence_Index",
    "CC_Skew",
)

# The extractor computes every feature above; the shipped detector consumes only
# the subset that survived the selection study.  Keeping the list separate means
# a CSV can still carry all 17 columns (and an ablation can restore them).
DETECTOR_FEATURES: tuple[str, ...] = (
    "Max_Logic_Depth",
    "CC0",
    "CO",
)


@dataclass
class Prepared:
    X: np.ndarray
    names: list[str]
    net_names: np.ndarray


def load_csv(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(path)


def prepare(
    frame: pd.DataFrame,
    *,
    features: tuple[str, ...] | list[str] = FEATURES,
    scaler: str | None = None,
) -> Prepared:
    features = _validate(frame, features)
    X = frame[features].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)

    if not np.isfinite(X).all():
        medians = np.nanmedian(X, axis=0)
        medians[~np.isfinite(medians)] = 0.0
        rows, columns = np.where(~np.isfinite(X))
        X[rows, columns] = medians[columns]

    if scaler == "robust":
        X = RobustScaler().fit_transform(X)
    elif scaler == "standard":
        X = StandardScaler().fit_transform(X)
    elif scaler is not None:
        raise ValueError("scaler must be 'robust', 'standard', or None")

    return Prepared(
        X=np.asarray(X, dtype=float),
        names=list(features),
        net_names=frame[NET].astype(str).to_numpy(),
    )


def _validate(frame: pd.DataFrame, features: tuple[str, ...] | list[str]) -> list[str]:
    if NET not in frame.columns:
        raise ValueError(f"Missing required column {NET!r}")
    features = list(features)
    missing = [feature for feature in features if feature not in frame.columns]
    if missing:
        raise ValueError(f"Missing feature columns: {missing}")
    if frame[NET].duplicated().any():
        raise ValueError("Duplicate Net_Name values; run one design at a time.")
    return features
