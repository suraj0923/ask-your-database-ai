"""Optional local model for free wording. Code, not the model, decides filters and dates."""
import json
import os
import re
from urllib.request import Request, urlopen

from .engine import DIMENSIONS, METRICS, make_plan
from .nlu import NEGATION, Clarify, normalise, periods, ranking, values


def ollama(prompt):
    body = {"model": os.getenv("MODEL", "llama3.2"), "format": "json", "prompt": prompt,
            "stream": False, "options": {"temperature": 0}}
    request = Request("http://localhost:11434/api/generate", json.dumps(body).encode(),
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=90) as response:
        return json.load(response)["response"]


def plan_with_model(question, ask=ollama):
    """The model picks only the measure and grouping. Everything else is read by code."""
    text = normalise(question)
    if set(text.split()) & NEGATION or "n't " in text:
        raise Clarify("Exclusions are not supported. Name the values you want to include.")
    start, end, compare, rest = periods(text)
    top, order, ranked, rest = ranking(rest)
    filters, rest = values(rest)
    if re.search(r"\d", rest):
        raise Clarify("There is a number or date in the question that I cannot apply.")
    prompt = (f"Choose a measure from {list(METRICS)} and up to two groupings from "
              f"{list(DIMENSIONS)} for the question. Do not group by a value that is only used "
              "as a filter. If the question needs anything else, set supported to false. "
              'Reply as JSON: {"supported": true, "metric": "...", "group_by": []}. '
              "Question: " + question)
    try:
        choice = json.loads(ask(prompt))
        if set(choice) != {"supported", "metric", "group_by"} or choice["supported"] is not True:
            raise Clarify("The model says this question is outside the supported data.")
        if ranked and top is None:
            top = 1
        return make_plan(choice["metric"], choice["group_by"], filters, start, end, top, order, compare)
    except (json.JSONDecodeError, TypeError, KeyError) as exc:
        raise Clarify("The model did not return a usable plan.") from exc
    except Clarify:
        raise
    except ValueError as exc:
        raise Clarify(f"The model's plan was refused: {exc}") from exc
    except OSError as exc:
        raise Clarify("Could not reach Ollama on localhost.") from exc
