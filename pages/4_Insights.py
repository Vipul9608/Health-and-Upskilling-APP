"""Insights: cross-domain correlations, weekly review, export."""
import datetime as dt
import io
import zipfile

import pandas as pd
import streamlit as st

import charts as ch
import db
import metrics as m

db.init_db()
st.title("Insights")
S = db.get_settings()
today = pd.Timestamp(dt.date.today())

runs = m.add_pace(db.read_df("runs"))
workouts = db.read_df("workouts")
study = db.read_df("study_sessions")
strain = db.read_df("muscle_strain")
morning = db.read_df("daily_morning")
refl = db.read_df("daily_reflection")
days = db.read_df("days")

# ---------------- weekly review ----------------
st.subheader("Weekly review (last 7 days)")
acwr = m.acute_chronic(m.daily_load(runs, workouts), end=today)
wr = m.weekly_review(runs, study, strain, morning, acwr, S, today)
if runs.empty and study.empty:
    st.caption("Log some runs and study sessions to get a review.")
else:
    c1, c2 = st.columns(2)
    c1.metric("Distance", f"{wr['km']:.1f} km", f"goal {S['weekly_run_goal_km']:g} km")
    c2.metric("Study", f"{wr['hours']:.1f} h", f"goal {S['weekly_study_goal_h']:g} h")
    with st.container(border=True):
        st.markdown(f"**Best study day:** {wr['best_study_day'] or 'none logged'}")
        st.markdown(f"**Longest run:** {wr['longest_run_day'] or 'none logged'}")
        st.markdown(f"**Biggest gap:** {wr['biggest_gap']}")
        st.markdown(f"**Fix next week:** {wr['fix']}")

# ---------------- correlations ----------------
st.subheader("Correlations")
if days.empty:
    st.caption("No data yet.")
else:
    idx = pd.DatetimeIndex(days["date"])
    df = pd.DataFrame(index=idx)
    df["study_hours"] = study.groupby("date")["hours"].sum().reindex(idx).fillna(0.0) if not study.empty else 0.0
    df["ran"] = idx.isin(runs["date"]).astype(float) if not runs.empty else 0.0
    df["sleep_hours"] = morning.set_index("date")["sleep_hours"].reindex(idx) if not morning.empty else float("nan")
    df["focus"] = study.groupby("date")["focus"].mean().reindex(idx) if not study.empty else float("nan")
    df["mood"] = refl.set_index("date")["mood"].reindex(idx) if not refl.empty else float("nan")
    load = m.daily_load(runs, workouts)
    df["load"] = load.reindex(idx).fillna(0.0) if not load.empty else 0.0
    df = df.reset_index(names="date")

    pairs = [("study_hours", "ran", "Study hours", "Ran that day (0/1)"),
             ("sleep_hours", "focus", "Sleep (hours)", "Average study focus"),
             ("load", "mood", "Training load (min x RPE)", "Mood")]
    for xc, yc, xl, yl in pairs:
        r, n = m.correlation(df[xc], df[yc])
        c1, c2 = st.columns([1, 2])
        with c1:
            st.markdown(f"**{xl} vs {yl}**")
            st.metric("Correlation (r)", "n/a" if r is None else f"{r:+.2f}")
            st.caption(f"Based on {n} day(s).")
            if n < 30:
                st.warning("Fewer than 30 days of overlap: this result is not reliable.")
            elif r is not None:
                strength = "weak" if abs(r) < 0.3 else "moderate" if abs(r) < 0.6 else "strong"
                st.caption(f"A {strength} {'positive' if r > 0 else 'negative'} relationship. Correlation does not show cause.")
        c2.plotly_chart(ch.corr_scatter(df, xc, yc, xl, yl), width="stretch")

# ---------------- export ----------------
st.subheader("Export")
tables = db.all_tables()
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    for name, t in tables.items():
        z.writestr(f"{name}.csv", t.to_csv(index=False))
xbuf = io.BytesIO()
with pd.ExcelWriter(xbuf, engine="openpyxl") as xw:
    for name, t in tables.items():
        t.to_excel(xw, sheet_name=name[:31], index=False)
c1, c2 = st.columns(2)
c1.download_button("Download all tables (CSV, zip)", buf.getvalue(), "daily_log_csv.zip", "application/zip", width="stretch")
c2.download_button("Download Excel workbook", xbuf.getvalue(), "daily_log.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
