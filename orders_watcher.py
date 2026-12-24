"""
Order monitor for the J&K High Court on hcservices.ecourts.gov.in -- Srinagar
and Jammu Wings and the Ladakh Bench.

Reads the cases the causelist watcher has already found (cases_auto.json --
never modified here) and, for each distinct case, on the eCourts bench of the
wing whose cause list it was found in:

  1. Links it once to its eCourts record (cino). That needs a Case Status >
     Case Number search, which is captcha-gated; the captcha is read by the
     ONNX model in captcha_solver.py. A linked case never needs this again.
  2. Reads the case-history page (no captcha) and downloads any order PDF
     not seen before, skipping byte-identical re-uploads (SHA-256).
  3. Extracts the full text of each new PDF (pdfplumber; Tesseract OCR as a
     fallback for scanned pages, when it's installed).

Everything is recorded in orders_index.json, with the PDFs and .txt files
under orders/<case>/. orders_status.json summarises the latest run for the
dashboard.
"""
import argparse
import hashlib
import io
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pdfplumber
import requests
from bs4 import BeautifulSoup

import deletions
import ecourts_client as ec
from order_dates import next_hearing_date

HERE = os.path.dirname(os.path.abspath(__file__))
CASES_FILE = os.path.join(HERE, "cases_auto.json")
INDEX_FILE = os.path.join(HERE, "orders_index.json")
STATUS_FILE = os.path.join(HERE, "orders_status.json")
# The most recent order of each case with its full text, for the dashboard's
# All Cases "Order" column (small enough to load with the page).
LATEST_FILE = os.path.join(HERE, "latest_orders.json")
ORDERS_DIR = os.path.join(HERE, "orders")
LOG_FILE = os.path.join(HERE, "orders.log")
# {"old number": "new number"} for cases eCourts has renumbered, e.g. an FAO
# converted to an RFA. Older causelist entries still carry the old number.
ALIASES_FILE = os.path.join(HERE, "case_aliases.json")

# cases_auto.json's "wing" -> ecourts_client.BENCH_CODES. Rows saved before
# the Jammu and Ladakh lists were read have no wing: they're all Srinagar.
WING_BENCH = {"Srinagar": "srinagar", "Jammu": "jammu", "Ladakh": "ladakh"}
REQUEST_GAP = 1.5             # seconds between portal requests -- keep the load light
MAX_LINKS_PER_RUN = 120       # captcha-gated searches per run
NOT_FOUND_RETRY = timedelta(days=14)
EXCERPT_LEN = 400

log = logging.getLogger("orders")

# "WP(C) 1394/2024", "CRM(M) 333/2022", "Arb P 12/2026", "Mac App 3/2025".
# Applications are written "CM(1095/2025)" -- number inside the brackets -- so
# they don't match. Text in [...] names an earlier/parent case and is dropped.
CASE_TOKEN = re.compile(r"(?<![A-Za-z0-9(])([A-Z][A-Za-z]*(?:\([A-Za-z]+\))?(?: [A-Z][a-z]*)?)\s+(\d{1,6})\s*/\s*(\d{4})\b")
NOT_CASE_TYPES = {"CAVEAT", "COURTNO"}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def norm_type(t):
    return re.sub(r"[^A-Z0-9()]", "", t.upper())


def case_key(ctype, number, year):
    return f"{ctype} {int(number)}/{year}"


def wing_of(m):
    return m.get("wing") or "Srinagar"


def index_key(key, wing):
    """orders_index.json key. Case numbers are per wing, so a Jammu or Ladakh
    case is "WP(C) 1/2026 [Jammu]"; Srinagar keys stay bare, as they were
    before the other wings were read (their orders/ folders don't move)."""
    return key if wing == "Srinagar" else f"{key} [{wing}]"


def plain_key(key):
    return re.sub(r"\s*\[[^\]]*\]$", "", key)


def case_slug(key):
    return re.sub(r"[^A-Za-z0-9]+", "_", key).strip("_")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def cases_in_entry(case_no_text):
    """The main case and any connected (c/w) cases named in a causelist entry."""
    text = re.sub(r"\[[^\]]*\]", " ", case_no_text)
    out = []
    for m in CASE_TOKEN.finditer(text):
        ctype, number, year = m.group(1), m.group(2), m.group(3)
        if any(word in norm_type(ctype) for word in NOT_CASE_TYPES):  # e.g. "RECTIFICATION Caveat"
            continue
        out.append((ctype, int(number), year))
    return out


def tracked_cases(matches, aliases=None):
    """{index key: {type, number, year, title, wing}} for every distinct case
    in each wing, with renumbered cases (aliases) tracked under their current
    number only."""
    aliases = aliases or {}
    found = {}
    for m in matches:
        wing = wing_of(m)
        for ctype, number, year in cases_in_entry(m.get("caseNo", "")):
            key = case_key(ctype, number, year)
            if key in aliases:
                renamed = cases_in_entry(aliases[key])
                if not renamed:
                    continue
                ctype, number, year = renamed[0]
                key = case_key(ctype, number, year)
            found.setdefault(index_key(key, wing), {"type": ctype, "number": number, "year": year,
                                                    "title": m.get("caseName", ""), "wing": wing})
    return found


# ---- portal access ---------------------------------------------------------

class Portal:
    """One requests session plus each bench's case-type table, with a polite
    gap between calls."""

    def __init__(self, manual_captcha=False):
        self.session = ec.new_session()
        self.manual = manual_captcha
        self._types = {}
        self._last = 0.0

    def wait(self):
        gap = time.monotonic() - self._last
        if gap < REQUEST_GAP:
            time.sleep(REQUEST_GAP - gap)
        self._last = time.monotonic()

    def type_code(self, ctype, bench):
        if bench not in self._types:
            self.wait()
            raw = ec.fetch_case_types(self.session, bench)
            self._types[bench] = {norm_type(k): v for k, v in raw.items()}
        return self._types[bench].get(norm_type(ctype))

    def search(self, code, number, year, bench):
        self.wait()
        return ec.search_by_case_number(
            self.session, code, number, year, bench=bench,
            tmp_captcha_path=os.path.join(HERE, "downloads", "_captcha.png"),
            auto=not self.manual,
        )

    def history(self, rec):
        self.wait()
        data = {
            "court_code": rec["court_code"], "state_code": ec.STATE_CODE,
            "court_complex_code": rec["court_code"], "case_no": rec["case_no"],
            "cino": rec["cino"], "appFlag": "",
        }
        r = ec._post_with_retry(self.session, ec.QRY + "o_civil_case_history.php",
                                data=data, headers=ec._ajax_headers())
        return r.text

    def pdf(self, url):
        self.wait()
        r = ec._get_with_retry(self.session, url, headers={"Referer": ec.MAIN_PAGE})
        return r.content.lstrip(b"\xef\xbb\xbf")


def parse_orders(history_html):
    """Rows of the 'Orders' table on a case-history page:
    [{no, date (ISO), judge, url, token}]. The token (the PDF's encrypted
    filename parameter) is stable across sessions and identifies the order."""
    soup = BeautifulSoup(history_html, "html.parser")
    table = soup.find("table", class_="order_table")
    if table is None:
        return []
    out = []
    for tr in table.find_all("tr"):
        a = tr.find("a", href=lambda h: h and "display_pdf.php" in h)
        if not a:
            continue
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        href = a["href"].strip()
        url = ec.BASE + "/" + href.lstrip("/")
        token = (parse_qs(urlparse(url).query).get("filename") or [href])[0]
        date = ""
        if len(cells) > 3:
            dm = re.match(r"(\d{2})-(\d{2})-(\d{4})", cells[3])
            if dm:
                date = f"{dm.group(3)}-{dm.group(2)}-{dm.group(1)}"
        no = re.sub(r"\D", "", cells[0]) if cells else ""
        out.append({
            "no": int(no) if no else None,
            "date": date,
            "judge": re.sub(r"\s+", " ", cells[2]) if len(cells) > 2 else "",
            "url": url,
            "token": token,
        })
    return out


# ---- text extraction --------------------------------------------------------

def extract_text(pdf_bytes):
    """Returns (text, pages, used_ocr). Pages with no text layer are OCR'd
    when pytesseract + the tesseract binary are available."""
    parts, used_ocr = [], False
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        pages = len(pdf.pages)
        for page in pdf.pages:
            t = (page.extract_text() or "").strip()
            if len(t) < 20:
                o = _ocr_page(page)
                if o:
                    t, used_ocr = o, True
            parts.append(t)
    return "\n\n".join(parts).strip(), pages, used_ocr


def _ocr_page(page):
    try:
        import pytesseract
        img = page.to_image(resolution=300).original
        return pytesseract.image_to_string(img).strip()
    except Exception as e:  # not installed, or tesseract binary missing
        log.debug("OCR unavailable: %s", e)
        return ""


# ---- the run -----------------------------------------------------------------

NEXT_DATE_VERSION = 1  # bump when order_dates.py changes, to re-read every order


def set_next_date(rec, text):
    """The next-hearing date the order's text gives (order_dates.py), or none."""
    nd, phrase = next_hearing_date(text, rec.get("date") or None)
    rec["next_date"] = nd
    rec["next_date_text"] = phrase
    rec["nd_v"] = NEXT_DATE_VERSION


def backfill_next_dates(cases):
    """Reads the next date out of already-downloaded orders that predate the
    parser (or an older version of it). Returns how many were updated."""
    n = 0
    for entry in cases.values():
        for rec in entry.get("orders", []):
            if rec.get("nd_v") == NEXT_DATE_VERSION or not rec.get("text") or rec.get("duplicate_of"):
                continue
            path = os.path.join(HERE, rec["text"])
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as f:
                set_next_date(rec, f.read())
            n += 1
    return n


def latest_orders(cases, hidden=None):
    """{case key: the case's most recent order, with its full text}. Among
    orders on the same date the highest-numbered one wins. Re-uploads and
    orders whose PDF couldn't be read as text are skipped for the text, but
    a scanned latest order is still listed (flagged no_text). `hidden`
    ({key: {tokens}}) leaves out orders in the dashboard's Recently deleted."""
    out = {}
    hidden = hidden or {}
    for key, entry in cases.items():
        orders = [o for o in entry.get("orders", []) if o.get("pdf") and not o.get("duplicate_of")
                  and o.get("token") not in hidden.get(key, ())]
        if not orders:
            continue
        o = max(orders, key=lambda r: (r.get("date") or "", r.get("no") or 0))
        text = ""
        if o.get("text") and not o.get("no_text"):
            path = os.path.join(HERE, o["text"])
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    text = f.read().strip()
        out[key] = {"wing": entry.get("wing") or "Srinagar",
                    "date": o.get("date"), "no": o.get("no"), "judge": o.get("judge", ""),
                    "pdf": o.get("pdf"), "next_date": o.get("next_date"), "text": text,
                    "no_text": not text}
    return out


def link_case(portal, key, entry):
    bench = WING_BENCH[entry.get("wing") or "Srinagar"]
    code = portal.type_code(entry["type"], bench)
    if not code:
        entry.update(status="unknown_type", error=f"case type {entry['type']!r} not on the {bench} bench's list")
        return False
    results = portal.search(code, entry["number"], entry["year"], bench)
    label = f"{entry['type']}/{entry['number']}/{entry['year']}"
    hit = next((r for r in results if norm_type(r["case_label"]) == norm_type(label)), None)
    hit = hit or (results[0] if len(results) == 1 else None)
    if not hit or not hit.get("cino"):
        entry.update(status="not_found", error="no matching record on the portal")
        return False
    entry.update(
        status="linked", error="", cino=hit["cino"], case_no=hit["case_no"],
        court_code=hit["court_code"] or ec.BENCH_CODES[bench], linked_at=now_iso(),
        parties=" vs ".join(p for p in (hit["petitioner"], hit["respondent"]) if p),
    )
    return True


def needs_link(entry, now):
    st = entry.get("status")
    if st == "linked":
        return False
    if st == "not_found" and entry.get("last_attempt"):
        return now - datetime.fromisoformat(entry["last_attempt"]) >= NOT_FOUND_RETRY
    return True


def check_case(portal, key, entry, download=True, skip=()):
    """Downloads new orders for one linked case. Returns the new order records.
    Orders whose token is in `skip` (deleted from the dashboard) are left alone."""
    rows = parse_orders(portal.history(entry))
    entry["last_checked"] = now_iso()
    orders = entry.setdefault("orders", [])
    seen_tokens = {o["token"] for o in orders}
    by_hash = {o["sha256"]: o for o in orders if o.get("sha256") and not o.get("duplicate_of")}
    new = []
    slug = case_slug(key)
    for row in rows:
        if row["token"] in seen_tokens or row["token"] in skip:
            continue
        rec = {k: row[k] for k in ("no", "date", "judge", "token")}
        rec["fetched_at"] = now_iso()
        if not download:  # report only; left unseen so a later run downloads it
            new.append(rec)
            continue
        data = portal.pdf(row["url"])
        if not data.startswith(b"%PDF"):
            log.warning("%s order %s: not a PDF (%d bytes), will retry next run", key, row["no"], len(data))
            continue
        digest = hashlib.sha256(data).hexdigest()
        rec["sha256"] = digest
        if digest in by_hash:
            rec["duplicate_of"] = by_hash[digest]["no"]
            orders.append(rec)
            seen_tokens.add(row["token"])
            log.info("%s order %s: same PDF as order %s, not stored again", key, row["no"], rec["duplicate_of"])
            continue
        stem = f"{(row['no'] or 0):03d}_{row['date'] or 'undated'}"
        rel_pdf = f"orders/{slug}/{stem}.pdf"
        rel_txt = f"orders/{slug}/{stem}.txt"
        os.makedirs(os.path.join(HERE, "orders", slug), exist_ok=True)
        with open(os.path.join(HERE, rel_pdf), "wb") as f:
            f.write(data)
        try:
            text, pages, used_ocr = extract_text(data)
        except Exception as e:
            log.warning("%s order %s: text extraction failed: %s", key, row["no"], e)
            text, pages, used_ocr = "", 0, False
        with open(os.path.join(HERE, rel_txt), "w", encoding="utf-8") as f:
            f.write(text)
        rec.update(pdf=rel_pdf, text=rel_txt, pages=pages, chars=len(text), ocr=used_ocr,
                   bytes=len(data), excerpt=re.sub(r"\s+", " ", text)[:EXCERPT_LEN])
        set_next_date(rec, text)
        if not text:
            rec["no_text"] = True
        orders.append(rec)
        seen_tokens.add(row["token"])
        by_hash[digest] = rec
        new.append(rec)
    orders.sort(key=lambda o: (o.get("no") or 0))
    return new


def run(only=None, download=True, manual_captcha=False, wing=None):
    matches = load_json(CASES_FILE, [])
    index = load_json(INDEX_FILE, {})
    cases = index.setdefault("cases", {})
    now = datetime.now(timezone.utc)

    aliases = load_json(ALIASES_FILE, {})
    for old in aliases:
        cases.pop(old, None)  # its orders live under the new number
    tracked = tracked_cases(matches, aliases)
    # cases deleted from the dashboard (Recently deleted or for good) aren't checked
    deleted = deletions.load()
    in_bin = set(deletions.deleted_case_keys(deleted)) - set(deleted.get("purged_cases", []))
    gone = deletions.deleted_case_keys(deleted)
    # Recently deleted cases keep their latest order, for when they're restored
    restorable = {k for k, v in tracked.items() if deletions.index_case_key(k, v["wing"]) in in_bin}
    tracked = {k: v for k, v in tracked.items() if deletions.index_case_key(k, v["wing"]) not in gone}
    if only or wing:
        tracked = {k: v for k, v in tracked.items()
                   if (not only or norm_type(plain_key(k)) == norm_type(only)) and (not wing or v["wing"] == wing)}
        if not tracked:
            log.error("No tracked case matches %r%s", only or "", f" in {wing}" if wing else "")
            return 1
    for key, info in tracked.items():
        entry = cases.setdefault(key, {"status": "new"})
        entry.update(type=info["type"], number=info["number"], year=info["year"], wing=info["wing"])
        entry.setdefault("title", info["title"])

    filled = backfill_next_dates(cases)
    if filled:
        log.info("Read next-hearing dates from %d existing orders", filled)
        save_json(INDEX_FILE, index)

    status = {"last_run": now_iso(), "ok": True, "problem": None,
              "linked_now": [], "link_failures": [], "new_orders": [], "errors": []}
    try:
        portal = Portal(manual_captcha=manual_captcha)
    except requests.RequestException as e:
        log.error("Could not reach hcservices.ecourts.gov.in: %s", e)
        status.update(ok=False, problem={"kind": "site_unreachable", "message": str(e)})
        save_json(STATUS_FILE, finish_status(status, cases))
        return 0

    # 1. link cases we don't have a cino for yet
    links = 0
    for key in sorted(tracked):
        entry = cases[key]
        if not needs_link(entry, now):
            continue
        if links >= MAX_LINKS_PER_RUN:
            log.info("Link limit reached for this run; the rest are linked next run")
            break
        links += 1
        entry["last_attempt"] = now_iso()
        try:
            if link_case(portal, key, entry):
                log.info("Linked %s -> %s", key, entry["cino"])
                status["linked_now"].append(key)
            else:
                log.info("Could not link %s: %s", key, entry.get("error"))
                status["link_failures"].append({"case": key, "why": entry.get("error")})
        except ec.InvalidCaptcha:
            entry.update(status="link_failed", error="captcha not accepted after several tries")
            status["link_failures"].append({"case": key, "why": entry["error"]})
        except (ec.EcourtsError, requests.RequestException) as e:
            entry.update(status="link_failed", error=str(e)[:200])
            status["link_failures"].append({"case": key, "why": entry["error"]})
        save_json(INDEX_FILE, index)  # keep progress if the run is cut short

    # 2. check every linked case for new orders
    for key in sorted(tracked):
        entry = cases[key]
        if entry.get("status") != "linked":
            continue
        try:
            for rec in check_case(portal, key, entry, download=download,
                                  skip=deletions.skip_tokens(deleted, key)):
                status["new_orders"].append({"case": key, "no": rec.get("no"), "date": rec.get("date"),
                                             "pdf": rec.get("pdf")})
                log.info("New order: %s #%s (%s)", key, rec.get("no"), rec.get("date"))
        except (ec.EcourtsError, requests.RequestException) as e:
            log.warning("Could not check %s: %s", key, e)
            status["errors"].append({"case": key, "why": str(e)[:200]})
        save_json(INDEX_FILE, index)

    index["updated"] = now_iso()
    save_json(INDEX_FILE, index)
    if not (only or wing):  # a partial run would otherwise drop every other case
        save_json(LATEST_FILE, latest_orders({k: cases[k] for k in set(tracked) | restorable if k in cases},
                                             deletions.deleted_order_tokens(deleted)))
    linked = sum(1 for k in tracked if cases[k].get("status") == "linked")
    if tracked and linked == 0 and status["link_failures"]:
        status.update(ok=False, problem={"kind": "link_failed",
                                         "message": "no case could be linked to its eCourts record"})
    save_json(STATUS_FILE, finish_status(status, {k: cases[k] for k in tracked}))
    log.info("Done: %d/%d cases linked, %d new orders", linked, len(tracked), len(status["new_orders"]))
    return 0


def finish_status(status, cases):
    status["cases_total"] = len(cases)
    status["cases_linked"] = sum(1 for c in cases.values() if c.get("status") == "linked")
    status["orders_total"] = sum(1 for c in cases.values() for o in c.get("orders", []) if not o.get("duplicate_of"))
    status["unlinked"] = sorted(
        ({"case": k, "status": c.get("status"), "why": c.get("error", "")} for k, c in cases.items()
         if c.get("status") != "linked"), key=lambda x: x["case"])
    return status


def main(argv=None):
    p = argparse.ArgumentParser(description="Download new J&K High Court orders for every tracked case.")
    p.add_argument("--case", help='only this case, e.g. "WP(C) 1394/2024"')
    p.add_argument("--wing", choices=sorted(WING_BENCH), help="only cases listed in this wing")
    p.add_argument("--no-download", action="store_true", help="list new orders without downloading them")
    p.add_argument("--manual-captcha", action="store_true", help="type captchas yourself instead of using the model")
    args = p.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(LOG_FILE, encoding="utf-8")],
    )
    return run(only=args.case, download=not args.no_download, manual_captcha=args.manual_captcha, wing=args.wing)


if __name__ == "__main__":
    sys.exit(main())
