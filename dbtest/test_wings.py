"""Reading all three wings' cause lists (Srinagar, Jammu, Ladakh).

The hrefs and link texts below are copied from the live pages
(causelistk.php / causelistj.php / causelistl.php) on 2026-12-10.
Run: python -m unittest dbtest/test_wings.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import causelist_core as core  # noqa: E402
from causelist_core import WINGS, classify_link, find_causelist_links, match_people, normalize_href  # noqa: E402
import causelist_watcher as w  # noqa: E402

SGR = "\\upload\\causelist\\sgr\\2026\\Dec\\weeklycauselist_07122026\\"
JMU = "\\upload\\causelist\\jmu\\Causelist_jmu_07_12_2026\\"
LDK = "\\upload\\causelist\\ldk\\2026\\"

LIVE_LINKS = [
    # (href, link text, expected type, expected date)
    (SGR + "causelist_07122026.pdf", "Causelist Dated:- 07-12-2026", "daywise", "2026-12-07"),
    (SGR + "entirelist_sgr.pdf", "Entire Causelist", "entire", ""),
    (SGR + "rjcourtsgr.pdf", "Registrar Judicial Causelist", "registrar", ""),
    ("\\upload/causelist/sgr/2026/Dec\\weeklycauselist_07122026\\Supplementary Cause List - 11.12.2026.pdf",
     "Supplementary Cause List - 11.12.2026", "supplementary", "2026-12-11"),
    ("\\upload/causelist/sgr/2026/Dec\\weeklycauselist_07122026\\Spl.Supplementary Cause List - 11.12.2026.pdf",
     "Spl.Supplementary Cause List - 11.12.2026", "supplementary", "2026-12-11"),
    # Jammu: the combined list is a bare "entire.pdf"
    (JMU + "entire.pdf", "Entire Causelist", "entire", ""),
    (JMU + "rjcourt.pdf", "Registrar Judicial Causelist", "registrar", ""),
    (JMU + "causelist_11122026.pdf", "Causelist Dated:- 11-12-2026", "daywise", "2026-12-11"),
    # Jammu supplementaries: only the link text says so
    (JMU + "supp1_11122026.pdf", "Supplementary Causelist  Dated:- 11-12-2026", "supplementary", "2026-12-11"),
    (JMU + "sup3a_11122026.pdf", "Supplementary Causelist Dated:- 11-12-2026", "supplementary", "2026-12-11"),
    (JMU + "Court_1_11Dec26_SUPPLEMENTARY.pdf", "Supplementary Causelist Court No 1  Dated:- 11-12-2026",
     "supplementary", "2026-12-11"),
    ("/upload/causelist/jmu/Causelist_jmu_31_01_2022\\Modified Cause list Notice vide order no. 7256-Jk(LD) of 2023 dated 30.05.2023.pdf",
     "CauseList Notice", "other", ""),
    # Ladakh
    (LDK + "Dec\\weeklycauselistladakh_07122026\\causelist_07122026.pdf", "Causelist Dated:- 07-12-2026",
     "daywise", "2026-12-07"),
    (LDK + "nov\\causelistl_16112026.pdf", "Causelist Dated:- 16-11-2026", "daywise", "2026-11-16"),
    (LDK + "Dec\\weeklycauselistladakh_07122026\\entirelist_ladakh.pdf", "Entirelist Ladakh", "entire", ""),
    (LDK + "nov\\entirelist_ldk.pdf", "Entire Causelist", "entire", ""),
    (LDK + "Dec\\weeklycauselistladakh_07122026\\1 TO 1 Court_13 SUP_10Dec26.pdf",
     "Supplementary Causelist Dated:- 10 -12-2026", "supplementary", "2026-12-10"),
    (LDK + "nov\\1 TO 1 Court_14 SUP_26Nov26 (1).pdf", "Supplementary Cause List - 26.11.2026",
     "supplementary", "2026-11-26"),
    (LDK + "nov\\DB Causelist 19-11-2026.pdf", "Causelist Dated:- 19-11-2026", "daywise", "2026-11-19"),
    (LDK + "nov\\1 TO 1 Court_14 ADVANCE_19Nov26.pdf", "Causelist Dated:- 19-11-2026", "daywise", "2026-11-19"),
    ("//upload/causelist/sgr/notices/notice_23112019.PDF", "Notice regarding Matters covered under section 28",
     "other", ""),
]


class ClassifyLinks(unittest.TestCase):
    def test_live_links(self):
        for href, text, kind, date in LIVE_LINKS:
            with self.subTest(href=href):
                self.assertEqual(classify_link(href, text), (kind, date))

    def test_entire_needs_the_whole_file_name(self):
        self.assertEqual(classify_link(JMU + "notentire.pdf", "x")[0], "other")

    def test_folder_case_is_kept(self):
        # the site is case-sensitive: /2026/Nov/ is a 404 where /2026/nov/ works
        self.assertIn("/2026/nov/", normalize_href(LDK + "nov\\causelistl_16112026.pdf"))
        self.assertIn("/2026/Dec/", normalize_href(LDK + "Dec\\x\\causelist_07122026.pdf"))

    def test_page_parsing_keeps_every_list(self):
        html = "".join('<a href="%s">%s</a>' % (h, t) for h, t, _, _ in LIVE_LINKS)
        links = find_causelist_links(html)
        self.assertEqual(len(links), len(LIVE_LINKS))

    def test_three_wings(self):
        self.assertEqual([wing for wing, _ in WINGS], ["Srinagar", "Jammu", "Ladakh"])
        self.assertEqual([u.rsplit("/", 1)[-1] for _, u in WINGS],
                         ["causelistk.php", "causelistj.php", "causelistl.php"])


class WingTagging(unittest.TestCase):
    def test_match_people_keeps_the_wing(self):
        entries = [{"caseNo": "WP(C) 1/2026", "caseName": "A Vs B", "advocate": "Syed Mohtasim",
                    "court": "3", "date": "2026-12-11", "wing": "Jammu"}]
        people = [{"person": "Syed Mohtasim", "terms": ["Syed Mohtasim"]}]
        self.assertEqual(match_people(entries, people, "x.pdf")[0]["wing"], "Jammu")

    def row(self, wing, **kw):
        r = {"wing": wing, "date": "2026-12-11", "court": "3", "caseNo": "WP(C) 1/2026",
             "caseName": "A Vs B", "people": ["Syed Mohtasim"], "person": "Syed Mohtasim"}
        r.update(kw)
        return r

    def test_same_court_and_number_in_two_wings_stay_apart(self):
        merged, added = w.merge_matches([], [self.row("Jammu"), self.row("Srinagar")])
        self.assertEqual(added, 2)
        self.assertEqual(sorted(r["wing"] for r in merged), ["Jammu", "Srinagar"])

    def test_same_wing_still_merges(self):
        merged, added = w.merge_matches([], [self.row("Ladakh"), self.row("Ladakh", people=["Other"])])
        self.assertEqual(added, 1)
        self.assertEqual(merged[0]["people"], ["Syed Mohtasim", "Other"])

    def test_old_rows_without_a_wing_are_srinagar(self):
        old = self.row("")
        del old["wing"]
        merged, added = w.merge_matches([old], [self.row("Srinagar")])
        self.assertEqual(added, 0, "the saved row and the new Srinagar one are the same hearing")
        self.assertEqual(merged[0]["wing"], "Srinagar")


class JammuCourtNumbers(unittest.TestCase):
    """Header lines as they appear in the 10.12.2026 Jammu day-wise list."""

    def walk(self, lines):
        cur = {"court": "", "bench": "", "benchType": "", "listType": "Regular", "date": "2026-12-10",
               "section": 0, "courtFromPage": False}
        seen = []
        for line in lines:
            if line.startswith("ROW "):
                seen.append({"sr": line[4:], "court": cur["court"], "benchType": cur["benchType"],
                             "date": cur["date"], "_section": cur["section"], "bench": cur["bench"]})
            else:
                core._update_header_state(line, cur)
        return core._fill_courts(seen)

    def test_court_from_the_next_page_and_from_the_bench(self):
        rows = self.walk([
            "REGULAR CAUSE LIST FOR THURSDAY (10/12/2026)", "BENCH NO.:DB-I", "HON'BLE THE CHIEF JUSTICE",
            "ROW 1",                                              # page 1: no court line yet
            "Court - 1 (268) 10/12/26(Thursday)", "ROW 2",        # page 2 reveals it
            "BENCH NO.:DB-II", "HON'BLE MR. JUSTICE SANJEEV KUMAR", "ROW 1",   # one page only: unknown
            "BENCH NO.:SB-II", "HON'BLE MR. JUSTICE RAJNESH OSWAL", "ROW 1",   # one page ...
            "BENCH NO.:SB-II", "HON'BLE MR. JUSTICE RAJNESH OSWAL", "ROW 3",   # ... same bench again
            "Court - 4 (291) 10/12/26(Thursday)", "ROW 4",
            "BENCH NO.:SPECIAL DB", "HON'BLE MR. JUSTICE X", "ROW 1",          # no bench type, no court
        ])
        self.assertEqual([(r["benchType"], r["sr"], r["court"]) for r in rows], [
            ("DB-I", "1", "1"), ("DB-I", "2", "1"),
            ("DB-II", "1", ""),
            ("SB-II", "1", "4"), ("SB-II", "3", "4"), ("SB-II", "4", "4"),
            ("", "1", ""),
        ])
        self.assertEqual(rows[1]["bench"], "HON'BLE THE CHIEF JUSTICE", "the page line keeps the judge")

    def test_srinagar_header_unchanged(self):
        rows = self.walk(["BENCH NO.:DB-II", "COURT NO.: 2", "HON'BLE MR. JUSTICE A", "ROW 1",
                          "COURT NO. : 2 (14) 10/12/26(Thursday)", "ROW 6",
                          "BENCH NO.:SB-I", "COURT NO.: 13", "HON'BLE MR. JUSTICE B", "ROW 1"])
        self.assertEqual([(r["benchType"], r["court"], r["bench"]) for r in rows], [
            ("DB-II", "2", "HON'BLE MR. JUSTICE A"), ("DB-II", "2", "HON'BLE MR. JUSTICE A"),
            ("SB-I", "13", "HON'BLE MR. JUSTICE B")])


class DownloadPaths(unittest.TestCase):
    def path(self, wing, href):
        return os.path.relpath(w.local_pdf_path(wing, normalize_href(href)), w.DOWNLOAD_DIR).replace("\\", "/")

    def test_same_name_in_two_wings(self):
        a = self.path("Srinagar", SGR + "causelist_11122026.pdf")
        b = self.path("Jammu", JMU + "causelist_11122026.pdf")
        self.assertEqual(a, "Srinagar/2026/Dec/weeklycauselist_07122026/causelist_11122026.pdf")
        self.assertEqual(b, "Jammu/Causelist_jmu_07_12_2026/causelist_11122026.pdf")

    def test_same_name_in_two_folders_of_one_wing(self):
        a = self.path("Ladakh", LDK + "nov\\entirelist_ldk.pdf")
        b = self.path("Ladakh", LDK + "Oct\\entirelist_ldk.pdf")
        self.assertEqual(a, "Ladakh/2026/nov/entirelist_ldk.pdf")
        self.assertEqual(b, "Ladakh/2026/Oct/entirelist_ldk.pdf")

    def test_spaces_are_readable(self):
        self.assertEqual(self.path("Ladakh", LDK + "nov\\DB Causelist 19-11-2026.pdf"),
                         "Ladakh/2026/nov/DB Causelist 19-11-2026.pdf")


if __name__ == "__main__":
    unittest.main()
