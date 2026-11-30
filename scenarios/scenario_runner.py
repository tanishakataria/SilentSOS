"""Run one scenario with one approach and return the final shared state."""
from __future__ import annotations

from typing import List, Optional

from baselines.rule_based import run_rule_based
from baselines.single_agent import run_single_agent
from scenarios.scenario_definitions import SCENARIOS, Scenario
from workflow.graph import run_workflow
from workflow.state import SOSState

APPROACH_A, APPROACH_B, APPROACH_C = "A_RULE_BASED", "B_SINGLE_AGENT", "C_MULTI_AGENT"
APPROACHES = [APPROACH_A, APPROACH_B, APPROACH_C]
APPROACH_LABELS = {APPROACH_A: "A: Rule-based", APPROACH_B: "B: Single agent", APPROACH_C: "C: Multi-agent"}


def run_scenario(scenario: Scenario, approach: str = APPROACH_C) -> SOSState:
    """Every run builds a fresh environment, so results are fully reproducible."""
    if approach == APPROACH_A:
        return run_rule_based(scenario)
    if approach == APPROACH_B:
        return run_single_agent(scenario)
    if approach == APPROACH_C:
        return run_workflow(scenario.make_state(APPROACH_C), scenario.make_env())
    raise ValueError(f"unknown approach {approach}")


def run_all(approaches: Optional[List[str]] = None, scenarios: Optional[List[Scenario]] = None):
    """Yield (scenario, approach, final_state) for every combination."""
    for sc in (scenarios or SCENARIOS):
        for ap in (approaches or APPROACHES):
            yield sc, ap, run_scenario(sc, ap)
