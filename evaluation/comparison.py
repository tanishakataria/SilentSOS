"""Reproducible evaluation pipeline: run every scenario with every approach, score, export."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from evaluation.metrics import evaluate_run, summarize
from evaluation.plots import plot_latency_per_scenario, plot_metric_bars, plot_pass_matrix
from evaluation.reports import write_run_logs, write_scenario_report
from evaluation.storage import save_to_sqlite
from scenarios.scenario_definitions import SCENARIOS, Scenario
from scenarios.scenario_runner import APPROACHES, run_scenario
from workflow.state import SOSState

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "data" / "results"
FIG_DIR = RESULTS_DIR / "figures"
LOG_DIR = ROOT / "logs"
DB_PATH = ROOT / "data" / "silentsos.db"
DOCS_DIR = ROOT / "docs"


def run_experiment(scenarios: Optional[List[Scenario]] = None,
                   approaches: Optional[List[str]] = None
                   ) -> Tuple[pd.DataFrame, pd.DataFrame, List[Tuple[str, str, SOSState]]]:
    """Returns (per-run table, per-approach summary, raw final states)."""
    scenarios, approaches = scenarios or SCENARIOS, approaches or APPROACHES
    rows, states = [], []
    for sc in scenarios:
        for ap in approaches:
            st = run_scenario(sc, ap)
            rows.append(evaluate_run(sc, ap, st))
            states.append((sc.scenario_id, ap, st))
    runs = pd.DataFrame(rows)
    return runs, summarize(runs), states


def export_results(runs: pd.DataFrame, summary: pd.DataFrame, states, results_dir: Path = RESULTS_DIR,
                   log_dir: Path = LOG_DIR, db_path: Optional[Path] = DB_PATH, docs_dir: Path = DOCS_DIR,
                   scenarios: Optional[List[Scenario]] = None) -> Dict[str, Path]:
    results_dir.mkdir(parents=True, exist_ok=True); log_dir.mkdir(parents=True, exist_ok=True)
    out = {"runs_csv": results_dir / "results_per_scenario.csv", "summary_csv": results_dir / "metrics_summary.csv",
           "events_jsonl": log_dir / "event_logs.jsonl", "events_csv": results_dir / "event_logs.csv"}
    runs.to_csv(out["runs_csv"], index=False)
    summary.to_csv(out["summary_csv"], index=False)
    ev_rows = []
    with open(out["events_jsonl"], "w", encoding="utf-8") as f:
        for sid, ap, st in states:
            for e in st.event_logs:
                rec = {"scenario_id": sid, "approach": ap, **json.loads(e.model_dump_json())}
                f.write(json.dumps(rec) + "\n")
                ev_rows.append({**{k: v for k, v in rec.items() if k != "data"}, "data": json.dumps(rec["data"])})
    pd.DataFrame(ev_rows).to_csv(out["events_csv"], index=False)
    fig_dir = results_dir / "figures"
    figs = plot_metric_bars(summary, fig_dir) + [plot_pass_matrix(runs, fig_dir), plot_latency_per_scenario(runs, fig_dir)]
    out["figures"] = fig_dir
    write_run_logs(states, log_dir / "scenarios")
    out["scenario_report"] = write_scenario_report(scenarios or SCENARIOS, runs, docs_dir / "SCENARIO_REPORT.md")
    out["run_logs"] = log_dir / "scenarios"
    if db_path is not None:
        save_to_sqlite(db_path, scenarios or SCENARIOS, runs, states)
        out["sqlite"] = db_path
    return out


def run_and_export(**kw) -> Tuple[pd.DataFrame, pd.DataFrame]:
    runs, summary, states = run_experiment()
    export_results(runs, summary, states, **kw)
    return runs, summary


if __name__ == "__main__":
    runs, summary = run_and_export()
    pd.set_option("display.width", 220); pd.set_option("display.max_columns", 30)
    print(summary.to_string(index=False))
    print("\nFailed checks:")
    print(runs.loc[~runs["passed"], ["scenario_id", "approach", "actual_status", "failed_checks"]].to_string(index=False))
