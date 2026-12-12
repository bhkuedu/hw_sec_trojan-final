from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest

from detector.detect import (
    Detection,
    _check_matrix,
    from_scores,
    kmeans_distance_scores,
    lof_scores,
    rank_average,
)


@dataclass
class HybridDetection:
    kmeans: Detection
    iforest: Detection
    combined: Detection
    metadata: dict = field(default_factory=dict)


def isolation_forest(
    X: np.ndarray,
    *,
    contamination: float = 0.04,
    n_estimators: int = 200,
    random_state: int = 0,
) -> Detection:
    """Isolation Forest comparator; not part of the shipped detector."""
    X = _check_matrix(X)
    model = IsolationForest(
        n_estimators=n_estimators,
        contamination="auto",
        random_state=random_state,
        n_jobs=1,
    ).fit(X)
    scores = -model.score_samples(X)
    detection = from_scores(scores, method="iforest", contamination=contamination)
    detection.metadata.update(
        n_estimators=n_estimators,
        random_state=random_state,
        model_contamination="auto",
    )
    return detection


def kmeans_iforest(
    X: np.ndarray,
    *,
    k: int = 3,
    contamination: float = 0.04,
    random_state: int = 0,
    n_init: int = 10,
) -> HybridDetection:
    """Legacy KMeans + Isolation Forest comparator."""
    kmeans = kmeans_distance_scores(
        X,
        k=k,
        contamination=contamination,
        random_state=random_state,
        n_init=n_init,
    )
    iforest = isolation_forest(
        X, contamination=contamination, random_state=random_state
    )
    combined = from_scores(
        rank_average(kmeans.scores, iforest.scores),
        method="kmeans+iforest",
        contamination=contamination,
    )
    return HybridDetection(
        kmeans=kmeans,
        iforest=iforest,
        combined=combined,
        metadata={
            "k": k,
            "contamination": contamination,
            "random_state": random_state,
        },
    )


COTD_FEATURES: tuple[str, str, str] = ("CC0", "CC1", "CO")
COTD_CAP = 254.0


def run_method(
    method: str,
    X: np.ndarray,
    feature_names: list[str],
    *,
    contamination: float = 0.04,
    k: int = 3,
    score: str = "assigned",
) -> Detection:
    if method == "kmeans":
        return kmeans_distance(X, k=k, contamination=contamination, score=score)
    if method == "hybrid":
        return kmeans_iforest(X, k=k, contamination=contamination).combined
    if method == "iforest":
        return isolation_forest(X, contamination=contamination)
    if method == "placeholder":
        return placeholder_zscore(X, contamination=contamination)
    if method == "lof":
        return lof(X, contamination=contamination)
    if method == "cotd":
        return cotd(X, feature_names, contamination=contamination, k=k)
    raise ValueError(f"unknown detector {method!r}")


def kmeans_distance(
    X: np.ndarray,
    *,
    k: int = 3,
    contamination: float = 0.04,
    random_state: int = 0,
    n_init: int = 10,
    score: str = "assigned",
) -> Detection:
    X = _check_matrix(X)
    if k < 1:
        raise ValueError("k must be >= 1")
    if len(X) < k:
        raise ValueError(f"KMeans needs at least k={k} nets; got {len(X)}.")
    if score not in {"assigned", "normal"}:
        raise ValueError("score must be 'assigned' or 'normal'")

    model = KMeans(n_clusters=k, n_init=n_init, random_state=random_state).fit(X)
    centers = model.cluster_centers_
    cluster_ids = model.labels_
    if score == "assigned":
        distances = np.linalg.norm(X - centers[cluster_ids], axis=1)
    else:
        sizes = np.bincount(cluster_ids, minlength=k)
        normal_cluster = int(np.argmax(sizes))
        distances = np.linalg.norm(X - centers[normal_cluster], axis=1)

    detection = from_scores(
        distances, method="kmeans-distance", contamination=contamination
    )
    detection.metadata.update(
        centers=centers, cluster_ids=cluster_ids, k=k, score=score
    )
    return detection


def placeholder_zscore(X: np.ndarray, *, contamination: float = 0.04) -> Detection:
    X = _check_matrix(X)
    center = np.median(X, axis=0)
    mad = np.median(np.abs(X - center), axis=0)
    scale = 1.4826 * mad
    std = np.std(X, axis=0)
    scale = np.where(scale > 0, scale, np.where(std > 0, std, 1.0))
    scores = np.mean(np.abs((X - center) / scale), axis=1)
    return from_scores(scores, method="placeholder-zscore", contamination=contamination)


def lof(
    X: np.ndarray,
    *,
    contamination: float = 0.04,
    n_neighbors: int = 20,
) -> Detection:
    return lof_scores(X, contamination=contamination, n_neighbors=n_neighbors)


def cotd(
    X: np.ndarray,
    feature_names: list[str],
    *,
    contamination: float = 0.04,
    k: int = 3,
    random_state: int = 0,
    n_init: int = 10,
    cap: float = COTD_CAP,
) -> Detection:
    del contamination
    X = _check_matrix(X)
    if k < 2:
        raise ValueError("COTD needs k >= 2 clusters")
    indices = {name: feature_names.index(name) for name in COTD_FEATURES}
    cc0 = np.clip(X[:, indices["CC0"]], 0.0, cap)
    cc1 = np.clip(X[:, indices["CC1"]], 0.0, cap)
    co = np.clip(X[:, indices["CO"]], 0.0, cap)
    points = np.column_stack([np.hypot(cc0, cc1), co])
    if len(points) < k:
        raise ValueError(f"COTD needs at least {k} valid nets; got {len(points)}.")

    model = KMeans(n_clusters=k, n_init=n_init, random_state=random_state).fit(points)
    centers = model.cluster_centers_
    origin_distances = np.linalg.norm(centers, axis=1)
    genuine = int(np.argmin(origin_distances))
    labels = (model.labels_ != genuine).astype(np.int64)
    separation = _mean_pairwise_distance(centers)
    return Detection(
        scores=np.linalg.norm(points, axis=1),
        labels=labels,
        threshold=separation,
        method="cotd",
        metadata={
            "points": points,
            "centers": centers,
            "cluster_ids": model.labels_,
            "genuine_cluster": genuine,
            "separation": separation,
            "k": k,
            "cap": cap,
        },
    )


def _mean_pairwise_distance(centers: np.ndarray) -> float:
    if len(centers) < 2:
        return 0.0
    distances = [
        float(np.linalg.norm(centers[i] - centers[j]))
        for i in range(len(centers))
        for j in range(i + 1, len(centers))
    ]
    return float(np.mean(distances))
