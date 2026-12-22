import argparse

from .service import answer, as_text

parser = argparse.ArgumentParser(prog="python -m assistant")
parser.add_argument("question")
parser.add_argument("--ai", action="store_true", help="use a local Ollama model if the rules cannot read it")
parser.add_argument("--sql", action="store_true", help="also print the SQL")
args = parser.parse_args()
result = answer(args.question, args.ai)
print(as_text(result))
if args.sql and result["status"] == "ok":
    print(result["sql"], result["params"])
raise SystemExit(0 if result["status"] == "ok" else 2)
