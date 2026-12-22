import json
import os
import sqlite3
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from assistant.engine import compile_sql, execute, make_plan, read_only, validate
from assistant.llm import plan_with_model
from assistant.nlu import Clarify, parse
from assistant.server import Handler, ThreadingHTTPServer
from assistant.service import answer
from assistant.warehouse import build


def reply(**fields):
    return lambda prompt: json.dumps({"supported": True, "metric": "return_rate", "group_by": [], **fields})


class AssistantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.db = build(Path(cls.folder.name) / "hospital.db")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_question_set(self):
        from evaluate import check
        self.assertEqual(check()["failures"], [])

    def test_identifiers_must_be_known(self):
        for bad in [dict(metric="salary"), dict(metric="returns", group_by=["ssn"]),
                    dict(metric="returns", filters={"payer": ["x' OR 1=1 --"]}),
                    dict(metric="returns", start="2025-01-01' --")]:
            with self.assertRaises(ValueError):
                make_plan(**bad)
        with self.assertRaises(ValueError):
            validate({**make_plan("returns"), "sql": "DROP TABLE admission"})

    def test_values_are_bound_parameters(self):
        sql, params = compile_sql(make_plan("returns", filters={"payer": ["Medicare"]}))
        self.assertNotIn("Medicare", sql)
        self.assertEqual(params, ["Medicare"])

    def test_connection_cannot_write(self):
        db = read_only(self.db)
        with self.assertRaises(sqlite3.DatabaseError):
            db.execute("DELETE FROM admission")
        db.close()

    def test_small_groups_are_hidden(self):
        result = execute(make_plan("admissions", ["hospital", "month"],
                                   {"department": ["Nephrology"], "payer": ["Self-pay"]}), self.db)
        self.assertGreater(result["suppressed"], 0)
        self.assertTrue(all(row[-1] >= 11 for row in result["rows"]))
        total = execute(make_plan("admissions", filters={"department": ["Nephrology"], "payer": ["Self-pay"]},
                                  start="2025-03-01", end="2025-04-01"), self.db)
        self.assertEqual((total["rows"], total["suppressed"]), ([], 1))

    def test_model_cannot_choose_or_drop_filters(self):
        plan = plan_with_model("how often do Medicaid folks bounce back in 2025", reply())
        self.assertEqual(plan["filters"], {"payer": ["Medicaid"]})
        self.assertEqual(plan["start"], "2025-01-01")
        with self.assertRaises(Clarify):
            plan_with_model("how often do folks bounce back", reply(filters={"payer": ["Medicare"]}))

    def test_model_refusals(self):
        for question, model in [("bounce backs except Medicare", reply()),
                                ("bounce backs since 2019", reply()),
                                ("surgeon salaries", reply(supported=False)),
                                ("bounce backs", reply(metric="salary")),
                                ("bounce backs", lambda prompt: "not json")]:
            with self.assertRaises(Clarify):
                plan_with_model(question, model)

    def test_every_question_is_logged(self):
        log = Path(self.folder.name) / "log.jsonl"
        self.assertEqual(answer("admissions by payer", db=self.db, log=log)["status"], "ok")
        self.assertEqual(answer("revenue by payer", db=self.db, log=log)["status"], "clarify")
        entries = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual([e["status"] for e in entries], ["ok", "clarify"])

    def test_web_page_rejects_other_hosts(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for host, status in [("evil.example", 404), (f"127.0.0.1:{server.server_port}", 200)]:
                client = HTTPConnection("127.0.0.1", server.server_port)
                client.request("GET", "/", headers={"Host": host})
                self.assertEqual(client.getresponse().status, status)
                client.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
