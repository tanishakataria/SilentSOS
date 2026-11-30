# Requirements checklist (project specification → evidence in this project)

Everything below was implemented and verified by running it (see `docs/TEST_REPORT.txt`, `data/results/`, `logs/`).

## Tech stack
| Requirement | Where |
|---|---|
| Python | whole project |
| LangGraph orchestration | `workflow/graph.py` (StateGraph, conditional edges, 5 nodes) |
| Streamlit UI | `app.py` |
| Pydantic structured data | `workflow/state.py`, tool request/result models in `tools/` |
| pytest | `tests/` and the recorded run in `docs/TEST_REPORT.txt` |
| SQLite for scenarios + results | `evaluation/storage.py` → `data/silentsos.db` (tables `scenarios`, `runs`, `events`) |
| Pandas evaluation / Matplotlib graphs | `evaluation/metrics.py`, `comparison.py`, `plots.py` |
| Free / open source, no paid API, works without an LLM | `requirements.txt` has no LLM or paid service; all decisions are deterministic Python |

## Five agents
| Agent | File | Requirement coverage |
|---|---|---|
| Coordinator | `agents/coordinator.py` | manages workflow, delegates, updates shared state, transitions, collects results, valid completion + error states |
| Location | `agents/location_agent.py` | Available / Changing / Stale / Unavailable; synthetic coordinates only; never fabricates; stale never current; structured `LocationInfo`; failures handled |
| Communication | `agents/communication_agent.py` | alert creation/sending, delivery status, acknowledgement, delayed ack, timeout, configurable retry limit, simulated failures, no real messaging API |
| Privacy | `agents/privacy_agent.py` + `tools/permissions.py` | predefined allowlist, permission check before sharing, unauthorized requests denied, no LLM override, decisions logged, no unnecessary sensitive data |
| Safety & Escalation | `agents/safety_agent.py` | cancellation, confirmation states, retry + escalation rules, no criminal identification / crime inference / threat judgement, policy-driven escalation (P1–P6) |

## Shared state
`workflow/state.py` → `SOSState`: SOS status, scenario id, location status + coordinates, internet status, contact permissions, message status, acknowledgement, retry count, cancellation state, escalation state, agent results, event logs, timestamps. Structured data only (no free-text hand-offs).

## Workflow (LangGraph)
Agent nodes, edges, conditional routing (`route_from_coordinator`), shared state, error handling (crash → `ERROR` terminal), cancellation, retry loop, policy-based routing, valid terminal states → `workflow/graph.py`. Diagrams: `docs/figures/architecture.png`, `docs/figures/workflow.png`, `docs/workflow_langgraph.mmd`.

## Simulated tools (`tools/`)
`get_simulated_location()`, `simulate_internet_status()`, `send_simulated_alert()`, `simulate_acknowledgement()`, `check_recipient_permission()`, `simulate_cancellation()`, `record_event()` – structured inputs/outputs, error handling (tools return `ok/error`, never raise).

## Streamlit dashboard – 16 required items (`app.py`)
1 title + description (header) · 2 SOS activation button · 3 Cancel SOS · 4 scenario selection · 5 location status card · 6 internet status card · 7 trusted contacts table · 8 acknowledgement card · 9 communication card · 10 privacy check card · 11 escalation card · 12 coordinator workflow card + node trace · 13 "Agent activity" tab · 14 "Event log" tab (filters + download) · 15 "Results & evaluation" tab · 16 Reset. Everything is labelled SIMULATED; no real data.

## Scenarios (need ≥ 8; there are 17) – `scenarios/scenario_definitions.py`
Required 1–8 = S01–S08 (normal, internet down, no ack, changing location, GPS unavailable, unauthorized recipient, accidental SOS + cancel, delayed ack). Extra: S09 stale GPS, S10 stale→fresh, S11 allowlisted contact without location permission, S12 internet permanently down, S13 all channels down, S14 cancel after alert, S15 unconfirmed cancel, S16 dropped message, S17 retry limit 1.
Each has initial state, injected events, expected outcome, actual outcome, pass/fail and event logs → `docs/SCENARIO_REPORT.md`, `data/results/results_per_scenario.csv`, `logs/scenarios/*.log`.

## Comparative experiment
A rule-based (`baselines/rule_based.py`), B single agent (`baselines/single_agent.py`), C multi-agent (graph). Each approach uses a distinct code path with the same scenarios, tools, injected events and criteria. B and C tie on task completion, escalation, unauthorized disclosures and recovery. The evaluation records delivery and acknowledgement time separately.

## Metrics – `evaluation/metrics.py` (definitions in its docstring and README)
Task completion rate · correct escalation rate · simulated alert latency · unauthorized disclosure count · failure recovery rate (+ extra: location-integrity violations, pass rate). Outputs: comparative tables, CSVs (`data/results/*.csv`), graphs (`data/results/figures/*.png`), summary statistics, event logs (`logs/event_logs.jsonl`, `logs/scenarios/*.log`). All numbers come from real executions.

## Logging
SOS activation, agent invocation, tool invocation, permission checks, alert attempts, acknowledgement status, retries, failures, cancellation, escalation decisions, workflow completion – readable simulated timestamps, no personal data (`tests/test_scenarios.py::test_event_log_covers_required_event_types`).

## Testing – `tests/`, report in `docs/TEST_REPORT.txt`
Each agent, simulated tools, privacy enforcement, unauthorized recipients, stale + unavailable GPS, retry limits, cancellation, failure handling, LangGraph transitions, scenario execution, evaluation metrics, comparative execution, plus Streamlit smoke tests.

## Process rules
Phases 1–9 followed; no real emergency APIs / location / contacts; no paid APIs; modular, student-readable code; decisions explained in README and `docs/TECHNICAL_DOCUMENTATION.md`; scope kept to a two-month course project.

## Final deliverables
Working project ✔ · LangGraph multi-agent architecture ✔ · five agents ✔ · simulated GPS/messaging tools ✔ · Streamlit interface ✔ · ≥ 8 scenarios ✔ · rule-based baseline ✔ · single-agent baseline ✔ · multi-agent ✔ · comparative evaluation ✔ · graphs ✔ · CSV results ✔ · event logs ✔ · automated tests ✔ · architecture diagram ✔ · workflow diagram ✔ · README with setup ✔ · final technical documentation ✔ (`docs/TECHNICAL_DOCUMENTATION.md` and `docs/Silent_SOS_Final_Report.docx`) · demo-ready app ✔ (double-click launcher).
