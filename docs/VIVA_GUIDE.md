# Viva / evaluation guide (for the student)

## 30-second pitch
"Silent SOS is a software-only simulation of a discreet emergency workflow. A Coordinator agent runs a LangGraph graph and delegates to four specialists: Location, Privacy, Communication and Safety/Escalation. They share one Pydantic state. All safety and privacy decisions are deterministic Python rules, no LLM. I compared it with a rule-based script and a single agent on 17 reproducible scenarios using five metrics."

## Walk-through of one run (S03: nobody answers)
1. Coordinator logs activation → asks **Location** (2 GPS samples → AVAILABLE).
2. Coordinator → **Privacy**: builds who may get alerts/location; handles info requests.
3. Coordinator → **Safety**: 3 s cancel countdown, nobody cancels → PROCEED.
4. Coordinator → **Communication**: sends to C1, C2 (delivered), waits 30 s.
5. Coordinator → **Safety**: timeout → RETRY. Coordinator increments `retry_count`, Location refreshes, Communication resends.
6. After 3 retries: Safety policy **P6** → ESCALATE → **Privacy** checks the emergency recipient → **Communication** sends via the fallback channel → terminal state `ESCALATED`.

## Likely questions
* **Why is it really multi-agent?** Five classes with separate responsibilities, separate tests, and a LangGraph graph where only the Coordinator decides the next node; they communicate only through `SOSState`.
* **Why no LLM?** Spec requires the core to work without one and safety/privacy must be deterministic and testable; an LLM could be argued out of a rule.
* **How do you know privacy cannot be bypassed?** Deny-by-default table in `tools/permissions.py`; Communication only adds location if the Privacy plan allows it; the *evaluator* independently re-checks every disclosure; tests include a mutation check (breaking the table makes tests fail).
* **What does stale GPS do?** It is kept but labelled `LAST_KNOWN_STALE`, `is_current=False`; unavailable GPS gives no coordinates.
* **Does it detect crime?** No. Escalation only happens when communication fails after the retry limit (policy P6). A test scans all logs for crime/threat words.
* **Were the baselines fair?** Same tools, same injected events, same metrics, same 3 s cancel countdown. A is deliberately simple (no retry/escalation/permissions). B is a reasonable single loop; it differs from C only by taking one GPS sample (so S04 fails) and by having no separate agents.
* **How did the single and multi-agent workflows compare?** They tied on completion, escalation, disclosure count and recovery. C detected movement in S04 using a second GPS sample. Its mean delivery latency was 8.56 simulated seconds versus 7.80 for B.
* **What does latency mean?** Simulated seconds computed from fixed tool delays, not real time.
* **Threats to validity?** I wrote scenarios and agents; small, deterministic sample; fixed delays; simplified contact behaviour.
* **How is it reproducible?** No randomness; fixed simulated start time; `test_experiment_is_deterministic` runs twice and compares.

## Where to look in the code
State `workflow/state.py` · graph `workflow/graph.py` · routing table `agents/coordinator.py` · policies `agents/safety_agent.py` · permissions `tools/permissions.py` · scenarios `scenarios/scenario_definitions.py` · metrics `evaluation/metrics.py`.

## Demo order
See "Demo script" in `README.md`.
