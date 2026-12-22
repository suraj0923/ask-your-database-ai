"""Check question reading against expected plans, and totals against a plain-Python recount."""
import json
import sqlite3
import tempfile
from pathlib import Path

from assistant.engine import MINIMUM, execute, make_plan
from assistant.nlu import Clarify, parse
from assistant.warehouse import build

Y25 = {"start": "2025-01-01", "end": "2026-01-01"}
# (question, expected plan as keyword arguments)
CASES = [
    ("admissions by hospital", dict(metric="admissions", group_by=["hospital"])),
    ("How many visits by payer for North only?", dict(metric="admissions", group_by=["payer"], filters={"region": ["North"]})),
    ("readmission rate by department", dict(metric="return_rate", group_by=["department"])),
    ("top 3 departments by return rate in 2025", dict(metric="return_rate", group_by=["department"], top=3, **Y25)),
    ("which hospital has the lowest readmission rate", dict(metric="return_rate", group_by=["hospital"], top=1, order="asc")),
    ("average length of stay by department for Medicare", dict(metric="average_stay", group_by=["department"], filters={"payer": ["Medicare"]})),
    ("admissions by month for Cardiology in 2024", dict(metric="admissions", group_by=["month"], filters={"department": ["Cardiology"]}, start="2024-01-01", end="2025-01-01")),
    ("returns by payer and age group", dict(metric="returns", group_by=["payer", "age_band"])),
    ("return rate by region 2024 vs 2025", dict(metric="return_rate", group_by=["region"], compare=[2024, 2025])),
    ("admissions for Medicare or Medicaid by hospital in q2 2025", dict(metric="admissions", group_by=["hospital"], filters={"payer": ["Medicare", "Medicaid"]}, start="2025-04-01", end="2025-07-01")),
    ("return rate in march 2025", dict(metric="return_rate", start="2025-03-01", end="2025-04-01")),
    ("admissions last year for Riverside and Cedar", dict(metric="admissions", filters={"hospital": ["Riverside", "Cedar"]}, **Y25)),
    ("return rate by hospital for Nephrology self-pay", dict(metric="return_rate", group_by=["hospital"], filters={"department": ["Nephrology"], "payer": ["Self-pay"]})),
    ("readmissions per quarter for 80+", dict(metric="returns", group_by=["quarter"], filters={"age_band": ["80+"]})),
]
REJECTED = ["visits by payer except North", "admissions not in 2025", "how many patients by hospital",
            "revenue by hospital", "admissions by surgeon", "return rate by payer in 2023",
            "admissions and return rate by payer", "return rate for Dr Smith",
            "admissions by hospital since march", "top departments and bottom hospitals by returns",
            "admissions in 2024 and 2025", "admissions by hospital for Cardiology or Medicare",
            "return rate over 65 by hospital", "delete from admission"]


def recount(path, plan):
    """Recompute totals without the SQL compiler."""
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    rows = db.execute("SELECT h.name hospital,h.region,d.name department,p.name payer,a.* FROM admission a "
                      "JOIN hospital h ON h.id=a.hospital_id JOIN department d ON d.id=a.department_id "
                      "JOIN payer p ON p.id=a.payer_id").fetchall()
    db.close()
    totals = {}
    for row in rows:
        day = row["admit_date"]
        if any(row[k] not in v for k, v in plan["filters"].items()):
            continue
        if plan["start"] and day < plan["start"] or plan["end"] and day >= plan["end"]:
            continue
        labels = {"month": day[:7], "year": day[:4], "quarter": f"{day[:4]}-Q{(int(day[5:7]) + 2) // 3}"}
        key = tuple(labels.get(g) or row[g] for g in plan["group_by"])
        if plan["compare"]:
            key += (int(day[:4]),)
        t = totals.setdefault(key, [0, 0, 0])
        t[0] += 1
        t[1] += row["returned"]
        t[2] += row["stay_days"]

    def value(n, returns, stay):
        if n < MINIMUM or plan["metric"] in ("returns", "return_rate") and 0 < returns < MINIMUM:
            return None
        return {"admissions": n, "returns": returns, "return_rate": 100 * returns / n,
                "average_stay": stay / n}[plan["metric"]]
    return {k: value(*v) for k, v in totals.items()}


def matches(plan, result, truth):
    width = len(plan["group_by"])
    for row in result["rows"]:
        key = tuple(row[:width])
        pairs = ([(truth.get((*key, y)), row[width + i]) for i, y in enumerate(plan["compare"])]
                 if plan["compare"] else [(truth[key], row[width])])
        if any((a is None) != (b is None) or a is not None and abs(a - b) > .011 for a, b in pairs):
            return False
    if not plan["compare"]:
        visible = [v for v in truth.values() if v is not None]
        expected = min(len(visible), plan["top"] or len(visible))
        if len(result["rows"]) != expected:
            return False
        if plan["top"] and result["rows"]:
            best = sorted(visible, reverse=plan["order"] == "desc")[:expected]
            return all(abs(a - r[-1]) <= .011 for a, r in zip(best, result["rows"]))
    return True


def check():
    wrong = []
    with tempfile.TemporaryDirectory() as folder:
        path = build(Path(folder) / "hospital.db")
        for question, expected in CASES:
            try:
                plan = parse(question)
            except Clarify as exc:
                wrong.append(f"{question}: {exc}")
                continue
            if plan != make_plan(**expected):
                wrong.append(f"{question}: read as {plan}")
            elif not matches(plan, execute(plan, path), recount(path, plan)):
                wrong.append(f"{question}: totals differ")
    for question in REJECTED:
        try:
            parse(question)
            wrong.append(f"{question}: should have been refused")
        except Clarify:
            pass
    return {"answerable_questions": len(CASES), "questions_to_refuse": len(REJECTED), "failures": wrong}


if __name__ == "__main__":
    report = check()
    Path(__file__).with_name("evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    raise SystemExit(bool(report["failures"]))
