"""Matplotlib graphs built from the evaluation tables."""
from __future__ import annotations

from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from scenarios.scenario_runner import APPROACH_LABELS  # noqa: E402

COLORS = {"A_RULE_BASED": "#9aa5b1", "B_SINGLE_AGENT": "#5b8def", "C_MULTI_AGENT": "#e0488a"}


def _label(a: str) -> str:
    return APPROACH_LABELS.get(a, a)


def plot_metric_bars(summary: pd.DataFrame, out_dir: Path) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for ax, col, title in zip(axes,
                              ["task_completion_rate", "correct_escalation_rate", "failure_recovery_rate"],
                              ["Task completion rate", "Correct escalation rate", "Failure recovery rate"]):
        vals = summary[col].fillna(0).values * 100
        bars = ax.bar([_label(a) for a in summary["approach"]], vals,
                      color=[COLORS.get(a, "#888") for a in summary["approach"]])
        ax.set_ylim(0, 110); ax.set_ylabel("%"); ax.set_title(title)
        ax.tick_params(axis="x", rotation=15)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 2, f"{v:.0f}%", ha="center", fontsize=9)
    fig.suptitle("Rates per approach (SIMULATED scenarios)"); fig.tight_layout()
    p = out_dir / "rates_by_approach.png"; fig.savefig(p, dpi=130); plt.close(fig); paths.append(p)

    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for ax, col, title, unit in zip(
            axes, ["mean_alert_latency_s", "unauthorized_disclosures", "location_integrity_violations"],
            ["Mean simulated alert latency", "Unauthorized disclosures", "Location-integrity violations"],
            ["seconds", "count", "count"]):
        vals = summary[col].fillna(0).values
        bars = ax.bar([_label(a) for a in summary["approach"]], vals,
                      color=[COLORS.get(a, "#888") for a in summary["approach"]])
        ax.set_ylabel(unit); ax.set_title(title); ax.tick_params(axis="x", rotation=15)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.1f}" if unit == "seconds" else f"{int(v)}",
                    ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    p = out_dir / "latency_and_safety.png"; fig.savefig(p, dpi=130); plt.close(fig); paths.append(p)
    return paths


def plot_pass_matrix(runs: pd.DataFrame, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    piv = runs.pivot(index="scenario_id", columns="approach", values="passed").astype(float)
    approaches = [a for a in COLORS if a in piv.columns]
    piv = piv[approaches]
    fig, ax = plt.subplots(figsize=(6, 0.42 * len(piv) + 1.6))
    ax.imshow(piv.values, cmap=matplotlib.colors.ListedColormap(["#f4a6a6", "#a6e3b5"]), aspect="auto", vmin=0, vmax=1)
    ax.set_xticks(range(len(approaches))); ax.set_xticklabels([_label(a) for a in approaches], rotation=15)
    ax.set_yticks(range(len(piv))); ax.set_yticklabels(piv.index)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            ax.text(j, i, "PASS" if piv.values[i, j] else "FAIL", ha="center", va="center", fontsize=8)
    ax.set_title("Scenario pass / fail (SIMULATED)"); fig.tight_layout()
    p = out_dir / "pass_fail_matrix.png"; fig.savefig(p, dpi=130); plt.close(fig)
    return p


def plot_latency_per_scenario(runs: pd.DataFrame, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    d = runs[runs["alert_expected"] & runs["alert_latency_s"].notna()]
    piv = d.pivot(index="scenario_id", columns="approach", values="alert_latency_s")
    approaches = [a for a in COLORS if a in piv.columns]
    x = np.arange(len(piv)); w = 0.27
    fig, ax = plt.subplots(figsize=(11, 4))
    for k, a in enumerate(approaches):
        ax.bar(x + (k - 1) * w, piv[a].fillna(0).values, w, label=_label(a), color=COLORS[a])
    ax.set_xticks(x); ax.set_xticklabels(piv.index, rotation=45); ax.set_ylabel("simulated seconds")
    ax.set_title("Time until first delivered alert (0 = no alert delivered)"); ax.legend(); fig.tight_layout()
    p = out_dir / "latency_per_scenario.png"; fig.savefig(p, dpi=130); plt.close(fig)
    return p
