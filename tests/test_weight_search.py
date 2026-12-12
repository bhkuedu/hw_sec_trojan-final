from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests.weight_search import operating_point, simplex_weights, sort_rows

ROOT = Path(__file__).resolve().parents[1]
TOY = ROOT / "tests/data/toy_design8_features.csv"


def _run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "tests/weight_search.py"), *map(str, args)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def test_simplex_weights_count_and_sum() -> None:
    for parts in (1, 2, 3):
        weights = simplex_weights(parts, 0.25)
        assert all(abs(sum(row) - 1.0) < 1e-9 for row in weights)
        assert all(len(row) == parts for row in weights)
    assert len(simplex_weights(2, 0.5)) == 3


def test_simplex_weights_rejects_non_divisor_step() -> None:
    with pytest.raises(ValueError, match="divide 1.0"):
        simplex_weights(2, 0.3)


def test_operating_point_reaches_target_with_minimal_flags() -> None:
    truth = np.array([1, 1, 0, 0, 0, 0])
    scores = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4])
    point = operating_point(scores, truth, 0.5)
    assert point["flags"] == 1
    assert point["tpr"] == pytest.approx(0.5)
    assert point["fpr"] == pytest.approx(0.0)
    assert point["precision"] == pytest.approx(1.0)


def test_operating_point_handles_zero_target() -> None:
    truth = np.array([1, 0, 1, 0])
    point = operating_point(np.array([4.0, 3.0, 2.0, 1.0]), truth, 0.0)
    assert point["flags"] == 0
    assert point["tpr"] == 0.0
    assert np.isfinite(point["auc"])


def test_sort_rows_precision_uses_worst_design() -> None:
    def row(name: str, p48: float, p8: float) -> dict:
        return {
            "weights": name,
            "max_fpr": 0.1,
            "mean_fpr": 0.1,
            "min_precision": min(p48, p8),
            "mean_precision": (p48 + p8) / 2,
            "min_auc": 0.7,
            "d48": {"precision": p48},
            "d8": {"precision": p8},
        }

    rows = [row("low", 0.30, 0.30), row("high", 0.60, 0.50), row("mid", 0.55, 0.52)]
    sort_rows(rows, "precision")
    assert [item["weights"] for item in rows] == ["mid", "high", "low"]


def test_cli_feature_subset_restricts_features() -> None:
    proc = _run(
        "--features",
        TOY,
        "--step",
        "0.5",
        "--sizes",
        "1",
        "--detectors",
        "kmeans",
        "--scalings",
        "raw",
        "--feature-subset",
        "Max_Logic_Depth,CC1",
        "--width",
        "200",
    )
    assert proc.returncode == 0, proc.stderr
    assert "2 features" in proc.stdout


def test_cli_rejects_unknown_feature_subset() -> None:
    proc = _run(
        "--features",
        TOY,
        "--feature-subset",
        "Not_A_Feature",
        "--sizes",
        "1",
        "--detectors",
        "kmeans",
        "--scalings",
        "raw",
    )
    assert proc.returncode == 2
    assert "unknown features" in proc.stderr


def test_cli_sweeps_scalings_and_compares_cotd() -> None:
    proc = _run(
        "--step",
        "0.5",
        "--sizes",
        "1,2",
        "--top",
        "5",
        "--detectors",
        "kmeans,iforest",
        "--scalings",
        "raw,standard",
        "--width",
        "200",
    )
    assert proc.returncode == 0, proc.stderr
    assert "COTD design48 native" in proc.stdout
    assert "COTD design8 @target" in proc.stdout
    assert "single-detector scaling sweep" in proc.stdout
    assert "kmeans(raw)" in proc.stdout
    assert "kmeans(std)" in proc.stdout


def test_cli_drops_affine_invariant_iforest_duplicates() -> None:
    proc = _run(
        "--step",
        "0.5",
        "--sizes",
        "1",
        "--top",
        "5",
        "--detectors",
        "iforest",
        "--scalings",
        "raw,standard",
        "--width",
        "200",
    )
    assert proc.returncode == 0, proc.stderr
    assert "equivalent scorers dropped: iforest(std)" in proc.stdout


def test_cli_single_design_features_path_and_csv(tmp_path: Path) -> None:
    out = tmp_path / "sweep.csv"
    proc = _run(
        "--features",
        TOY,
        "--step",
        "0.5",
        "--sizes",
        "1,2",
        "--detectors",
        "kmeans,knn",
        "--scalings",
        "raw",
        "--csv",
        out,
        "--width",
        "200",
    )
    assert proc.returncode == 0, proc.stderr
    frame = pd.read_csv(out)
    assert len(frame) > 0
    assert "max_fpr" in frame.columns
    assert "toy_design8_tpr" in frame.columns
