"""Apply db/schema_robotics.sql to the robotics Supabase project via the Management API.

Env:
  SUPABASE_ACCESS_TOKEN  personal access token (Management API)
  SUPABASE_PROJECT_REF   project ref (default read from env, no hand-typed literals)

Idempotent: the schema file only creates-if-not-exists / replaces robotics_* objects.
"""
import os
import sys
from pathlib import Path

import requests

TOKEN = os.environ.get("SUPABASE_ACCESS_TOKEN", "").strip()
REF = os.environ.get("SUPABASE_PROJECT_REF", "").strip()

if not TOKEN or not REF:
    print("FATAL: SUPABASE_ACCESS_TOKEN and/or SUPABASE_PROJECT_REF not set", file=sys.stderr)
    sys.exit(1)

if sys.argv[1:] == ["--private-marks"]:
    SQL_PATH = Path(__file__).with_name("schema_job_marks.sql")
    sql = SQL_PATH.read_text(encoding="utf-8")
elif sys.argv[1:] == ["--team-clock"]:
    SQL_PATH = Path(__file__).with_name("schema_team_queue_clock.sql")
    sql = SQL_PATH.read_text(encoding="utf-8")
elif sys.argv[1:] == ["--robotics-text"]:
    SQL_PATH = Path(__file__).with_name("schema_robotics_text.sql")
    sql = SQL_PATH.read_text(encoding="utf-8")
elif len(sys.argv) == 1:
    SQL_PATH = Path(__file__).resolve().parent / "schema_robotics.sql"
    sql = SQL_PATH.read_text(encoding="utf-8")
    sql += "\n\n" + (SQL_PATH.parent / "schema_notifications.sql").read_text(encoding="utf-8")
else:
    raise SystemExit("Unknown schema request")

r = requests.post(
    f"https://api.supabase.com/v1/projects/{REF}/database/query",
    headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    json={"query": sql},
    timeout=90,
)
if r.status_code in (200, 201):
    print(f"[MIGRATE] OK {SQL_PATH.name}")
else:
    print(f"[MIGRATE] FAIL {r.status_code}", file=sys.stderr)
    sys.exit(1)

