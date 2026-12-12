from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.stats import rankdata
from sklearn.cluster import KMeans
from sklearn.neighbors import LocalOutlierFactor, NearestNeighbors
from sklearn.preprocessing import RobustScaler, StandardScaler


@dataclass
class Detection:
    scores: np.ndarray
    labels: np.ndarray
    threshold: float
    method: str
    metadata: dict = field(default_factory=dict)

    @property
    def n_flagged(self) -> int:
        return int(np.sum(self.labels == 1))


def threshold_from_scores(scores: np.ndarray, contamination: float = 0.4) -> float:
    if not 0.0 <= contamination < 1.0:
        raise ValueError("contamination must satisfy 0 <= contamination < 1")

    # Make sure scores are valid
    scores = _check_scores(scores)

    if contamination == 0.0:
        return float("inf")

    # everything at and above (1 - contamination)
    return float(np.quantile(scores, 1.0 - contamination))


def from_scores(
    scores: np.ndarray,
    *,
    method: str,
    contamination: float = 0.4,
) -> Detection:

    # Make sure the scores are valid
    scores = _check_scores(scores)

    # Threshold is calculated, we want the contamination% top of scores
    threshold = threshold_from_scores(scores, contamination)

    # The labels for the scores are those above the threshold
    labels = (scores >= threshold).astype(np.int64)

    return Detection(scores=scores, labels=labels, threshold=threshold, method=method)


def kmeans_distance_scores(
    X: np.ndarray,
    *,
    k: int = 3,
    contamination: float = 0.4,
    random_state: int = 0,
    n_init: int = 10,
) -> Detection:
    X = _check_matrix(X)  # Make sure our matrix has valid values & shape
    if k < 1:
        raise ValueError("k must be >= 1")
    if len(X) < k:
        raise ValueError(f"KMeans needs at least k={k} nets; got {len(X)}.")

    # Fit clusters to the data, we use k to determine the amount
    model = KMeans(n_clusters=k, n_init=n_init, random_state=random_state).fit(X)

    # Distances from the center of each cluster to its relevant data points
    distances = np.linalg.norm(X - model.cluster_centers_[model.labels_], axis=1)

    # Calculate detection scores with this method
    detection = from_scores(
        distances, method="kmeans-distance", contamination=contamination
    )

    # Add metadata
    detection.metadata.update(
        k=k,
        inertia=float(model.inertia_),
        random_state=random_state,
        n_init=n_init,
        cluster_labels=model.labels_.copy(),
        centers=model.cluster_centers_.copy(),
    )

    return detection


def knn_distance_scores(
    X: np.ndarray,
    *,
    n_neighbors: int = 10,
    contamination: float = 0.4,
) -> Detection:
    X = _check_matrix(X)

    if X.shape[0] < 2:
        raise ValueError("kNN needs at least 2 rows")

    n_neighbors = max(1, min(n_neighbors, X.shape[0] - 1))

    Z = StandardScaler().fit_transform(X)

    # Find the nearest eighbors
    distances = NearestNeighbors(n_neighbors=n_neighbors + 1).fit(Z).kneighbors(Z)[0]

    # Model scores
    scores = distances[:, 1:].mean(axis=1)

    # Calculate detection scores from the model
    detection = from_scores(scores, method="knn-distance", contamination=contamination)
    # Add metadata
    detection.metadata.update(n_neighbors=n_neighbors, standardized=True)
    return detection


def kmeans_knn(
    X: np.ndarray,
    *,
    k: int = 3,
    n_neighbors: int = 10,
    contamination: float = 0.4,
    random_state: int = 0,
    n_init: int = 10,
    kmeans_weight: float = 0.60,
    knn_scaled_share: float = 0.25,
) -> Detection:
    X = _check_matrix(X)
    if not 0.0 <= kmeans_weight <= 1.0:
        raise ValueError("kmeans_weight must be in [0, 1]")
    if not 0.0 <= knn_scaled_share <= 1.0:
        raise ValueError("knn_scaled_share must be in [0, 1]")

    kmeans = kmeans_distance_scores(
        X, k=k, contamination=contamination, random_state=random_state, n_init=n_init
    )

    knn = knn_distance_scores(X, n_neighbors=n_neighbors, contamination=contamination)

    knn_standard = knn_distance_scores(
        StandardScaler().fit_transform(X),
        n_neighbors=n_neighbors,
        contamination=contamination,
    )

    knn_total = 1.0 - kmeans_weight

    weights = (
        kmeans_weight,
        knn_total * (1.0 - knn_scaled_share),
        knn_total * knn_scaled_share,
    )
    combined = from_scores(
        rank_average_many(
            [kmeans.scores, knn.scores, knn_standard.scores], list(weights)
        ),
        method="kmeans+knn",
        contamination=contamination,
    )
    combined.metadata.update(
        k=k,
        n_neighbors=n_neighbors,
        contamination=contamination,
        random_state=random_state,
        kmeans_weight=weights[0],
        knn_weight=weights[1],
        knn_standard_weight=weights[2],
        kmeans=kmeans,
        knn=knn,
        knn_standard=knn_standard,
    )
    return combined


def lof_scores(
    X: np.ndarray,
    *,
    contamination: float = 0.04,
    n_neighbors: int = 20,
) -> Detection:
    X = _check_matrix(X)
    if len(X) < 2:
        raise ValueError("LOF needs at least 2 nets.")

    k = max(1, min(n_neighbors, len(X) - 1))
    model = LocalOutlierFactor(
        n_neighbors=k, novelty=True, contamination=contamination
    ).fit(X)
    scores = -model.score_samples(X)
    detection = from_scores(scores, method="lof", contamination=contamination)
    detection.metadata.update(n_neighbors=k, sklearn_offset=float(model.offset_))
    return detection


def kmeans_knn_lof(
    X: np.ndarray,
    *,
    k: int = 3,
    n_neighbors: int = 10,
    lof_neighbors: int = 20,
    contamination: float = 0.40,
    random_state: int = 0,
    n_init: int = 10,
    kmeans_weight: float = 0.30,
    knn_weight: float = 0.50,
    lof_weight: float = 0.20,
) -> Detection:
    X = _check_matrix(X)
    weights = (kmeans_weight, knn_weight, lof_weight)
    if any(weight < 0.0 for weight in weights):
        raise ValueError("weights must be non-negative")
    if abs(sum(weights) - 1.0) > 1e-9:
        raise ValueError("weights must sum to 1")

    kmeans = kmeans_distance_scores(
        RobustScaler().fit_transform(X),
        k=k,
        contamination=contamination,
        random_state=random_state,
        n_init=n_init,
    )
    knn = knn_distance_scores(X, n_neighbors=n_neighbors, contamination=contamination)
    lof = lof_scores(
        RobustScaler().fit_transform(X),
        contamination=contamination,
        n_neighbors=lof_neighbors,
    )

    combined = from_scores(
        rank_average_many([kmeans.scores, knn.scores, lof.scores], list(weights)),
        method="kmeans+knn+lof",
        contamination=contamination,
    )
    combined.metadata.update(
        k=k,
        n_neighbors=n_neighbors,
        lof_neighbors=lof.metadata["n_neighbors"],
        contamination=contamination,
        random_state=random_state,
        kmeans_weight=weights[0],
        knn_weight=weights[1],
        lof_weight=weights[2],
        kmeans=kmeans,
        knn=knn,
        lof=lof,
    )
    return combined


def rank_average_many(
    score_list: list[np.ndarray], weight_list: list[float]
) -> np.ndarray:
    if len(score_list) != len(weight_list):
        raise ValueError("score_list and weight_list must have equal length")
    if not score_list:
        raise ValueError("at least one score vector is required")

    first = _check_scores(score_list[0])
    n = first.size
    total = np.zeros(n)
    for scores, weight in zip(score_list, weight_list):
        values = _check_scores(scores)
        if values.size != n:
            raise ValueError("score vectors must have equal length")
        if weight < 0:
            raise ValueError("weights must be non-negative")
        total += weight * (rankdata(values, method="average") / n)
    return total


def rank_average(
    scores_a: np.ndarray, scores_b: np.ndarray, *, weight: float = 0.5
) -> np.ndarray:
    a = _check_scores(scores_a)
    b = _check_scores(scores_b)

    n = a.size
    if n == 1:
        return np.array([1.0])

    ra = rankdata(a, method="average") / n
    rb = rankdata(b, method="average") / n
    return weight * ra + (1.0 - weight) * rb


def _check_matrix(X: np.ndarray) -> np.ndarray:
    X = np.asarray(X, dtype=float)
    if X.ndim != 2 or X.shape[0] == 0 or X.shape[1] == 0:
        raise ValueError(f"X must be a non-empty 2-D matrix; got {X.shape}")
    if not np.isfinite(X).all():
        raise ValueError("X contains NaN/inf; run detector.preprocess.prepare first.")
    return X


def _check_scores(scores: np.ndarray) -> np.ndarray:
    scores = np.asarray(scores, dtype=float).reshape(-1)
    if not np.isfinite(scores).all():
        raise ValueError("scores contain NaN/inf")
    return scores
