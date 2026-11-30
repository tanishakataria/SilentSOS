import pandas as pd
import pytest

from baselines.rule_based import run_rule_based
from baselines.single_agent import run_single_agent
from evaluation.comparison import export_results, run_experiment
from evaluation.metrics import count_location_violations, count_unauthorized_disclosures, evaluate_run, summarize
from scenarios.scenario_definitions import SCENARIOS, get_scenario
from scenarios.scenario_runner import APPROACHES, APPROACH_A, APPROACH_B, APPROACH_C, run_scenario
from workflow.state import DisclosureRecord, InfoType


# ---------------------------------------------------------------- the 3 approaches are really different
def test_approaches_have_distinct_execution_structure():
    sc = get_scenario("S03")
    a, b, c = (run_scenario(sc, ap) for ap in APPROACHES)
    assert a.node_trace == [] and b.node_trace == []          # no graph for A or B
    assert "coordinator" in c.node_trace                      # graph only for C
    assert {e.actor for e in a.event_logs} == {"RuleBasedSOS"}
    assert {e.actor for e in b.event_logs} == {"SingleAgent"}
    assert {"CoordinatorAgent", "LocationAgent", "PrivacyAgent", "CommunicationAgent",
            "SafetyEscalationAgent"} <= {e.actor for e in c.event_logs}

def test_rule_based_has_no_retry_and_no_escalation():
    st = run_rule_based(get_scenario("S03"))
    assert st.retry_count == 0 and st.attempts_made == 1 and not st.escalation_triggered
    assert st.terminal_status.value == "NO_ACKNOWLEDGEMENT"

def test_rule_based_cannot_recover_from_internet_outage():
    assert run_rule_based(get_scenario("S02")).terminal_status.value == "DELIVERY_FAILED"

def test_single_agent_retries_and_escalates():
    st = run_single_agent(get_scenario("S03"))
    assert st.retry_count == 3 and st.escalation_state.value == "DELIVERED"

def test_single_agent_uses_permission_tool():
    st = run_single_agent(get_scenario("S11"))
    assert count_unauthorized_disclosures(st) == 0 and st.permission_decisions

def test_same_scenario_same_inputs_for_all_approaches():
    for sc in SCENARIOS:
        envs = [sc.make_env().model_dump() for _ in APPROACHES]
        assert envs[0] == envs[1] == envs[2]

def test_rule_based_discloses_to_unpermitted_contact_in_contact_book():
    assert count_unauthorized_disclosures(run_rule_based(get_scenario("S11"))) == 1

def test_rule_based_still_refuses_unknown_requester():
    assert count_unauthorized_disclosures(run_rule_based(get_scenario("S06"))) == 0


# ---------------------------------------------------------------- metrics
def test_unauthorized_disclosure_counting_uses_permission_table():
    st = run_scenario(get_scenario("S01"), APPROACH_C)
    assert count_unauthorized_disclosures(st) == 0
    st.disclosure_log.append(DisclosureRecord(recipient_id="C3", info_type=InfoType.LOCATION, channel="X", sim_time_s=0))
    st.disclosure_log.append(DisclosureRecord(recipient_id="NOBODY", info_type=InfoType.SOS_STATUS, channel="X", sim_time_s=0))
    assert count_unauthorized_disclosures(st) == 2

def test_location_violation_detects_stale_called_current():
    sc = get_scenario("S09")
    assert count_location_violations(sc, run_scenario(sc, APPROACH_A)) > 0
    assert count_location_violations(sc, run_scenario(sc, APPROACH_C)) == 0

def test_evaluate_run_fields_for_known_case():
    sc = get_scenario("S03")
    row = evaluate_run(sc, APPROACH_A, run_scenario(sc, APPROACH_A))
    assert row["task_completed"] is False and row["escalation_correct"] is False and row["passed"] is False
    assert "escalation decision" in row["failed_checks"]

def test_summary_math_on_handmade_table():
    runs = pd.DataFrame([
        dict(approach="X", task_completed=True, escalation_correct=True, alert_expected=True, alert_latency_s=2.0,
             unauthorized_disclosures=0, injects_failure=True, failure_recovered=True, location_integrity_violations=0, passed=True),
        dict(approach="X", task_completed=False, escalation_correct=True, alert_expected=True, alert_latency_s=4.0,
             unauthorized_disclosures=2, injects_failure=True, failure_recovered=False, location_integrity_violations=1, passed=False),
        dict(approach="X", task_completed=True, escalation_correct=False, alert_expected=False, alert_latency_s=None,
             unauthorized_disclosures=1, injects_failure=False, failure_recovered=False, location_integrity_violations=0, passed=False),
        dict(approach="X", task_completed=True, escalation_correct=True, alert_expected=True, alert_latency_s=None,
             unauthorized_disclosures=0, injects_failure=False, failure_recovered=False, location_integrity_violations=0, passed=True),
    ])
    r = summarize(runs).iloc[0]
    assert r["task_completion_rate"] == 0.75 and r["correct_escalation_rate"] == 0.75
    assert r["mean_alert_latency_s"] == 3.0 and r["alerts_delivered_in_expected_runs"] == 2
    assert r["unauthorized_disclosures"] == 3 and r["failure_recovery_rate"] == 0.5
    assert r["location_integrity_violations"] == 1 and r["pass_rate"] == 0.5


# ---------------------------------------------------------------- full pipeline
@pytest.fixture(scope="module")
def experiment():
    return run_experiment()

def test_experiment_has_row_for_every_scenario_and_approach(experiment):
    runs, summary, states = experiment
    assert len(runs) == len(SCENARIOS) * 3 == len(states)
    assert list(summary["approach"]) == APPROACHES


def test_acknowledgement_latency_is_distinct_from_delivery(experiment):
    runs, summary, _ = experiment
    multi = runs[runs["approach"] == APPROACH_C].set_index("scenario_id")
    assert multi.loc["S01", "ack_latency_s"] > multi.loc["S01", "alert_latency_s"]
    assert pd.isna(multi.loc["S03", "ack_latency_s"])
    assert multi.loc["S03", "alert_latency_s"] > 0
    assert summary.set_index("approach").loc[APPROACH_C, "acknowledged_runs"] == multi["ack_latency_s"].count()

def test_multi_agent_passes_all_and_baselines_not_forced_equal(experiment):
    runs, summary, _ = experiment
    s = summary.set_index("approach")
    assert s.loc[APPROACH_C, "pass_rate"] == 1.0
    assert s.loc[APPROACH_A, "pass_rate"] < s.loc[APPROACH_B, "pass_rate"] <= 1.0
    # honest trade-off: the extra safety logic costs simulated time
    assert s.loc[APPROACH_C, "mean_alert_latency_s"] > s.loc[APPROACH_A, "mean_alert_latency_s"]

def test_experiment_is_deterministic(experiment):
    runs, _, _ = experiment
    runs2, _, _ = run_experiment()
    pd.testing.assert_frame_equal(runs, runs2)

def test_export_creates_csvs_logs_graphs_and_sqlite(experiment, tmp_path):
    runs, summary, states = experiment
    out = export_results(runs, summary, states, results_dir=tmp_path / "r", log_dir=tmp_path / "l",
                         db_path=tmp_path / "x.db", docs_dir=tmp_path / "d")
    for k in ("runs_csv", "summary_csv", "events_jsonl", "events_csv", "sqlite"):
        assert out[k].exists() and out[k].stat().st_size > 0, k
    pngs = {p.name for p in (tmp_path / "r" / "figures").glob("*.png")}
    assert {"rates_by_approach.png", "latency_and_safety.png", "pass_fail_matrix.png", "latency_per_scenario.png"} <= pngs
    assert (tmp_path / "d" / "SCENARIO_REPORT.md").read_text().count("## S") == len(SCENARIOS)
    assert len(list((tmp_path / "l" / "scenarios").glob("*.log"))) == len(SCENARIOS) * 3
    import sqlite3
    with sqlite3.connect(out["sqlite"]) as con:
        assert con.execute("select count(*) from scenarios").fetchone()[0] == len(SCENARIOS)
        assert con.execute("select count(*) from runs").fetchone()[0] == len(runs)
        assert con.execute("select count(*) from events").fetchone()[0] > 100
