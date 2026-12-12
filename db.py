"""SQLite storage for Daily Log. One file: data/daily_log.db (override with DAILY_LOG_DB)."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

BASE = Path(__file__).parent
DB_PATH = Path(os.environ.get("DAILY_LOG_DB", BASE / "data" / "daily_log.db"))

MUSCLES = ["calves", "shins", "quads", "hamstrings", "glutes", "hip_flexors",
           "lower_back", "core", "knees", "ankles", "shoulders"]
CATEGORIES = ["SQL", "Python", "Spark/PySpark", "Airflow", "dbt", "Kafka/streaming",
              "Cloud (AWS/GCP/Azure)", "Data modelling", "Warehousing (Snowflake/BigQuery/Redshift)",
              "Docker/Git/Linux", "System design", "Other"]
RESOURCE_TYPES = ["course", "docs", "book", "project", "LeetCode/SQL practice", "video", "other"]
MEAL_TYPES = ["breakfast", "lunch", "dinner", "snack"]
TERRAINS = ["road", "trail", "treadmill"]
PLANNED = ["Run", "Strength", "Cross-train", "Rest"]

TABLES = ["days", "daily_morning", "shoes", "runs", "workouts", "muscle_strain", "foods",
          "meals", "hydration", "study_sessions", "daily_reflection", "settings"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS days (date TEXT PRIMARY KEY);

CREATE TABLE IF NOT EXISTS daily_morning (
  date TEXT PRIMARY KEY REFERENCES days(date) ON DELETE CASCADE,
  sleep_hours REAL, sleep_quality INTEGER CHECK (sleep_quality BETWEEN 1 AND 5),
  resting_hr INTEGER, weight_kg REAL,
  energy INTEGER CHECK (energy BETWEEN 1 AND 5),
  soreness INTEGER CHECK (soreness BETWEEN 1 AND 5),
  planned_workout TEXT, planned_run_km REAL,
  planned_study_topic TEXT, planned_study_hours REAL
);

CREATE TABLE IF NOT EXISTS shoes (
  shoe_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT UNIQUE NOT NULL, start_km REAL DEFAULT 0,
  retire_km REAL DEFAULT 600, active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS runs (
  date TEXT PRIMARY KEY REFERENCES days(date) ON DELETE CASCADE,
  distance_km REAL NOT NULL, duration_sec INTEGER NOT NULL,
  avg_hr INTEGER, rpe INTEGER CHECK (rpe BETWEEN 1 AND 10),
  terrain TEXT, shoe_id INTEGER REFERENCES shoes(shoe_id) ON DELETE SET NULL,
  weather TEXT, notes TEXT
);

CREATE TABLE IF NOT EXISTS workouts (
  workout_id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL REFERENCES days(date) ON DELETE CASCADE,
  type TEXT NOT NULL, duration_min INTEGER, rpe INTEGER, notes TEXT
);

CREATE TABLE IF NOT EXISTS muscle_strain (
  date TEXT NOT NULL REFERENCES days(date) ON DELETE CASCADE,
  muscle TEXT NOT NULL,
  level INTEGER NOT NULL CHECK (level BETWEEN 0 AND 5),
  pain_flag INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (date, muscle)
);

CREATE TABLE IF NOT EXISTS foods (
  food_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT UNIQUE NOT NULL, kcal REAL, protein_g REAL, carbs_g REAL, fat_g REAL
);

CREATE TABLE IF NOT EXISTS meals (
  meal_id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL REFERENCES days(date) ON DELETE CASCADE,
  meal_type TEXT,
  food_id INTEGER REFERENCES foods(food_id) ON DELETE SET NULL,
  description TEXT, kcal REAL, protein_g REAL, carbs_g REAL, fat_g REAL
);

CREATE TABLE IF NOT EXISTS hydration (
  date TEXT PRIMARY KEY REFERENCES days(date) ON DELETE CASCADE,
  water_l REAL
);

CREATE TABLE IF NOT EXISTS study_sessions (
  session_id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL REFERENCES days(date) ON DELETE CASCADE,
  topic TEXT NOT NULL, category TEXT NOT NULL, hours REAL NOT NULL,
  focus INTEGER CHECK (focus BETWEEN 1 AND 5),
  resource_type TEXT, built_or_practised TEXT, takeaway TEXT
);

CREATE TABLE IF NOT EXISTS daily_reflection (
  date TEXT PRIMARY KEY REFERENCES days(date) ON DELETE CASCADE,
  mood INTEGER CHECK (mood BETWEEN 1 AND 5), win TEXT, blocker TEXT
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE INDEX IF NOT EXISTS idx_workouts_date ON workouts(date);
CREATE INDEX IF NOT EXISTS idx_meals_date ON meals(date);
CREATE INDEX IF NOT EXISTS idx_study_date ON study_sessions(date);
CREATE INDEX IF NOT EXISTS idx_study_topic ON study_sessions(topic);
"""

DEFAULT_SETTINGS = {
    "weekly_run_goal_km": 30.0,
    "weekly_study_goal_h": 10.0,
    "total_study_goal_h": 500.0,
    "kcal_target": 2400.0,
    "protein_target_g": 110.0,
    "height_cm": 170.0,
    "weight_kg": 70.0,
    "strain_alert_level": 3.0,
    "shoe_warn_km": 600.0,
}

_inited_for: str | None = None


@contextmanager
def conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init_db() -> None:
    """Create tables and default settings if missing. Safe to call on every rerun."""
    global _inited_for
    if _inited_for == str(DB_PATH) and DB_PATH.exists():
        return
    with conn() as c:
        c.executescript(SCHEMA)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, str(v)))
        if c.execute("SELECT COUNT(*) FROM shoes").fetchone()[0] == 0:
            c.execute("INSERT INTO shoes(name, start_km, retire_km) VALUES ('My running shoes', 0, 600)")
    _inited_for = str(DB_PATH)


def _check(table: str) -> str:
    if table not in TABLES:
        raise ValueError(f"unknown table {table}")
    return table


def _clean(v):
    """Convert pandas/numpy missing values and numpy scalars to plain Python for sqlite."""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):
        return v.item()
    return v


# ---------- settings ----------
def get_settings() -> dict:
    with conn() as c:
        rows = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}
    out = dict(DEFAULT_SETTINGS)
    for k, v in rows.items():
        try:
            out[k] = float(v)
        except ValueError:
            out[k] = v
    return out


def set_settings(values: dict) -> None:
    with conn() as c:
        for k, v in values.items():
            c.execute("INSERT INTO settings(key, value) VALUES (?, ?) "
                      "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, str(v)))


# ---------- generic date-keyed helpers ----------
def ensure_day(c, d: str) -> None:
    c.execute("INSERT OR IGNORE INTO days(date) VALUES (?)", (d,))


def get_row(table: str, d: str) -> dict | None:
    with conn() as c:
        r = c.execute(f"SELECT * FROM {_check(table)} WHERE date = ?", (d,)).fetchone()
    return dict(r) if r else None


def upsert(table: str, d: str, data: dict) -> None:
    """Insert or update the single row for date d (tables keyed by date)."""
    data = {k: _clean(v) for k, v in data.items()}
    cols = ["date"] + list(data)
    sql = (f"INSERT INTO {_check(table)} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
           f"ON CONFLICT(date) DO UPDATE SET " + ",".join(f"{k}=excluded.{k}" for k in data))
    with conn() as c:
        ensure_day(c, d)
        c.execute(sql, [d] + list(data.values()))


def delete_for_date(table: str, d: str) -> None:
    with conn() as c:
        c.execute(f"DELETE FROM {_check(table)} WHERE date = ?", (d,))


def get_rows(table: str, d: str) -> pd.DataFrame:
    with conn() as c:
        return pd.read_sql_query(f"SELECT * FROM {_check(table)} WHERE date = ? ORDER BY 1", c, params=(d,))


def replace_rows(table: str, d: str, rows: list[dict]) -> None:
    """Replace every row of `table` for date d (used by the editable tables)."""
    with conn() as c:
        ensure_day(c, d)
        c.execute(f"DELETE FROM {_check(table)} WHERE date = ?", (d,))
        for r in rows:
            r = {k: _clean(v) for k, v in r.items()}
            cols = ["date"] + list(r)
            c.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                      [d] + list(r.values()))


def replace_strain(d: str, levels: dict[str, tuple[int, bool]]) -> None:
    rows = [{"muscle": m, "level": int(lv), "pain_flag": int(p)} for m, (lv, p) in levels.items()]
    replace_rows("muscle_strain", d, rows)


def read_df(table: str) -> pd.DataFrame:
    with conn() as c:
        df = pd.read_sql_query(f"SELECT * FROM {_check(table)}", c)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
    return df


def logged_sections(d: str) -> dict[str, bool]:
    with conn() as c:
        def has(t):
            return c.execute(f"SELECT 1 FROM {t} WHERE date = ? LIMIT 1", (d,)).fetchone() is not None
        return {"Morning": has("daily_morning"), "Run": has("runs"), "Workout": has("workouts"),
                "Muscles": has("muscle_strain"), "Food": has("meals"),
                "Study": has("study_sessions"), "Reflection": has("daily_reflection")}


# ---------- foods / shoes ----------
def add_food(name, kcal, protein, carbs, fat) -> None:
    with conn() as c:
        c.execute("INSERT INTO foods(name, kcal, protein_g, carbs_g, fat_g) VALUES (?,?,?,?,?) "
                  "ON CONFLICT(name) DO UPDATE SET kcal=excluded.kcal, protein_g=excluded.protein_g, "
                  "carbs_g=excluded.carbs_g, fat_g=excluded.fat_g", (name, kcal, protein, carbs, fat))


def delete_food(food_id: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM foods WHERE food_id = ?", (int(food_id),))


def add_meal_from_food(d: str, meal_type: str, food: dict, servings: float) -> None:
    with conn() as c:
        ensure_day(c, d)
        c.execute("INSERT INTO meals(date, meal_type, food_id, description, kcal, protein_g, carbs_g, fat_g) "
                  "VALUES (?,?,?,?,?,?,?,?)",
                  (d, meal_type, int(food["food_id"]), f"{food['name']} x{servings:g}",
                   (food["kcal"] or 0) * servings, (food["protein_g"] or 0) * servings,
                   (food["carbs_g"] or 0) * servings, (food["fat_g"] or 0) * servings))


def add_shoe(name: str, start_km: float, retire_km: float) -> None:
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO shoes(name, start_km, retire_km) VALUES (?,?,?)",
                  (name, start_km, retire_km))


def update_shoe(shoe_id: int, name: str, start_km: float, retire_km: float, active: bool) -> None:
    with conn() as c:
        c.execute("UPDATE shoes SET name=?, start_km=?, retire_km=?, active=? WHERE shoe_id=?",
                  (name, start_km, retire_km, int(active), int(shoe_id)))


# ---------- seed bookkeeping ----------
def get_seed_meta() -> dict:
    with conn() as c:
        r = c.execute("SELECT value FROM settings WHERE key = 'seed_meta'").fetchone()
    return json.loads(r["value"]) if r else {}


def set_seed_meta(meta: dict) -> None:
    set_settings({"seed_meta": json.dumps(meta)})


def clear_seed() -> int:
    """Delete only rows created by seed.py (dates, shoes, foods it recorded)."""
    meta = get_seed_meta()
    n = 0
    with conn() as c:
        for d in meta.get("dates", []):
            c.execute("DELETE FROM days WHERE date = ?", (d,))
            n += 1
        for sid in meta.get("shoes", []):
            c.execute("DELETE FROM shoes WHERE shoe_id = ?", (sid,))
        for fid in meta.get("foods", []):
            c.execute("DELETE FROM foods WHERE food_id = ?", (fid,))
        c.execute("DELETE FROM settings WHERE key = 'seed_meta'")
    return n


def clear_everything() -> None:
    with conn() as c:
        for t in ["days", "shoes", "foods"]:
            c.execute(f"DELETE FROM {t}")


# ---------- backup / restore / export ----------
def db_bytes() -> bytes:
    with conn() as c:
        return c.serialize()


def restore_from_bytes(data: bytes) -> str | None:
    """Validate an uploaded .db and replace the current database. Returns an error string or None."""
    global _inited_for
    if not data.startswith(b"SQLite format 3"):
        return "That file is not a SQLite database."
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        f.write(data)
        tmp = f.name
    try:
        t = sqlite3.connect(tmp)
        names = {r[0] for r in t.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        t.close()
        missing = {"days", "runs", "study_sessions", "settings"} - names
        if missing:
            return f"Not a Daily Log database (missing tables: {', '.join(sorted(missing))})."
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        DB_PATH.write_bytes(data)
    finally:
        Path(tmp).unlink(missing_ok=True)
    _inited_for = None
    init_db()  # adds any tables/settings the older backup lacked
    return None


def all_tables() -> dict[str, pd.DataFrame]:
    with conn() as c:
        return {t: pd.read_sql_query(f"SELECT * FROM {t}", c) for t in TABLES if t != "days"}
