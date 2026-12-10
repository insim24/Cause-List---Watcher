"""How the watcher copes when the court site misbehaves, against a local fake
court site (no real network):

  - brief outages / 5xx replies are retried, then succeed
  - a site that stays down is *handled*: last good data kept, live board and
    dashboard still refreshed, run_status.json says why, exit code 0
  - a rejected certificate is not retried and fails the run (exit 1)
  - a page with no cause list links, or PDFs with no case rows, fail the run
    (the layout probably changed: needs a code fix)

The cause list page is the real one captured on 2026-10-19, with its links
pointed at the fake site.
Run: python -m unittest dbtest/test_watcher_resilience.py
"""
import json
import re
import os
import shutil
import socket
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import causelist_core  # noqa: E402
import causelist_watcher as w  # noqa: E402
import display_board  # noqa: E402

PAGE = open(os.path.join(HERE, "fixture_causelist_page_2026-10-19.html"), encoding="utf-8").read()
BOARD = open(os.path.join(HERE, "fixture_active.html"), encoding="utf-8").read()
REAL_PDF = open(os.path.join(ROOT, "downloads", "causelist_10082026.pdf"), "rb").read()
# a valid PDF with one line of text and no case table
EMPTY_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R"
    b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
    b"4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (No cases today) Tj ET\nendstream endobj\n"
    b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
    b"trailer<</Root 1 0 R>>\n%%EOF\n"
)


class FakeCourt:
    """Serves the cause list page, PDFs and display board. `plan[kind]` is a
    list of replies used in turn (the last one repeats): an int status, or
    'ok' for the real content. `hits[kind]` counts requests."""

    def __init__(self):
        self.plan = {"page": ["ok"], "pdf": ["ok"], "board": ["ok"]}
        self.pdf_body = REAL_PDF
        self.page_body = None
        self.hits = {"page": 0, "pdf": 0, "board": 0}
        court = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                kind = "pdf" if self.path.lower().endswith(".pdf") else "board" if self.path.startswith("/dis") else "page"
                n = court.hits[kind]
                court.hits[kind] += 1
                steps = court.plan[kind]
                step = steps[min(n, len(steps) - 1)]
                if step != "ok":
                    self.send_response(step)
                    self.end_headers()
                    return
                if kind == "pdf":
                    body, ctype = court.pdf_body, "application/pdf"
                elif kind == "board":
                    body, ctype = BOARD.encode(), "text/html"
                else:
                    body, ctype = (court.page_body or court.page()).encode(), "text/html"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def page(self):
        return PAGE.replace("https://jkhighcourt.nic.in", self.base)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class WatcherResilience(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.court = FakeCourt()
        self.saved = {}
        patches = {
            (w, "WINGS"): (("Srinagar", self.court.base + "/causelistk.php"),),
            (causelist_core, "BASE"): self.court.base,
            (display_board, "DISPLAY_BOARD_URL"): self.court.base + "/dis/",
            (w, "RETRY_BACKOFF"): 0,
            (w, "DOWNLOAD_DIR"): os.path.join(self.tmp, "downloads"),
            (w, "CERTS_DIR"): os.path.join(ROOT, "certs"),
        }
        for name in ("DATA_FILE", "MANIFEST_FILE", "DASHBOARD_FILE", "DISPLAY_BOARD_FILE",
                     "RUN_STATUS_FILE", "LOG_FILE", "TITLE_WATCH_FILE", "CONFIG_FILE"):
            patches[(w, name)] = os.path.join(self.tmp, os.path.basename(getattr(w, name)))
        for (mod, name), value in patches.items():
            self.saved[(mod, name)] = getattr(mod, name)
            setattr(mod, name, value)
        with open(w.CONFIG_FILE, "w") as f:
            json.dump({"people": [{"name": "Syed Mohtasim", "aliases": []}]}, f)
        self.previous = [{"id": "x", "date": "2026-10-01", "court": "11", "caseNo": "WP(C) 1/2020",
                          "caseName": "A Vs B", "people": ["Syed Mohtasim"], "person": "Syed Mohtasim"}]
        w.save_json(w.DATA_FILE, self.previous)
        w.save_json(w.RUN_STATUS_FILE, {"last_success": "2026-10-18T05:00:00+00:00"})

    def tearDown(self):
        for (mod, name), value in self.saved.items():
            setattr(mod, name, value)
        self.court.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def status(self):
        return w.load_json(w.RUN_STATUS_FILE, {})

    def only_some_pdfs(self, n):
        """Keep just the first n cause list links, so tests stay quick."""
        links = [l for l in causelist_core.find_causelist_links(PAGE) if l["type"] != "other"]
        keep = {l["url"] for l in links[:n]}
        lists = {l["url"] for l in links}

        # the page's hrefs are raw ("\upload/...\x.pdf"); compare them normalised
        def swap(m):
            url = causelist_core.normalize_href(m.group(1))
            return m.group(0) if url in keep or url not in lists else 'href="/elsewhere/not-a-list.txt"'
        page = re.sub(r'href="([^"]+)"', swap, PAGE)
        self.court.page_body = page.replace("https://jkhighcourt.nic.in", self.court.base)
        self.assertEqual(len([l for l in causelist_core.find_causelist_links(page) if l["type"] != "other"]), n)

    def test_brief_outage_is_retried_then_succeeds(self):
        self.only_some_pdfs(1)
        self.court.plan["page"] = [503, 502, "ok"]
        self.court.plan["pdf"] = [500, "ok"]
        self.assertEqual(w.main([]), 0)
        self.assertEqual(self.court.hits["page"], 3)
        self.assertEqual(self.court.hits["pdf"], 2)
        st = self.status()
        self.assertTrue(st["ok"])
        self.assertIsNone(st["problem"])
        self.assertEqual(st["last_success"], st["last_run"])

    def test_site_down_keeps_last_data_and_still_updates_board(self):
        self.court.plan["page"] = [503]
        self.assertEqual(w.main([]), 0, "a down site is handled, not a failure")
        self.assertEqual(self.court.hits["page"], 4, "1 try + 3 retries")
        st = self.status()
        self.assertFalse(st["ok"])
        self.assertEqual(st["problem"]["kind"], "site_unreachable")
        self.assertEqual(st["last_success"], "2026-10-18T05:00:00+00:00", "last good run remembered")
        self.assertEqual(w.load_json(w.DATA_FILE, None), self.previous, "saved cases untouched")
        self.assertEqual(self.court.hits["board"], 1, "live board still fetched")
        self.assertTrue(os.path.exists(w.DASHBOARD_FILE), "dashboard still regenerated")

    def test_connection_refused_is_handled_too(self):
        w.WINGS = (("Srinagar", "http://127.0.0.1:%d/causelistk.php" % free_port()),)
        self.assertEqual(w.main([]), 0)
        self.assertEqual(self.status()["problem"]["kind"], "site_unreachable")

    def test_one_wing_down_is_a_warning_and_the_others_are_read(self):
        self.only_some_pdfs(1)
        w.WINGS = (("Srinagar", self.court.base + "/causelistk.php"),
                   ("Jammu", "http://127.0.0.1:%d/causelistj.php" % free_port()))
        self.assertEqual(w.main([]), 0)
        st = self.status()
        self.assertTrue(st["ok"])
        self.assertEqual(st["warnings"], ["The Jammu cause list page didn't respond"])
        self.assertEqual(self.court.hits["pdf"], 1, "Srinagar's list still read")

    def test_every_pdf_down_is_handled(self):
        self.only_some_pdfs(2)
        self.court.plan["pdf"] = [503]
        self.assertEqual(w.main([]), 0)
        self.assertEqual(self.status()["problem"]["kind"], "site_unreachable")
        self.assertEqual(w.load_json(w.DATA_FILE, None), self.previous)

    def test_one_pdf_down_is_a_warning_not_a_failure(self):
        self.only_some_pdfs(2)
        self.court.plan["pdf"] = [503, 503, 503, 503, "ok"]   # first PDF exhausts its retries
        self.assertEqual(w.main([]), 0)
        st = self.status()
        self.assertTrue(st["ok"])
        self.assertEqual(len(st["warnings"]), 1)
        self.assertRegex(st["warnings"][0], r"^Couldn't download ")

    def test_certificate_error_is_not_retried_and_fails(self):
        # https to a plain-http port fails the TLS handshake, like a bad certificate
        w.WINGS = (("Srinagar", self.court.base.replace("http://", "https://") + "/causelistk.php"),)
        self.assertEqual(w.main([]), 1)
        self.assertEqual(self.court.hits["page"], 0, "not retried (the handshake never reaches HTTP)")
        st = self.status()
        self.assertFalse(st["ok"])
        self.assertEqual(st["problem"]["kind"], "certificate")
        self.assertEqual(w.load_json(w.DATA_FILE, None), self.previous)

    def test_page_moved_fails(self):
        self.court.plan["page"] = [404]
        self.assertEqual(w.main([]), 1)
        self.assertEqual(self.court.hits["page"], 1, "a 404 isn't retried")
        self.assertEqual(self.status()["problem"]["kind"], "site_error")

    def test_page_without_links_fails(self):
        self.court.page_body = "<html><body><p>Under maintenance</p></body></html>"
        self.assertEqual(w.main([]), 1)
        self.assertEqual(self.status()["problem"]["kind"], "no_links")

    def test_pdfs_without_case_rows_fail(self):
        self.only_some_pdfs(2)
        self.court.pdf_body = EMPTY_PDF
        self.assertEqual(w.main([]), 1)
        self.assertEqual(self.status()["problem"]["kind"], "nothing_parsed")

    def test_crash_is_recorded(self):
        self.only_some_pdfs(1)
        real = w.match_people
        w.match_people = lambda *a, **k: 1 / 0
        try:
            self.assertEqual(w.main([]), 1)
        finally:
            w.match_people = real
        st = self.status()
        self.assertEqual(st["problem"]["kind"], "crash")
        self.assertIn("ZeroDivisionError", st["problem"]["message"])

    def test_dry_run_writes_nothing(self):
        self.court.plan["page"] = [503]
        os.remove(w.RUN_STATUS_FILE)
        self.assertEqual(w.main(["--dry-run"]), 0)
        self.assertFalse(os.path.exists(w.RUN_STATUS_FILE))

    def test_transient_classification(self):
        import requests
        resp = lambda code: type("R", (), {"status_code": code})()
        self.assertTrue(w.is_transient(requests.exceptions.ConnectionError()))
        self.assertTrue(w.is_transient(requests.exceptions.ReadTimeout()))
        self.assertTrue(w.is_transient(requests.exceptions.HTTPError(response=resp(503))))
        self.assertTrue(w.is_transient(requests.exceptions.HTTPError(response=resp(429))))
        self.assertFalse(w.is_transient(requests.exceptions.HTTPError(response=resp(404))))
        self.assertFalse(w.is_transient(requests.exceptions.SSLError()), "SSLError is a ConnectionError subclass")
        self.assertFalse(w.is_transient(ValueError()))


if __name__ == "__main__":
    unittest.main()
