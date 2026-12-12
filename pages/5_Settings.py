"""Settings, foods, shoes, demo data, backup and restore."""
import datetime as dt

import pandas as pd
import streamlit as st

import db
import seed

db.init_db()
st.title("Settings")
S = db.get_settings()

st.warning("**Hosting note:** on Streamlit Community Cloud the app's files are wiped whenever it restarts or "
           "is redeployed, which would delete your data. Use **Backup and restore** below regularly, or host the "
           "database somewhere persistent.")

# ---------------- goals ----------------
st.subheader("Goals and targets")
with st.form("goals"):
    c1, c2, c3 = st.columns(3)
    run_goal = c1.number_input("Weekly run goal (km)", 0.0, 500.0, float(S["weekly_run_goal_km"]), 1.0)
    study_goal = c2.number_input("Weekly study goal (hours)", 0.0, 100.0, float(S["weekly_study_goal_h"]), 0.5)
    total_goal = c3.number_input("Total study goal (hours)", 1.0, 10000.0, float(S["total_study_goal_h"]), 10.0)
    c1, c2, c3 = st.columns(3)
    kcal = c1.number_input("Daily calorie target", 0.0, 10000.0, float(S["kcal_target"]), 50.0)
    prot = c2.number_input("Daily protein target (g)", 0.0, 500.0, float(S["protein_target_g"]), 5.0)
    weight = c3.number_input("Weight (kg, fallback)", 20.0, 250.0, float(S["weight_kg"]), 0.5)
    c1, c2, c3 = st.columns(3)
    height = c1.number_input("Height (cm)", 100.0, 250.0, float(S["height_cm"]), 1.0)
    thr = c2.slider("Muscle alert level", 1, 5, int(S["strain_alert_level"]),
                    help="Alert when a muscle reaches this strain on 3+ of the last 7 days.")
    shoe_warn = c3.number_input("Shoe warning line (km)", 100.0, 2000.0, float(S["shoe_warn_km"]), 50.0)
    if st.form_submit_button("Save settings", type="primary"):
        db.set_settings({"weekly_run_goal_km": run_goal, "weekly_study_goal_h": study_goal, "total_study_goal_h": total_goal,
                         "kcal_target": kcal, "protein_target_g": prot, "weight_kg": weight, "height_cm": height,
                         "strain_alert_level": thr, "shoe_warn_km": shoe_warn})
        st.success("Saved.")
        st.rerun()

# ---------------- shoes ----------------
st.subheader("Shoes")
shoes = db.read_df("shoes")
with st.form("shoes_form"):
    ed = st.data_editor(shoes, num_rows="dynamic", hide_index=True, width="stretch", key="shoes_ed",
                        column_config={"shoe_id": None,
                                       "name": st.column_config.TextColumn("Name", required=True),
                                       "start_km": st.column_config.NumberColumn("Km before tracking", min_value=0),
                                       "retire_km": st.column_config.NumberColumn("Retire at (km)", min_value=50),
                                       "active": st.column_config.CheckboxColumn("Active")})
    if st.form_submit_button("Save shoes"):
        for _, r in ed.dropna(subset=["name"]).iterrows():
            start, ret = float(r["start_km"] or 0), float(r["retire_km"] if pd.notna(r["retire_km"]) else 600)
            active = bool(r["active"]) if pd.notna(r["active"]) else True
            if pd.isna(r["shoe_id"]):
                db.add_shoe(str(r["name"]).strip(), start, ret)
            else:
                db.update_shoe(int(r["shoe_id"]), str(r["name"]).strip(), start, ret, active)
        st.success("Saved. Shoes with runs on them are kept; untick Active to hide one.")
        st.rerun()

# ---------------- foods ----------------
st.subheader("My foods")
st.caption("Per one serving. These appear in the quick-add on the Today page.")
with db.conn() as c:
    foods = pd.read_sql_query("SELECT * FROM foods ORDER BY name", c)
with st.form("foods_form"):
    fed = st.data_editor(foods, num_rows="dynamic", hide_index=True, width="stretch", key="foods_ed",
                         column_config={"food_id": None, "name": st.column_config.TextColumn("Food", required=True),
                                        "kcal": st.column_config.NumberColumn("kcal", min_value=0),
                                        "protein_g": st.column_config.NumberColumn("Protein g", min_value=0),
                                        "carbs_g": st.column_config.NumberColumn("Carbs g", min_value=0),
                                        "fat_g": st.column_config.NumberColumn("Fat g", min_value=0)})
    if st.form_submit_button("Save foods"):
        keep = fed.dropna(subset=["name"])
        keep_names = {str(n).strip() for n in keep["name"]}
        for _, r in foods.iterrows():
            if r["name"] not in keep_names:
                db.delete_food(int(r["food_id"]))
        for _, r in keep.iterrows():
            db.add_food(str(r["name"]).strip(), *[float(r[c]) if pd.notna(r[c]) else 0.0
                                                  for c in ("kcal", "protein_g", "carbs_g", "fat_g")])
        st.success("Saved.")
        st.rerun()

# ---------------- demo data ----------------
st.subheader("Demo data")
meta = db.get_seed_meta()
st.caption(f"{len(meta.get('dates', []))} demo day(s) currently loaded. Loading only fills dates that are empty; "
           "clearing removes only demo rows, never your own entries (unless you edited a demo day, which then counts as demo).")
c1, c2 = st.columns(2)
if c1.button("Load 90 days of demo data", width="stretch"):
    n = seed.load_seed()
    st.success(f"Added {n} demo day(s).")
    st.rerun()
if c2.button("Clear demo data", width="stretch"):
    n = db.clear_seed()
    st.success(f"Removed {n} demo day(s).")
    st.rerun()

# ---------------- backup ----------------
st.subheader("Backup and restore")
st.download_button("Download backup (.db)", db.db_bytes(), f"daily_log_backup_{dt.date.today():%Y%m%d}.db",
                   "application/octet-stream", width="stretch")
up = st.file_uploader("Restore from a backup file (replaces ALL current data)", type=["db", "sqlite"])
if up is not None:
    sure = st.checkbox("I understand this replaces everything currently in the app")
    if st.button("Restore now", disabled=not sure):
        err = db.restore_from_bytes(up.getvalue())
        if err:
            st.error(err)
        else:
            st.success("Restored.")
            st.rerun()

with st.expander("Danger zone"):
    sure = st.checkbox("Delete ALL data, including my real entries", key="wipe_ok")
    if st.button("Delete everything", disabled=not sure):
        db.clear_everything()
        st.success("All data deleted.")
        st.rerun()
