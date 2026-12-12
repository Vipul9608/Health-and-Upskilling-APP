"""Fitness dashboard."""
import datetime as dt

import pandas as pd
import streamlit as st

import charts as ch
import db
import metrics as m

db.init_db()
st.title("Fitness")
S = db.get_settings()
today = pd.Timestamp(dt.date.today())

runs_all = m.add_pace(db.read_df("runs"))
workouts_all = db.read_df("workouts")
strain_all = db.read_df("muscle_strain")
meals_all = db.read_df("meals")
morning_all = db.read_df("daily_morning")
shoes = db.read_df("shoes")

# ---- range filter ----
choice = st.radio("Range", ["7 days", "30 days", "90 days", "365 days", "Custom"], index=1, horizontal=True)
if choice == "Custom":
    rng = st.date_input("From / to", value=(today - pd.Timedelta(days=29), today))
    start, end = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2 else (today - pd.Timedelta(days=29), today))
    start, end = pd.Timestamp(start), pd.Timestamp(end)
else:
    start, end = today - pd.Timedelta(days=int(choice.split()[0]) - 1), today

runs = m.in_range(runs_all, start, end)
if runs_all.empty:
    st.info("No runs logged yet. Add one on the Today page, or load demo data in Settings.")

# ---- KPIs ----
wk_now = m.last_n_days_sum(runs_all, "distance_km", today, 7)
wk_prev = m.last_n_days_sum(runs_all, "distance_km", today, 7, offset=7)
ap = m.avg_pace(runs)
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Total km", f"{runs['distance_km'].sum():.1f}" if not runs.empty else "0")
k2.metric("Runs", len(runs))
k3.metric("Avg pace", m.fmt_pace(ap))
k4.metric("Longest run", f"{runs['distance_km'].max():.1f} km" if not runs.empty else "-")
k5.metric("Run streak", f"{m.current_streak(runs_all['date'], today)} d" if not runs_all.empty else "0 d")
k6.metric("Last 7 days", f"{wk_now:.1f} km", f"{wk_now - wk_prev:+.1f} vs previous 7" if wk_prev or wk_now else None)

# ---- alerts ----
alerts = m.strain_alerts(strain_all, today, S["strain_alert_level"])
for a in alerts:
    st.warning(f"**{a['muscle'].replace('_', ' ').title()}**: {a['reason']}. Consider an easy or rest day.")

# ---- mileage / pace ----
weekly = m.weekly_mileage(runs)
c1, c2 = st.columns(2)
c1.plotly_chart(ch.weekly_mileage_fig(weekly, S["weekly_run_goal_km"]), width="stretch")
if not weekly.empty and weekly["over_10pct"].any():
    c1.caption(f"{int(weekly['over_10pct'].sum())} week(s) rose more than 10% over the week before. "
               "That is a rule of thumb for injury risk, not a law.")
c2.plotly_chart(ch.pace_trend_fig(runs), width="stretch")

c1, c2 = st.columns(2)
c1.plotly_chart(ch.pace_hr_fig(runs), width="stretch")
load = m.daily_load(runs_all, workouts_all)
acwr = m.acute_chronic(load, end=today)
acwr_view = m.in_range(acwr, start, end) if not acwr.empty else acwr
c2.plotly_chart(ch.load_fig(acwr_view), width="stretch")

# ---- muscles ----
c1, c2 = st.columns([3, 2])
c1.plotly_chart(ch.strain_heatmap(m.in_range(strain_all, start, end)), width="stretch")
c2.plotly_chart(ch.strain_bar(m.avg_strain_last_days(strain_all, end, 7)), width="stretch")

# ---- nutrition ----
nd = m.nutrition_daily(m.in_range(meals_all, start, end))
if not nd.empty:
    wt = S["weight_kg"]
    if not morning_all.empty and morning_all["weight_kg"].notna().any():
        wt = float(morning_all.dropna(subset=["weight_kg"])["weight_kg"].iloc[-1])
    rk = runs_all.set_index("date")["distance_km"] if not runs_all.empty else pd.Series(dtype=float)
    nd["burn"] = [m.run_burn_kcal(rk.get(d, 0.0), wt) for d in nd["date"]]
    st.caption(f"Burn estimate uses your latest weight ({wt:.1f} kg) and counts running only. "
               "It ignores resting metabolism, walking and strength work, so it is not a calorie deficit.")
c1, c2 = st.columns(2)
c1.plotly_chart(ch.calories_fig(nd, S["kcal_target"]), width="stretch")
c2.plotly_chart(ch.macros_fig(nd, S["protein_target_g"]), width="stretch")

# ---- sleep / weight ----
sl = m.in_range(morning_all, start, end)
joined = sl.merge(runs[["date", "pace_sec"]], on="date", how="left") if not sl.empty else sl
c1, c2 = st.columns(2)
c1.plotly_chart(ch.sleep_fig(joined), width="stretch")
c2.plotly_chart(ch.sleep_energy_fig(sl), width="stretch")
st.plotly_chart(ch.weight_fig(sl), width="stretch")

# ---- race predictor / shoes ----
c1, c2 = st.columns(2)
with c1:
    st.subheader("Race predictor (estimate)")
    pred = m.predict_races(runs_all, today)
    if pred is None:
        st.caption("Needs a run of 3 km or more in the last 90 days.")
    else:
        st.caption(f"Based on your {pred['basis_km']:.1f} km run on {pred['basis_date']:%d %b} in {m.fmt_duration(pred['basis_sec'])} "
                   "using Riegel: T2 = T1 x (D2/D1)^1.06. Training runs are usually slower than race effort, "
                   "but long distances assume you have trained for them.")
        st.dataframe(pd.DataFrame({"Distance": list(pred["predictions"]),
                                   "Predicted time": [m.fmt_duration(v) for v in pred["predictions"].values()]}),
                     hide_index=True, width="stretch")
with c2:
    sm = m.shoe_mileage(shoes, runs_all)
    st.plotly_chart(ch.shoe_fig(sm, S["shoe_warn_km"]), width="stretch")
    for _, r in sm[(sm["over"]) & (sm["active"] == 1)].iterrows():
        st.warning(f"{r['name']} has {r['km']:.0f} km, past its {r['retire_km']:.0f} km limit.")

# ---- calendar ----
if not runs_all.empty or not workouts_all.empty:
    days = pd.concat([runs_all[["date"]], workouts_all[["date"]]]).assign(v=1.0).groupby("date")["v"].max()
else:
    days = pd.Series(dtype=float)
st.plotly_chart(ch.calendar_heatmap(days, "Training days (last 26 weeks)", binary=True), width="stretch")
