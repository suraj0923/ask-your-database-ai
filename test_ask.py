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
