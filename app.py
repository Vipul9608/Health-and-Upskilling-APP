"""Daily Log: running, fitness and data-engineering study tracker.   Run:  streamlit run app.py"""
import streamlit as st

import db

st.set_page_config(page_title="Daily Log", page_icon=":material/monitoring:", layout="wide")


def _password_ok() -> bool:
    """Optional gate. Set APP_PASSWORD in Streamlit secrets to require it; unset = no gate (local use)."""
    try:
        pw = st.secrets.get("APP_PASSWORD")
    except Exception:
        pw = None
    if not pw:
        return True
    if st.session_state.get("authed"):
        return True
    st.title("Daily Log")
    entered = st.text_input("Password", type="password")
    if entered:
        if entered == str(pw):
            st.session_state["authed"] = True
            st.rerun()
        st.error("Wrong password.")
    return False


if _password_ok():
    db.init_db()
    nav = st.navigation([
        st.Page("pages/1_Today.py", title="Today", icon=":material/edit_calendar:", default=True),
        st.Page("pages/2_Fitness.py", title="Fitness", icon=":material/directions_run:"),
        st.Page("pages/3_Upskilling.py", title="Upskilling", icon=":material/school:"),
        st.Page("pages/4_Insights.py", title="Insights", icon=":material/insights:"),
        st.Page("pages/5_Settings.py", title="Settings", icon=":material/settings:"),
    ])
    nav.run()
