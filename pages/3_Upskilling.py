"""Upskilling dashboard."""
import datetime as dt

import pandas as pd
import streamlit as st

import charts as ch
import db
import metrics as m

db.init_db()
st.title("Upskilling")
S = db.get_settings()
today = pd.Timestamp(dt.date.today())
study_all = db.read_df("study_sessions")

choice = st.radio("Range", ["7 days", "30 days", "90 days", "365 days", "All", "Custom"], index=1, horizontal=True)
if choice == "Custom":
    rng = st.date_input("From / to", value=(today - pd.Timedelta(days=29), today))
    start, end = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2 else (today - pd.Timedelta(days=29), today))
    start, end = pd.Timestamp(start), pd.Timestamp(end)
elif choice == "All":
    start, end = (study_all["date"].min() if not study_all.empty else today), today
else:
    start, end = today - pd.Timedelta(days=int(choice.split()[0]) - 1), today
study = m.in_range(study_all, start, end)

if study_all.empty:
    st.info("No study sessions yet. Log one on the Today page (Study tab), or load demo data in Settings.")

wk, mo = m.week_hours(study_all, today)
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Last 7 days", f"{wk:.1f} h", f"goal {S['weekly_study_goal_h']:g} h")
k2.metric("This month", f"{mo:.1f} h")
k3.metric("Study streak", f"{m.current_streak(study_all['date'], today)} d" if not study_all.empty else "0 d")
k4.metric("Avg focus", f"{study['focus'].mean():.1f} / 5" if not study.empty and study["focus"].notna().any() else "-")
k5.metric("Topics touched", study["topic"].str.strip().str.lower().nunique() if not study.empty else 0)

c1, c2 = st.columns([3, 1])
c1.plotly_chart(ch.study_daily_fig(m.study_daily(study)), width="stretch")
c2.plotly_chart(ch.goal_ring(wk, S["weekly_study_goal_h"]), width="stretch")

c1, c2 = st.columns(2)
c1.plotly_chart(ch.category_donut(study), width="stretch")
c2.plotly_chart(ch.category_area(study), width="stretch")

c1, c2 = st.columns(2)
c1.plotly_chart(ch.radar(study, db.CATEGORIES), width="stretch")
br = m.build_ratio(study)
c2.plotly_chart(ch.resource_bar(study), width="stretch")
c2.metric("Build ratio", f"{br:.0%}" if br is not None else "-",
          help="Hours on projects and LeetCode/SQL practice divided by total hours.")

days = study_all.groupby("date")["hours"].sum() if not study_all.empty else pd.Series(dtype=float)
st.plotly_chart(ch.calendar_heatmap(days, "Study days (last 26 weeks; darker = more hours)", unit=" h"), width="stretch")
st.plotly_chart(ch.weekday_week_heatmap(study), width="stretch")

c1, c2 = st.columns(2)
c1.plotly_chart(ch.focus_scatter(study), width="stretch")
c2.plotly_chart(ch.cumulative_fig(study_all, S["total_study_goal_h"]), width="stretch")

st.subheader("Topics")
ts = m.topic_summary(study_all, today)
if ts.empty:
    st.caption("Nothing to show yet.")
else:
    n_stale = int(ts["needs_revision"].sum())
    if n_stale:
        st.warning(f"{n_stale} topic(s) not touched for more than 14 days. Revise them before they fade.")
    show = ts.assign(first_studied=ts["first_studied"].dt.date, last_studied=ts["last_studied"].dt.date)
    st.dataframe(show, hide_index=True, width="stretch", column_config={
        "total_hours": st.column_config.NumberColumn("Total h", format="%.1f"),
        "needs_revision": st.column_config.CheckboxColumn("Needs revision")})

st.subheader("What I learned")
q = st.text_input("Search takeaways, topics and notes")
log = study_all.dropna(subset=["takeaway"]) if not study_all.empty else study_all
if not log.empty:
    if q:
        mask = log[["topic", "takeaway", "built_or_practised"]].fillna("").apply(
            lambda col: col.str.contains(q, case=False, regex=False)).any(axis=1)
        log = log[mask]
    log = log.sort_values("date", ascending=False)
    st.dataframe(log.assign(date=log["date"].dt.date)[["date", "topic", "category", "hours", "takeaway", "built_or_practised"]],
                 hide_index=True, width="stretch")
else:
    st.caption("No takeaways logged yet.")
