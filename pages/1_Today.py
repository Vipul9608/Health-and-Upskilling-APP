"""Today: morning and night logging. Every section is its own form; saving re-saves that section for the chosen date."""
import datetime as dt

import pandas as pd
import streamlit as st

import db
import metrics as m

db.init_db()
st.title("Today")

d = st.date_input("Date", value=dt.date.today(), max_value=dt.date.today())
ds = d.isoformat()
S = db.get_settings()
k = ds  # widget keys include the date so defaults refresh when the date changes

done = db.logged_sections(ds)
st.caption("Logged for this date: " + "  ".join(f"{'✅' if v else '▫️'} {n}" for n, v in done.items()))

tab_m, tab_run, tab_w, tab_mu, tab_f, tab_s, tab_r = st.tabs(
    ["Morning", "Run", "Workout", "Muscles", "Food", "Study", "Reflection"])


def _num(v, default=0.0):
    return default if v is None or pd.isna(v) else v


# ---------------- Morning ----------------
with tab_m:
    row = db.get_row("daily_morning", ds) or {}
    last_w = None
    mdf = db.read_df("daily_morning")
    if not mdf.empty and mdf["weight_kg"].notna().any():
        last_w = float(mdf.dropna(subset=["weight_kg"])["weight_kg"].iloc[-1])
    with st.form(f"morning_{k}"):
        st.caption("Optional numbers: leave 0 to skip.")
        c1, c2 = st.columns(2)
        sleep = c1.number_input("Sleep (hours)", 0.0, 14.0, float(_num(row.get("sleep_hours"), 7.0)), 0.25)
        sq = c2.slider("Sleep quality", 1, 5, int(_num(row.get("sleep_quality"), 3)))
        c1, c2 = st.columns(2)
        rhr = c1.number_input("Resting heart rate (bpm)", 0, 120, int(_num(row.get("resting_hr"), 0)))
        wt = c2.number_input("Body weight (kg)", 0.0, 250.0, float(_num(row.get("weight_kg"), last_w or 0.0)), 0.1)
        c1, c2 = st.columns(2)
        en = c1.slider("Energy", 1, 5, int(_num(row.get("energy"), 3)))
        so = c2.slider("Overall soreness", 1, 5, int(_num(row.get("soreness"), 1)))
        c1, c2 = st.columns(2)
        pw = row.get("planned_workout") or "Run"
        plan = c1.selectbox("Planned workout", db.PLANNED, index=db.PLANNED.index(pw) if pw in db.PLANNED else 0)
        pkm = c2.number_input("Planned run (km)", 0.0, 100.0, float(_num(row.get("planned_run_km"), 0.0)), 0.5)
        c1, c2 = st.columns([2, 1])
        stopic = c1.text_input("Study plan: topic", row.get("planned_study_topic") or "")
        sh = c2.number_input("Planned hours", 0.0, 16.0, float(_num(row.get("planned_study_hours"), 0.0)), 0.5)
        if st.form_submit_button("Save morning log", type="primary", width="stretch"):
            db.upsert("daily_morning", ds, {
                "sleep_hours": sleep, "sleep_quality": sq, "resting_hr": rhr or None, "weight_kg": wt or None,
                "energy": en, "soreness": so, "planned_workout": plan, "planned_run_km": pkm or None,
                "planned_study_topic": stopic.strip() or None, "planned_study_hours": sh or None})
            st.success("Morning log saved.")
            st.rerun()

# ---------------- Run ----------------
with tab_run:
    run = db.get_row("runs", ds)
    with db.conn() as c:
        shoe_rows = [dict(r) for r in c.execute("SELECT shoe_id, name FROM shoes WHERE active = 1 ORDER BY name")]
    shoe_names = ["(none)"] + [s["name"] for s in shoe_rows]
    with st.form(f"run_{k}"):
        ran = st.checkbox("I ran today", value=bool(run))
        c1, c2 = st.columns(2)
        dist = c1.number_input("Distance (km)", 0.0, 200.0, float(_num(run and run["distance_km"], 0.0)), 0.1)
        dur_txt = c2.text_input("Duration (mm:ss or h:mm:ss)", m.fmt_duration(run["duration_sec"]) if run else "")
        c1, c2 = st.columns(2)
        hr = c1.number_input("Average HR (bpm, 0 = skip)", 0, 230, int(_num(run and run["avg_hr"], 0)))
        rpe = c2.slider("Perceived effort (RPE 1-10)", 1, 10, int(_num(run and run["rpe"], 5)))
        c1, c2 = st.columns(2)
        terr = run["terrain"] if run and run["terrain"] in db.TERRAINS else "road"
        terrain = c1.selectbox("Terrain", db.TERRAINS, index=db.TERRAINS.index(terr))
        cur_shoe = next((s["name"] for s in shoe_rows if run and s["shoe_id"] == run["shoe_id"]), "(none)")
        shoe = c2.selectbox("Shoes", shoe_names, index=shoe_names.index(cur_shoe) if cur_shoe in shoe_names else 0)
        weather = st.text_input("Weather (optional)", (run and run["weather"]) or "")
        notes = st.text_area("Notes about the run", (run and run["notes"]) or "", height=80)
        b1, b2 = st.columns(2)
        save = b1.form_submit_button("Save run", type="primary", width="stretch")
        delete = b2.form_submit_button("Delete run", width="stretch")
        if save:
            secs = m.parse_duration(dur_txt)
            if not ran:
                db.delete_for_date("runs", ds)
                st.success("No run recorded for this date.")
                st.rerun()
            elif dist <= 0 or secs is None:
                st.error("Enter a distance above 0 and a duration like 42:30.")
            else:
                sid = next((s["shoe_id"] for s in shoe_rows if s["name"] == shoe), None)
                db.upsert("runs", ds, {"distance_km": dist, "duration_sec": secs, "avg_hr": hr or None, "rpe": rpe,
                                       "terrain": terrain, "shoe_id": sid, "weather": weather.strip() or None,
                                       "notes": notes.strip() or None})
                st.success(f"Saved: {dist:g} km at {m.fmt_pace(secs / dist)}")
                st.rerun()
        if delete:
            db.delete_for_date("runs", ds)
            st.rerun()

# ---------------- Workout ----------------
with tab_w:
    st.caption("Strength or other sessions. Add, edit or delete rows, then save.")
    w = db.get_rows("workouts", ds)[["type", "duration_min", "rpe", "notes"]]
    with st.form(f"workout_{k}"):
        ed = st.data_editor(w, num_rows="dynamic", width="stretch", hide_index=True, key=f"wed_{k}",
                            column_config={"type": st.column_config.TextColumn("Type", required=True),
                                           "duration_min": st.column_config.NumberColumn("Minutes", min_value=1, max_value=600, step=5),
                                           "rpe": st.column_config.NumberColumn("RPE 1-10", min_value=1, max_value=10, step=1),
                                           "notes": st.column_config.TextColumn("Notes")})
        if st.form_submit_button("Save workouts", type="primary", width="stretch"):
            ed = ed.dropna(subset=["type"])
            ed = ed[ed["type"].astype(str).str.strip() != ""]
            db.replace_rows("workouts", ds, ed.to_dict("records"))
            st.success("Workouts saved.")
            st.rerun()

# ---------------- Muscles ----------------
with tab_mu:
    st.caption("0 = fresh, 5 = very sore or strained. Tick 'pain' for sharp or joint pain, not ordinary soreness.")
    cur = {r["muscle"]: r for r in db.get_rows("muscle_strain", ds).to_dict("records")}
    with st.form(f"strain_{k}"):
        vals = {}
        for mu in db.MUSCLES:
            c1, c2 = st.columns([4, 1])
            lv = c1.slider(mu.replace("_", " ").title(), 0, 5, int(cur.get(mu, {}).get("level", 0)), key=f"s_{mu}_{k}")
            pn = c2.checkbox("Pain", value=bool(cur.get(mu, {}).get("pain_flag", 0)), key=f"p_{mu}_{k}")
            vals[mu] = (lv, pn)
        if st.form_submit_button("Save muscle log", type="primary", width="stretch"):
            db.replace_strain(ds, vals)
            st.success("Muscle log saved.")
            st.rerun()

# ---------------- Food ----------------
with tab_f:
    with db.conn() as c:
        foods = [dict(r) for r in c.execute("SELECT * FROM foods ORDER BY name")]
    if foods:
        with st.form(f"quickfood_{k}", clear_on_submit=True):
            st.markdown("**Quick add from My foods**")
            c1, c2, c3 = st.columns([3, 2, 1])
            fname = c1.selectbox("Food", [f["name"] for f in foods])
            mtype = c2.selectbox("Meal", db.MEAL_TYPES)
            srv = c3.number_input("Servings", 0.25, 10.0, 1.0, 0.25)
            if st.form_submit_button("Add", width="stretch"):
                db.add_meal_from_food(ds, mtype, next(f for f in foods if f["name"] == fname), srv)
                st.rerun()
    else:
        st.info("Save foods you eat often in Settings > My foods for one-click adding.")
    meals = db.get_rows("meals", ds)[["meal_id", "food_id", "meal_type", "description", "kcal", "protein_g", "carbs_g", "fat_g"]]
    hyd = db.get_row("hydration", ds)
    with st.form(f"meals_{k}"):
        st.markdown("**Today's meals** (edit, delete, or add rows for anything not in My foods)")
        ed = st.data_editor(meals, num_rows="dynamic", width="stretch", hide_index=True, key=f"med_{k}",
                            column_config={"meal_id": None, "food_id": None,
                                           "meal_type": st.column_config.SelectboxColumn("Meal", options=db.MEAL_TYPES, required=True),
                                           "description": st.column_config.TextColumn("What"),
                                           "kcal": st.column_config.NumberColumn("kcal", min_value=0),
                                           "protein_g": st.column_config.NumberColumn("Protein g", min_value=0),
                                           "carbs_g": st.column_config.NumberColumn("Carbs g", min_value=0),
                                           "fat_g": st.column_config.NumberColumn("Fat g", min_value=0)})
        water = st.number_input("Water (litres)", 0.0, 15.0, float(_num(hyd and hyd["water_l"], 0.0)), 0.25)
        if st.form_submit_button("Save meals and water", type="primary", width="stretch"):
            ed = ed.dropna(subset=["meal_type"]).drop(columns=["meal_id"])
            db.replace_rows("meals", ds, ed.to_dict("records"))
            if water > 0:
                db.upsert("hydration", ds, {"water_l": water})
            else:
                db.delete_for_date("hydration", ds)
            st.success("Saved.")
            st.rerun()
    if not meals.empty:
        t = meals[["kcal", "protein_g", "carbs_g", "fat_g"]].sum()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("kcal", f"{t['kcal']:.0f}", f"{t['kcal'] - S['kcal_target']:+.0f} vs target")
        c2.metric("Protein", f"{t['protein_g']:.0f} g")
        c3.metric("Carbs", f"{t['carbs_g']:.0f} g")
        c4.metric("Fat", f"{t['fat_g']:.0f} g")

# ---------------- Study ----------------
with tab_s:
    st.caption("One row per topic studied today. Hours and category are required.")
    sdf = db.get_rows("study_sessions", ds)[["topic", "category", "hours", "focus", "resource_type", "built_or_practised", "takeaway"]]
    with st.form(f"study_{k}"):
        ed = st.data_editor(sdf, num_rows="dynamic", width="stretch", hide_index=True, key=f"sed_{k}",
                            column_config={"topic": st.column_config.TextColumn("Topic", required=True),
                                           "category": st.column_config.SelectboxColumn("Category", options=db.CATEGORIES, required=True),
                                           "hours": st.column_config.NumberColumn("Hours", min_value=0.25, max_value=16, step=0.25, required=True),
                                           "focus": st.column_config.NumberColumn("Focus 1-5", min_value=1, max_value=5, step=1),
                                           "resource_type": st.column_config.SelectboxColumn("Resource", options=db.RESOURCE_TYPES),
                                           "built_or_practised": st.column_config.TextColumn("What I built / practised"),
                                           "takeaway": st.column_config.TextColumn("One-line takeaway")})
        if st.form_submit_button("Save study log", type="primary", width="stretch"):
            ok = ed.dropna(subset=["topic", "category", "hours"])
            ok = ok[ok["topic"].astype(str).str.strip() != ""]
            skipped = len(ed.dropna(how="all")) - len(ok)
            db.replace_rows("study_sessions", ds, ok.to_dict("records"))
            st.success(f"Saved {len(ok)} session(s)." + (f" Skipped {skipped} incomplete row(s)." if skipped else ""))
            st.rerun()

# ---------------- Reflection ----------------
with tab_r:
    ref = db.get_row("daily_reflection", ds) or {}
    with st.form(f"refl_{k}"):
        mood = st.slider("Mood", 1, 5, int(_num(ref.get("mood"), 3)))
        win = st.text_input("One win today", ref.get("win") or "")
        blocker = st.text_input("One blocker", ref.get("blocker") or "")
        if st.form_submit_button("Save reflection", type="primary", width="stretch"):
            db.upsert("daily_reflection", ds, {"mood": mood, "win": win.strip() or None, "blocker": blocker.strip() or None})
            st.success("Reflection saved.")
            st.rerun()
