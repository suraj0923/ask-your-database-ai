"""Retrieve relevant metric definitions and compile a restricted aggregate plan."""
import argparse
from pathlib import Path
import json
import os
import re
import sqlite3
from urllib.request import Request, urlopen

METRICS = {
    "visits": ("visits encounters count volume total", "SUM(visits)"),
    "returns": ("returns readmissions count early", "SUM(early)"),
    "rate": ("rate percentage percent share proportion", "ROUND(100.0*SUM(early)/SUM(visits),2)")
}
GROUPS = {"payer": "payer insurance coverage", "site": "site hospital facility"}
SEED = [("North", "Public", 100, 11), ("North", "Private", 200, 15),
        ("South", "Public", 150, 18), ("South", "Private", 75, 9)]


GRAMMAR = json.loads(Path(__file__).with_name("grammar.json").read_text())
FILTERS = {"North": "site", "South": "site", "Private": "payer", "Public": "payer"}


def plan(question, ai=False):
    normalized = " ".join(question.lower().split()).removesuffix("?").strip()
    match = re.fullmatch(GRAMMAR["pattern"], normalized)
    if not match:
        raise ValueError("Unsupported question. Try: visits by payer for North only")
    label, dimension, value = match.groups()
    metric = GRAMMAR["metrics"][label]
    group = "payer" if dimension in ("payer", "insurance") else "site"
    value = value.title() if value else None
    if ai:
        prompt = (f"Classify the question using metrics {list(METRICS)}, groups {list(GROUPS)} "
                  f"and filter values {list(FILTERS)} or null. Return JSON with keys "
                  "metric, group, filter. No SQL. Question: " + question)
        body = {"model": os.getenv("MODEL", "llama3.2"), "format": "json",
                "prompt": prompt, "stream": False, "options": {"temperature": 0}}
        request = Request("http://localhost:11434/api/generate", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=90) as response:
            result = json.loads(json.load(response)["response"])
        if result != dict(metric=metric, group=group, filter=value):
            raise ValueError("Model disagrees with validated plan")
    return metric, group, value


def compile_sql(metric, group, value=None):
    if group not in GROUPS or metric not in METRICS or (value is not None and value not in FILTERS):
        raise ValueError("Unsupported plan")
    where = f" WHERE {FILTERS[value]} = ?" if value else ""
    sql = (f"SELECT {group}, {METRICS[metric][1]} AS result FROM activity{where} "
           f"GROUP BY {group} ORDER BY result DESC, {group}")
    return sql, (value,) if value else ()


def run(query):
    sql, params = query
    if os.getenv("DATABASE_URL"):
        import psycopg
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            db.execute("SET TRANSACTION READ ONLY")
            db.execute("SET LOCAL statement_timeout = '3s'")
            return db.execute(sql.replace("?", "%s"), params).fetchall()
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE activity(site TEXT,payer TEXT,visits INTEGER,early INTEGER)")
        db.executemany("INSERT INTO activity VALUES(?,?,?,?)", SEED)
        db.execute("PRAGMA query_only=ON")
        return db.execute(sql, params).fetchall()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?", default="Readmission rate by payer")
    parser.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    try:
        sql = compile_sql(*plan(args.question, args.ai))
    except ValueError as exc:
        parser.error(str(exc))
    print(sql[0], sql[1])
    for label, value in run(sql):
        print(label, value)
