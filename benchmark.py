"""Independent aggregate oracle for the constrained question grammar."""
from itertools import product
from decimal import Decimal, ROUND_HALF_UP
import json
from ask import SEED, compile_sql, plan, run


def expected(metric, dimension, condition):
    buckets = {}
    for site, payer, visits, early in SEED:
        if condition and condition not in (site, payer):
            continue
        key = payer if dimension == "payer" else site
        totals = buckets.setdefault(key, [0,0])
        totals[0] += visits
        totals[1] += early
    def value(n,e):
        if metric == "visits":
            return n
        if metric == "returns":
            return e
        return (Decimal(100*e)/n).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    return {k:value(*v) for k,v in buckets.items()}


def check():
    count = 0
    for metric, group, value in product(["visits","returns","rate"], ["payer","site"],
                                         [None,"North","South","Private","Public"]):
        question = f"{metric} by {group}" + (f" for {value}" if value else "")
        actual = run(compile_sql(*plan(question)))
        if {k:Decimal(str(v)) for k,v in actual} != expected(metric, group, value):
            raise AssertionError(question)
        count += 1
    rejected = ["visits by payer in West", "visits by month", "rate by site in 2025",
                "returns by payer except North", "visits by payer or site",
                "patients by payer", "visits by site for North and South"]
    for text in rejected:
        try:
            plan(text)
        except ValueError:
            continue
        raise AssertionError(text)
    return {"supported_plans_checked":count, "unsupported_rejected":len(rejected)}


if __name__ == "__main__":
    print(json.dumps(check(),indent=2))
