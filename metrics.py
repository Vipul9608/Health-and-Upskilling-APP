"""All calculations. Pure functions: no Streamlit, no database. Each docstring states the formula."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

RACES = {"5K": 5.0, "10K": 10.0, "Half marathon": 21.0975, "Marathon": 42.195}
BUILD_TYPES = ("project", "LeetCode/SQL practice")


# ---------- formatting / parsing ----------
def parse_duration(text: str) -> int | None:
    """'mm:ss' or 'h:mm:ss' (or plain minutes) -> seconds. None if invalid or <= 0."""
    try:
        parts = [float(p) for p in str(text).strip().split(":")]
    except ValueError:
        return None
    if len(parts) == 1:
        secs = parts[0] * 60
    elif len(parts) == 2:
        secs = parts[0] * 60 + parts[1]
    elif len(parts) == 3:
        secs = parts[0] * 3600 + parts[1] * 60 + parts[2]
    else:
        return None
    return int(round(secs)) if secs > 0 else None


def fmt_duration(sec) -> str:
    if sec is None or pd.isna(sec):
        return "-"
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_pace(sec) -> str:
    return "-" if sec is None or pd.isna(sec) else f"{fmt_duration(sec)} /km"


def to_date(x) -> date:
    if isinstance(x, pd.Timestamp):
        return x.date()
    if isinstance(x, datetime):
        return x.date()
    return x


# ---------- running ----------
def pace_sec_per_km(distance_km: float, duration_sec: float) -> float | None:
    """pace = duration_sec / distance_km (seconds per km). None if distance <= 0."""
    if not distance_km or distance_km <= 0:
        return None
    return duration_sec / distance_km


def add_pace(runs: pd.DataFrame) -> pd.DataFrame:
    runs = runs.copy()
    if runs.empty:
        runs["pace_sec"] = pd.Series(dtype=float)
        return runs
    runs["pace_sec"] = runs["duration_sec"] / runs["distance_km"]
    return runs


def in_range(df: pd.DataFrame, start, end, col: str = "date") -> pd.DataFrame:
    if df.empty:
        return df
    return df[(df[col] >= pd.Timestamp(start)) & (df[col] <= pd.Timestamp(end))]


def avg_pace(runs: pd.DataFrame) -> float | None:
    """Overall pace = total duration / total distance (distance-weighted, not a mean of paces)."""
    if runs.empty or runs["distance_km"].sum() <= 0:
        return None
    return runs["duration_sec"].sum() / runs["distance_km"].sum()


def weekly_mileage(runs: pd.DataFrame) -> pd.DataFrame:
    """km per ISO week (Monday start), zero-filled for weeks without runs, plus a 4-week moving average
    ma4 = mean(km of this and previous 3 weeks) (fewer weeks at the start)."""
    if runs.empty:
        return pd.DataFrame(columns=["week_start", "km", "ma4", "prev_km", "pct_change", "over_10pct"])
    r = runs.copy()
    r["week_start"] = r["date"] - pd.to_timedelta(r["date"].dt.weekday, unit="D")
    wk = r.groupby("week_start")["distance_km"].sum()
    full = pd.date_range(wk.index.min(), wk.index.max(), freq="7D")
    wk = wk.reindex(full, fill_value=0.0).rename_axis("week_start").rename("km").reset_index()
    wk["ma4"] = wk["km"].rolling(4, min_periods=1).mean()
    return week_over_week_flags(wk)


def week_over_week_flags(weekly: pd.DataFrame, threshold: float = 0.10) -> pd.DataFrame:
    """pct_change = km / previous week km - 1 (only when previous week > 0); over_10pct if > threshold."""
    w = weekly.copy()
    w["prev_km"] = w["km"].shift(1)
    w["pct_change"] = np.where(w["prev_km"] > 0, w["km"] / w["prev_km"] - 1, np.nan)
    w["over_10pct"] = w["pct_change"] > threshold
    return w


def current_streak(dates, today) -> int:
    """Consecutive days ending today (or yesterday if today isn't logged yet)."""
    s = {to_date(d) for d in dates}
    today = to_date(today)
    cur = today if today in s else today - timedelta(days=1)
    n = 0
    while cur in s:
        n += 1
        cur -= timedelta(days=1)
    return n


def last_n_days_sum(df: pd.DataFrame, col: str, today, n: int = 7, offset: int = 0) -> float:
    """Sum of col over the n days ending (today - offset). offset=n gives the previous period."""
    end = pd.Timestamp(to_date(today)) - pd.Timedelta(days=offset)
    start = end - pd.Timedelta(days=n - 1)
    return float(in_range(df, start, end)[col].sum()) if not df.empty else 0.0


def daily_load(runs: pd.DataFrame, workouts: pd.DataFrame) -> pd.Series:
    """Session-RPE load per day = duration_min x RPE, summed over runs and workouts (rows without RPE skipped)."""
    parts = []
    if not runs.empty:
        r = runs.dropna(subset=["rpe"])
        parts.append(pd.Series((r["duration_sec"] / 60 * r["rpe"]).values, index=r["date"].values))
    if not workouts.empty:
        w = workouts.dropna(subset=["rpe", "duration_min"])
        parts.append(pd.Series((w["duration_min"] * w["rpe"]).values, index=w["date"].values))
    if not parts:
        return pd.Series(dtype=float)
    s = pd.concat(parts)
    s.index = pd.DatetimeIndex(s.index)
    return s.groupby(level=0).sum().sort_index()


def acute_chronic(load: pd.Series, end=None) -> pd.DataFrame:
    """acute = 7-day mean load, chronic = 28-day mean load (zero-filled rest days),
    acwr = acute / chronic (only when chronic > 0 and >= 28 days of history exist)."""
    if load.empty:
        return pd.DataFrame(columns=["date", "load", "acute", "chronic", "acwr"])
    last = pd.Timestamp(end) if end is not None else load.index.max()
    idx = pd.date_range(load.index.min(), max(last, load.index.max()), freq="D")
    s = load.reindex(idx, fill_value=0.0)
    out = pd.DataFrame({"load": s})
    out["acute"] = s.rolling(7, min_periods=7).mean()
    out["chronic"] = s.rolling(28, min_periods=28).mean()
    out["acwr"] = np.where(out["chronic"] > 0, out["acute"] / out["chronic"], np.nan)
    return out.rename_axis("date").reset_index()


def riegel(t1_sec: float, d1_km: float, d2_km: float, exponent: float = 1.06) -> float:
    """Riegel: T2 = T1 x (D2 / D1) ^ 1.06."""
    return t1_sec * (d2_km / d1_km) ** exponent


def predict_races(runs: pd.DataFrame, today, window_days: int = 90, min_km: float = 3.0) -> dict | None:
    """Best recent effort = the run (>= min_km, within window) with the fastest Riegel-predicted 5K.
    Predictions for every distance in RACES come from that one run."""
    if runs.empty:
        return None
    r = in_range(runs, pd.Timestamp(to_date(today)) - pd.Timedelta(days=window_days), today)
    r = r[r["distance_km"] >= min_km]
    if r.empty:
        return None
    r = r.assign(_p5=[riegel(t, d, 5.0) for t, d in zip(r["duration_sec"], r["distance_km"])])
    best = r.loc[r["_p5"].idxmin()]
    return {
        "basis_date": best["date"], "basis_km": float(best["distance_km"]),
        "basis_sec": float(best["duration_sec"]),
        "predictions": {n: riegel(best["duration_sec"], best["distance_km"], d) for n, d in RACES.items()},
    }


def run_burn_kcal(distance_km: float, weight_kg: float) -> float:
    """Running-only estimate: kcal = distance_km x body_weight_kg x 1.0 (ignores everything else)."""
    return float(distance_km) * float(weight_kg) * 1.0


def shoe_mileage(shoes: pd.DataFrame, runs: pd.DataFrame) -> pd.DataFrame:
    """km on shoe = start_km + sum of run distances logged on it."""
    if shoes.empty:
        return pd.DataFrame(columns=["name", "km", "retire_km", "active", "over"])
    used = runs.groupby("shoe_id")["distance_km"].sum() if not runs.empty else pd.Series(dtype=float)
    out = shoes.copy()
    out["km"] = out["start_km"].fillna(0) + out["shoe_id"].map(used).fillna(0.0)
    out["over"] = out["km"] >= out["retire_km"]
    return out[["name", "km", "retire_km", "active", "over"]]


def strain_alerts(strain: pd.DataFrame, today, level: float = 3, window: int = 7) -> list[dict]:
    """Alert if a muscle has level >= `level` on 3+ of the last 7 days, or a pain flag on 2 consecutive days."""
    if strain.empty:
        return []
    end = pd.Timestamp(to_date(today))
    s = in_range(strain, end - pd.Timedelta(days=window - 1), end)
    alerts = []
    for muscle, g in s.groupby("muscle"):
        n_high = int((g["level"] >= level).sum())
        if n_high >= 3:
            alerts.append({"muscle": muscle, "reason": f"strain >= {level:g} on {n_high} of the last {window} days"})
        pain_days = sorted(g.loc[g["pain_flag"] == 1, "date"])
        if any((b - a).days == 1 for a, b in zip(pain_days, pain_days[1:])):
            alerts.append({"muscle": muscle, "reason": "pain flagged on 2 consecutive days"})
    return alerts


def avg_strain_last_days(strain: pd.DataFrame, end, days: int = 7) -> pd.DataFrame:
    if strain.empty:
        return pd.DataFrame(columns=["muscle", "avg_level"])
    s = in_range(strain, pd.Timestamp(to_date(end)) - pd.Timedelta(days=days - 1), end)
    return s.groupby("muscle")["level"].mean().rename("avg_level").reset_index().sort_values("avg_level", ascending=False)


def nutrition_daily(meals: pd.DataFrame) -> pd.DataFrame:
    if meals.empty:
        return pd.DataFrame(columns=["date", "kcal", "protein_g", "carbs_g", "fat_g"])
    return meals.groupby("date")[["kcal", "protein_g", "carbs_g", "fat_g"]].sum().reset_index()


# ---------- upskilling ----------
def study_daily(study: pd.DataFrame) -> pd.DataFrame:
    if study.empty:
        return pd.DataFrame(columns=["date", "hours", "ma7"])
    d = study.groupby("date")["hours"].sum()
    d = d.reindex(pd.date_range(d.index.min(), d.index.max(), freq="D"), fill_value=0.0)
    out = d.rename("hours").rename_axis("date").reset_index()
    out["ma7"] = out["hours"].rolling(7, min_periods=1).mean()
    return out


def build_ratio(study: pd.DataFrame) -> float | None:
    """build ratio = hours on (project + LeetCode/SQL practice) / total hours."""
    if study.empty or study["hours"].sum() <= 0:
        return None
    return float(study.loc[study["resource_type"].isin(BUILD_TYPES), "hours"].sum() / study["hours"].sum())


def topic_summary(study: pd.DataFrame, today, stale_days: int = 14) -> pd.DataFrame:
    """Per topic: first/last studied, total hours, sessions; needs_revision if last studied > stale_days ago."""
    cols = ["topic", "category", "first_studied", "last_studied", "total_hours", "sessions", "days_since", "needs_revision"]
    if study.empty:
        return pd.DataFrame(columns=cols)
    s = study.assign(key=study["topic"].str.strip().str.lower())
    g = s.groupby("key").agg(topic=("topic", "first"), category=("category", "first"),
                             first_studied=("date", "min"), last_studied=("date", "max"),
                             total_hours=("hours", "sum"), sessions=("hours", "size")).reset_index(drop=True)
    g["days_since"] = (pd.Timestamp(to_date(today)) - g["last_studied"]).dt.days
    g["needs_revision"] = g["days_since"] > stale_days
    return g.sort_values("last_studied", ascending=False)[cols]


def week_hours(study: pd.DataFrame, today) -> tuple[float, float]:
    """(hours in the last 7 days, hours in the current calendar month)."""
    t = pd.Timestamp(to_date(today))
    wk = last_n_days_sum(study, "hours", t, 7)
    mo = float(study[(study["date"].dt.year == t.year) & (study["date"].dt.month == t.month)]["hours"].sum()) if not study.empty else 0.0
    return wk, mo


# ---------- insights ----------
def correlation(x: pd.Series, y: pd.Series) -> tuple[float | None, int]:
    """Pearson r on rows where both exist. Returns (r, n); r is None if n < 3 or a series is constant."""
    df = pd.concat([x, y], axis=1).dropna()
    n = len(df)
    if n < 3 or df.iloc[:, 0].std() == 0 or df.iloc[:, 1].std() == 0:
        return None, n
    return float(df.iloc[:, 0].corr(df.iloc[:, 1])), n


def weekly_review(runs, study, strain, morning, load_df, settings, today) -> dict:
    """Rule-based weekly card for the 7 days ending today. No LLM."""
    t = pd.Timestamp(to_date(today))
    start = t - pd.Timedelta(days=6)
    r, s, mo = in_range(runs, start, t), in_range(study, start, t), in_range(morning, start, t)
    km, hrs = float(r["distance_km"].sum()) if not r.empty else 0.0, float(s["hours"].sum()) if not s.empty else 0.0
    best_study = None
    if not s.empty:
        bd = s.groupby("date")["hours"].sum()
        best_study = f"{bd.idxmax():%a %d %b} ({bd.max():.1f} h studied)"
    longest = None
    if not r.empty:
        lr = r.loc[r["distance_km"].idxmax()]
        longest = f"{lr['date']:%a %d %b} ({lr['distance_km']:.1f} km run)"
    run_goal, study_goal = settings["weekly_run_goal_km"], settings["weekly_study_goal_h"]
    run_pct, study_pct = km / run_goal if run_goal else 1, hrs / study_goal if study_goal else 1
    gap = (f"Running is further from its goal ({km:.1f} of {run_goal:g} km)" if run_pct < study_pct
           else f"Study is further from its goal ({hrs:.1f} of {study_goal:g} h)")
    if min(run_pct, study_pct) >= 1:
        gap = "Both weekly goals were met"
    alerts = strain_alerts(strain, t, settings["strain_alert_level"])
    acwr = None
    if load_df is not None and not load_df.empty and load_df["acwr"].notna().any():
        acwr = float(load_df["acwr"].dropna().iloc[-1])
    sleep = float(mo["sleep_hours"].mean()) if not mo.empty and mo["sleep_hours"].notna().any() else None
    br = build_ratio(s)
    if alerts:
        fix = f"Recurring strain in {alerts[0]['muscle'].replace('_', ' ')} ({alerts[0]['reason']}). Take an easy or rest day and review it."
    elif acwr is not None and acwr > 1.3:
        fix = f"Training load is spiking (acute:chronic {acwr:.2f}). Keep the next few days easy."
    elif sleep is not None and sleep < 7:
        fix = f"Average sleep was {sleep:.1f} h. Protect sleep before adding volume."
    elif br is not None and br < 0.3:
        fix = f"Only {br:.0%} of study time was building or practising. Add a project or practice block."
    elif run_pct < 0.8 or study_pct < 0.8:
        fix = "Schedule the missed sessions in the morning plan, not at night."
    else:
        fix = "Nothing is flagged. Repeat this week."
    return {"km": km, "hours": hrs, "best_study_day": best_study, "longest_run_day": longest,
            "biggest_gap": gap, "fix": fix}
