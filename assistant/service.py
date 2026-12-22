"""One entry point for the command line and the web page, with a query log."""
import json
from datetime import datetime, timezone
from pathlib import Path

from .engine import describe, execute
from .llm import ollama, plan_with_model
from .nlu import Clarify, parse
from .warehouse import DB, ensure

LOG = Path(__file__).resolve().parent.parent / "logs" / "queries.jsonl"


def answer(question, ai=False, db=DB, log=LOG, ask=ollama):
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "question": question[:500]}
    try:
        if len(question) > 500:
            raise Clarify("Keep the question under 500 characters.")
        source = "rules"
        try:
            plan = parse(question)
        except Clarify:
            if not ai:
                raise
            plan, source = plan_with_model(question, ask), "model"
        result = execute(plan, ensure(db))
        result.update(status="ok", understood=describe(plan), source=source)
        entry.update(status="ok", source=source, plan=plan, rows=len(result["rows"]),
                     suppressed=result["suppressed"])
    except Clarify as exc:
        result = {"status": "clarify", "message": str(exc)}
        entry.update(status="clarify", message=str(exc))
    if log:
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    return result


def as_text(result):
    if result["status"] != "ok":
        return result["message"]
    rows = [result["columns"]] + [["hidden" if v is None else str(v) for v in r] for r in result["rows"]]
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    lines = [f"Understood as: {result['understood']}"]
    lines += ["  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip() for r in rows]
    if not result["rows"]:
        lines.append("Nothing to show.")
    if result["suppressed"]:
        lines.append(f"{result['suppressed']} small group(s) hidden.")
    return "\n".join(lines)
