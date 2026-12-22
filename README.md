# Ask a hospital activity database

[Interactive results](https://suraj0923.github.io/ask-your-database-ai/) · [Dashboard source](docs/index.html)

```mermaid
flowchart TD
    Question --> Retrieval --> Plan --> Compiler --> Database
```

Which payer has the higher return rate? In the synthetic example, Public has 29 returns across 250 visits (11.6%). The query divides totals to avoid averaging unequal groups.

Run locally with Python 3.11+ and no dependencies.

    python3 ask.py "readmission rate by payer"
    python3 ask.py "visits by hospital"

The offline parser supports one metric and one grouping. Add one exact filter, for example `How many visits by payer for North only?` (Private 200, Public 100). Other supported values are South, Public and Private. Unsupported conditions and joins fail closed. Review the printed SQL for the intended meaning.

## Fuller assistant (version 2)

A second, richer path sits in `assistant/`. It needs only Python. It builds 24,000 **fictional** admissions for six hospitals over 2024 and 2025 on first use.

    python3 -m assistant "top 3 departments by return rate in 2025"
    python3 -m assistant "return rate by region 2024 vs 2025" --sql
    python3 -m assistant.server     # then open http://localhost:8000

- **Semantic layer:** `assistant/semantic.json` lists the allowed measures, groupings, values and joins.
- **Questions:** up to two groupings, several filters, a year, quarter or month, rankings and year comparisons.
- **Refusals:** the rules stop on any word they cannot account for, and on exclusions.
- **Safety:** only validated plans become SQL, values are bound parameters and the connection is read-only.
- **Small groups:** groups under 11 admissions, or with 1 to 10 returns for return measures, are hidden.
- **Log:** every question is recorded in `logs/queries.jsonl`, which Git ignores.

With Ollama running, `--ai` handles free wording when the rules cannot. The model picks only the measure and grouping. Filters, dates and rankings are still read by code.

`python3 evaluate.py` checks 14 answerable questions against a separate recount and 14 that must be refused. [Results](evaluation.json). The questions were written alongside the parser, so this is a regression check, not an accuracy score for unseen wording.

**Limits:** the model can still misread the measure, or overlook a condition written only in words, so read the "Understood as" line. No real Ollama run is included in these results. Hiding small groups does not stop someone subtracting one query from another. The web page has no login and listens only on your computer. The PostgreSQL option applies to the original four-row demo only.

## Original demo: optional local AI and PostgreSQL

With Ollama serving llama3.2 on localhost, append --ai to the command. The optional model independently classifies a supported request. Its plan must agree exactly with the grammar, including the filter. The model receives those definitions and your question, never database rows. A fixed SQL compiler checks the returned choices. A valid plan can still misinterpret intent.

For PostgreSQL, install requirements.txt, run demo.sql once in a fresh test database and supply DATABASE_URL via the environment for a read-only account with SELECT on activity. Otherwise the demo uses in-memory SQLite. Use synthetic questions only.

## Verification and container

Run `python3 -m unittest` in the project environment. Build the aggregate dashboard with `docker build -t portfolio-demo .` and start it with `docker run --rm -p 127.0.0.1:8080:8080 portfolio-demo`. Open http://localhost:8080. The image serves a browser application and aggregate snapshots. Regenerating analysis files does not automatically refresh the embedded data.

For a disposable PostgreSQL demo, set POSTGRES_PASSWORD in your shell and start docker compose up -d. The fresh container runs demo.sql automatically. Set the reader password interactively with the following command.

    docker compose exec db psql -U postgres -c '\password portfolio_reader'

Use portfolio_reader on localhost port 5433, database postgres, for DATABASE_URL. Do not commit passwords. Stop the demo with docker compose down.

## How much of the language is covered?

Run `python benchmark.py` on the synthetic fixture. The test computes expected answers independently using decimal arithmetic across three metrics, two groupings and five filter choices. It also checks seven unsupported requests. [SQLite results](validation.json). The PostgreSQL CI job repeats the same checks against demo.sql. These cases cover the structured plan space, not unrestricted natural language or model accuracy.

### Measure optional model agreement

Run `python assess_model.py` with a local Ollama server. This sends only 30 built-in synthetic questions, checks each returned plan at temperature zero, and reports disagreements without executing SQL. Connection errors stop evaluation. The deterministic SQLite score is not an Ollama score.
