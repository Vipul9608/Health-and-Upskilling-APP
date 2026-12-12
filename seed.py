"""Generate 90 days of realistic FAKE data so the dashboards have something to show.
Only dates that have no data yet are filled, and what was created is recorded so it can be cleared
without touching your real entries.   Run:  python seed.py   (or use the button in Settings)."""
from __future__ import annotations

import random
from datetime import date, timedelta

import db

SEED_FOODS = [("Oats with banana", 350, 12, 60, 7), ("Dal rice", 520, 18, 90, 8),
              ("Chicken curry with roti", 650, 40, 55, 28), ("Paneer sandwich", 420, 20, 40, 19),
              ("Eggs x3", 230, 18, 2, 16), ("Protein shake", 180, 30, 6, 3), ("Banana", 105, 1, 27, 0),
              ("Curd bowl", 150, 8, 12, 8)]
TOPICS = {
    "SQL": ["Window functions", "CTEs and subqueries", "Query optimisation"],
    "Python": ["pandas transformations", "Python generators", "Writing pytest tests"],
    "Spark/PySpark": ["PySpark DataFrames", "Spark joins and shuffles"],
    "Airflow": ["Airflow DAG basics", "Airflow sensors and retries"],
    "dbt": ["dbt models and tests", "dbt incremental models"],
    "Kafka/streaming": ["Kafka producers and consumers"],
    "Cloud (AWS/GCP/Azure)": ["S3 and IAM basics", "BigQuery partitioning"],
    "Data modelling": ["Star schema design", "Slowly changing dimensions"],
    "Docker/Git/Linux": ["Docker compose", "Git branching"],
    "System design": ["Batch vs streaming trade-offs"],
}
RESOURCES = ["course", "video", "docs", "project", "LeetCode/SQL practice", "book"]
RES_W = [3, 3, 2, 3, 2, 1]


def load_seed(days: int = 90, today: date | None = None, rng_seed: int = 42) -> int:
    """Insert fake data for the last `days` days. Returns the number of days created."""
    db.init_db()
    rng = random.Random(rng_seed)
    today = today or date.today()
    meta = db.get_seed_meta()
    new_days: list[str] = []

    with db.conn() as c:
        existing = {r[0] for r in c.execute("SELECT date FROM days")}
        shoe_ids = meta.get("shoes", [])
        if not shoe_ids:
            for name, start in [("Seed trainers A", 220.0), ("Seed trainers B", 0.0)]:
                cur = c.execute("INSERT OR IGNORE INTO shoes(name, start_km, retire_km) VALUES (?,?,600)", (name, start))
                if cur.lastrowid:
                    shoe_ids.append(cur.lastrowid)
        food_ids = meta.get("foods", [])
        foods = []
        if not food_ids:
            for f in SEED_FOODS:
                cur = c.execute("INSERT OR IGNORE INTO foods(name,kcal,protein_g,carbs_g,fat_g) VALUES (?,?,?,?,?)", f)
                if cur.lastrowid:
                    food_ids.append(cur.lastrowid)
        foods = [dict(r) for r in c.execute("SELECT * FROM foods WHERE food_id IN (%s)" % ",".join("?" * len(food_ids)), food_ids)] if food_ids else []
        shoes_use = shoe_ids or [r[0] for r in c.execute("SELECT shoe_id FROM shoes LIMIT 1")]

        pain_start = rng.randint(30, 60)  # a short run of knee pain mid-way, for the alerts to find
        for i in range(days):
            d = today - timedelta(days=days - 1 - i)
            ds = d.isoformat()
            if ds in existing:
                continue
            new_days.append(ds)
            c.execute("INSERT INTO days(date) VALUES (?)", (ds,))
            wd = d.weekday()
            progress = i / days
            ran = (wd in (0, 2, 4, 6) and rng.random() < 0.85) or (wd in (1, 5) and rng.random() < 0.25)

            sleep = round(min(9, max(5, rng.gauss(7.0, 0.8))), 1)
            c.execute("INSERT INTO daily_morning VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (ds, sleep, max(1, min(5, round(sleep - 3 + rng.gauss(0, 0.7)))), round(rng.gauss(58 - 3 * progress, 1.5)),
                       round(72.5 - 1.8 * progress + rng.gauss(0, 0.3), 1),
                       max(1, min(5, round(2 + (sleep - 6) * 0.8 + rng.gauss(0, 0.6)))), rng.randint(1, 3),
                       "Run" if ran else rng.choice(["Rest", "Strength", "Cross-train"]),
                       round(rng.uniform(5, 12), 1) if ran else None, rng.choice(list(TOPICS.values()))[0], round(rng.uniform(1, 3), 1)))

            km = 0.0
            if ran:
                long_run = wd == 6
                km = round(rng.uniform(11, 16) if long_run else rng.uniform(4.5, 9.5), 1)
                km = round(km * (0.8 + 0.3 * progress), 1)
                pace = (6.35 - 0.45 * progress + (0.25 if long_run else 0) + rng.gauss(0, 0.12)) * 60 - (sleep - 7) * 4
                dur = int(km * pace)
                rpe = max(3, min(9, round(3 + km / 3 + rng.gauss(0, 0.7))))
                hr = round(150 + (rpe - 5) * 4 - 5 * progress + rng.gauss(0, 3))
                c.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)",
                          (ds, km, dur, hr, rpe, rng.choices(["road", "trail", "treadmill"], [6, 2, 1])[0],
                           shoes_use[0] if i < days * 0.55 or len(shoes_use) == 1 else shoes_use[1],
                           rng.choice(["clear", "humid", "cool", "windy", None]), None))
            if wd in (1, 3) and rng.random() < 0.6:
                c.execute("INSERT INTO workouts(date,type,duration_min,rpe,notes) VALUES (?,?,?,?,?)",
                          (ds, "Strength", rng.choice([30, 40, 45]), rng.randint(5, 8), "Legs and core"))

            for mu in db.MUSCLES:
                base = rng.random() < 0.25
                lvl = int(base)
                if km:
                    if mu in ("calves", "quads", "hamstrings", "glutes"):
                        lvl += 1 + int(km > 9) + int(rng.random() < 0.3)
                    if mu in ("shins", "ankles") and rng.random() < 0.3:
                        lvl += 1
                pain = 0
                if mu == "knees" and pain_start <= i <= pain_start + 3:
                    lvl, pain = max(lvl, 3), 1
                c.execute("INSERT INTO muscle_strain VALUES (?,?,?,?)", (ds, mu, max(0, min(5, lvl)), pain))

            if foods:
                target = 2300 + km * 60 + rng.gauss(0, 150)
                total = 0.0
                for mt, n in [("breakfast", 1), ("lunch", 1), ("dinner", 1), ("snack", rng.randint(0, 2))]:
                    for _ in range(n):
                        f, srv = rng.choice(foods), rng.choice([1, 1, 1.5])
                        total += f["kcal"] * srv
                        c.execute("INSERT INTO meals(date,meal_type,food_id,description,kcal,protein_g,carbs_g,fat_g) VALUES (?,?,?,?,?,?,?,?)",
                                  (ds, mt, f["food_id"], f"{f['name']} x{srv:g}", f["kcal"] * srv, f["protein_g"] * srv,
                                   f["carbs_g"] * srv, f["fat_g"] * srv))
                c.execute("INSERT INTO hydration VALUES (?,?)", (ds, round(rng.uniform(2.0, 3.6), 1)))

            studies = rng.random() < (0.85 if wd < 5 else 0.7)
            if studies:
                for _ in range(rng.choice([1, 1, 2])):
                    cat = rng.choice(list(TOPICS))
                    topic = rng.choice(TOPICS[cat])
                    hrs = round(rng.choice([0.5, 1, 1, 1.5, 2, 2.5, 3]) * (1.2 if wd >= 5 else 1), 1)
                    focus = max(1, min(5, round(4.2 - 0.35 * max(0, hrs - 1.5) + (sleep - 7) * 0.3 + rng.gauss(0, 0.7))))
                    res = rng.choices(RESOURCES, RES_W)[0]
                    c.execute("INSERT INTO study_sessions(date,topic,category,hours,focus,resource_type,built_or_practised,takeaway) VALUES (?,?,?,?,?,?,?,?)",
                              (ds, topic, cat, hrs, focus, res, "Small exercise" if res in ("project", "LeetCode/SQL practice") else None,
                               f"Key idea from {topic.lower()}"))
            c.execute("INSERT INTO daily_reflection VALUES (?,?,?,?)",
                      (ds, max(1, min(5, round(3 + (sleep - 7) * 0.5 + rng.gauss(0, 0.8)))),
                       rng.choice(["Finished a hard session", "Stayed consistent", "Solved a tricky query", None]),
                       rng.choice(["Tired legs", "Distracted", None, None])))

    db.set_seed_meta({"dates": meta.get("dates", []) + new_days, "shoes": shoe_ids, "foods": food_ids})
    return len(new_days)


if __name__ == "__main__":
    print(f"Seeded {load_seed()} days into {db.DB_PATH}")
