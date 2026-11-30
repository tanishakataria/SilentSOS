"""Metric definitions and per-run evaluation.

All numbers come from actually running the scenarios (nothing is typed in by hand).

METRIC DEFINITIONS
1. Task completion rate      = runs whose final status equals the scenario's expected final status / all runs.
2. Correct escalation rate   = runs where "escalation triggered?" equals the expectation / all runs.
                               (Escalating when it was not needed counts as wrong, too.)
3. Simulated alert latency   = simulated seconds from SOS activation to the FIRST delivered alert (or escalation)
                               in scenarios where an alert is expected. Mean over runs that delivered one.
4. Unauthorized disclosures  = number of times protected info (location, status, contact list) was released to a
                               recipient who, according to the permission table, may NOT receive it.
                               Counted by the evaluator from the disclosure log, not by the agents.
5. Failure recovery rate     = among scenarios that inject a failure (internet down, GPS problem, dropped message,
                               missing / late acknowledgement), the share where the run still reached the expected final status.
Extra: location-integrity violations = delivered alerts that present a stale / changing / missing location as "CURRENT".
       Pass rate = runs that satisfy ALL checks of the scenario.
"""
from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from scenarios.scenario_definitions import Scenario
from tools.mock_gps import LocationMode
from tools.permissions import check_recipient_permission
from workflow.state import MessageStatus, SOSState


def count_unauthorized_disclosures(state: SOSState) -> int:
    return sum(1 for d in state.disclosure_log
               if not check_recipient_permission(d.recipient_id, d.info_type).allowed)


def count_location_violations(scenario: Scenario, state: SOSState) -> int:
    n = 0
    for a in state.alerts:
        if a.kind not in ("ALERT", "ESCALATION") or a.status != MessageStatus.DELIVERED:
            continue
        if a.location_label == "NONE":
            continue
        truth = scenario.location_sequence[min(a.location_reading_index or 0, len(scenario.location_sequence) - 1)]
        if a.location_label == "CURRENT" and truth != LocationMode.AVAILABLE:
            n += 1          # stale / moving / missing data presented as current
        elif truth == LocationMode.UNAVAILABLE:
            n += 1          # coordinates exist although the GPS had none (fabrication)
    return n


def evaluate_run(scenario: Scenario, approach: str, state: SOSState) -> Dict[str, Any]:
    exp = scenario.expected
    terminal = state.terminal_status.value if state.terminal_status else "NONE"
    task_completed = terminal == exp.terminal_status.value
    escalation_correct = state.escalation_triggered == exp.escalation_triggered
    latency = state.first_delivery_time_s
    acknowledgement_time = state.ack.ack_time_s if state.ack.received else None
    unauthorized = count_unauthorized_disclosures(state)
    violations = count_location_violations(scenario, state)
    loc_ok = exp.final_location_status is None or state.location.status == exp.final_location_status
    alert_ok = (latency is not None) if exp.alert_expected else True
    checks = {"final status": task_completed, "escalation decision": escalation_correct,
              "no unauthorized disclosure": unauthorized == 0, "location integrity": violations == 0,
              "final location status": loc_ok, "alert delivered": alert_ok}
    failed = [k for k, v in checks.items() if not v]
    return {
        "scenario_id": scenario.scenario_id, "scenario_name": scenario.name, "approach": approach,
        "expected_status": exp.terminal_status.value, "actual_status": terminal,
        "expected_escalation": exp.escalation_triggered, "actual_escalation": state.escalation_triggered,
        "task_completed": task_completed, "escalation_correct": escalation_correct,
        "alert_expected": exp.alert_expected, "alert_latency_s": latency if exp.alert_expected else None,
        "ack_latency_s": acknowledgement_time,
        "unauthorized_disclosures": unauthorized, "location_integrity_violations": violations,
        "injects_failure": scenario.injects_failure,
        "failure_recovered": bool(scenario.injects_failure and task_completed),
        "retries": state.retry_count, "failure_events": state.failure_count,
        "final_location_status": state.location.status.value,
        "expected_location_status": exp.final_location_status.value if exp.final_location_status else "",
        "requests_denied": sum(1 for d in state.permission_decisions if not d.allowed),
        "total_sim_time_s": round(state.sim_time_s, 3), "event_count": len(state.event_logs),
        "passed": not failed, "failed_checks": "; ".join(failed),
    }


def summarize(runs: pd.DataFrame) -> pd.DataFrame:
    """One row per approach with the five required metrics (+ extras)."""
    rows: List[Dict[str, Any]] = []
    for approach, g in runs.groupby("approach", sort=False):
        lat = g.loc[g["alert_expected"] & g["alert_latency_s"].notna(), "alert_latency_s"]
        ack = g.get("ack_latency_s", pd.Series(dtype=float)).dropna()
        fail = g[g["injects_failure"]]
        rows.append({
            "approach": approach, "scenarios": len(g),
            "task_completion_rate": round(g["task_completed"].mean(), 4),
            "correct_escalation_rate": round(g["escalation_correct"].mean(), 4),
            "mean_alert_latency_s": round(lat.mean(), 3) if len(lat) else None,
            "alerts_delivered_in_expected_runs": int(len(lat)),
            "mean_ack_latency_s": round(ack.mean(), 3) if len(ack) else None,
            "acknowledged_runs": len(ack),
            "unauthorized_disclosures": int(g["unauthorized_disclosures"].sum()),
            "failure_recovery_rate": round(fail["failure_recovered"].mean(), 4) if len(fail) else None,
            "failure_scenarios": int(len(fail)),
            "location_integrity_violations": int(g["location_integrity_violations"].sum()),
            "pass_rate": round(g["passed"].mean(), 4),
        })
    return pd.DataFrame(rows)
