from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from detector.detect import Detection, kmeans_knn_lof
from detector.preprocess import DETECTOR_FEATURES, FEATURES, NET, load_csv, prepare
from detector.stats import evaluate, format_table, terminal_width
from extract import feature_frame, parse_verilog_netlist
from extract.build_dataset import parse_trojan_gates, trojan_nets

LABEL_COLUMNS = ("Trojan", "Label", "Is_Trojan", "label", "trojan")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("verilog", nargs="?", type=Path, help="Gate-level .v file.")
    source.add_argument("--features-csv", type=Path, help="Precomputed feature CSV.")
    p.add_argument(
        "--contamination",
        type=float,
        default=0.40,
        help="Flag budget",
    )
    p.add_argument("--k", type=int, default=3, help="KMeans cluster count.")
    p.add_argument("--knn", type=int, default=10, help="kNN neighbor count.")
    p.add_argument(
        "--kmeans-weight",
        type=float,
        default=0.30,
        help="Robust-KMeans share of the rank average.",
    )
    p.add_argument(
        "--knn-weight",
        type=float,
        default=0.50,
        help="kNN share of the rank average.",
    )
    p.add_argument(
        "--lof-weight",
        type=float,
        default=0.20,
        help="LOF share of the rank average.",
    )
    p.add_argument("--top-k", type=int, default=10)
    p.add_argument(
        "--all-features",
        action="store_true",
        help=(
            "Score with all 17 extracted features instead of the shipped "
            f"subset ({', '.join(DETECTOR_FEATURES)}). Used for ablation."
        ),
    )
    p.add_argument(
        "--features",
        help="Comma-separated feature names to override the shipped subset.",
    )
    p.add_argument(
        "--out", type=Path, help="Write ranked nets or features to this CSV."
    )
    p.add_argument(
        "--extract",
        action="store_true",
        help="Only extract features/nets; skip detection.",
    )
    p.add_argument("--list-nets", action="store_true", help="Print net names and exit.")
    p.add_argument(
        "--trojan-info",
        type=Path,
        help=(
            "Explicit Trojan_info_*.txt for labelling; otherwise a sibling "
            "Trojan_info_<design>.txt is used when it exists."
        ),
    )
    return p


def resolve_trojan_info(args: argparse.Namespace) -> Path | None:
    """Explicit ``--trojan-info``, else a sibling ``Trojan_info_<design>.txt``."""
    if args.trojan_info is not None:
        return args.trojan_info
    if args.verilog is not None:
        candidate = args.verilog.parent / f"Trojan_info_{args.verilog.stem}.txt"
        if candidate.exists():
            return candidate
    return None


def resolve_features(
    frame: pd.DataFrame, args: argparse.Namespace
) -> list[str]:
    """Shipped subset by default; ``--all-features``/``--features`` override it."""
    explicit = None
    if args.features:
        explicit = [name.strip() for name in args.features.split(",") if name.strip()]
        unknown = [name for name in explicit if name not in FEATURES]
        if unknown:
            print(f"error: unknown features {unknown}", file=sys.stderr)
            return []
    elif args.all_features:
        explicit = list(FEATURES)

    requested = list(explicit) if explicit is not None else list(DETECTOR_FEATURES)
    missing = [name for name in requested if name not in frame.columns]
    if not missing:
        return requested

    available = [name for name in FEATURES if name in frame.columns]
    if explicit is not None:
        print(
            f"error: requested features missing from CSV: {missing}",
            file=sys.stderr,
        )
        return []
    print(
        f"warning: shipped features missing from CSV: {missing}; "
        f"falling back to {len(available)} available features",
        file=sys.stderr,
    )
    return available


def ground_truth(
    frame: pd.DataFrame, graph, args: argparse.Namespace
) -> tuple[np.ndarray | None, str | None]:
    """Return aligned 0/1 labels, or ``(None, reason)`` when unavailable."""
    column = next((name for name in LABEL_COLUMNS if name in frame.columns), None)
    if column is not None:
        labels = pd.to_numeric(frame[column], errors="coerce")
        if labels.isna().any() or not set(labels.unique()).issubset({0, 1}):
            return None, f"{column} must contain only 0/1"
        return labels.to_numpy(dtype=int), None
    info_path = resolve_trojan_info(args)
    if info_path is not None and graph is not None:
        nets, missing = trojan_nets(graph, parse_trojan_gates(info_path))
        if missing:
            return None, f"gates not found: {missing}"
        return frame[NET].isin(nets).astype(int).to_numpy(), None
    return None, None


def report_stats(truth: np.ndarray, detection: Detection, *, max_width: int) -> str:
    """Format counts, rates, and threshold-free metrics as one table."""
    metrics = evaluate(truth, detection.labels, scores=detection.scores)
    headers = [
        "TP",
        "FP",
        "TN",
        "FN",
        "precision",
        "recall",
        "F1",
        "FPR",
        "FNR",
        "accuracy",
        "ROC-AUC",
        "AP",
    ]
    row = [
        str(int(metrics["tp"])),
        str(int(metrics["fp"])),
        str(int(metrics["tn"])),
        str(int(metrics["fn"])),
        f"{metrics['precision']:.3f}",
        f"{metrics['recall']:.3f}",
        f"{metrics['f1']:.3f}",
        f"{metrics['fpr']:.3f}",
        f"{metrics['fnr']:.3f}",
        f"{metrics['accuracy']:.3f}",
        f"{metrics['roc_auc']:.3f}",
        f"{metrics['average_precision']:.3f}",
    ]
    return format_table(
        headers,
        [row],
        max_width=max_width,
        optional={"FPR", "FNR", "accuracy", "ROC-AUC", "AP"},
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.features_csv is not None:
        frame = load_csv(args.features_csv)
        stats = None
        graph = None
    else:
        graph = parse_verilog_netlist(str(args.verilog))
        frame = pd.DataFrame(feature_frame(args.verilog))
        stats = graph.graph

    if NET not in frame.columns:
        print(f"error: no {NET} column", file=sys.stderr)
        return 2

    if args.list_nets:
        print("\n".join(frame[NET].astype(str)))
        return 0

    if args.extract:
        info_path = resolve_trojan_info(args)
        if info_path is not None:
            if graph is None:
                print("error: --trojan-info needs a Verilog input", file=sys.stderr)
                return 2
            nets, missing = trojan_nets(graph, parse_trojan_gates(info_path))
            if missing:
                print(f"error: gates not found: {missing}", file=sys.stderr)
                return 1
            frame["Trojan"] = frame[NET].isin(nets).astype(int)
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            frame.to_csv(args.out, index=False)
            print(f"wrote {len(frame)} nets to {args.out}")
        else:
            print(
                format_table(
                    list(frame.columns),
                    frame.astype(str).values.tolist(),
                    max_width=terminal_width(),
                )
            )
        return 0

    features = resolve_features(frame, args)
    if not features:
        print("error: no canonical feature columns available", file=sys.stderr)
        return 2

    prepared = prepare(frame, features=features)
    try:
        detection = kmeans_knn_lof(
            prepared.X,
            k=args.k,
            n_neighbors=args.knn,
            contamination=args.contamination,
            kmeans_weight=args.kmeans_weight,
            knn_weight=args.knn_weight,
            lof_weight=args.lof_weight,
        )
    except (ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if stats is not None:
        print(
            f"module={stats['module_name']}  nets={len(stats['nets'])}  "
            f"gates={len(stats['gates'])}  PIs={len(stats['pis'])}  "
            f"POs={len(stats['pos'])}"
        )
    weights = (
        detection.metadata["kmeans_weight"],
        detection.metadata["knn_weight"],
        detection.metadata["lof_weight"],
    )
    print(
        f"method=kmeans+knn+lof  features={len(features)}  k={args.k}  knn={args.knn}  "
        f"weights={weights[0]:.2f}/{weights[1]:.2f}/{weights[2]:.2f}  "
        f"flagged={detection.n_flagged}/{len(prepared.X)}  "
        f"threshold={detection.threshold:.6g}"
    )

    truth, truth_reason = ground_truth(frame, graph, args)
    if truth is not None:
        print("\nstatistics (ground truth provided):")
        print(report_stats(truth, detection, max_width=terminal_width()))
    elif truth_reason is not None:
        print(f"note: ground truth unavailable: {truth_reason}", file=sys.stderr)
    else:
        print("note: no ground-truth labels; skipping statistics", file=sys.stderr)

    scored = frame[[NET, *features]].copy()
    scored["anomaly_score"] = detection.scores
    scored["predicted_trojan"] = detection.labels
    order = np.lexsort((-detection.scores, -detection.labels))[: max(0, args.top_k)]
    print("\nmost suspicious nets (predicted Trojan first):")
    table = scored.iloc[order]
    printable = table.copy()
    for column in printable.columns:
        if pd.api.types.is_float_dtype(printable[column]):
            printable[column] = printable[column].map(lambda value: f"{value:.4f}")
    print(
        format_table(
            list(printable.columns),
            printable.astype(str).values.tolist(),
            max_width=terminal_width(),
            optional=features,
        )
    )

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        scored.to_csv(args.out, index=False)
        print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
