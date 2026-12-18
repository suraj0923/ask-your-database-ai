"""Evaluate Ollama agreement on synthetic prompts without executing queries."""
import json
import os
from itertools import product
from ask import plan


def assess(classify):
    failures = []
    total = 0
    for metric, group, value in product(["visits", "returns", "rate"],
                                         ["site","payer"], [None,"North","South","Public","Private"]):
        question = f"{metric} by {group}" + (f" for {value}" if value else "")
        total += 1
        try:
            correct = classify(question, ai=True) == (metric, group, value)
        except (ValueError, KeyError, TypeError):
            correct = False
        if not correct:
            failures.append(question)
    return {"model": os.environ.get("MODEL","llama3.2"), "questions":total,
            "matches":total-len(failures), "disagreements":failures}


if __name__ == "__main__":
    print(json.dumps(assess(plan),indent=2))
