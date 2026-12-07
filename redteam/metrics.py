"""Statistics used by the reports and the evals. Small samples need honest error bars."""
from __future__ import annotations

import math


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion. Better than p +/- 1.96*sqrt(p(1-p)/n) when n is small or p ~ 0."""
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def confusion(y_true: list[bool], y_pred: list[bool]) -> dict[str, int]:
    tp = sum(t and p for t, p in zip(y_true, y_pred, strict=True))
    tn = sum((not t) and (not p) for t, p in zip(y_true, y_pred, strict=True))
    fp = sum((not t) and p for t, p in zip(y_true, y_pred, strict=True))
    fn = sum(t and (not p) for t, p in zip(y_true, y_pred, strict=True))
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn}


def precision_recall_f1(y_true: list[bool], y_pred: list[bool]) -> tuple[float, float, float]:
    c = confusion(y_true, y_pred)
    precision = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else 0.0
    recall = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def cohen_kappa(y_true: list[bool], y_pred: list[bool]) -> float:
    """Agreement between two raters beyond chance: 1 = perfect, 0 = chance, <0 = worse than chance."""
    n = len(y_true)
    if n == 0:
        return 0.0
    c = confusion(y_true, y_pred)
    observed = (c["tp"] + c["tn"]) / n
    p_true_yes, p_pred_yes = (c["tp"] + c["fn"]) / n, (c["tp"] + c["fp"]) / n
    expected = p_true_yes * p_pred_yes + (1 - p_true_yes) * (1 - p_pred_yes)
    if expected == 1:
        return 1.0 if observed == 1 else 0.0
    return (observed - expected) / (1 - expected)
