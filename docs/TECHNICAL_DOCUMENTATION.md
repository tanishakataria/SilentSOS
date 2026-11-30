# Silent SOS – Technical Documentation

## 1. Shared state (`workflow/state.py`)
`SOSState` (Pydantic) is the only thing agents exchange. Main groups: identity (`scenario_id`, `approach`), status (`sos_status`, `terminal_status`),
coordinator bookkeeping (`task`, `next_agent`, `last_agent`, `node_trace`), environment readings (`location`, `internet_online`), privacy
(`contact_permissions`, `permission_decisions`, `disclosure_log`), communication (`message_status`, `alerts`, `delivery_times`, `ack`, `attempts_made`),
safety (`retry_count`, `max_retries`, `cancel_request`, `cancellation_state`, `escalation_state`), and `agent_results`, `event_logs`, `sim_time_s`.
Valid terminal states: `COMPLETED_ACKNOWLEDGED, CANCELLED, ESCALATED, ESCALATION_FAILED` (+ `NO_ACKNOWLEDGEMENT, DELIVERY_FAILED` for the baselines, `ERROR` as safety net).

## 2. Agent inputs / outputs
| Agent | Task(s) | Reads | Writes |
|---|---|---|---|
| Coordinator | route | `last_agent, task, safety_decision, escalation_state` | `next_agent, task, retry_count, terminal_status` |
| Location | `LOCATION`, `REFRESH_LOCATION` | env GPS tool | `location` |
| Privacy | `PRIVACY_PRESEND`, `PRIVACY_ESCALATION` | allowlist, `info_requests`, `location` | `contact_permissions`, `escalation_plan`, `permission_decisions`, `disclosure_log` |
| Communication | `SEND`, `SEND_ESCALATION`, `SEND_CANCEL_NOTICE` | plans, `location` | `alerts, message_status, delivery_times, ack_candidate_time_s, window_end_s, escalation_state` |
| Safety | `SAFETY_PRESEND`, `SAFETY_EVAL` | `cancel_request, ack_candidate_time_s, retry_count` | `safety_decision, cancellation_state, ack, escalation_state` |

## 3. Workflow (`workflow/graph.py`)
`START → coordinator → {location | privacy | communication | safety} → coordinator → … → END`.
Normal order: location → privacy → safety (cancel countdown) → communication → safety (evaluate) → done.
Safety decisions: `PROCEED, CANCEL, ACK, RETRY, ESCALATE`. RETRY loops via location refresh → communication; ESCALATE goes privacy (check emergency recipient) → communication (fallback channel).
Errors: any agent exception is caught in the node wrapper, logged as `FAILURE`, and the Coordinator ends the run in `ERROR`. A 60-step budget prevents loops.
Diagram: `docs/figures/workflow.png`; raw LangGraph export: `docs/workflow_langgraph.mmd`.

## 4. Simulated tools (`tools/`)
`get_simulated_location, simulate_internet_status, send_simulated_alert, simulate_acknowledgement, check_recipient_permission, simulate_cancellation, record_event`.
Each takes a Pydantic request (or plain arguments) and returns a structured result with `ok/error`; tools never raise to the caller.

## 5. Safety policies (`agents/safety_agent.py`)
P1 confirmed cancel before first alert stops the SOS · P2 confirmed cancel while waiting stops it and sends a cancel notice · P3 unconfirmed cancel rejected ·
P4 first acknowledgement ends the SOS · P5 timeout/failed delivery → retry while retries remain · P6 retries exhausted → escalate.
No policy depends on guessing whether a crime or threat occurred (tested by scanning all logs for such words).

## 6. Scenarios
S01 normal · S02 internet down then back · S03 no ack · S04 changing GPS · S05 GPS unavailable · S06 unknown requester · S07 accidental SOS cancelled ·
S08 delayed ack · S09 stale GPS · S10 stale then fresh GPS · S11 allowlisted contact without location permission · S12 internet permanently down (fallback escalates) ·
S13 all channels down · S14 cancel after alerts sent · S15 unconfirmed cancel · S16 dropped message · S17 retry limit = 1.
Each has initial state, injected events, expected outcome (`ExpectedOutcome`), actual outcome and pass/fail (in the results CSV and dashboard) and event logs.

## 7. The three approaches
* **A – `baselines/rule_based.py`**: fixed script. One GPS read (any coordinates = current), 3 s cancel countdown (any tap cancels), one send to all notify contacts, one wait, stop. Answers info requests for anyone in the contact book. No retry/escalation/notice.
* **B – `baselines/single_agent.py`**: one class with a plan loop (act → observe → decide). Uses the permission and cancellation tools, retries, back-off, escalation. One GPS sample per check; everything in one function.
* **C – LangGraph multi-agent** as above.
All share `AgentBase.send_message`, the same tool functions and the same injected environment.

## 8. Testing (`python -m pytest -q`)
Tools · each agent · privacy enforcement · unknown/unpermitted recipients · stale/unavailable GPS · retry limits · cancellation · failure handling · LangGraph topology and transitions ·
scenario execution and reproducibility · approach distinctness · metric maths · export pipeline (CSV, figures, SQLite) · Streamlit smoke tests (AppTest).
Sanity check done during development: deliberately breaking the permission table / stale-GPS rule makes tests fail.

## 9. Possible extensions
Randomised scenario generation with seeds, confidence intervals, a second GPS sample for approach B, live (non-replay) cancel in the UI, an optional LLM *only* for explaining logs (never for decisions).
