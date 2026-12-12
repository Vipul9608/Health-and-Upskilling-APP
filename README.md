# Daily Log

Streamlit app to track running, fitness and data-engineering study. Morning form for your baseline, night forms for what actually happened, and dashboards for fitness, upskilling and cross-domain insights.

## Run it on your computer (recommended: your data stays on your machine)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. Go to **Settings > Load 90 days of demo data** to see the dashboards before you have real data, then **Clear demo data** when you are done (your own entries are not touched).

Your data lives in `data/daily_log.db` (created automatically, never uploaded to GitHub).

## Deploy on Streamlit Community Cloud

1. Create a **private** GitHub repo (health data) and upload everything in this folder. `data/.gitkeep` keeps the folder; the `.gitignore` keeps your database out of the repo.
2. Go to https://share.streamlit.io, sign in with GitHub, click **Create app**, pick the repo, branch `main`, main file `app.py`. Under **Advanced settings** choose Python 3.12 or 3.13.
3. Under **Advanced settings > Secrets** add a password so strangers cannot open your log:
   ```toml
   APP_PASSWORD = "choose-something-long"
   ```
4. Deploy. In app **Settings > Sharing** keep the app restricted to invited viewers if your plan allows.

### Important: data does not persist on Community Cloud
The app's files are reset when it restarts, sleeps for long or is redeployed, and the database goes with them. Until you move to a persistent database:

- Open **Settings > Backup and restore** and download a backup regularly (weekly at least).
- After a reset, upload that backup with **Restore**.

## Files

| File | Purpose |
|---|---|
| `app.py` | entry point, navigation, optional password |
| `db.py` | SQLite schema, saving, backup/restore |
| `metrics.py` | every calculation, pure functions with the formula in each docstring |
| `charts.py` | Plotly figures (all show a friendly empty state) |
| `seed.py` | fake data generator (`python seed.py`) |
| `pages/` | Today, Fitness, Upskilling, Insights, Settings |
| `tests/test_metrics.py` | hand-checked tests: `pip install -r requirements-dev.txt && pytest -q` |

## Notes on the numbers
- **Muscle strain** is self-rated (0-5), not measured.
- **Acute:chronic load** uses session-RPE (minutes x RPE). The 0.8-1.3 band is a rough guide, not a diagnosis.
- **Calorie burn** is a running-only estimate: km x kg x 1.0. It ignores resting metabolism and everything else.
- **Race predictor** uses Riegel (T2 = T1 x (D2/D1)^1.06) on your best recent run of 3 km or more.
- **Correlations** need 30+ overlapping days to mean anything; the Insights page warns you below that.

## v2 ideas (not built)
Strava/Garmin import, a persistent hosted database (Supabase/Postgres), multi-user login, photo/barcode food logging, LLM-written weekly review.
