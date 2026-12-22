"""Put real assistant answers on the static results page."""
import html
import re
import tempfile
from pathlib import Path

from assistant.service import answer
from assistant.warehouse import build

QUESTIONS = ["top 3 departments by return rate in 2025", "return rate by region 2024 vs 2025",
             "average length of stay by department for Medicare", "how many patients by hospital"]


def cell(value):
    return "hidden" if value is None else html.escape(str(value))


def section(db):
    parts = ["<!-- examples --><section><small>Version 2 · command line and local web page</small>"
             "<h2>A larger warehouse: 24,000 fictional admissions</h2>"
             "<p>Saved answers from the fuller assistant, which adds dates, several filters, rankings, "
             "year comparisons and small-group hiding. It asks for a rewording when it cannot account "
             "for every word.</p>"]
    for question in QUESTIONS:
        result = answer(question, db=db, log=None)
        parts.append(f"<h2>{html.escape(question)}</h2>")
        if result["status"] != "ok":
            parts.append(f"<p>{html.escape(result['message'])}</p>")
            continue
        head = "".join(f"<th>{cell(c.replace('_', ' '))}</th>" for c in result["columns"])
        body = "".join("<tr>" + "".join(f"<td>{cell(v)}</td>" for v in row) + "</tr>" for row in result["rows"])
        parts.append(f"<p><small>Understood as: {html.escape(result['understood'])}</small></p>"
                     f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
    return "".join(parts) + "</section><!-- /examples -->"


def main():
    page = Path(__file__).with_name("docs") / "index.html"
    text = page.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as folder:
        block = section(build(Path(folder) / "hospital.db"))
    if "<!-- examples -->" in text:
        text = re.sub(r"<!-- examples -->.*<!-- /examples -->", lambda m: block, text, flags=re.S)
    else:
        text = text.replace("<footer>", block + "<footer>", 1)
    page.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
