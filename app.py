"""Silent SOS - Streamlit dashboard.  EVERYTHING SHOWN HERE IS SIMULATED.

Run with:  streamlit run app.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from evaluation.comparison import FIG_DIR, RESULTS_DIR, export_results, run_experiment
from evaluation.metrics import count_unauthorized_disclosures, evaluate_run
from scenarios.scenario_definitions import SCENARIOS, get_scenario
from scenarios.scenario_runner import APPROACH_C, APPROACH_LABELS, APPROACHES, run_scenario
from tools.permissions import TRUSTED_CONTACTS
from workflow.state import CancelRequest, EscalationState, MessageStatus, SOSState, TerminalStatus

ROOT = Path(__file__).resolve().parent
DOCS_FIG = ROOT / "docs" / "figures"

st.set_page_config(page_title="Silent SOS (SIMULATED)", page_icon="🛡️", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.4rem;}
.hero {background: linear-gradient(120deg,#4f46e5,#db2777); color:white; padding:1.2rem 1.5rem; border-radius:16px; margin-bottom:.8rem;}
.hero h1 {margin:0; font-size:1.9rem; color:white;} .hero p {margin:.3rem 0 0 0; opacity:.92;}
.sim-banner {background:#fef3c7; color:#92400e; border:1px solid #fcd34d; padding:.45rem .8rem; border-radius:10px; font-weight:600; margin-bottom:.8rem;}
.card {background:var(--secondary-background-color); border-radius:14px; padding:.9rem 1rem; border:1px solid rgba(128,128,128,.25); height:100%;}
.card h4 {margin:0 0 .5rem 0; font-size:.95rem; letter-spacing:.02em;}
.badge {display:inline-block; padding:.15rem .6rem; border-radius:999px; font-size:.8rem; font-weight:700; color:white;}
.b-green{background:#16a34a}.b-red{background:#dc2626}.b-amber{background:#d97706}.b-blue{background:#2563eb}.b-grey{background:#64748b}.b-pink{background:#db2777}
.chip {display:inline-block; padding:.1rem .55rem; margin:.1rem; border-radius:8px; font-size:.78rem; background:rgba(79,70,229,.15); border:1px solid rgba(79,70,229,.4);}
</style>
""", unsafe_allow_html=True)

BADGE = {
    "AVAILABLE": "b-green", "CHANGING": "b-amber", "STALE": "b-amber", "UNAVAILABLE": "b-red", "UNKNOWN": "b-grey",
    "DELIVERED": "b-green", "NOT_SENT": "b-grey", "BLOCKED_BY_PRIVACY": "b-pink",
    "COMPLETED_ACKNOWLEDGED": "b-green", "CANCELLED": "b-blue", "ESCALATED": "b-pink", "ESCALATION_FAILED": "b-red",
    "NO_ACKNOWLEDGEMENT": "b-red", "DELIVERY_FAILED": "b-red", "ERROR": "b-red",
    "NOT_TRIGGERED": "b-grey", "TRIGGERED": "b-amber", "FAILED": "b-red",
}


def badge(text: str, cls: str | None = None) -> str:
    return f'<span class="badge {cls or BADGE.get(text, "b-red" if text.startswith("FAILED") else "b-grey")}">{text}</span>'


def card(title: str, body_html: str):
    st.markdown(f'<div class="card"><h4>{title}</h4>{body_html}</div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ session state
for key, default in [("result", None), ("scenario_id", SCENARIOS[0].scenario_id), ("approach_used", APPROACH_C),
                     ("custom_run", False), ("custom_note", ""), ("experiment", None)]:
    st.session_state.setdefault(key, default)


def do_run(scenario_id: str, approach: str, cancel: CancelRequest | None = None, retries: int | None = None):
    sc = get_scenario(scenario_id).model_copy(deep=True)
    custom = False
    note = ""
    if cancel is not None:
        sc.cancel_request, custom = cancel, True
        note = f"user cancel at t={cancel.at_s}s, confirmed={cancel.confirmed}"
    if retries is not None and retries != sc.max_retries:
        sc.max_retries, custom = retries, True
        note = (note + "; " if note else "") + f"retry limit overridden to {retries}"
    st.session_state.update(result=run_scenario(sc, approach), scenario_id=scenario_id, approach_used=approach,
                            custom_run=custom, custom_note=note)


# ------------------------------------------------------------------ header + sidebar
st.markdown('<div class="hero"><h1>🛡️ Silent SOS</h1><p>A multi-agent AI system to help women in emergencies - '
            'academic, software-only prototype for an Agentic AI course.</p></div>', unsafe_allow_html=True)
st.markdown('<div class="sim-banner">SIMULATED: no real police, ambulance, SMS, GPS or personal data is used anywhere. '
            'Coordinates, contacts and messages are all fictional.</div>', unsafe_allow_html=True)

with st.sidebar:
    st.header("Simulation controls")
    sid = st.selectbox("Scenario", [s.scenario_id for s in SCENARIOS],
                       format_func=lambda i: f"{i} - {get_scenario(i).name}",
                       index=[s.scenario_id for s in SCENARIOS].index(st.session_state.scenario_id))
    approach = st.radio("Approach", APPROACHES, format_func=lambda a: APPROACH_LABELS[a], index=2)
    retry_limit = st.number_input("Retry limit", 0, 6, get_scenario(sid).max_retries, key=f"retry_{sid}",
                                  help="Configurable retry limit (scenario default shown).")
    sc = get_scenario(sid)
    st.caption(sc.description)
    if st.button("🚨 Activate SIMULATED SOS", type="primary", width="stretch"):
        do_run(sid, approach, retries=int(retry_limit))
    st.divider()
    st.subheader("Cancel SOS")
    cancel_at = st.number_input("Cancel pressed at (simulated seconds)", 0.0, 120.0, 1.0, 0.5)
    cancel_ok = st.checkbox("Cancellation confirmed (simulated PIN)", value=True)
    if st.button("✋ Cancel SOS", width="stretch"):
        do_run(sid, approach, cancel=CancelRequest(at_s=cancel_at, confirmed=cancel_ok), retries=int(retry_limit))
    st.divider()
    if st.button("♻️ Reset simulation", width="stretch"):
        for k in ("result", "custom_run", "custom_note"):
            st.session_state[k] = None if k == "result" else (False if k == "custom_run" else "")
        st.rerun()

res: SOSState | None = st.session_state.result
tab_live, tab_agents, tab_log, tab_eval, tab_arch = st.tabs(
    ["📟 Live dashboard", "🤖 Agent activity", "📜 Event log", "📊 Results & evaluation", "🏗️ Architecture"])

# ------------------------------------------------------------------ live dashboard
with tab_live:
    if res is None:
        st.info("Pick a scenario in the sidebar and press **Activate SIMULATED SOS**.")
        sc = get_scenario(sid)
        c1, c2 = st.columns(2)
        c1.markdown("**Initial state (scenario)**"); c1.json(sc.initial_state_summary())
        c2.markdown("**Injected events**"); c2.write(sc.injected_events)
        c2.markdown(f"**Expected outcome:** `{sc.expected.terminal_status.value}`")
    else:
        term = res.terminal_status.value if res.terminal_status else "RUNNING"
        m = st.columns(5)
        m[0].metric("Final status", term)
        m[1].metric("SOS status", res.sos_status.value)
        m[2].metric("Simulated time", f"{res.sim_time_s:.1f} s")
        m[3].metric("Retries", f"{res.retry_count}/{res.max_retries}")
        m[4].metric("Approach", APPROACH_LABELS[st.session_state.approach_used].split(":")[0])
        st.caption(f"Scenario {res.scenario_id} - {get_scenario(res.scenario_id).name} "
                   f"{'(custom run: ' + st.session_state.custom_note + ')' if st.session_state.custom_run else ''}")
        r1 = st.columns(3)
        with r1[0]:
            loc = res.location
            coords = (f"{loc.latitude}, {loc.longitude} (fictional)" if loc.latitude is not None else "none - not invented")
            card("1. Simulated location", f"{badge(loc.status.value)}<br><small>current: {loc.is_current}</small><br>"
                 f"<small>coordinates: {coords}</small><br><small>{loc.note}</small>")
        with r1[1]:
            net = {None: "not checked", True: "ONLINE", False: "OFFLINE"}[res.internet_online]
            card("2. Simulated internet", f"{badge(net, 'b-green' if res.internet_online else 'b-red' if res.internet_online is False else 'b-grey')}"
                 f"<br><small>send attempts made: {res.attempts_made}</small><br><small>failures logged: {res.failure_count}</small>")
        with r1[2]:
            done = res.terminal_status is not None
            card("12. Coordinator workflow", f"{badge(term)}<br><small>{'finished' if done else 'running'} after "
                 f"{len([n for n in res.node_trace if n != 'coordinator']) or len(res.event_logs)} "
                 f"{'agent steps' if res.node_trace else 'events (no graph in this approach)'}</small>")
        st.write("")
        r2 = st.columns(3)
        with r2[0]:
            ack = res.ack
            card("8. Contact acknowledgement",
                 badge("RECEIVED" if ack.received else "NONE", "b-green" if ack.received else "b-grey") +
                 (f"<br><small>from {ack.contact_id} at t={ack.ack_time_s}s {'(DELAYED)' if ack.delayed else ''}</small>" if ack.received else ""))
        with r2[1]:
            ds = [a.status for a in res.alerts if a.kind == "ALERT"]
            card("9. Communication status",
                 f"{badge(MessageStatus.DELIVERED.value if MessageStatus.DELIVERED in ds else (ds[-1].value if ds else 'NOT_SENT'))}"
                 f"<br><small>alert messages: {len(ds)}, delivered: {sum(s == MessageStatus.DELIVERED for s in ds)}</small>")
        with r2[2]:
            denied = sum(1 for d in res.permission_decisions if not d.allowed)
            bad = count_unauthorized_disclosures(res)
            card("10. Privacy check status",
                 f"{badge('NO LEAKS' if bad == 0 else f'{bad} UNAUTHORIZED', 'b-green' if bad == 0 else 'b-red')}"
                 f"<br><small>checks: {len(res.permission_decisions)}, denied: {denied}</small>")
        st.write("")
        r3 = st.columns(2)
        with r3[0]:
            esc = res.escalation_state.value
            card("11. Escalation status", f"{badge(esc)}<br><small>cancellation: {res.cancellation_state.value}</small>")
        with r3[1]:
            chips = "".join(f'<span class="chip">{n}</span>' for n in res.node_trace) or "<small>baseline approach: no graph nodes</small>"
            card("Workflow trace (LangGraph nodes)", chips)

        st.subheader("7. Trusted contacts (SIMULATED)")
        rows = []
        for cid, c in TRUSTED_CONTACTS.items():
            plan = res.contact_permissions.get(cid)
            rows.append({"ID": cid, "Name": c.display_name, "Role": c.role,
                         "May get alerts": "yes" if "ALERT" in {i.value for i in c.allowed} else "no",
                         "May get location": "yes" if "LOCATION" in {i.value for i in c.allowed} else "no",
                         "Message status": res.message_status.get(cid, MessageStatus.NOT_SENT).value,
                         "Acknowledged": "yes" if res.ack.received and res.ack.contact_id == cid else "-"})
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        st.subheader("Scenario: expected vs actual")
        sc = get_scenario(res.scenario_id)
        if st.session_state.custom_run:
            st.warning("Custom run (cancel / retry override): the scenario's expected outcome does not apply.")
        else:
            row = evaluate_run(sc, st.session_state.approach_used, res)
            ca, cb = st.columns(2)
            ca.markdown("**Initial state**"); ca.json(sc.initial_state_summary())
            ca.markdown("**Injected events**"); ca.write(sc.injected_events)
            cb.markdown(f"**Expected:** `{row['expected_status']}`, escalation = `{row['expected_escalation']}`")
            cb.markdown(f"**Actual:** `{row['actual_status']}`, escalation = `{row['actual_escalation']}`")
            (cb.success if row["passed"] else cb.error)(f"{'PASS' if row['passed'] else 'FAIL'}"
                                                        + ("" if row["passed"] else f" - failed checks: {row['failed_checks']}"))

# ------------------------------------------------------------------ agent activity
with tab_agents:
    if res is None:
        st.info("Run a scenario to see what each agent did.")
    else:
        df = pd.DataFrame([{"seq": e.seq, "time": e.timestamp, "sim_s": e.sim_time_s, "actor": e.actor,
                            "type": e.event_type.value, "message": e.message} for e in res.event_logs])
        st.caption("13. Agent activity - every event is attributed to the agent or baseline that produced it.")
        summary = df.groupby("actor").agg(events=("seq", "count"), first_t=("sim_s", "min"), last_t=("sim_s", "max")).reset_index()
        st.dataframe(summary, width="stretch", hide_index=True)
        for actor, g in df.groupby("actor", sort=False):
            with st.expander(f"{actor} ({len(g)} events)"):
                st.dataframe(g[["time", "type", "message"]], width="stretch", hide_index=True)
        if res.agent_results:
            st.markdown("**Latest result reported by each agent (structured)**")
            st.json({k: v for k, v in res.agent_results.items()})

# ------------------------------------------------------------------ event log
with tab_log:
    if res is None:
        st.info("No events yet.")
    else:
        df = pd.DataFrame([{"seq": e.seq, "timestamp": e.timestamp, "sim_s": e.sim_time_s, "actor": e.actor,
                            "type": e.event_type.value, "message": e.message, "data": str(e.data)} for e in res.event_logs])
        f1, f2 = st.columns(2)
        types = f1.multiselect("Event types", sorted(df["type"].unique()), default=sorted(df["type"].unique()))
        actors = f2.multiselect("Actors", sorted(df["actor"].unique()), default=sorted(df["actor"].unique()))
        view = df[df["type"].isin(types) & df["actor"].isin(actors)]
        st.dataframe(view, width="stretch", hide_index=True, height=480)
        st.download_button("Download this log (CSV)", view.to_csv(index=False), f"event_log_{res.scenario_id}.csv", "text/csv")

# ------------------------------------------------------------------ evaluation
with tab_eval:
    st.markdown("Runs **every scenario with all three approaches** and computes the five metrics from the real executions.")
    if st.button("▶ Run full evaluation (17 scenarios x 3 approaches)"):
        with st.spinner("Running..."):
            runs, summary, states = run_experiment()
            export_results(runs, summary, states)
            st.session_state.experiment = (runs, summary)
    exp = st.session_state.experiment
    runs_path = RESULTS_DIR / "results_per_scenario.csv"
    summary_path = RESULTS_DIR / "metrics_summary.csv"
    if exp is None and runs_path.is_file() and summary_path.is_file():
        exp = (pd.read_csv(runs_path), pd.read_csv(summary_path))
        st.caption("Showing the last exported results from data/results/ (press the button to recompute).")
    if exp is None:
        st.info("No results yet - press the button above.")
    else:
        runs, summary = exp
        st.subheader("Summary per approach")
        st.dataframe(summary, width="stretch", hide_index=True)
        st.subheader("Per scenario")
        view = runs.reindex(columns=["scenario_id", "approach", "expected_status", "actual_status", "alert_latency_s", "ack_latency_s",
                     "unauthorized_disclosures", "location_integrity_violations", "retries", "passed", "failed_checks"])
        st.dataframe(view, width="stretch", hide_index=True)
        d1, d2 = st.columns(2)
        d1.download_button("Download per-scenario CSV", runs.to_csv(index=False), "results_per_scenario.csv", "text/csv")
        d2.download_button("Download summary CSV", summary.to_csv(index=False), "metrics_summary.csv", "text/csv")
        for img in ["rates_by_approach.png", "latency_and_safety.png", "pass_fail_matrix.png", "latency_per_scenario.png"]:
            if (FIG_DIR / img).exists():
                st.image(str(FIG_DIR / img), width="stretch")

# ------------------------------------------------------------------ architecture
with tab_arch:
    for img, cap in [("architecture.png", "Architecture"), ("workflow.png", "Workflow")]:
        if (DOCS_FIG / img).exists():
            st.subheader(cap); st.image(str(DOCS_FIG / img), width="stretch")
        else:
            st.info("Run `python docs/make_diagrams.py` to create the diagrams.")
