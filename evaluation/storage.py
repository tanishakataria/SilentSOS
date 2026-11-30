"""Optional SQLite storage for scenarios, run results and event logs."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

from scenarios.scenario_definitions import Scenario
from workflow.state import SOSState


def save_to_sqlite(db_path: Path, scenarios: Iterable[Scenario], runs: pd.DataFrame,
                   events: Iterable[tuple[str, str, SOSState]]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as con:
        con.execute("DROP TABLE IF EXISTS scenarios")
        con.execute("DROP TABLE IF EXISTS events")
        con.execute("CREATE TABLE scenarios (scenario_id TEXT PRIMARY KEY, name TEXT, definition_json TEXT)")
        con.executemany("INSERT INTO scenarios VALUES (?,?,?)",
                        [(s.scenario_id, s.name, s.model_dump_json()) for s in scenarios])
        runs.to_sql("runs", con, if_exists="replace", index=False)
        con.execute("CREATE TABLE events (scenario_id TEXT, approach TEXT, seq INT, timestamp TEXT, "
                    "sim_time_s REAL, actor TEXT, event_type TEXT, message TEXT, data_json TEXT)")
        rows = [(sid, ap, e.seq, e.timestamp, e.sim_time_s, e.actor, e.event_type.value, e.message,
                 json.dumps(e.data)) for sid, ap, st in events for e in st.event_logs]
        con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?)", rows)
