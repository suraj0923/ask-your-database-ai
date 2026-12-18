"""Retrieve relevant metric definitions and compile a restricted aggregate plan."""
import argparse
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


def plan(question, ai=False):
    tokens = set(re.findall("[a-z]+", question.lower()))
    def score(words):
        return len(tokens.intersection(words.split()))
    candidates = sorted(METRICS, key=lambda m: score(METRICS[m][0]), reverse=True)
    groups = [g for g in GROUPS if score(GROUPS[g])]
    if ai:
        context = {m: METRICS[m][0] for m in candidates[:2]}
        prompt = (f"Choose metric from {context} and group from {GROUPS}. "
                  "Return JSON with keys metric and group. No SQL. Question: " + question)
        body = {"model": os.getenv("MODEL", "llama3.2"), "format": "json",
                "prompt": prompt, "stream": False}
        request = Request("http://localhost:11434/api/generate", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=90) as response:
            result = json.loads(json.load(response)["response"])
        if result["metric"] not in context:
            raise ValueError("Unsupported metric")
        return result["metric"], result["group"]
    if len(groups) != 1 or not score(METRICS[candidates[0]][0]):
        raise ValueError("Ask for visits, returns or rate by site or payer")
    return ("rate" if score(METRICS["rate"][0]) else candidates[0]), groups[0]


def compile_sql(metric, group):
    if group not in GROUPS or metric not in METRICS:
        raise ValueError("Unsupported plan")
    return (f"SELECT {group}, {METRICS[metric][1]} AS result FROM activity "
            f"GROUP BY {group} ORDER BY result DESC, {group}")


def run(sql):
    if os.getenv("DATABASE_URL"):
        import psycopg
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            db.execute("SET TRANSACTION READ ONLY")
            db.execute("SET LOCAL statement_timeout = '3s'")
            return db.execute(sql).fetchall()
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE activity(site TEXT,payer TEXT,visits INTEGER,early INTEGER)")
        db.executemany("INSERT INTO activity VALUES(?,?,?,?)", SEED)
        db.execute("PRAGMA query_only=ON")
        return db.execute(sql).fetchall()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?", default="Readmission rate by payer")
    parser.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    sql = compile_sql(*plan(args.question, args.ai))
    print(sql)
    for label, value in run(sql):
        print(label, value)
