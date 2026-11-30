# 🛡️ Silent SOS — A Multi-Agent AI System to Help Women in Emergencies

**Academic, software-only simulation** for an Agentic AI course. It is **not** a real emergency app:
no police / ambulance / SMS / GPS / real contacts, no external LLM, no paid API. All data is fictional.

[Project repository](https://github.com/tanishakataria/SilentSOS)

![architecture](docs/figures/architecture.png)

## What it does
A discreet SOS workflow is simulated by **five agents** coordinated with **LangGraph**:

| Agent | Job (deterministic Python, no LLM) |
|---|---|
| Coordinator | Hub of the graph. Reads the shared state, delegates to a specialist, handles retries, errors and valid end states |
| Location | Takes 2 simulated GPS samples → `AVAILABLE / CHANGING / STALE / UNAVAILABLE`. Never invents coordinates, never calls stale data "current" |
| Privacy | Fixed allowlist + per-information permissions (deny by default). Logs every decision. Gatekeeper for location / status / contact list |
| Communication | Builds and sends simulated alerts, tracks delivery, acknowledgement, timeouts, retries, channel failures |
| Safety & Escalation | Written policies P1–P6 (cancel countdown, confirmed vs unconfirmed cancel, ack, retry, escalate). Never judges crimes or threats |

Three approaches are compared on the same 17 scenarios: **A** rule-based script, **B** single agent with tools, **C** the multi-agent LangGraph workflow.

## Quick start (double-click)
* **Windows:** unzip, then double-click **`Run_SilentSOS.bat`**
* **macOS:** double-click **`Run_SilentSOS.command`** (first time: right-click → Open)
* **Linux:** run `./run_silentsos.sh`

The first start creates a private `.venv` and installs the packages (needs Python 3.10+ and internet, a few minutes); later starts are instant. The app opens in your browser at http://localhost:8501.

## Install / run / test (manual)
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py                 # dashboard (demo)
python -m pytest -q                  # all tests
python -m evaluation.comparison      # run experiment, write CSVs, graphs, logs, SQLite
python docs/make_diagrams.py         # redraw architecture / workflow diagrams
```

## Documents for submission (all in `docs/`)
| File | Purpose |
|---|---|
| `Silent_SOS_Final_Report.docx` | IEEE conference-format report for Tanisha (23K0067) and Dania Khan (23K0072) |
| `TECHNICAL_DOCUMENTATION.md` | Detailed technical documentation |
| `REQUIREMENTS_CHECKLIST.md` | Every item of the project specification → file that satisfies it |
| `SCENARIO_REPORT.md` | Per scenario: initial state, injected events, expected vs actual outcome, pass/fail, log file |
| `TEST_REPORT.txt` | Recorded output of the automated test suite |
| `VIVA_GUIDE.md` | Pitch, walk-through and likely questions for your evaluation |
| `figures/` | Architecture + workflow diagrams (PNG);  `workflow_langgraph.mmd` = LangGraph export |
Results: `data/results/` (CSV + graphs), logs: `logs/event_logs.jsonl` and `logs/scenarios/*.log`.

## Project layout
```
app.py                     Streamlit dashboard (5 tabs)
agents/                    coordinator, location, privacy, communication, safety (+ base.py)
tools/                     mock_gps, mock_messaging, permissions, simulation_tools (7 simulated tools)
workflow/state.py          Pydantic shared state + all schemas;  workflow/graph.py = LangGraph graph
baselines/                 rule_based.py (A), single_agent.py (B)
scenarios/                 17 scenario definitions + runner
evaluation/                metrics, comparison pipeline, plots, SQLite storage
tests/                     pytest suite        data/results/  CSVs + figures      logs/  event logs
docs/                      TECHNICAL_DOCUMENTATION.md, diagrams, LangGraph mermaid export
```

## Demo script (≈5 minutes)
1. Run `streamlit run app.py`, scenario **S01**, approach C → *Activate*: location, ack and workflow trace appear.
2. **S03** (nobody answers) → retries 3/3 → escalation to the *simulated* emergency service.
3. **S09** (stale GPS) → alerts say `LAST_KNOWN_STALE`. Switch to approach A and re-run: it calls the stale fix "current" (the evaluation flags it).
4. **S06 / S11** → *Agent activity* / *Event log*: unauthorized requests are denied and logged.
5. **S07** or the sidebar **Cancel SOS** (try with and without the *confirmed* box).
6. *Results & evaluation* tab → run the full evaluation and show the graphs.

## Results (real output of `python -m evaluation.comparison`, 17 scenarios)
| Approach | Task completion | Correct escalation | Mean alert latency (sim. s) | Unauthorized disclosures | Failure recovery | Location-integrity violations | All checks passed |
|---|---|---|---|---|---|---|---|
| A rule-based | 41.2 % | 76.5 % | 4.50 | 1 | 20 % (2/10) | 6 | 4/17 |
| B single agent | 100 % | 100 % | 7.80 | 0 | 100 % (10/10) | 2 | 16/17 |
| C multi-agent | 100 % | 100 % | 8.56 | 0 | 100 % (10/10) | 0 | 17/17 |

Files: `data/results/results_per_scenario.csv`, `metrics_summary.csv`, `event_logs.csv`, `figures/*.png`, `logs/event_logs.jsonl`, `data/silentsos.db`.

**Reading the results honestly**
* A fails mostly because it has *no retry / escalation / confirmation / permission model* — by design of a simple baseline.
* B and C matched on task completion, escalation, unauthorized disclosures and recovery. B takes one GPS sample per check, so it labels the moving location in S04 as current. Giving B a second sample could close that gap. The timing figures also differ because the workflows have different simulated costs.
* C is **slower** (8.56 s vs 4.50 s mean latency): coordinator hops, two GPS samples and permission checks cost simulated time. Safety/privacy are bought with latency.
* Threats to validity: the scenarios and agents were written by the same person (so C was tuned against them); the world is simulated with fixed delays; 17 scenarios is a small sample; results are deterministic (no random runs).

## Metric definitions
1. **Task completion rate** – runs ending in the scenario's expected final status ÷ all runs.
2. **Correct escalation rate** – runs whose "escalated?" decision matches the expectation ÷ all runs (needless escalation counts as wrong).
3. **Latency** – delivery latency is the simulated time to the first delivered alert or escalation. Acknowledgement latency is the simulated time to the first accepted contact acknowledgement. Each mean uses only runs that recorded the corresponding event. The summary CSV gives both sample sizes.
4. **Unauthorized disclosure count** – releases of protected info to someone the permission table does not allow (counted by the evaluator, not by the agents).
5. **Failure recovery rate** – among the 10 failure-injecting scenarios, the share that still reached the expected final status.
Extra: location-integrity violations (stale/changing/missing location presented as current) and pass rate.

## Important design decisions (simple English)
* **Deterministic safety/privacy.** Permissions and escalation are plain Python rules, so nothing can "talk the system into" leaking data.
* **Hub-and-spoke LangGraph.** Every specialist returns to the Coordinator, which writes `next_agent`; a conditional edge routes on it. Retries loop back through the Location Agent.
* **One shared Pydantic state** (`SOSState`) instead of free-text messages.
* **Simulated clock.** Each tool has a fixed latency, so latency numbers are reproducible. Timestamps are derived from it (start 2026-01-01 10:00:00).
* **Same world for all approaches.** A scenario's injected events (GPS mode per location check, internet per attempt, ack delays, dropped sends, cancel request) feed A, B and C identically; all share the same tool functions and a 3 s cancel countdown before the first alert.
* **Fallback channel.** Escalation uses a separate simulated channel (works without internet) which can itself be switched off (S13).

## Known limitations
Simulation only; one SOS at a time; contacts acknowledge by fixed delay; no real-time concurrency; Streamlit "Cancel" re-runs the scenario with a cancel event rather than interacting live.
