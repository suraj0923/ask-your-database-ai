"""Validate a query plan, compile it to fixed SQL and run it read-only."""
import json
import sqlite3
import time
from datetime import date
from pathlib import Path

SEMANTIC = json.loads(Path(__file__).with_name("semantic.json").read_text())
METRICS, DIMENSIONS = SEMANTIC["metrics"], SEMANTIC["dimensions"]
VALUES, MINIMUM = SEMANTIC["values"], SEMANTIC["minimum_group_size"]
TIME = ("month", "quarter", "year")
KEYS = ("metric", "group_by", "filters", "start", "end", "top", "order", "compare")


def make_plan(metric, group_by=(), filters=None, start=None, end=None, top=None,
              order="desc", compare=None):
    return validate(dict(metric=metric, group_by=list(group_by), filters=filters or {},
                         start=start, end=end, top=top, order=order,
                         compare=list(compare) if compare else None))


def validate(plan):
    """Every identifier must come from semantic.json. Anything else is refused."""
    if not isinstance(plan, dict) or set(plan) != set(KEYS):
        raise ValueError("Plan has missing or unexpected fields")
    if not isinstance(plan["metric"], str) or plan["metric"] not in METRICS:
        raise ValueError("Unknown metric")
    groups = plan["group_by"]
    if (not isinstance(groups, list) or len(groups) > 2
            or any(not isinstance(g, str) or g not in DIMENSIONS for g in groups)
            or len(set(groups)) != len(groups)):
        raise ValueError("Group by at most two different known dimensions")
    if not isinstance(plan["filters"], dict):
        raise ValueError("Filters must be a mapping")
    for name, chosen in plan["filters"].items():
        if (name not in VALUES or not isinstance(chosen, list) or not chosen
                or any(v not in VALUES[name] for v in chosen)):
            raise ValueError("Unknown filter")
    for key in ("start", "end"):
        if plan[key] is not None:
            date.fromisoformat(plan[key])
    if plan["start"] and plan["end"] and plan["start"] >= plan["end"]:
        raise ValueError("Start date must be before end date")
    top = plan["top"]
    if top is not None and (type(top) is not int or not 1 <= top <= 50 or not groups):
        raise ValueError("Top needs a grouping and a number from 1 to 50")
    if plan["order"] not in ("asc", "desc"):
        raise ValueError("Unknown order")
    compare = plan["compare"]
    if compare is not None:
        if (not isinstance(compare, list) or len(compare) != 2 or compare[0] == compare[1]
                or any(type(y) is not int or y not in (2024, 2025) for y in compare)):
            raise ValueError("Compare two different years from 2024 and 2025")
        if plan["start"] or plan["end"] or top or set(groups) & set(TIME):
            raise ValueError("A year comparison cannot also use dates, top or time groups")
    return plan


def compile_sql(plan):
    plan = validate(plan)
    groups = plan["group_by"]
    names = list(groups) + list(plan["filters"])
    joins = [SEMANTIC["joins"][j] for j in SEMANTIC["joins"]
             if any(DIMENSIONS[n].get("join") == j for n in names)]
    where, params = [], []
    for name, chosen in sorted(plan["filters"].items()):
        where.append(f"{DIMENSIONS[name]['sql']} IN ({','.join('?' * len(chosen))})")
        params += chosen
    if plan["start"]:
        where.append("a.admit_date >= ?")
        params.append(plan["start"])
    if plan["end"]:
        where.append("a.admit_date < ?")
        params.append(plan["end"])
    if plan["compare"]:
        where.append("substr(a.admit_date,1,4) IN (?,?)")
        params += [str(y) for y in plan["compare"]]
    select = [f"{DIMENSIONS[g]['sql']} AS g{i}" for i, g in enumerate(groups)]
    keys = [f"g{i}" for i in range(len(groups))]
    if plan["compare"]:
        select.append("substr(a.admit_date,1,4) AS period")
        keys.append("period")
    # COUNT and returns come back with every row so small groups can be hidden.
    select += [f"{METRICS[plan['metric']]['sql']} AS result", "COUNT(*) AS n", "SUM(a.returned) AS r"]
    sql = " ".join([f"SELECT {', '.join(select)} FROM admission a", *joins])
    if where:
        sql += " WHERE " + " AND ".join(where)
    if keys:
        sql += " GROUP BY " + ", ".join(keys)
    return sql, params


def hidden(metric, n, returns):
    if n < MINIMUM:
        return True
    return metric in ("returns", "return_rate") and 0 < returns < MINIMUM


def read_only(path):
    db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
    db.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
    deadline = time.monotonic() + 3
    db.set_progress_handler(lambda: time.monotonic() > deadline, 10000)
    return db


def execute(plan, path):
    sql, params = compile_sql(plan)
    db = read_only(path)
    try:
        raw = db.execute(sql, params).fetchall()
    finally:
        db.close()
    width, metric = len(plan["group_by"]), plan["metric"]
    cells = {}
    for row in raw:
        key, rest = tuple(row[:width]), row[width:]
        period = int(rest[0]) if plan["compare"] else None
        value, n, returns = rest[-3:]
        if n:
            cells.setdefault(key, {})[period] = None if hidden(metric, n, returns) else value
    if plan["compare"]:
        first, second = plan["compare"]
        out = []
        for key, found in sorted(cells.items()):
            a, b = found.get(first), found.get(second)
            change = None if a is None or b is None else round(b - a, 2)
            out.append([*key, a, b, change])
        columns = [*plan["group_by"], str(first), str(second), "change"]
        suppressed = sum(None in row[width:] for row in out)
    else:
        shown = [[*k, v[None]] for k, v in cells.items() if v[None] is not None]
        suppressed = len(cells) - len(shown)
        shown.sort(key=lambda r: r[:width])
        if not set(plan["group_by"]) & set(TIME) or plan["top"]:
            shown.sort(key=lambda r: r[-1], reverse=plan["order"] == "desc")
        out = shown[:plan["top"]] if plan["top"] else shown
        if suppressed and not width:
            out = []
        columns = [*plan["group_by"], metric]
    return {"columns": columns, "rows": out, "suppressed": suppressed, "sql": sql, "params": params}


def describe(plan):
    text = plan["metric"].replace("_", " ")
    if plan["group_by"]:
        text += " by " + " and ".join(g.replace("_", " ") for g in plan["group_by"])
    for name, chosen in sorted(plan["filters"].items()):
        text += f"; {name.replace('_', ' ')} is {' or '.join(chosen)}"
    if plan["start"] or plan["end"]:
        text += f"; admitted from {plan['start'] or 'the start'} to before {plan['end'] or 'the end'}"
    if plan["compare"]:
        text += f"; comparing {plan['compare'][0]} with {plan['compare'][1]}"
    if plan["top"]:
        text += f"; {'highest' if plan['order'] == 'desc' else 'lowest'} {plan['top']}"
    return text
