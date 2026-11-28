import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import watch


class WatchTests(unittest.TestCase):
    def test_topic_and_author_filters(self):
        self.assertEqual(watch.topic_matches("Wi-Fi sensing on campus", "crowd mobility"), ["campus sensing"])
        self.assertEqual(watch.topic_matches("Zero-shot indoor mobility transfer", ""), ["mobility transfer"])
        self.assertEqual(watch.topic_matches("Crowd re-targeting", ""), ["crowd retargeting"])
        self.assertEqual(watch.topic_matches("Transfer learning in astrophysics", ""), [])
        self.assertEqual(watch.author_matches(["Dingqi Yang", "Peiyang Wang"]), ["Dingqi Yang"])

    def test_watchlist_covers_every_author(self):
        self.assertEqual(len(watch.NAMES), 14)
        searches = list(watch.searches())
        for name in watch.NAMES:
            self.assertTrue(any(source == "crossref" and author and name == q
                                for _, source, q, author in searches))
            self.assertTrue(any(source == "arxiv" and author and name in q
                                for _, source, q, author in searches))

    def test_arxiv_feed_records_reporting_total(self):
        feed = b'''<feed xmlns="http://www.w3.org/2005/Atom"
            xmlns:o="http://a9.com/-/spec/opensearch/1.1/"><o:totalResults>3</o:totalResults>
            <entry><title>Indoor transfer</title><author><name>Yidi Wang</name></author>
            <summary>foo</summary><published>2026-11-01T12:00:00Z</published>
            <id>http://arxiv.org/abs/example</id></entry></feed>'''
        with patch.object(watch, "read_url", return_value=feed):
            records, available, retrieved = watch.arxiv("test", date(2026, 11, 1), date(2026, 11, 28))
        self.assertEqual((available, retrieved), (3, 1))
        self.assertEqual(records[0][1], ["Yidi Wang"])
        self.assertEqual(records[0][-1], "https://arxiv.org/abs/example")

    def test_second_run_records_coverage_without_repeating_paper(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE seen(title TEXT PRIMARY KEY, first_seen TEXT)")
        db.execute("CREATE TABLE runs(time TEXT PRIMARY KEY, report TEXT)")
        hits = {"subject": {"title": "Subject"}}
        self.assertEqual(watch.save_run(db, "1", [], hits)["new_candidate_count"], 1)
        second = watch.save_run(db, "2", [{"status": "failed"}], hits)
        self.assertEqual(second["new_candidates"], [])
        self.assertEqual(second["queries"], [{"status": "failed"}])

    def test_crossref_names_and_publication_date(self):
        item = {"title": ["Crowd routines"], "DOI": "10.example/test",
                "author": [{"given": "Dingqi", "family": "Yang"}], "published": {"date-parts": [[2026, 11]]}}
        data = {"message": {"total-results": 1, "items": [item]}}
        with patch.object(watch, "read_url", return_value=json.dumps(data)) as read:
            records, available, inspected = watch.crossref("Dingqi Yang", True, date(2026, 11, 1), date(2026, 11, 28))
        self.assertIn("query.author", read.call_args.args[1])
        self.assertEqual((available, inspected), (1, 1))
        self.assertEqual(records, [("Crowd routines", ["Dingqi Yang"], "", "2026-11", "https://doi.org/10.example/test")])

    def test_archived_logs_restore_deduplication(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE seen(title TEXT PRIMARY KEY, first_seen TEXT)")
        db.execute("CREATE TABLE runs(time TEXT PRIMARY KEY, report TEXT)")
        paper = {"title": "Crowd routines", "links": ["https://example.org"]}
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "1.json").write_text(json.dumps({"time_utc": "yesterday", "queries": [],
                                                        "new_candidates": [paper]}))
            watch.restore_exports(db, folder)
        self.assertEqual(watch.save_run(db, "today", [], {"crowd routines": paper})["new_candidates"], [])


if __name__ == "__main__":
    unittest.main()
