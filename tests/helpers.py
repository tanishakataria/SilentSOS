from scenarios.scenario_definitions import get_scenario
from scenarios.scenario_runner import APPROACH_C, run_scenario


def run_c(sid: str):
    return run_scenario(get_scenario(sid), APPROACH_C)
