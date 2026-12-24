#!/usr/bin/env python3
"""
causelist_watcher.py

Checks the J&K High Court's cause list pages -- Srinagar Wing, Jammu Wing and
the Ladakh Bench -- for PDFs, downloads the ones you've asked for (day-wise /
entire / registrar / supplementary), searches them for your name, and keeps a
running local record + dashboard. Every case found is tagged with its wing.

Usage:
    python causelist_watcher.py            # normal run
    python causelist_watcher.py --dry-run  # fetch & parse, don't save anything

Setup:
    1. pip install -r requirements.txt
    2. cp config.example.json config.json   (then edit config.json)
    3. python causelist_watcher.py
See README.md for scheduling it to run automatically (Task Scheduler / cron / GitHub Actions).
"""
import argparse
import hashlib
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone

import requests

from causelist_core import (
    PARSER_VERSION,
    WINGS,
    build_people,
    build_title_watches,
    extract_entries_from_pdf,
    find_causelist_links,
    guess_date_from_filename,
    match_people,
    primary_case_id,
)
import deletions
from dashboard_template import render_dashboard
from display_board import fetch_display_board

HERE = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(HERE, "downloads")
RUN_STATUS_FILE = os.path.join(HERE, "run_status.json")
CERTS_DIR = os.path.join(HERE, "certs")   # extra trusted roots for the court sites (see court_ca_bundle)
DATA_FILE = os.path.join(HERE, "cases_auto.json")
MANIFEST_FILE = os.path.join(HERE, "manifest.json")
DASHBOARD_FILE = os.path.join(HERE, "causelist_dashboard.html")
DISPLAY_BOARD_FILE = os.path.join(HERE, "display_board.json")
LOG_FILE = os.path.join(HERE, "watcher.log")
# seconds; overridable so tests needn't wait
RETRY_BACKOFF = float(os.environ.get("CAUSELIST_RETRY_BACKOFF", "5"))
CONFIG_FILE = os.path.join(HERE, "config.json")
# Ad-hoc case-title searches, written by the dashboard's Search button.
TITLE_WATCH_FILE = os.path.join(HERE, "title_watches.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
PDF_HEADERS = dict(HEADERS, **{"Accept": "application/pdf,*/*"})


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler(sys.stdout)],
    )


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            logging.warning("Could not read %s, starting fresh", path)
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_config():
    if not os.path.exists(CONFIG_FILE):
        logging.error(
            "config.json not found. Copy config.example.json to config.json and fill in your name."
        )
        sys.exit(1)
    cfg = load_json(CONFIG_FILE, {})
    has_single = bool(cfg.get("name"))
    has_people = bool(cfg.get("people")) and any(p.get("name") for p in cfg["people"])
    if not has_single and not has_people:
        logging.error(
            "config.json needs either a 'name', or a 'people' list with at least one name. "
            "See config.example.json / README.md."
        )
        sys.exit(1)
    cfg.setdefault("aliases", [])
    cfg.setdefault("list_types", ["daywise", "supplementary", "entire", "registrar"])
    return cfg


class RunProblem(Exception):
    """Something unexpected that needs a code fix (the run fails, and the
    auto-fix workflow picks it up). `kind` is shown on the dashboard."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind
        self.message = message


def is_transient(e):
    """The court site being down, slow or overloaded: worth retrying later,
    not a bug. A rejected certificate is never transient."""
    if isinstance(e, requests.exceptions.SSLError):
        return False
    if isinstance(e, requests.exceptions.HTTPError):
        return e.response is not None and (e.response.status_code >= 500 or e.response.status_code == 429)
    return isinstance(e, (requests.exceptions.ConnectionError, requests.exceptions.Timeout))


def make_session():
    """A session that retries brief network failures and 5xx/429 replies
    (pausing 0s, then RETRY_BACKOFF*2, *4... between tries) but not
    certificate errors, which waiting doesn't fix."""
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    retry = Retry(
        total=4, connect=3, read=3, status=3, other=0,
        backoff_factor=RETRY_BACKOFF,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    session = requests.Session()
    session.verify = court_ca_bundle()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def write_status(ok, problem=None, warnings=()):
    """run_status.json: how the last run went, for the dashboard."""
    prev = load_json(RUN_STATUS_FILE, {})
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_json(RUN_STATUS_FILE, {
        "last_run": now,
        "ok": ok,
        "last_success": now if ok else prev.get("last_success"),
        "problem": {"kind": problem.kind, "message": problem.message} if problem else None,
        "warnings": list(warnings),
    })


def fetch_page(session, page_url):
    resp = session.get(page_url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return resp.text


def local_pdf_path(wing, url):
    """Where a wing's PDF is kept: downloads/<wing>/ plus the site's own
    folders under upload/causelist/<wing code>/. File names repeat across
    wings (Jammu and Srinagar both publish causelist_01122026.pdf) and even
    within one (Ladakh's nov/ and Oct/ folders both hold entirelist_ldk.pdf),
    so the bare file name isn't enough to keep them apart."""
    from urllib.parse import unquote, urlparse

    parts = [p for p in unquote(urlparse(url).path).split("/") if p]
    low = [p.lower() for p in parts]
    if "causelist" in low and low.index("causelist") + 2 < len(parts):
        parts = parts[low.index("causelist") + 2:]   # drop upload/causelist/<sgr|jmu|ldk>
    else:
        parts = parts[-1:]
    safe = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", p).strip(" .") or "_" for p in parts]
    return os.path.join(DOWNLOAD_DIR, wing, *safe)


def download_pdf(session, url, dest_path, referer=None):
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    headers = dict(PDF_HEADERS, Referer=referer) if referer else PDF_HEADERS
    resp = session.get(url, headers=headers, timeout=60)
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "")
    if "pdf" not in content_type.lower() and resp.content[:4] != b"%PDF":
        raise ValueError(f"Response doesn't look like a PDF (Content-Type: {content_type})")
    with open(dest_path, "wb") as f:
        f.write(resp.content)
    return hashlib.sha256(resp.content).hexdigest()


def court_ca_bundle():
    """CA bundle for this script's requests (which only go to the court's
    sites): certifi's current roots plus the extra ones in certs/. Both court
    sites chain to emSign Root CA - G1, which certifi dropped in 2026.10.18
    while browsers and Windows still trust it, so without this every request
    fails with CERTIFICATE_VERIFY_FAILED."""
    import certifi

    extra = sorted(f for f in os.listdir(CERTS_DIR) if f.endswith(".pem")) if os.path.isdir(CERTS_DIR) else []
    if not extra:
        return certifi.where()
    path = os.path.join(DOWNLOAD_DIR, "_ca_bundle.pem")
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    with open(path, "w", encoding="ascii") as out:
        with open(certifi.where(), encoding="ascii") as f:
            out.write(f.read())
        for name in extra:
            with open(os.path.join(CERTS_DIR, name), encoding="ascii") as f:
                out.write("\n" + f.read())
    return path


def _matched_by(r):
    return (["advocate"] if r.get("people") else []) + (["search"] if r.get("titles") else [])


def prune_titles(existing, titles):
    """Drops search tags for searches since removed from the dashboard, and
    any case that was only saved because of one."""
    live = set(titles)
    kept = []
    for r in existing:
        if r.get("titles"):
            r["titles"] = [t for t in r["titles"] if t in live]
        if r.get("people") or r.get("person") or r.get("titles"):
            r["matchedBy"] = _matched_by(r) or ["advocate"]
            kept.append(r)
    removed = len(existing) - len(kept)
    existing[:] = kept
    return removed


def watch_key(people, titles):
    """Changes whenever what we look for changes, so already-seen PDFs get
    searched again for a new name or title (not just new PDFs)."""
    terms = sorted(t.lower() for p in people for t in p["terms"] if t) + ["title:" + t.lower() for t in sorted(titles)]
    return hashlib.sha256("\n".join(terms).encode("utf-8")).hexdigest()[:16]


def merge_matches(existing, new_results):
    """Dedup key is (wing, date, court, normalized primary case id) — NOT the
    raw sr/caseNo strings, since those can vary slightly between the daywise
    and entire-causelist PDFs for the exact same case. The wing is part of
    it because court numbers repeat across wings: "Court No. 3" on the same
    day in Jammu and in Srinagar are different hearings. When the same case is
    seen again (whether from a different tracked person or a different
    source PDF), its 'people' list is merged rather than creating a
    duplicate row — this is what actually fixes cases appearing multiple
    times on the dashboard."""
    for item in existing:
        if "people" not in item:  # migrate pre-grouping saved data
            item["people"] = [item["person"]] if item.get("person") else []
        if not item.get("wing"):  # saved before Jammu/Ladakh were read: all Srinagar
            item["wing"] = "Srinagar"

    def key(r):
        return (r.get("wing") or "Srinagar", r.get("date"), r.get("court"), primary_case_id(r.get("caseNo")))

    def absorb(target, r):
        merged = list(target.get("people", []))
        for p in r.get("people", []):
            if p not in merged:
                merged.append(p)
        target["people"] = merged
        target["person"] = ", ".join(merged)
        titles = list(target.get("titles", []))
        for t in r.get("titles", []):
            if t not in titles:
                titles.append(t)
        target["titles"] = titles
        target["matchedBy"] = _matched_by(target)
        # prefer whichever version actually has these set
        for f in ("sr", "bench", "benchType", "listType", "caseName"):
            if not target.get(f) and r.get(f):
                target[f] = r[f]

    # Guard: if the saved list ever holds two rows for the same hearing,
    # fold them together here rather than carrying the duplicate forward.
    index = {}
    deduped = []
    for r in existing:
        k = key(r)
        if k in index:
            absorb(index[k], r)
        else:
            index[k] = r
            deduped.append(r)
    existing[:] = deduped

    added = 0
    for r in new_results:
        k = key(r)
        if k in index:
            absorb(index[k], r)
        else:
            r = dict(r)
            r["id"] = "-".join(str(x) for x in k) + f"-{added}-{int(time.time())}"
            existing.append(r)
            index[k] = r
            added += 1
    return existing, added


def run(dry_run=False):
    setup_logging()
    cfg = load_config()
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    manifest = load_json(MANIFEST_FILE, {})
    matches = load_json(DATA_FILE, [])
    people = build_people(cfg)
    people_label = ", ".join(p["person"] for p in people)
    titles = build_title_watches(load_json(TITLE_WATCH_FILE, []))
    logging.info("Watching for: %s", people_label)
    if titles:
        logging.info("Saved title searches: %s", ", ".join(titles))
    wkey = watch_key(people, titles)

    session = make_session()
    warnings = []
    pages = []          # (wing, page url, links) for each wing whose page loaded
    unreachable = []
    for wing, page_url in WINGS:
        logging.info("Fetching %s (%s)", page_url, wing)
        try:
            html = fetch_page(session, page_url)
        except Exception as e:
            if not is_transient(e):
                kind = "certificate" if isinstance(e, requests.exceptions.SSLError) else "site_error"
                raise RunProblem(kind, f"Could not load the {wing} cause list page: {e}")
            logging.warning("%s cause list page unreachable after retries: %s", wing, e)
            unreachable.append(e)
            warnings.append(f"The {wing} cause list page didn't respond")
            continue
        links = find_causelist_links(html)
        if not links:
            raise RunProblem("no_links", f"The {wing} cause list page loaded but had no cause list links on it; "
                                         "the site's layout may have changed.")
        pages.append((wing, page_url, links))

    if not pages:
        # The site is down or overloaded even after retries: a known, temporary
        # state. Keep the last good data, still refresh the live board, and let
        # the next scheduled run try again.
        logging.warning("Court site unreachable after retries, keeping the last good data: %s", unreachable[0])
        problem = RunProblem("site_unreachable", f"The cause list site didn't respond: {unreachable[0]}")
        if not dry_run:
            refresh_board_and_dashboard(session, matches, people_label)
            write_status(False, problem)
        return

    wanted = []
    for wing, page_url, links in pages:
        mine = [dict(l, wing=wing, page=page_url) for l in links if l["type"] in cfg["list_types"]]
        logging.info("%s: found %d causelist link(s) on the page (%d after filtering by list_types)",
                     wing, len(links), len(mine))
        wanted.extend(mine)

    stats = {wing: {"pdfs": 0, "parsed": 0, "rows": 0, "matches": 0} for wing, _, _ in pages}
    new_results_total = []
    download_errors = []
    parsed = 0
    rows_read = 0
    for link in wanted:
        wing = link["wing"]
        fname = os.path.basename(link["url"].split("?")[0])
        dest = local_pdf_path(wing, link["url"])
        stats[wing]["pdfs"] += 1
        try:
            logging.info("Downloading %s: %s (%s)", wing, fname, link["type"])
            file_hash = download_pdf(session, link["url"], dest, referer=link["page"])
        except Exception as e:
            logging.warning("Could not download %s: %s", link["url"], e)
            download_errors.append(e)
            warnings.append(f"Couldn't download {wing} {fname}")
            continue

        prev = manifest.get(link["url"])
        if (prev and prev.get("hash") == file_hash and prev.get("parser_version") == PARSER_VERSION
                and prev.get("watch_key") == wkey):
            logging.info("Unchanged since last run, skipping re-parse: %s %s", wing, fname)
            continue
        manifest[link["url"]] = {
            "hash": file_hash,
            "parser_version": PARSER_VERSION,
            "watch_key": wkey,
            "wing": wing,
            "last_seen": datetime.now().isoformat(),
        }

        try:
            date_guess = link.get("date") or guess_date_from_filename(fname)
            entries = extract_entries_from_pdf(dest, fallback_date=date_guess, wing=wing)
        except Exception as e:
            logging.warning("Could not read text from %s %s: %s (may be a scanned/image PDF)", wing, fname, e)
            warnings.append(f"Couldn't read {wing} {fname}")
            continue
        parsed += 1
        rows_read += len(entries)
        stats[wing]["parsed"] += 1
        stats[wing]["rows"] += len(entries)

        if not entries:
            logging.info("No case entries found in %s %s (empty, scanned, or an unrecognized layout) — skipping", wing, fname)
            continue

        results = match_people(entries, people, fname, titles)
        stats[wing]["matches"] += len(results)
        logging.info("%s %s: %d case row(s) read, %d potential match(es)", wing, fname, len(entries), len(results))
        new_results_total.extend(results)

    for wing, st in stats.items():
        logging.info("%s: %d PDF(s), %d parsed, %d case row(s) read, %d match(es)",
                     wing, st["pdfs"], st["parsed"], st["rows"], st["matches"])

    if wanted and len(download_errors) == len(wanted):
        if not all(is_transient(e) for e in download_errors):
            raise RunProblem("downloads_failed", f"None of the {len(wanted)} cause list PDFs could be downloaded: {download_errors[0]}")
        logging.warning("Every PDF download failed (site unreachable), keeping the last good data")
        if not dry_run:
            refresh_board_and_dashboard(session, matches, people_label)
            write_status(False, RunProblem("site_unreachable", f"The cause list PDFs couldn't be downloaded: {download_errors[0]}"))
        return
    if parsed >= 2 and rows_read == 0:
        raise RunProblem("nothing_parsed", f"Read {parsed} cause list PDFs but found no case rows in any of them; "
                                           "the PDF layout may have changed.")

    if dry_run:
        logging.info("Dry run — nothing saved. Would have added up to %d match(es).", len(new_results_total))
        return

    pruned = prune_titles(matches, titles)
    if pruned:
        logging.info("Removed %d case(s) found only by searches that have since been removed", pruned)
    # cases deleted for good from the dashboard are never saved again
    deleted = deletions.load()
    blocked = [r for r in new_results_total if deletions.row_blocked(r, deleted)]
    if blocked:
        logging.info("Skipped %d listing(s) of cases you deleted", len(blocked))
        new_results_total = [r for r in new_results_total if not deletions.row_blocked(r, deleted)]
    matches = [r for r in matches if not deletions.row_blocked(r, deleted)]
    matches, added = merge_matches(matches, new_results_total)
    save_json(DATA_FILE, matches)
    save_json(MANIFEST_FILE, manifest)
    refresh_board_and_dashboard(session, matches, people_label)
    write_status(True, warnings=warnings)

    logging.info("Added %d new match(es). Total saved: %d. Dashboard: %s", added, len(matches), DASHBOARD_FILE)
    for r in new_results_total:
        logging.info(
            "  -> [%s] %s | %s | Court %s | Sr %s | %s",
            r.get("person") or ("search: " + ", ".join(r.get("titles", []))), r.get("date"), r.get("wing"),
            r.get("court"), r.get("sr"), r.get("caseNo"),
        )


def rerender_dashboard():
    """Rebuilds the dashboard from the saved data, without reading the cause
    lists or the live board (used after deletions.py removes cases)."""
    people_label = ", ".join(p["person"] for p in build_people(load_config()))
    html = render_dashboard(load_json(DATA_FILE, []), people_label,
                            source_note="updated " + datetime.now().strftime("%d %b %Y, %I:%M %p"),
                            board=load_json(DISPLAY_BOARD_FILE, None))
    with open(DASHBOARD_FILE, "w", encoding="utf-8") as f:
        f.write(html)


def refresh_board_and_dashboard(session, matches, people_label):
    board = None
    try:
        logging.info("Fetching live display board")
        board = fetch_display_board(session, HEADERS)
        save_json(DISPLAY_BOARD_FILE, board)
        logging.info("Display board: %s", json.dumps(board))
    except Exception as e:
        logging.warning("Could not fetch the live display board (non-fatal): %s", e)
        board = load_json(DISPLAY_BOARD_FILE, None)  # fall back to last-known state if we have one

    dashboard_html = render_dashboard(
        matches,
        people_label,
        source_note="last checked " + datetime.now().strftime("%d %b %Y, %I:%M %p"),
        board=board,
    )
    with open(DASHBOARD_FILE, "w", encoding="utf-8") as f:
        f.write(dashboard_html)


def main(argv=None):
    """Exit code 0: data is current, or the site was only unreachable
    (handled: last good data kept, next run retries). 1: something
    unexpected that needs fixing (the auto-fix workflow picks these up)."""
    parser = argparse.ArgumentParser(description="Check the J&K High Court cause lists (Srinagar, Jammu, Ladakh) for your cases.")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and parse but don't save or update the dashboard")
    args = parser.parse_args(argv)
    try:
        run(dry_run=args.dry_run)
    except RunProblem as p:
        logging.error("%s", p.message)
        if not args.dry_run:
            write_status(False, p)
        return 1
    except Exception as e:
        logging.exception("Unexpected error")
        if not args.dry_run:
            write_status(False, RunProblem("crash", f"{type(e).__name__}: {e}"))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
