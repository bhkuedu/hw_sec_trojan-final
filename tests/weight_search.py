from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.covariance import EllipticEnvelope, MinCovDet
from sklearn.decomposition import PCA
from sklearn.metrics import roc_auc_score
from sklearn.mixture import GaussianMixture
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import MinMaxScaler, QuantileTransformer, StandardScaler
from sklearn.svm import OneClassSVM

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from detector.detect import (
    kmeans_distance_scores,
    knn_distance_scores,
)
from detector.preprocess import FEATURES, prepare
from detector.stats import format_table, terminal_width
from tests.baselines import COTD_FEATURES, cotd, isolation_forest, lof

ROOT = Path(__file__).resolve().parents[1]
LABEL_COLUMNS = ("Trojan", "Label", "Is_Trojan", "label", "trojan")
SCALING_TAGS = {
    "raw": "raw",
    "standard": "std",
    "robust": "rob",
    "minmax": "mm",
    "quantile": "qt",
}


def _standardized(X: np.ndarray) -> np.ndarray:
    return StandardScaler().fit_transform(X)


def _kmeans_scores(X: np.ndarray) -> np.ndarray:
    return kmeans_distance_scores(X).scores


def _knn_scores(X: np.ndarray) -> np.ndarray:
    return knn_distance_scores(X).scores


def _iforest_scores(X: np.ndarray) -> np.ndarray:
    return isolation_forest(X).scores


def _lof_scores(X: np.ndarray) -> np.ndarray:
    return lof(X).scores


def _gmm_scores(X: np.ndarray) -> np.ndarray:
    Z = _standardized(X)
    model = GaussianMixture(n_components=3, covariance_type="diag", random_state=0)
    return -model.fit(Z).score_samples(Z)


def _elliptic_scores(X: np.ndarray) -> np.ndarray:
    Z = _standardized(X)
    return -EllipticEnvelope(random_state=0).fit(Z).decision_function(Z)


def _mahalanobis_scores(X: np.ndarray) -> np.ndarray:
    return MinCovDet(random_state=0).fit(X).mahalanobis(X)


def _ocsvm_scores(X: np.ndarray) -> np.ndarray:
    Z = _standardized(X)
    return -OneClassSVM(nu=0.1, gamma="scale").fit(Z).decision_function(Z)


def _pca_scores(X: np.ndarray) -> np.ndarray:
    Z = _standardized(X)
    model = PCA(n_components=5, random_state=0).fit(Z)
    return np.linalg.norm(Z - model.inverse_transform(model.transform(Z)), axis=1)


def _knn_local_scores(X: np.ndarray) -> np.ndarray:
    Z = _standardized(X)
    distances = NearestNeighbors(n_neighbors=10).fit(Z).kneighbors(Z)[0]
    return distances[:, 1:].mean(axis=1)


DETECTORS = {
    "kmeans": _kmeans_scores,
    "knn": _knn_scores,
    "iforest": _iforest_scores,
    "lof": _lof_scores,
    "gmm": _gmm_scores,
    "elliptic": _elliptic_scores,
    "mahalanobis": _mahalanobis_scores,
    "ocsvm": _ocsvm_scores,
    "pca": _pca_scores,
    "knn_local": _knn_local_scores,
}


def scaled_matrix(frame: pd.DataFrame, features: list[str], scaling: str) -> np.ndarray:
    """Return the feature matrix under one named scaling."""
    if scaling == "raw":
        return prepare(frame, features=features).X
    if scaling in {"standard", "robust"}:
        return prepare(frame, features=features, scaler=scaling).X

    raw = prepare(frame, features=features).X
    if scaling == "minmax":
        return MinMaxScaler().fit_transform(raw)
    if scaling == "quantile":
        transformer = QuantileTransformer(
            output_distribution="normal", n_quantiles=100, random_state=0
        )
        return transformer.fit_transform(raw)
    raise ValueError(f"unknown scaling {scaling!r}")


def scorer_name(detector: str, scaling: str) -> str:
    return f"{detector}({SCALING_TAGS[scaling]})"


def simplex_weights(parts: int, step: float) -> list[tuple[float, ...]]:
    """All weight tuples of length ``parts`` on a ``step`` grid summing to 1."""
    steps = round(1.0 / step)
    if steps < 1 or abs(steps * step - 1.0) > 1e-9:
        raise ValueError("step must divide 1.0 evenly (e.g. 0.25, 0.10, 0.05)")

    results: list[tuple[int, ...]] = []

    def walk(remaining: int, slots: int, prefix: tuple[int, ...]) -> None:
        if slots == 1:
            results.append(prefix + (remaining,))
            return
        for value in range(remaining + 1):
            walk(remaining - value, slots - 1, prefix + (value,))

    walk(steps, parts, ())
    return [tuple(value * step for value in combo) for combo in results]


def operating_point(
    scores: np.ndarray, truth: np.ndarray, target: float
) -> dict[str, float]:
    """Metrics when enough top-scored nets are flagged to reach ``target`` TPR."""
    scores = np.asarray(scores, dtype=float).reshape(-1)
    truth = np.asarray(truth, dtype=int).reshape(-1)
    positives = int(truth.sum())
    negatives = len(truth) - positives
    auc = (
        float(roc_auc_score(truth, scores))
        if 0 < positives < len(truth)
        else float("nan")
    )

    if positives == 0:
        return _point(0, 0, 0, 0.0, positives, negatives, auc)

    need = max(0, min(int(np.ceil(target * positives)), positives))
    order = np.argsort(-scores, kind="stable")
    hits = np.cumsum(truth[order] == 1)

    if need == 0:
        tp = fp = k = 0
    else:
        k = int(np.searchsorted(hits, need)) + 1
        tp = int(hits[k - 1])
        fp = k - tp

    best_youden = float(
        np.max(hits / positives - (np.arange(1, len(truth) + 1) - hits) / negatives)
    )
    return _point(k, tp, fp, best_youden, positives, negatives, auc)


def _point(
    k: int,
    tp: int,
    fp: int,
    youden: float,
    positives: int,
    negatives: int,
    auc: float,
) -> dict[str, float]:
    tpr = tp / positives if positives else 0.0
    fpr = fp / negatives if negatives else 0.0
    return {
        "flags": k,
        "budget": k / (positives + negatives),
        "tpr": tpr,
        "fpr": fpr,
        "precision": tp / k if k else 0.0,
        "accuracy": (tp + negatives - fp) / (positives + negatives),
        "youden": youden,
        "auc": auc,
    }


def load_design(
    path: Path, subset: list[str] | None = None
) -> tuple[pd.DataFrame, np.ndarray, list[str]]:
    frame = pd.read_csv(path)
    column = next((name for name in LABEL_COLUMNS if name in frame.columns), None)
    if column is None:
        raise ValueError(f"{path} has no label column")
    truth = pd.to_numeric(frame[column], errors="coerce").to_numpy(int)
    features = [feature for feature in FEATURES if feature in frame.columns]
    if not features:
        raise ValueError(f"{path} has none of the {len(FEATURES)} known features")
    if subset:
        missing = [name for name in subset if name not in frame.columns]
        if missing:
            raise ValueError(f"unknown features {missing}")
        features = list(subset)
    return frame, truth, features


def ranks_for(
    frame: pd.DataFrame,
    features: list[str],
    detectors: list[str],
    scalings: list[str],
) -> dict[str, np.ndarray]:
    ranks: dict[str, np.ndarray] = {}
    for detector in detectors:
        for scaling in scalings:
            X = scaled_matrix(frame, features, scaling)
            ranks[scorer_name(detector, scaling)] = rankdata(
                DETECTORS[detector](X)
            ) / len(X)
    return ranks


def dedupe_scorers(
    loaded: dict[str, dict], names: list[str]
) -> tuple[list[str], list[str]]:
    """Drop scorers whose rank vectors match an earlier one on every design."""
    kept: list[str] = []
    signatures: list[tuple[np.ndarray, ...]] = []
    dropped: list[str] = []
    for name in names:
        signature = tuple(
            np.asarray(loaded[design]["ranks"][name], dtype=float) for design in loaded
        )
        duplicate = any(
            all(
                np.allclose(left, right, atol=1e-12)
                for left, right in zip(signature, other)
            )
            for other in signatures
        )
        if duplicate:
            dropped.append(name)
            continue
        kept.append(name)
        signatures.append(signature)
    return kept, dropped


def cotd_points(
    frame: pd.DataFrame, truth: np.ndarray, target: float
) -> tuple[dict, dict]:
    prepared = prepare(frame, features=list(COTD_FEATURES), scaler=None)
    result = cotd(prepared.X, prepared.names, k=3)
    native_tp = int(((result.labels == 1) & (truth == 1)).sum())
    native_fp = int(((result.labels == 1) & (truth == 0)).sum())
    native = {
        "flags": int((result.labels == 1).sum()),
        "tpr": native_tp / truth.sum(),
        "fpr": native_fp / (len(truth) - truth.sum()),
    }
    return native, operating_point(result.scores, truth, target)


def combination_rows(
    ranks: dict[str, np.ndarray],
    truth: np.ndarray,
    names: list[str],
    sizes: list[int],
    step: float,
    target: float,
):
    for size in sizes:
        for subset in itertools.combinations(names, size):
            for weights in simplex_weights(size, step):
                scores = np.zeros(len(truth))
                for weight, name in zip(weights, subset):
                    scores += weight * ranks[name]
                yield subset, weights, operating_point(scores, truth, target)


def combined_scores(
    ranks: dict[str, np.ndarray], truth: np.ndarray, subset, weights
) -> np.ndarray:
    scores = np.zeros(len(truth))
    for weight, name in zip(weights, subset):
        scores += weight * ranks[name]
    return scores


def score_combinations(
    loaded: dict[str, dict],
    names: list[str],
    sizes: list[int],
    step: float,
    target: float,
) -> list[dict]:
    first = next(iter(loaded))
    rows: list[dict] = []
    for subset, weights, _ in combination_rows(
        loaded[first]["ranks"], loaded[first]["truth"], names, sizes, step, target
    ):
        label = " + ".join(
            f"{name} {weight:.2f}" for name, weight in zip(subset, weights)
        )
        row: dict = {"weights": label, "subset": subset, "weights_tuple": weights}
        for design, data in loaded.items():
            scores = combined_scores(data["ranks"], data["truth"], subset, weights)
            row[design] = operating_point(scores, data["truth"], target)
        row["max_fpr"] = max(row[design]["fpr"] for design in loaded)
        row["mean_fpr"] = float(np.mean([row[design]["fpr"] for design in loaded]))
        row["min_precision"] = min(row[design]["precision"] for design in loaded)
        row["mean_precision"] = float(
            np.mean([row[design]["precision"] for design in loaded])
        )
        row["min_auc"] = min(row[design]["auc"] for design in loaded)
        row["min_youden"] = min(row[design]["youden"] for design in loaded)
        rows.append(row)
    return rows


def sort_rows(rows: list[dict], key: str) -> None:
    if key == "fpr":
        rows.sort(key=lambda row: (row["max_fpr"], row["mean_fpr"], -row["min_auc"]))
    elif key == "youden":
        rows.sort(key=lambda row: (-row["min_youden"], row["max_fpr"]))
    elif key == "precision":
        rows.sort(
            key=lambda row: (
                -row["min_precision"],
                -row["mean_precision"],
                row["max_fpr"],
            )
        )
    else:
        rows.sort(key=lambda row: (-row["min_auc"], row["max_fpr"]))


def write_csv(rows: list[dict], designs: list[str], path: Path) -> None:
    flat = []
    for row in rows:
        entry = {"weights": row["weights"], "max_fpr": row["max_fpr"]}
        for design in designs:
            for name, value in row[design].items():
                entry[f"{design}_{name}"] = value
        flat.append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(flat).to_csv(path, index=False)


def combination_table(
    rows: list[dict], designs: list[str], top: int, width: int
) -> str:
    headers = ["weights"]
    for design in designs:
        headers.append(f"{design} TPR/FPR (flags)")
    headers += ["worst FPR", "worst prec", "min AUC"]
    table_rows = []
    for row in rows[:top]:
        cells = [row["weights"]]
        for design in designs:
            point = row[design]
            cells.append(f"{point['tpr']:.3f}/{point['fpr']:.3f} ({point['flags']})")
        cells.append(f"{row['max_fpr']:.3f}")
        cells.append(f"{row['min_precision']:.3f}")
        cells.append(f"{row['min_auc']:.3f}")
        table_rows.append(cells)
    optional = {"min AUC", "worst prec"} | {
        f"{design} TPR/FPR (flags)" for design in designs
    }
    optional.add("worst FPR")
    return format_table(headers, table_rows, max_width=width, optional=optional)


def scaling_table(rows: list[dict], designs: list[str], width: int) -> str:
    """Best-first comparison of each single detector under every scaling."""
    single = sorted(
        (row for row in rows if len(row["subset"]) == 1),
        key=lambda row: (row["max_fpr"], -row["min_auc"]),
    )
    headers = ["detector (scaling)"]
    for design in designs:
        headers.append(f"{design} TPR/FPR")
    headers += ["worst FPR", "min AUC"]
    table_rows = []
    for row in single:
        cells = [row["subset"][0]]
        for design in designs:
            point = row[design]
            cells.append(f"{point['tpr']:.3f}/{point['fpr']:.3f}")
        cells += [f"{row['max_fpr']:.3f}", f"{row['min_auc']:.3f}"]
        table_rows.append(cells)
    optional = {"min AUC", "worst FPR"} | {f"{design} TPR/FPR" for design in designs}
    return format_table(headers, table_rows, max_width=width, optional=optional)


def parse_names(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-tpr", type=float, default=0.80)
    parser.add_argument("--step", type=float, default=0.10)
    parser.add_argument("--sizes", default="1,2,3")
    parser.add_argument("--detectors", default="kmeans,knn,iforest,lof")
    parser.add_argument(
        "--scalings",
        default="raw,standard,robust",
        help=f"Comma-separated scalings; choose from {sorted(SCALING_TAGS)}.",
    )
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--width", type=int, default=terminal_width())
    parser.add_argument(
        "--sort", choices=["fpr", "youden", "auc", "precision"], default="fpr"
    )
    parser.add_argument(
        "--designs", default="design48,design8", help="Comma-separated design names."
    )
    parser.add_argument(
        "--features", type=Path, help="One feature CSV instead of designs."
    )
    parser.add_argument(
        "--feature-subset",
        default="",
        help="Comma-separated feature names to restrict the detectors to; default all.",
    )
    parser.add_argument("--csv", type=Path, help="Write the full result table here.")
    return parser.parse_args(argv)


def resolve_paths(args: argparse.Namespace) -> dict[str, Path]:
    if args.features is not None:
        return {args.features.stem.replace("_features", ""): args.features}
    return {
        name: ROOT / f"data/features/trojan/{name}_features.csv"
        for name in parse_names(args.designs)
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sizes = [int(value) for value in parse_names(args.sizes)]
    detectors = parse_names(args.detectors)
    scalings = parse_names(args.scalings)

    unknown_detectors = [name for name in detectors if name not in DETECTORS]
    unknown_scalings = [name for name in scalings if name not in SCALING_TAGS]
    if unknown_detectors:
        print(f"error: unknown detectors {unknown_detectors}", file=sys.stderr)
        return 2
    if unknown_scalings:
        print(f"error: unknown scalings {unknown_scalings}", file=sys.stderr)
        return 2

    paths = resolve_paths(args)
    subset = parse_names(args.feature_subset)
    unknown_features = [name for name in subset if name not in FEATURES]
    if unknown_features:
        print(f"error: unknown features {unknown_features}", file=sys.stderr)
        return 2
    loaded: dict[str, dict] = {}
    for name, path in paths.items():
        frame, truth, features = load_design(path, subset)
        loaded[name] = {
            "truth": truth,
            "features": features,
            "ranks": ranks_for(frame, features, detectors, scalings),
            "cotd": cotd_points(frame, truth, args.target_tpr),
        }

    requested = [
        scorer_name(detector, scaling) for detector in detectors for scaling in scalings
    ]
    names, dropped = dedupe_scorers(loaded, requested)

    rows = score_combinations(loaded, names, sizes, args.step, args.target_tpr)
    sort_rows(rows, args.sort)

    if args.csv is not None:
        write_csv(rows, list(loaded), args.csv)

    designs = list(loaded)
    n_features = len(next(iter(loaded.values()))["features"])
    print(
        f"target TPR {args.target_tpr:.2f} | step {args.step:.2f} | "
        f"sizes {sizes} | scalings {scalings} | {n_features} features | "
        f"{len(names)} scorers | {len(rows)} combinations"
    )
    if dropped:
        print(f"equivalent scorers dropped: {', '.join(dropped)}")
    print()
    print(combination_table(rows, designs, args.top, args.width))
    print()
    print("single-detector scaling sweep")
    print(scaling_table(rows, designs, args.width))

    for design, data in loaded.items():
        native, budgeted = data["cotd"]
        print()
        print(
            f"COTD {design} native: TPR {native['tpr']:.3f} / FPR {native['fpr']:.3f} "
            f"({native['flags']} flags)"
        )
        print(
            f"COTD {design} @target: TPR {budgeted['tpr']:.3f} / "
            f"FPR {budgeted['fpr']:.3f} ({budgeted['flags']} flags)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
