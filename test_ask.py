import unittest
from unittest.mock import patch
from ask import compile_sql, plan, run


class QueryTests(unittest.TestCase):
    def test_weighted_rate(self):
        with patch.dict("os.environ", {"DATABASE_URL": ""}):
            self.assertEqual(run(compile_sql(*plan("return rate by payer")))[0], ("Public", 11.6))

    def test_invalid_group(self):
        with self.assertRaises(ValueError):
            compile_sql("visits", "unapproved")

    def test_ambiguous(self):
        with self.assertRaises(ValueError):
            plan("visits by payer and site")

    def test_north(self):
        with patch.dict("os.environ", {"DATABASE_URL": ""}):
            query = compile_sql(*plan("How many visits by payer for North only?"))
            self.assertEqual(run(query), [("Private", 200), ("Public", 100)])
            self.assertEqual(run(compile_sql(*plan("rate by site for public"))),
                             [("South", 12.0), ("North", 11.0)])

    def test_no_silent_filter_loss(self):
        for text in ["visits by site in 2025", "returns by payer except North",
                     "visits by payer in West", "rate by site for North and South"]:
            with self.assertRaises(ValueError):
                plan(text)

    def test_model_cannot_drop_filter(self):
        with patch("ask.urlopen") as request:
            request.return_value.__enter__.return_value.read.return_value = '{"response":"{}"}'
            with self.assertRaises(ValueError):
                plan("visits by payer for north", ai=True)

    def test_complete_plan_matrix(self):
        from benchmark import check
        with patch.dict("os.environ", {"DATABASE_URL": ""}):
            self.assertEqual(check()["supported_plans_checked"],30)

    def test_disagreements_are_counted(self):
        from assess_model import assess
        def omit_filter(q, ai):
            return (*plan(q)[:2], None)
        self.assertEqual(assess(omit_filter)["matches"],6)
