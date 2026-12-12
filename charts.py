"""Plotly figure builders. Every function returns a figure; with no data it returns a friendly empty state."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import metrics as m

GREEN = "#2e9e5b"
ORANGE = "#f08a24"
BLUE = "#3b82f6"
GREY = "rgba(128,128,128,0.18)"
H = 340


def _base(fig: go.Figure, title: str | None = None, h: int = H) -> go.Figure:
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=15)) if title else None, height=h,
                      margin=dict(l=10, r=10, t=45 if title else 15, b=10),
                      legend=dict(orientation="h", y=-0.2), hovermode="closest")
    return fig


def empty_fig(msg: str = "No data yet. Log an entry on the Today page.", title: str | None = None, h: int = 240) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=msg, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
                       font=dict(size=14, color="gray"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _base(fig, title, h)


def _pace_axis(fig: go.Figure, values: pd.Series) -> None:
    lo, hi = float(values.min()), float(values.max())
    step = 15 if hi - lo < 180 else 30 if hi - lo < 420 else 60
    ticks = np.arange(np.floor(lo / step) * step, hi + step, step)
    fig.update_yaxes(tickvals=ticks, ticktext=[m.fmt_duration(t) for t in ticks], autorange="reversed",
                     title="Pace (min/km, faster is higher)")


# ---------- fitness ----------
def weekly_mileage_fig(weekly: pd.DataFrame, goal_km: float | None = None) -> go.Figure:
    if weekly.empty:
        return empty_fig(title="Weekly mileage")
    colors = [ORANGE if f else GREEN for f in weekly["over_10pct"].fillna(False)]
    fig = go.Figure(go.Bar(x=weekly["week_start"], y=weekly["km"], marker_color=colors, name="km",
                           hovertemplate="Week of %{x|%d %b}<br>%{y:.1f} km<extra></extra>"))
    fig.add_scatter(x=weekly["week_start"], y=weekly["ma4"], mode="lines", name="4-week average",
                    line=dict(color=BLUE, width=3))
    if goal_km:
        fig.add_hline(y=goal_km, line_dash="dot", annotation_text="weekly goal")
    fig.update_yaxes(title="km")
    return _base(fig, "Weekly mileage (orange = rose more than 10% vs previous week)")


def pace_trend_fig(runs: pd.DataFrame) -> go.Figure:
    if runs.empty:
        return empty_fig(title="Pace trend")
    r = runs.sort_values("date")
    bins = pd.cut(r["distance_km"], [0, 5, 10, 15, 1000], labels=["< 5 km", "5-10 km", "10-15 km", "15+ km"])
    fig = go.Figure()
    for lab in bins.cat.categories:
        s = r[bins == lab]
        if s.empty:
            continue
        fig.add_scatter(x=s["date"], y=s["pace_sec"], mode="markers", name=str(lab),
                        customdata=np.c_[s["distance_km"], [m.fmt_pace(p) for p in s["pace_sec"]]],
                        hovertemplate="%{x|%d %b}<br>%{customdata[1]}<br>%{customdata[0]:.1f} km<extra></extra>")
    fig.add_scatter(x=r["date"], y=r["pace_sec"].rolling(7, min_periods=1).mean(), mode="lines",
                    name="7-run average", line=dict(color="gray", width=2))
    _pace_axis(fig, r["pace_sec"])
    return _base(fig, "Pace per run")


def _trendline(fig, x, y):
    if len(x) >= 3 and np.ptp(x) > 0:
        k, b = np.polyfit(x, y, 1)
        xs = np.array([x.min(), x.max()])
        fig.add_scatter(x=xs, y=k * xs + b, mode="lines", name="trend", line=dict(color="gray", dash="dash"))


def pace_hr_fig(runs: pd.DataFrame) -> go.Figure:
    r = runs.dropna(subset=["avg_hr"]) if not runs.empty else runs
    if r.empty:
        return empty_fig("Add average heart rate to your runs to see this chart.", "Pace vs heart rate")
    fig = go.Figure(go.Scatter(x=r["avg_hr"], y=r["pace_sec"], mode="markers", name="runs",
                               customdata=np.c_[[m.fmt_pace(p) for p in r["pace_sec"]], r["date"].dt.strftime("%d %b")],
                               hovertemplate="%{customdata[1]}<br>%{x} bpm<br>%{customdata[0]}<extra></extra>"))
    _trendline(fig, r["avg_hr"].to_numpy(float), r["pace_sec"].to_numpy(float))
    _pace_axis(fig, r["pace_sec"])
    fig.update_xaxes(title="Average heart rate (bpm)")
    return _base(fig, "Aerobic efficiency: same HR at a faster pace is progress")


def load_fig(acwr: pd.DataFrame) -> go.Figure:
    if acwr.empty or acwr["acwr"].notna().sum() == 0:
        return empty_fig("Needs RPE on runs and 28+ days of history.", "Training load: acute vs chronic")
    fig = go.Figure()
    fig.add_scatter(x=acwr["date"], y=acwr["acute"], name="Acute load (7d)", line=dict(color=ORANGE))
    fig.add_scatter(x=acwr["date"], y=acwr["chronic"], name="Chronic load (28d)", line=dict(color=BLUE))
    fig.add_scatter(x=acwr["date"], y=acwr["acwr"], name="Acute:chronic ratio", yaxis="y2",
                    line=dict(color=GREEN, width=3))
    fig.add_hrect(y0=0.8, y1=1.3, yref="y2", fillcolor="rgba(46,158,91,0.15)", line_width=0)
    fig.update_layout(yaxis=dict(title="Avg daily load (min x RPE)"),
                      yaxis2=dict(title="Ratio", overlaying="y", side="right", showgrid=False, rangemode="tozero"))
    return _base(fig, "Training load (green band = 0.8-1.3 sweet spot; a rough guide, not a diagnosis)")


def strain_heatmap(strain: pd.DataFrame) -> go.Figure:
    if strain.empty:
        return empty_fig(title="Muscle strain")
    piv = strain.pivot_table(index="muscle", columns="date", values="level", aggfunc="max")
    piv = piv.reindex([x for x in ["calves", "shins", "quads", "hamstrings", "glutes", "hip_flexors", "lower_back",
                                   "core", "knees", "ankles", "shoulders"] if x in piv.index])
    fig = go.Figure(go.Heatmap(z=piv.values, x=piv.columns, y=[i.replace("_", " ") for i in piv.index],
                               zmin=0, zmax=5, colorscale="YlOrRd", xgap=1, ygap=1,
                               colorbar=dict(title="Strain"),
                               hovertemplate="%{y}<br>%{x|%d %b}: %{z}<extra></extra>"))
    pain = strain[strain["pain_flag"] == 1]
    if not pain.empty:
        fig.add_scatter(x=pain["date"], y=pain["muscle"].str.replace("_", " "), mode="markers", name="pain flag",
                        marker=dict(symbol="x", color="black", size=8))
    fig.update_yaxes(autorange="reversed")
    return _base(fig, "Muscle strain by day (x = pain flagged)", h=380)


def strain_bar(avg: pd.DataFrame) -> go.Figure:
    if avg.empty:
        return empty_fig(title="Average strain, last 7 days")
    a = avg.sort_values("avg_level")
    fig = go.Figure(go.Bar(x=a["avg_level"], y=a["muscle"].str.replace("_", " "), orientation="h",
                           marker=dict(color=a["avg_level"], colorscale="YlOrRd", cmin=0, cmax=5)))
    fig.update_xaxes(range=[0, 5], title="Average strain (0-5)")
    return _base(fig, "Average strain, last 7 days", h=380)


def calories_fig(daily: pd.DataFrame, kcal_target: float | None = None) -> go.Figure:
    if daily.empty:
        return empty_fig("Log meals to see intake.", "Calories in vs estimated running burn")
    fig = go.Figure(go.Bar(x=daily["date"], y=daily["kcal"], name="Intake (kcal)", marker_color=BLUE))
    fig.add_scatter(x=daily["date"], y=daily["burn"], name="Running burn estimate", line=dict(color=ORANGE, width=3))
    if kcal_target:
        fig.add_hline(y=kcal_target, line_dash="dot", annotation_text="target")
    return _base(fig, "Calories in vs running-only burn (burn = km x kg x 1.0)")


def macros_fig(daily: pd.DataFrame, protein_target: float | None = None) -> go.Figure:
    if daily.empty:
        return empty_fig("Log meals to see macros.", "Macros per day")
    fig = go.Figure()
    for col, name, color in [("protein_g", "Protein", GREEN), ("carbs_g", "Carbs", BLUE), ("fat_g", "Fat", ORANGE)]:
        fig.add_bar(x=daily["date"], y=daily[col], name=name, marker_color=color)
    if protein_target:
        fig.add_hline(y=protein_target, line_dash="dot", annotation_text="protein target (g)")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(title="grams")
    return _base(fig, "Macros per day (grams)")


def sleep_fig(df: pd.DataFrame) -> go.Figure:
    """df columns: date, sleep_hours, sleep_quality, energy, pace_sec (same-day run, nullable)."""
    d = df.dropna(subset=["sleep_hours", "pace_sec"]) if not df.empty else df
    if d.empty:
        return empty_fig("Needs morning sleep entries and runs on the same days.", "Sleep vs run pace")
    fig = go.Figure(go.Scatter(x=d["sleep_hours"], y=d["pace_sec"], mode="markers",
                               marker=dict(color=d["sleep_quality"], colorscale="Viridis", showscale=True,
                                           colorbar=dict(title="Sleep quality")),
                               customdata=np.c_[[m.fmt_pace(p) for p in d["pace_sec"]], d["date"].dt.strftime("%d %b")],
                               hovertemplate="%{customdata[1]}<br>%{x} h sleep<br>%{customdata[0]}<extra></extra>"))
    _trendline(fig, d["sleep_hours"].to_numpy(float), d["pace_sec"].to_numpy(float))
    _pace_axis(fig, d["pace_sec"])
    fig.update_xaxes(title="Sleep the night before (hours)")
    return _base(fig, "Sleep vs run pace")


def sleep_energy_fig(df: pd.DataFrame) -> go.Figure:
    d = df.dropna(subset=["sleep_hours", "energy"]) if not df.empty else df
    if d.empty:
        return empty_fig("Needs morning sleep and energy entries.", "Sleep vs energy")
    fig = go.Figure(go.Box(x=d["sleep_hours"].round().astype(int).astype(str) + " h", y=d["energy"], name="energy"))
    fig.update_yaxes(title="Energy (1-5)")
    return _base(fig, "Energy by hours slept")


def weight_fig(morning: pd.DataFrame) -> go.Figure:
    d = morning.dropna(subset=["weight_kg"]) if not morning.empty else morning
    if d.empty:
        return empty_fig("Add body weight in the morning form.", "Weight trend")
    fig = go.Figure(go.Scatter(x=d["date"], y=d["weight_kg"], mode="markers", name="weight"))
    fig.add_scatter(x=d["date"], y=d["weight_kg"].rolling(7, min_periods=1).mean(), mode="lines",
                    name="7-day average", line=dict(color=BLUE, width=3))
    fig.update_yaxes(title="kg")
    return _base(fig, "Weight trend")


def calendar_heatmap(values: pd.Series, title: str, binary: bool = False, weeks: int = 26,
                     unit: str = "") -> go.Figure:
    """GitHub-style grid. values: Series indexed by Timestamp date. Shows the last `weeks` weeks."""
    end = pd.Timestamp.today().normalize()
    first_monday = end - pd.Timedelta(days=end.weekday()) - pd.Timedelta(weeks=weeks - 1)
    days = pd.date_range(first_monday, end)
    v = values.reindex(days).fillna(0.0) if not values.empty else pd.Series(0.0, index=days)
    if values.empty or float(v.sum()) == 0:
        return empty_fig(title=title)
    if binary:
        v = (v > 0).astype(float)
    wk = ((days - first_monday).days // 7).to_numpy()
    wd = days.weekday.to_numpy()
    z = np.full((7, weeks), np.nan)
    text = np.full((7, weeks), "", dtype=object)
    for d, w, k, val in zip(days, wk, wd, v):
        z[k, w] = val
        text[k, w] = f"{d:%a %d %b %Y}: " + ("trained" if binary and val else "rest" if binary else f"{val:.1f}{unit}")
    x = [first_monday + pd.Timedelta(weeks=i) for i in range(weeks)]
    cs = [[0, GREY], [1, GREEN]] if binary else [[0, GREY], [0.001, "#c6e9c5"], [1, "#1b6b3a"]]
    fig = go.Figure(go.Heatmap(z=z, x=x, y=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], text=text,
                               hoverinfo="text", colorscale=cs, showscale=not binary, xgap=3, ygap=3))
    fig.update_yaxes(autorange="reversed")
    return _base(fig, title, h=230)


def shoe_fig(shoes: pd.DataFrame, warn_km: float) -> go.Figure:
    s = shoes[shoes["active"] == 1] if not shoes.empty else shoes
    if s.empty:
        return empty_fig("Add shoes in Settings.", "Shoe mileage")
    fig = go.Figure(go.Bar(x=s["km"], y=s["name"], orientation="h",
                           marker_color=[ORANGE if k >= r else GREEN for k, r in zip(s["km"], s["retire_km"])]))
    fig.add_vline(x=warn_km, line_dash="dot", annotation_text=f"{warn_km:g} km")
    fig.update_xaxes(title="km")
    return _base(fig, "Shoe mileage (orange = past retire distance)", h=200 + 30 * len(s))


# ---------- upskilling ----------
def study_daily_fig(daily: pd.DataFrame) -> go.Figure:
    if daily.empty:
        return empty_fig(title="Daily study hours")
    fig = go.Figure(go.Bar(x=daily["date"], y=daily["hours"], name="hours", marker_color=BLUE))
    fig.add_scatter(x=daily["date"], y=daily["ma7"], mode="lines", name="7-day average", line=dict(color=ORANGE, width=3))
    fig.update_yaxes(title="hours")
    return _base(fig, "Daily study hours")


def goal_ring(hours: float, goal: float, title: str = "This week vs goal") -> go.Figure:
    done = min(hours, goal) if goal else 0
    fig = go.Figure(go.Pie(values=[done, max(goal - hours, 0) or 0.0001], hole=0.72, sort=False, textinfo="none",
                           marker=dict(colors=[GREEN, GREY]), hoverinfo="skip"))
    fig.add_annotation(text=f"<b>{hours:.1f}</b> / {goal:g} h", x=0.5, y=0.5, showarrow=False, font=dict(size=20))
    fig.update_layout(showlegend=False)
    return _base(fig, title, h=260)


def category_donut(study: pd.DataFrame) -> go.Figure:
    if study.empty:
        return empty_fig(title="Hours by category")
    g = study.groupby("category")["hours"].sum().sort_values(ascending=False)
    fig = go.Figure(go.Pie(labels=g.index, values=g.values, hole=0.5, sort=False,
                           hovertemplate="%{label}<br>%{value:.1f} h (%{percent})<extra></extra>"))
    return _base(fig, "Hours by category")


def category_area(study: pd.DataFrame) -> go.Figure:
    if study.empty:
        return empty_fig(title="Category hours by week")
    s = study.assign(week=study["date"] - pd.to_timedelta(study["date"].dt.weekday, unit="D"))
    p = s.pivot_table(index="week", columns="category", values="hours", aggfunc="sum", fill_value=0)
    fig = go.Figure()
    for c in p.columns:
        fig.add_scatter(x=p.index, y=p[c], name=c, stackgroup="one", mode="lines")
    fig.update_yaxes(title="hours / week")
    return _base(fig, "Hours per week by category")


def radar(study: pd.DataFrame, categories: list[str]) -> go.Figure:
    if study.empty:
        return empty_fig(title="Topic coverage")
    g = study.groupby("category")["hours"].sum().reindex(categories, fill_value=0)
    share = (g / g.sum() * 100).round(1)
    labels = [c.split(" (")[0] for c in categories]
    fig = go.Figure(go.Scatterpolar(r=list(share) + [share.iloc[0]], theta=labels + [labels[0]], fill="toself",
                                    hovertemplate="%{theta}: %{r}% of hours<extra></extra>"))
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, ticksuffix="%")))
    return _base(fig, "Topic coverage (share of study hours; dents = gaps)", h=400)


def weekday_week_heatmap(study: pd.DataFrame) -> go.Figure:
    if study.empty:
        return empty_fig(title="Hours by weekday and week")
    s = study.assign(week=study["date"] - pd.to_timedelta(study["date"].dt.weekday, unit="D"),
                     wd=study["date"].dt.weekday)
    p = s.pivot_table(index="wd", columns="week", values="hours", aggfunc="sum", fill_value=0).reindex(range(7), fill_value=0)
    fig = go.Figure(go.Heatmap(z=p.values, x=p.columns, y=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                               colorscale="Greens", xgap=2, ygap=2, colorbar=dict(title="hours"),
                               hovertemplate="Week of %{x|%d %b}, %{y}: %{z:.1f} h<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    return _base(fig, "Hours by weekday and week", h=300)


def focus_scatter(study: pd.DataFrame) -> go.Figure:
    d = study.dropna(subset=["focus"]) if not study.empty else study
    if d.empty:
        return empty_fig(title="Focus vs session length")
    fig = go.Figure(go.Scatter(x=d["hours"], y=d["focus"], mode="markers", text=d["topic"],
                               marker=dict(size=9, opacity=0.6),
                               hovertemplate="%{text}<br>%{x} h, focus %{y}<extra></extra>"))
    _trendline(fig, d["hours"].to_numpy(float), d["focus"].to_numpy(float))
    fig.update_xaxes(title="Session hours")
    fig.update_yaxes(title="Focus (1-5)", range=[0.5, 5.5])
    return _base(fig, "Do longer sessions hurt focus?")


def resource_bar(study: pd.DataFrame) -> go.Figure:
    if study.empty:
        return empty_fig(title="Hours by resource type")
    g = study.groupby("resource_type")["hours"].sum().sort_values()
    fig = go.Figure(go.Bar(x=g.values, y=g.index, orientation="h",
                           marker_color=[GREEN if i in m.BUILD_TYPES else BLUE for i in g.index]))
    fig.update_xaxes(title="hours")
    return _base(fig, "Hours by resource type (green = building / practising)")


def cumulative_fig(study: pd.DataFrame, goal: float) -> go.Figure:
    if study.empty:
        return empty_fig(title="Cumulative study hours")
    d = study.groupby("date")["hours"].sum().sort_index().cumsum()
    fig = go.Figure(go.Scatter(x=d.index, y=d.values, mode="lines", fill="tozeroy", name="cumulative hours"))
    fig.add_hline(y=goal, line_dash="dot", annotation_text=f"goal {goal:g} h")
    fig.update_yaxes(title="hours", range=[0, max(goal, float(d.max())) * 1.05])
    return _base(fig, "Cumulative study hours toward your goal")


def corr_scatter(df: pd.DataFrame, xcol: str, ycol: str, xlabel: str, ylabel: str) -> go.Figure:
    d = df[[xcol, ycol]].dropna()
    if len(d) < 3:
        return empty_fig("Not enough overlapping days.", f"{xlabel} vs {ylabel}")
    fig = go.Figure(go.Scatter(x=d[xcol], y=d[ycol], mode="markers", marker=dict(opacity=0.6)))
    _trendline(fig, d[xcol].to_numpy(float), d[ycol].to_numpy(float))
    fig.update_xaxes(title=xlabel)
    fig.update_yaxes(title=ylabel)
    return _base(fig, f"{xlabel} vs {ylabel}", h=280)
