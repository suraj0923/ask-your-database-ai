"""Build a seeded, fictional hospital warehouse in SQLite."""
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "hospital.db"
FIRST, LAST = date(2024, 1, 1), date(2025, 12, 31)
HOSPITALS = [("Lakeview", "North"), ("Summit", "North"), ("Prairie", "North"),
             ("Riverside", "South"), ("Harbor", "South"), ("Cedar", "South")]
# name: (share of admissions, extra return risk, mean length of stay)
DEPARTMENTS = {"General Medicine": (34, .00, 4.0), "Cardiology": (22, .03, 4.5),
               "Orthopedics": (18, -.04, 3.0), "Neurology": (12, .01, 5.0),
               "Oncology": (10, .06, 6.0), "Nephrology": (4, .08, 5.5)}
PAYERS = {"Medicare": (40, .03), "Medicaid": (22, .04), "Commercial": (32, -.02), "Self-pay": (6, .00)}
AGES = {"18-44": (18, -.02), "45-64": (30, 0.0), "65-79": (36, .02), "80+": (16, .04)}

SCHEMA = """
CREATE TABLE hospital(id INTEGER PRIMARY KEY, name TEXT UNIQUE, region TEXT);
CREATE TABLE department(id INTEGER PRIMARY KEY, name TEXT UNIQUE);
CREATE TABLE payer(id INTEGER PRIMARY KEY, name TEXT UNIQUE);
CREATE TABLE admission(id INTEGER PRIMARY KEY, hospital_id INTEGER REFERENCES hospital,
 department_id INTEGER REFERENCES department, payer_id INTEGER REFERENCES payer,
 age_band TEXT, admit_date TEXT, stay_days INTEGER, returned INTEGER);
CREATE INDEX admission_date ON admission(admit_date);
"""


def pick(rng, table):
    return rng.choices(list(table), [v[0] for v in table.values()])[0]


def rows(n=24000, seed=11):
    rng = random.Random(seed)
    days = (LAST - FIRST).days + 1
    for _ in range(n):
        hospital = rng.randrange(len(HOSPITALS))
        dept, payer, age = pick(rng, DEPARTMENTS), pick(rng, PAYERS), pick(rng, AGES)
        admitted = FIRST + timedelta(rng.randrange(days))
        risk = .11 + DEPARTMENTS[dept][1] + PAYERS[payer][1] + AGES[age][1]
        risk -= .02 if admitted.year == 2025 else 0
        stay = max(1, round(rng.gammavariate(3, DEPARTMENTS[dept][2] / 3)))
        yield (hospital + 1, list(DEPARTMENTS).index(dept) + 1, list(PAYERS).index(payer) + 1,
               age, admitted.isoformat(), stay, int(rng.random() < max(.01, risk)))


def build(path=DB):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    with db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO hospital(name,region) VALUES(?,?)", HOSPITALS)
        db.executemany("INSERT INTO department(name) VALUES(?)", [(d,) for d in DEPARTMENTS])
        db.executemany("INSERT INTO payer(name) VALUES(?)", [(p,) for p in PAYERS])
        db.executemany("INSERT INTO admission(hospital_id,department_id,payer_id,age_band,"
                       "admit_date,stay_days,returned) VALUES(?,?,?,?,?,?,?)", rows())
    db.close()
    return path


def ensure(path=DB):
    return Path(path) if Path(path).exists() else build(path)
