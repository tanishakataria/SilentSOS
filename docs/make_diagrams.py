"""Generates docs/figures/architecture.png, workflow.png and docs/workflow_langgraph.mmd.
Run:  python docs/make_diagrams.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from workflow.graph import workflow_mermaid

OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def box(ax, x, y, w, h, text, fc="#eef2ff", ec="#4f46e5", fs=9, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=fc, ec=ec, lw=1.5))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", wrap=True)


def arrow(ax, p1, p2, text="", color="#475569", style="-|>", rad=0.0, fs=7.5, ls="-"):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=12, color=color, lw=1.4,
                                 connectionstyle=f"arc3,rad={rad}", linestyle=ls))
    if text:
        ax.text((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 + 0.12, text, ha="center", fontsize=fs, color=color,
                bbox=dict(fc="white", ec="none", pad=0.5))


def architecture():
    fig, ax = plt.subplots(figsize=(13, 8.2)); ax.set_xlim(0, 13); ax.set_ylim(0, 8.2); ax.axis("off")
    ax.set_title("Silent SOS - architecture (everything is SIMULATED)", fontsize=14, fontweight="bold")
    box(ax, 0.3, 7.0, 12.4, 0.8, "Streamlit dashboard (app.py): scenario picker - SOS / Cancel / Reset - status panels - agent activity - event log - evaluation", "#fef3c7", "#d97706", 10, True)
    box(ax, 0.3, 5.7, 3.6, 0.9, "Scenario runner\n17 reproducible scenarios", "#ecfeff", "#0891b2", 9, True)
    box(ax, 4.2, 5.7, 3.6, 0.9, "Evaluation pipeline\nmetrics - CSV - graphs - SQLite", "#ecfeff", "#0891b2", 9, True)
    box(ax, 8.1, 5.7, 4.6, 0.9, "Baselines for comparison\nA: rule-based    B: single agent", "#f1f5f9", "#64748b", 9, True)
    ax.add_patch(FancyBboxPatch((0.3, 1.9), 8.6, 3.5, boxstyle="round,pad=0.02,rounding_size=0.15", fc="#fdf2f8", ec="#db2777", lw=2))
    ax.text(0.5, 5.15, "Approach C - LangGraph multi-agent workflow", fontsize=10.5, fontweight="bold", color="#9d174d")
    box(ax, 3.1, 3.5, 3.0, 0.9, "COORDINATOR AGENT\nroutes the workflow", "#fce7f3", "#be185d", 9.5, True)
    box(ax, 0.6, 2.2, 1.9, 0.9, "Location\nAgent", "#fff", "#db2777"); box(ax, 2.7, 2.2, 1.9, 0.9, "Privacy\nAgent", "#fff", "#db2777")
    box(ax, 4.8, 2.2, 1.9, 0.9, "Communication\nAgent", "#fff", "#db2777"); box(ax, 6.9, 2.2, 1.9, 0.9, "Safety &\nEscalation Agent", "#fff", "#db2777")
    for x in (1.55, 3.65, 5.75, 7.85):
        arrow(ax, (4.6, 3.5), (x, 3.1), style="<|-|>", color="#be185d")
    box(ax, 6.6, 3.9, 2.1, 1.0, "Shared state\n(Pydantic SOSState)\nread + written by all", "#fef9c3", "#ca8a04", 8.5, True)
    arrow(ax, (6.1, 4.0), (6.6, 4.2), style="<|-|>", color="#ca8a04")
    ax.add_patch(FancyBboxPatch((9.2, 1.9), 3.5, 3.5, boxstyle="round,pad=0.02,rounding_size=0.15", fc="#f0fdf4", ec="#16a34a", lw=2))
    ax.text(9.35, 5.15, "Simulated tools (deterministic)", fontsize=10, fontweight="bold", color="#166534")
    for i, t in enumerate(["get_simulated_location()", "simulate_internet_status()", "send_simulated_alert()",
                           "simulate_acknowledgement()", "check_recipient_permission()", "simulate_cancellation()", "record_event()"]):
        box(ax, 9.4, 4.5 - i * 0.37, 3.1, 0.3, t, "#fff", "#16a34a", 7.5)
    arrow(ax, (8.9, 2.65), (9.2, 2.65), "calls", "#16a34a")
    box(ax, 0.3, 0.3, 12.4, 1.1, "Fixed synthetic world: fictional coordinates - fictional trusted-contact allowlist (Python table, no LLM) - "
        "injected failures (internet, GPS, delays, drops).\nNo real police / ambulance / SMS / GPS / personal data. No external LLM or paid API.", "#f8fafc", "#94a3b8", 9)
    for x in (2.1, 6.0, 10.4):
        arrow(ax, (x, 6.65), (x, 7.0), "", "#d97706", style="<|-|>")
    arrow(ax, (2.1, 5.7), (2.1, 5.4), "", "#0891b2")
    fig.tight_layout(); fig.savefig(OUT / "architecture.png", dpi=140); plt.close(fig)


def workflow():
    fig, ax = plt.subplots(figsize=(13, 8.6)); ax.set_xlim(0, 13); ax.set_ylim(0, 8.6); ax.axis("off")
    ax.set_title("Silent SOS - workflow (Coordinator hub; every specialist reports back to it)", fontsize=14, fontweight="bold")
    S = dict(fc="#fce7f3", ec="#be185d")
    box(ax, 0.3, 7.5, 1.6, 0.6, "START\nSOS pressed", "#e2e8f0", "#475569", 8.5, True)
    box(ax, 2.5, 7.5, 2.0, 0.6, "Location Agent\n(2 samples)", **S, fs=8.5)
    box(ax, 5.1, 7.5, 2.0, 0.6, "Privacy Agent\nplan + info requests", **S, fs=8.5)
    box(ax, 7.7, 7.5, 2.4, 0.6, "Safety Agent\n3 s cancel countdown", **S, fs=8.5)
    for a, b in [((1.9, 7.8), (2.5, 7.8)), ((4.5, 7.8), (5.1, 7.8)), ((7.1, 7.8), (7.7, 7.8))]:
        arrow(ax, a, b)
    box(ax, 10.6, 7.5, 2.1, 0.6, "CANCELLED\n(no alert sent)", "#fee2e2", "#dc2626", 8.5, True)
    arrow(ax, (10.1, 7.8), (10.6, 7.8), "confirmed\ncancel", "#dc2626")
    box(ax, 7.7, 6.0, 2.4, 0.7, "Communication Agent\nsend alerts, wait for ack", **S, fs=8.5)
    arrow(ax, (8.9, 7.5), (8.9, 6.7), "PROCEED")
    box(ax, 7.7, 4.4, 2.4, 0.8, "Safety Agent\nevaluate attempt", **S, fs=8.5)
    arrow(ax, (8.9, 6.0), (8.9, 5.2))
    box(ax, 10.6, 5.7, 2.1, 0.8, "Send cancel notice\nthen CANCELLED", "#fee2e2", "#dc2626", 8.5)
    arrow(ax, (10.1, 4.9), (11.4, 5.7), "confirmed cancel\nafter alert", "#dc2626", rad=-0.2)
    box(ax, 10.6, 3.9, 2.1, 0.9, "COMPLETED_\nACKNOWLEDGED", "#dcfce7", "#16a34a", 8.5, True)
    arrow(ax, (10.1, 4.6), (10.6, 4.35), "ack", "#16a34a")
    box(ax, 4.3, 4.4, 2.6, 0.8, "Coordinator: retry += 1\nLocation Agent refreshes GPS", "#fef9c3", "#ca8a04", 8.5)
    arrow(ax, (7.7, 4.8), (6.9, 4.8), "timeout and\nretries left", "#ca8a04")
    arrow(ax, (5.6, 5.2), (7.7, 6.35), "send again", "#ca8a04", rad=-0.25)
    box(ax, 7.7, 2.6, 2.4, 0.8, "Privacy Agent\nchecks emergency recipient", **S, fs=8.5)
    arrow(ax, (8.9, 4.4), (8.9, 3.4), "retry limit reached\n= policy P6 escalate", "#be185d")
    box(ax, 7.7, 1.1, 2.4, 0.8, "Communication Agent\nsend via fallback channel", **S, fs=8.5)
    arrow(ax, (8.9, 2.6), (8.9, 1.9))
    box(ax, 4.3, 0.3, 2.8, 0.8, "ESCALATED\n(delivered to SIMULATED emergency service)", "#dbeafe", "#2563eb", 8, True)
    box(ax, 10.2, 0.3, 2.6, 0.8, "ESCALATION_FAILED\n(channel down, logged)", "#ffedd5", "#ea580c", 8, True)
    arrow(ax, (7.7, 1.3), (7.1, 0.9), "delivered", "#2563eb"); arrow(ax, (10.1, 1.3), (10.8, 1.1), "failed", "#ea580c")
    ax.text(0.3, 3.2, "Rules:\n- every box = one LangGraph node\n- edges back to the Coordinator are\n  not drawn to keep the picture readable\n- stale / changing / missing GPS is\n  always labelled, never called 'current'\n- unconfirmed cancel is rejected\n- no step can share data without the\n  Privacy Agent's permission table",
            fontsize=8.5, va="top", bbox=dict(fc="#f8fafc", ec="#94a3b8", boxstyle="round"))
    fig.tight_layout(); fig.savefig(OUT / "workflow.png", dpi=140); plt.close(fig)


if __name__ == "__main__":
    architecture(); workflow()
    (ROOT / "docs" / "workflow_langgraph.mmd").write_text(workflow_mermaid(), encoding="utf-8")
    print("diagrams written to", OUT)
