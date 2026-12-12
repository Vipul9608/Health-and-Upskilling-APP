"""Hand-checked tests for metrics.py.   Run:  pytest -q"""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import metrics as m  # noqa: E402


def runs_df(rows):
    df = pd.DataFrame(rows, columns=["date", "distance_km", "duration_sec", "rpe"])
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_parse_and_format_duration():
    assert m.parse_duration("42:30") == 2550
    assert m.parse_duration("1:05:00") == 3900
    assert m.parse_duration("30") == 1800
    assert m.parse_duration("abc") is None
    assert m.parse_duration("0:00") is None
    assert m.fmt_duration(2550) == "42:30"
    assert m.fmt_duration(3900) == "1:05:00"


def test_pace():
    assert m.pace_sec_per_km(10, 3000) == 300  # 10 km in 50:00 = 5:00 per km
    assert m.pace_sec_per_km(0, 100) is None
    assert m.fmt_pace(300) == "5:00 /km"


def test_avg_pace_is_distance_weighted():
    r = runs_df([("2026-01-01", 5, 1500, 5), ("2026-01-02", 15, 5400, 5)])  # 5:00 and 6:00 per km
    assert m.avg_pace(r) == pytest.approx(6900 / 20)  # 5:45, not the plain mean 5:30


def test_weekly_mileage_zero_fills_and_flags_over_10_percent():
    # weeks starting Mon 5 Jan, 12 Jan, 19 Jan, 26 Jan 2026 -> 10, 0, 10, 12 km
    r = runs_df([("2026-01-05", 10, 3000, 5), ("2026-01-19", 10, 3000, 5), ("2026-01-26", 12, 3600, 5)])
    w = m.weekly_mileage(r)
    assert list(w["km"]) == [10, 0, 10, 12]
    assert list(w["ma4"]) == pytest.approx([10, 5, 20 / 3, 8])  # mean of up to 4 weeks
    assert list(w["over_10pct"]) == [False, False, False, True]  # 10 -> 12 = +20%; 0 -> 10 has no base
    assert w["pct_change"].iloc[3] == pytest.approx(0.2)


def test_ten_percent_rule_not_flagged_at_5_percent():
    r = runs_df([("2026-01-05", 20, 6000, 5), ("2026-01-12", 21, 6300, 5)])
    assert not m.weekly_mileage(r)["over_10pct"].any()


def test_daily_load_sums_runs_and_workouts():
    runs = runs_df([("2026-01-05", 10, 3600, 5)])  # 60 min x RPE 5 = 300
    wk = pd.DataFrame({"date": pd.to_datetime(["2026-01-05"]), "duration_min": [30], "rpe": [6]})  # 180
    assert m.daily_load(runs, wk).iloc[0] == 480


def test_acute_chronic_ratio():
    # 28 days at load 100, then 7 days at load 200 -> acute 200, chronic (21*100 + 7*200)/28 = 125, ratio 1.6
    idx = pd.date_range("2026-01-01", periods=35)
    load = pd.Series([100.0] * 28 + [200.0] * 7, index=idx)
    out = m.acute_chronic(load)
    last = out.iloc[-1]
    assert last["acute"] == pytest.approx(200)
    assert last["chronic"] == pytest.approx(125)
    assert last["acwr"] == pytest.approx(1.6)
    assert out["acwr"].iloc[:27].isna().all()  # no ratio before 28 days of history


def test_riegel():
    assert m.riegel(1500, 5, 5) == pytest.approx(1500)
    assert m.riegel(1500, 5, 10) == pytest.approx(1500 * 2 ** 1.06)
    assert m.riegel(1500, 5, 10) == pytest.approx(3127, abs=1)  # 25:00 5K -> about 52:07 10K


def test_predict_races_uses_fastest_equivalent_effort():
    r = runs_df([("2026-01-02", 5, 1500, 5), ("2026-01-05", 10, 3300, 5)])  # 10K in 55:00 predicts a slower 5K
    p = m.predict_races(r, pd.Timestamp("2026-01-10"))
    assert p["basis_km"] == 5
    assert p["predictions"]["10K"] == pytest.approx(1500 * 2 ** 1.06)
    assert m.predict_races(r, pd.Timestamp("2026-06-01")) is None  # nothing in the last 90 days


def test_streaks():
    d = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)]
    assert m.current_streak(d, date(2026, 1, 3)) == 3
    assert m.current_streak(d, date(2026, 1, 4)) == 3  # today not logged yet, streak still alive
    assert m.current_streak(d, date(2026, 1, 5)) == 0
    assert m.current_streak([date(2026, 1, 1), date(2026, 1, 3)], date(2026, 1, 3)) == 1
    assert m.current_streak([], date(2026, 1, 3)) == 0


def test_strain_alerts():
    days = pd.date_range("2026-01-04", "2026-01-10")
    rows = [{"date": d, "muscle": "calves", "level": 3 if i in (0, 2, 4) else 1, "pain_flag": 0} for i, d in enumerate(days)]
    rows += [{"date": days[1], "muscle": "knees", "level": 1, "pain_flag": 1},
             {"date": days[2], "muscle": "knees", "level": 1, "pain_flag": 1},
             {"date": days[4], "muscle": "ankles", "level": 1, "pain_flag": 1},
             {"date": days[6], "muscle": "ankles", "level": 1, "pain_flag": 1}]
    alerts = m.strain_alerts(pd.DataFrame(rows), pd.Timestamp("2026-01-10"), level=3)
    got = {(a["muscle"]) for a in alerts}
    assert got == {"calves", "knees"}  # ankles pain is not on consecutive days


def test_build_ratio_and_topic_summary():
    s = pd.DataFrame({"date": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]),
                      "topic": ["SQL joins", "sql joins", "Spark", "dbt"], "category": ["SQL", "SQL", "Spark/PySpark", "dbt"],
                      "hours": [2.0, 1.0, 1.0, 1.0],
                      "resource_type": ["project", "LeetCode/SQL practice", "video", "video"]})
    assert m.build_ratio(s.iloc[:4]) == pytest.approx(3 / 5)
    assert m.build_ratio(s.iloc[0:0]) is None
    ts = m.topic_summary(s, date(2026, 1, 20))
    sql = ts[ts["topic"] == "SQL joins"].iloc[0]
    assert sql["total_hours"] == 3.0 and sql["sessions"] == 2
    assert sql["days_since"] == 18 and bool(sql["needs_revision"])
    assert not bool(m.topic_summary(s, date(2026, 1, 10)).iloc[0]["needs_revision"])  # 6 days since: fine


def test_correlation():
    x = pd.Series([1, 2, 3, 4, 5])
    assert m.correlation(x, x * 2 + 1) == (pytest.approx(1.0), 5)
    assert m.correlation(x, -x)[0] == pytest.approx(-1.0)
    assert m.correlation(x, pd.Series([3, 3, 3, 3, 3]))[0] is None  # constant series
    assert m.correlation(x.iloc[:2], x.iloc[:2])[0] is None  # n < 3
    assert m.correlation(pd.Series([1, np.nan, 3, 4]), pd.Series([2, 5, np.nan, 8]))[1] == 2  # pairwise complete


def test_run_burn_formula():
    assert m.run_burn_kcal(10, 70) == 700
