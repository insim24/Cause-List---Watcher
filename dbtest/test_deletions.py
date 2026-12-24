"""
Deleting cases and orders from the dashboard (deletions.py, deleted.json).
Run: python -m unittest dbtest.test_deletions
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import deletions as dl  # noqa: E402
import orders_watcher as ow  # noqa: E402

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
RECENT = (NOW - timedelta(days=3)).isoformat()
OLD = (NOW - timedelta(days=31)).isoformat()


class Keys(unittest.TestCase):
    """Must match caseKey() / caseLinkKeys() in the dashboard."""

    def test_case_key(self):
        self.assertEqual(dl.case_key("WP(C) 1319/2025"), "WPC1319/2025")
        self.assertEqual(dl.case_key("CM(5339/2026) in WP(C) 1319/2025"), "WPC1319/2025")
        self.assertEqual(dl.case_key("[OWP 12/2010] LPA 007/2025"), "LPA7/2025")
        self.assertEqual(dl.case_key("Crl A(D) 61/2024"), "AD61/2024")   # as the dashboard reads it
        self.assertIsNone(dl.case_key("no number"))

    def test_link_keys_wing_and_caveat(self):
        row = {"caseNo": "FAO 26/2026 Caveat 12/2026", "wing": "Jammu"}
        self.assertEqual(dl.link_keys(row), ["JAMMU:FAO26/2026", "JAMMU:CAVEAT12/2026"])
        self.assertEqual(dl.link_keys({"caseNo": "", "caseName": "Alpha vs State"}), ["name:ALPHAVSSTATE"])
        self.assertEqual(dl.index_case_key("WP(C) 1/2026 [Ladakh]", "Ladakh"), "LADAKH:WPC1/2026")
        self.assertEqual(dl.index_case_key("WP(C) 1/2026", None), "WPC1/2026")


class Purge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.p = mock.patch.object(ow, "HERE", self.tmp)
        self.p.start()
        self.rows = [
            {"caseNo": "WP(C) 1/2024", "caseName": "ALPHA VS STATE", "date": "2026-12-01", "court": "3", "wing": "Srinagar"},
            {"caseNo": "WP(C) 1/2024", "caseName": "ALPHA VS STATE", "date": "2026-12-10", "court": "3", "wing": "Srinagar"},
            # LPA 9/2025 is listed only as connected with WP(C) 1/2024
            {"caseNo": "WP(C) 1/2024 LPA 9/2025", "caseName": "ALPHA VS STATE", "date": "2026-12-15", "court": "3"},
            {"caseNo": "OWP 5/2020", "caseName": "BETA VS UT", "date": "2026-12-10", "court": "4", "wing": "Srinagar"},
            {"caseNo": "OWP 5/2020", "caseName": "BETA VS UT", "date": "2026-12-12", "court": "1", "wing": "Jammu"},
        ]
        self.index = {"cases": {
            "WP(C) 1/2024": {"wing": "Srinagar", "orders": [self.order("WP_C_1_2024", 1, "2026-11-01"),
                                                          self.order("WP_C_1_2024", 2, "2026-12-01")]},
            "LPA 9/2025": {"wing": "Srinagar", "orders": [self.order("LPA_9_2025", 1, "2026-10-01")]},
            "OWP 5/2020": {"wing": "Srinagar", "orders": [
                self.order("OWP_5_2020", 1, "2026-09-01"), self.order("OWP_5_2020", 2, "2026-10-01"),
                {"no": 3, "date": "2026-10-01", "token": "OWP_5_2020-3", "duplicate_of": 2},
                self.order("OWP_5_2020", 4, "2026-11-01")]},
            "OWP 5/2020 [Jammu]": {"wing": "Jammu", "orders": [self.order("OWP_5_2020_Jammu", 1, "2026-11-05")]},
        }}
        self.write("cases_auto.json", self.rows)
        self.write("orders_index.json", self.index)
        self.write("latest_orders.json", ow.latest_orders(self.index["cases"]))

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.tmp)

    def order(self, slug, no, date):
        os.makedirs(os.path.join(self.tmp, "orders", slug), exist_ok=True)
        rec = {"no": no, "date": date, "token": f"{slug}-{no}", "pdf": f"orders/{slug}/{no:03d}_{date}.pdf",
               "text": f"orders/{slug}/{no:03d}_{date}.txt"}
        for k in ("pdf", "text"):
            with open(os.path.join(self.tmp, rec[k]), "w") as f:
                f.write(f"order {no}")
        return rec

    def write(self, name, data):
        with open(os.path.join(self.tmp, name), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def read(self, name):
        with open(os.path.join(self.tmp, name), encoding="utf-8") as f:
            return json.load(f)

    def exists(self, rel):
        return os.path.exists(os.path.join(self.tmp, rel))

    def delete_case(self, keys, at, purge=False):
        return {"keys": keys, "label": "x", "deleted_at": at, "purge": purge}

    def test_recently_deleted_stays_for_30_days(self):
        self.write("deleted.json", {"cases": {"WPC1/2024": self.delete_case(["WPC1/2024"], RECENT)},
                                    "orders": {"OWP 5/2020#OWP_5_2020-1": {"case": "OWP 5/2020", "token": "OWP_5_2020-1",
                                                                            "deleted_at": RECENT}}})
        out = dl.purge(now=NOW, here=self.tmp)
        self.assertEqual(out, {"cases": 0, "rows": 0, "orders": 0, "files": 0})
        self.assertEqual(len(self.read("cases_auto.json")), 5)
        self.assertTrue(self.exists("orders/WP_C_1_2024/001_2026-11-01.pdf"))
        self.assertEqual(len(self.read("deleted.json")["cases"]), 1)

    def test_case_removed_for_good_after_30_days(self):
        self.write("deleted.json", {"cases": {"WPC1/2024": self.delete_case(["WPC1/2024"], OLD)}})
        out = dl.purge(now=NOW, here=self.tmp)
        self.assertEqual(out["cases"], 1)
        self.assertEqual(out["rows"], 3)
        rows = self.read("cases_auto.json")
        self.assertEqual([r["caseNo"] for r in rows], ["OWP 5/2020", "OWP 5/2020"])
        index = self.read("orders_index.json")["cases"]
        # its own orders; a case listed with it as connected keeps its orders
        self.assertNotIn("WP(C) 1/2024", index)
        self.assertIn("LPA 9/2025", index)
        self.assertIn("OWP 5/2020", index)
        self.assertFalse(self.exists("orders/WP_C_1_2024/002_2026-12-01.pdf"))
        self.assertTrue(self.exists("orders/LPA_9_2025/001_2026-10-01.txt"))
        self.assertEqual(out["files"], 4)
        latest = self.read("latest_orders.json")
        self.assertNotIn("WP(C) 1/2024", latest)
        d = self.read("deleted.json")
        self.assertEqual(d["cases"], {})
        self.assertEqual(d["purged_cases"], ["WPC1/2024"])
        # listed again later: never saved
        self.assertTrue(dl.row_blocked({"caseNo": "WP(C) 1/2024", "wing": "Srinagar"}, d))
        self.assertFalse(dl.row_blocked({"caseNo": "WP(C) 1/2024", "wing": "Jammu"}, d))

    def test_delete_forever_is_immediate_and_per_wing(self):
        self.write("deleted.json", {"cases": {"JAMMU:OWP5/2020": self.delete_case(["JAMMU:OWP5/2020"], RECENT, purge=True)}})
        dl.purge(now=NOW, here=self.tmp)
        rows = self.read("cases_auto.json")
        self.assertEqual(sum(1 for r in rows if r["caseNo"] == "OWP 5/2020"), 1)   # the Srinagar one stays
        index = self.read("orders_index.json")["cases"]
        self.assertNotIn("OWP 5/2020 [Jammu]", index)
        self.assertIn("OWP 5/2020", index)
        self.assertTrue(self.exists("orders/OWP_5_2020/004_2026-11-01.pdf"))

    def test_order_removed_with_its_reupload_and_latest_updated(self):
        self.write("deleted.json", {"orders": {
            "OWP 5/2020#OWP_5_2020-2": {"case": "OWP 5/2020", "token": "OWP_5_2020-2", "no": 2, "deleted_at": OLD},
            "OWP 5/2020#OWP_5_2020-4": {"case": "OWP 5/2020", "token": "OWP_5_2020-4", "no": 4, "deleted_at": RECENT,
                                        "purge": True}}})
        out = dl.purge(now=NOW, here=self.tmp)
        self.assertEqual(out["orders"], 2)
        orders = self.read("orders_index.json")["cases"]["OWP 5/2020"]["orders"]
        self.assertEqual([o["no"] for o in orders], [1])
        self.assertFalse(self.exists("orders/OWP_5_2020/002_2026-10-01.pdf"))
        self.assertFalse(self.exists("orders/OWP_5_2020/004_2026-11-01.txt"))
        self.assertTrue(self.exists("orders/OWP_5_2020/001_2026-09-01.pdf"))
        self.assertEqual(self.read("latest_orders.json")["OWP 5/2020"]["no"], 1)
        d = self.read("deleted.json")
        self.assertEqual(d["orders"], {})
        self.assertEqual(sorted(d["purged_orders"]["OWP 5/2020"]), ["OWP_5_2020-2", "OWP_5_2020-3", "OWP_5_2020-4"])
        self.assertEqual(dl.skip_tokens(d, "OWP 5/2020"), {"OWP_5_2020-2", "OWP_5_2020-3", "OWP_5_2020-4"})
        self.assertEqual(len(self.read("cases_auto.json")), 5)   # cause-list rows untouched

    def test_latest_skips_recently_deleted_order(self):
        cases = self.index["cases"]
        hidden = dl.deleted_order_tokens({"orders": {"x": {"case": "OWP 5/2020", "token": "OWP_5_2020-4"}}})
        self.assertEqual(ow.latest_orders(cases, hidden)["OWP 5/2020"]["no"], 2)

    def test_missing_files_and_unknown_order_are_fine(self):
        os.remove(os.path.join(self.tmp, "orders/OWP_5_2020/001_2026-09-01.pdf"))
        self.write("deleted.json", {"orders": {
            "OWP 5/2020#OWP_5_2020-1": {"case": "OWP 5/2020", "token": "OWP_5_2020-1", "purge": True},
            "GONE 1/2020#t": {"case": "GONE 1/2020", "token": "t", "purge": True}}})
        out = dl.purge(now=NOW, here=self.tmp)
        self.assertEqual(out["files"], 1)
        self.assertEqual(self.read("deleted.json")["purged_orders"]["GONE 1/2020"], ["t"])

    def test_no_deleted_file(self):
        self.assertEqual(dl.purge(now=NOW, here=self.tmp)["cases"], 0)
        self.assertFalse(self.exists("deleted.json"))


class Watchers(unittest.TestCase):
    def test_check_case_skips_deleted_orders(self):
        class Portal:
            def history(self, rec):
                return ('<table class="order_table"><tr><td>1</td><td>X</td><td>J</td><td>01-01-2025</td>'
                        '<td><a href="cases/display_pdf.php?filename=gone&cino=C">View</a></td></tr></table>')

            def pdf(self, url):
                raise AssertionError("a deleted order was downloaded")
        entry = {"status": "linked"}
        self.assertEqual(ow.check_case(Portal(), "WP(C) 1/2025", entry, skip={"gone"}), [])
        self.assertEqual(entry["orders"], [])


    def test_orders_run_skips_deleted_cases_but_keeps_their_latest_order(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        f = lambda n: os.path.join(tmp, n)  # noqa: E731
        rows = [{"caseNo": "WP(C) 1/2024", "wing": "Srinagar"}, {"caseNo": "OWP 5/2020", "wing": "Srinagar"},
                {"caseNo": "LPA 2/2020", "wing": "Srinagar"}]
        linked = lambda: {"status": "linked", "cino": "C", "orders": [  # noqa: E731
            {"no": 1, "date": "2026-01-01", "token": "t1", "pdf": "x.pdf"}]}
        index = {"cases": {"WP(C) 1/2024": linked(), "OWP 5/2020": linked(), "LPA 2/2020": linked()}}
        deleted = {"cases": {"OWP5/2020": {"keys": ["OWP5/2020"], "deleted_at": RECENT}},
                   "purged_cases": ["LPA2/2020"]}
        for name, data in (("cases_auto.json", rows), ("orders_index.json", index), ("deleted.json", deleted)):
            with open(f(name), "w", encoding="utf-8") as fh:
                json.dump(data, fh)
        portal = mock.Mock()
        portal.history.return_value = ""
        with mock.patch.multiple(ow, CASES_FILE=f("cases_auto.json"), INDEX_FILE=f("orders_index.json"),
                                 STATUS_FILE=f("orders_status.json"), LATEST_FILE=f("latest_orders.json"),
                                 ALIASES_FILE=f("case_aliases.json"), HERE=tmp, Portal=mock.Mock(return_value=portal)), \
                mock.patch.object(dl, "DELETED_FILE", f("deleted.json")):
            ow.run()
        checked = [c.args[0] for c in portal.history.call_args_list]
        self.assertEqual(len(checked), 1)          # only WP(C) 1/2024
        self.assertEqual((checked[0]["type"], str(checked[0]["number"])), ("WP(C)", "1"))
        latest = ow.load_json(f("latest_orders.json"), {})
        self.assertEqual(sorted(latest), ["OWP 5/2020", "WP(C) 1/2024"])   # restorable keeps its latest
        self.assertEqual(ow.load_json(f("orders_status.json"), {})["cases_total"], 1)


if __name__ == "__main__":
    unittest.main()
