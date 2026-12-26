"""Run: python -m unittest   (no AI, network or email needed)"""
import datetime as dt
import unittest

from sidekick.core import extract_json, norm_url, parse_deadline
from sidekick.tracker import apply_reply, parse_reply
from sidekick.__main__ import _in_window


class Replies(unittest.TestCase):
    def test_done(self):
        self.assertEqual(parse_reply("DONE")["done"], True)

    def test_done_except(self):
        r = parse_reply("done except 2, 5\n\nOn Mon, Bjorn wrote:\n> SKIP 1")
        self.assertEqual((r["done"], r["except"], r["skip"]), (True, {2, 5}, set()))

    def test_skip(self):
        r = parse_reply("Skip 3 and 4")
        self.assertEqual((r["done"], r["skip"]), (False, {3, 4}))

    def test_quoted_text_ignored(self):
        self.assertFalse(parse_reply("thanks!\n> DONE")["done"])

    def test_apply(self):
        apps = {"postings": {"a": {"status": "emailed"}, "b": {"status": "emailed"}, "c": {"status": "emailed"}},
                "batches": {"HX4Q": {"urls": ["a", "b", "c"]}}}
        applied, skipped = apply_reply(apps, "HX4Q", parse_reply("DONE except 2 skip 3"))
        self.assertEqual([p["status"] for p in apps["postings"].values()], ["applied", "emailed", "skipped"])


class Parsing(unittest.TestCase):
    def test_deadlines(self):
        self.assertEqual(parse_deadline("2027-01-06"), dt.date(2027, 1, 6))
        self.assertEqual(parse_deadline("Closes January 11, 2027 at 11:59 PM"), dt.date(2027, 1, 11))
        self.assertIsNone(parse_deadline("rolling"))

    def test_json(self):
        self.assertEqual(extract_json('Sure! ```json\n{"a": [1, "}"]}\n``` done'), {"a": [1, "}"]})
        self.assertEqual(extract_json('<think>{"no": 1}</think>{"yes": 2}'), {"yes": 2})

    def test_url(self):
        self.assertEqual(norm_url("http://X.com/job/?utm=1"), "https://x.com/job")

    def test_window(self):
        self.assertTrue(_in_window("23:00-07:00", dt.datetime(2027, 1, 1, 2, 0)))
        self.assertFalse(_in_window("23:00-07:00", dt.datetime(2027, 1, 1, 12, 0)))
        self.assertTrue(_in_window("", dt.datetime(2027, 1, 1, 12, 0)))


if __name__ == "__main__":
    unittest.main()
