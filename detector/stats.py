from __future__ import annotations

import shutil
from dataclasses import dataclass

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def terminal_width(default: int = 100) -> int:
    return shutil.get_terminal_size(fallback=(default, 24)).columns


@dataclass(frozen=True)
class Confusion:
    tp: int
    fp: int
    tn: int
    fn: int

    @property
    def n(self) -> int:
        return self.tp + self.fp + self.tn + self.fn

    @property
    def precision(self) -> float:
        return _div(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> float:
        return _div(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> float:
        precision, recall = self.precision, self.recall
        return _div(2 * precision * recall, precision + recall)

    @property
    def fpr(self) -> float:
        return _div(self.fp, self.fp + self.tn)

    @property
    def fnr(self) -> float:
        return _div(self.fn, self.fn + self.tp)

    @property
    def accuracy(self) -> float:
        return _div(self.tp + self.tn, self.n)


def confusion(y_true: np.ndarray, y_pred: np.ndarray) -> Confusion:
    # What is the actual nature of it?
    truth = _binary(y_true, "y_true")
    # What did we predict?
    predicted = _binary(y_pred, "y_pred")
    if truth.shape != predicted.shape:
        raise ValueError("y_true and y_pred have different lengths")
    return Confusion(
        # True positive
        tp=int(np.sum((truth == 1) & (predicted == 1))),
        # False positive
        fp=int(np.sum((truth == 0) & (predicted == 1))),
        # True negative
        tn=int(np.sum((truth == 0) & (predicted == 0))),
        # False negative
        fn=int(np.sum((truth == 1) & (predicted == 0))),
    )


def evaluate(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    *,
    scores: np.ndarray | None = None,
) -> dict[str, float]:
    # Did our model get it wrong, right? (true negative, true positive, false negative, false positive)
    conf = confusion(y_true, y_pred)

    result = {
        "tp": conf.tp,
        "fp": conf.fp,
        "tn": conf.tn,
        "fn": conf.fn,
        "precision": conf.precision,
        "recall": conf.recall,
        "f1": conf.f1,
        "fpr": conf.fpr,
        "fnr": conf.fnr,
        "accuracy": conf.accuracy,
        "roc_auc": float("nan"),
        "average_precision": float(
            "nan",
        ),
    }

    if scores is not None:
        values = np.asarray(scores, dtype=float).reshape(-1)
        truth = _binary(y_true, "y_true")
        if np.unique(truth).size == 2:
            result["roc_auc"] = float(roc_auc_score(truth, values))
            result["average_precision"] = float(average_precision_score(truth, values))

    return result


def format_summary(cm: Confusion, *, max_width: int | None = None) -> str:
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
    ]
    row = [
        str(cm.tp),
        str(cm.fp),
        str(cm.tn),
        str(cm.fn),
        f"{cm.precision:.3f}",
        f"{cm.recall:.3f}",
        f"{cm.f1:.3f}",
        f"{cm.fpr:.3f}",
        f"{cm.fnr:.3f}",
        f"{cm.accuracy:.3f}",
    ]
    return format_table(
        headers,
        [row],
        max_width=max_width,
        optional={"FPR", "FNR", "accuracy"},
    )


def format_table(
    headers: list[str],
    rows: list[list[str]],
    *,
    max_width: int | None = None,
    optional: set[str] | tuple[str, ...] = (),
) -> str:
    max_width = max_width or terminal_width()
    headers = [str(header) for header in headers]
    rows = [[str(cell) for cell in row] for row in rows]
    optional = set(optional)

    keep = list(range(len(headers)))
    widths = [_column_width(headers, rows, index) for index in keep]

    def table_width() -> int:
        return sum(widths) + 2 * (len(widths) - 1) if widths else 0

    for index in reversed([index for index in keep if headers[index] in optional]):
        if table_width() <= max_width:
            break
        position = keep.index(index)
        keep.pop(position)
        widths.pop(position)

    while table_width() > max_width and max(widths, default=0) > 8:
        widest = widths.index(max(widths))
        widths[widest] -= 1

    lines = [_render_row(headers, keep, widths)]
    lines.append("  ".join("-" * width for width in widths))
    lines.extend(_render_row(row, keep, widths) for row in rows)
    return "\n".join(lines)


def _column_width(headers: list[str], rows: list[list[str]], index: int) -> int:
    return max([len(headers[index])] + [len(row[index]) for row in rows])


def _render_row(row: list[str], keep: list[int], widths: list[int]) -> str:
    cells = []
    for index, width in zip(keep, widths):
        text = row[index]
        cells.append(
            text.ljust(width)
            if len(text) <= width
            else (text[: width - 1] + "…").ljust(width)
        )
    return "  ".join(cells)


def _binary(values: np.ndarray, name: str) -> np.ndarray:
    array = np.asarray(values).reshape(-1)
    if array.size == 0:
        raise ValueError(f"{name} is empty")
    if not np.all(np.isin(np.unique(array), [0, 1])):
        raise ValueError(f"{name} must contain only 0/1")
    return array.astype(np.int64)


def _div(numerator: float, denominator: float) -> float:
    return float(numerator) / float(denominator) if denominator else 0.0


__all__ = [
    "Confusion",
    "confusion",
    "evaluate",
    "format_summary",
    "format_table",
    "terminal_width",
]
