"""
Cases and orders deleted from the dashboard.

The dashboard writes deleted.json (with the signed-in GitHub user's token):

  {"cases":  {"<case id>": {"keys": [...], "label", "wing", "deleted_at", "purge"}},
   "orders": {"<index key>#<token>": {"case", "token", "no", "date", "label", "deleted_at", "purge"}},
   "purged_cases":  ["<case key>", ...],
   "purged_orders": {"<index key>": ["<token>", ...]}}

"cases" and "orders" are the Recently deleted list: hidden on the dashboard,
restorable, and kept on disk. `python deletions.py` (the "Apply deletions"
workflow) removes for good whatever has been there KEEP_DAYS days or is
marked "purge" (Delete forever): a case's cause-list rows (cases_auto.json),
its orders and their PDF/text files; an order's record and files. What's
removed is remembered in purged_cases / purged_orders so the watchers never
add it back: a deleted case stays deleted even if it's listed again.

Case keys are the dashboard's (caseKey() / caseLinkKeys() in
dashboard_template.py): "WPC1/2026", "CAVEAT12/2026", "name:ALPHAVSSTATE",
with "JAMMU:" / "LADAKH:" in front outside Srinagar.
"""
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DELETED_FILE = os.path.join(HERE, "deleted.json")
CASES_FILE = os.path.join(HERE, "cases_auto.json")
INDEX_FILE = os.path.join(HERE, "orders_index.json")
LATEST_FILE = os.path.join(HERE, "latest_orders.json")
KEEP_DAYS = 30

log = logging.getLogger("deletions")

_CASE_RE = re.compile(r"([A-Za-z][A-Za-z.]*(?:\([A-Za-z]+\))?)[\s-]*(\d+)\s*/\s*(\d{4})")
_CAVEAT_RE = re.compile(r"caveat\s*(\d+)\s*/\s*(\d{4})", re.I)


def case_key(case_no):
    """caseKey() in the dashboard: the first main case number, outside round
    brackets, ignoring [related lower-court cases]."""
    s = re.sub(r"\[[^\]]*\]", " ", str(case_no or ""))
    for m in _CASE_RE.finditer(s):
        before = s[:m.start()]
        if before.count("(") > before.count(")"):
            continue
        return re.sub(r"[^A-Z]", "", m.group(1).upper()) + str(int(m.group(2))) + "/" + m.group(3)
    return None


def wing_key(key, wing):
    if not key:
        return key
    return key if not wing or wing == "Srinagar" else wing.upper() + ":" + key


def link_keys(row):
    """caseLinkKeys() in the dashboard: every key that ties a cause-list row
    to its case."""
    wing = row.get("wing") or "Srinagar"
    k = case_key(row.get("caseNo")) or ("name:" + re.sub(r"[^A-Z]", "", str(row.get("caseName") or "").upper()))
    s = re.sub(r"\[[^\]]*\]", " ", str(row.get("caseNo") or ""))
    caveats = ["CAVEAT%d/%s" % (int(n), y) for n, y in _CAVEAT_RE.findall(s)]
    return [wing_key(x, wing) for x in [k] + caveats]


def index_case_key(index_key, wing):
    """The dashboard key of an orders_index.json case ("WP(C) 1/2026 [Jammu]")."""
    return wing_key(case_key(index_key), wing or "Srinagar")


def load(path=None):
    try:
        with open(path or DELETED_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        d = {}
    d = d if isinstance(d, dict) else {}
    for k, empty in (("cases", {}), ("orders", {}), ("purged_cases", []), ("purged_orders", {})):
        if not isinstance(d.get(k), type(empty)):
            d[k] = empty
    return d


def deleted_case_keys(d, include_recent=True):
    keys = set(d.get("purged_cases", []))
    if include_recent:
        for c in d.get("cases", {}).values():
            keys.update(c.get("keys") or [])
    return keys


def row_blocked(row, d):
    """A cause-list row of a case deleted for good: never saved again."""
    purged = set(d.get("purged_cases", []))
    return bool(purged) and any(k in purged for k in link_keys(row))


def skip_tokens(d, index_key):
    """Order tokens of a case never to download: removed for good, or in
    Recently deleted (those are still in orders_index.json anyway)."""
    toks = set(d.get("purged_orders", {}).get(index_key, []))
    toks.update(o.get("token") for o in d.get("orders", {}).values() if o.get("case") == index_key)
    return toks


def deleted_order_tokens(d):
    """{index key: {tokens}} in Recently deleted."""
    out = {}
    for o in d.get("orders", {}).values():
        out.setdefault(o.get("case"), set()).add(o.get("token"))
    return out


def _due(item, now):
    if item.get("purge"):
        return True
    try:
        at = datetime.fromisoformat(str(item.get("deleted_at")).replace("Z", "+00:00"))
    except ValueError:
        return False
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return now - at >= timedelta(days=KEEP_DAYS)


def _remove_files(order, here):
    n = 0
    for rel in (order.get("pdf"), order.get("text")):
        if not rel:
            continue
        try:
            os.remove(os.path.join(here, rel))
            n += 1
        except FileNotFoundError:
            pass
        except OSError as e:
            log.warning("could not delete %s: %s", rel, e)
    return n


def _load_json(path, empty):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return empty


def _save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def purge(now=None, here=None):
    """Removes for good everything due in deleted.json. Returns a summary
    dict; files are only written when something changed."""
    import orders_watcher as ow  # heavy imports; only needed here

    here = here or HERE
    now = now or datetime.now(timezone.utc)
    dpath = os.path.join(here, "deleted.json")
    d = load(dpath)
    rows = _load_json(os.path.join(here, "cases_auto.json"), [])
    index = _load_json(os.path.join(here, "orders_index.json"), {})
    cases = index.get("cases", {})
    latest = _load_json(os.path.join(here, "latest_orders.json"), {})
    out = {"cases": 0, "rows": 0, "orders": 0, "files": 0}
    touched = set()   # index keys whose latest order may have changed

    # -- cases --
    due = {cid: c for cid, c in d["cases"].items() if _due(c, now)}
    if due:
        keys = set().union(*(set(c.get("keys") or []) for c in due.values()))
        gone = [r for r in rows if any(k in keys for k in link_keys(r))]
        kept = [r for r in rows if not any(k in keys for k in link_keys(r))]
        # only the case itself: cases listed with it as connected matters keep
        # their orders (they can be deleted on their own from Court orders)
        drop = {k for k in cases if index_case_key(k, cases[k].get("wing")) in keys}
        for k in sorted(drop):
            for o in cases[k].get("orders", []):
                out["files"] += _remove_files(o, here)
            out["orders"] += sum(1 for o in cases[k].get("orders", []) if not o.get("duplicate_of"))
            del cases[k]
            latest.pop(k, None)
            for oid in [oid for oid, o in d["orders"].items() if o.get("case") == k]:
                del d["orders"][oid]
        rows[:] = kept
        out["rows"] = len(gone)
        out["cases"] = len(due)
        d["purged_cases"] = sorted(set(d["purged_cases"]) | keys)
        for cid in due:
            del d["cases"][cid]
            log.info("Deleted case %s for good (%s)", cid, due[cid].get("label", ""))

    # -- orders --
    done = 0
    for oid, item in list(d["orders"].items()):
        if not _due(item, now):
            continue
        done += 1
        k, tok = item.get("case"), item.get("token")
        entry = cases.get(k)
        toks = {tok}
        if entry:
            target = next((o for o in entry.get("orders", []) if o.get("token") == tok), None)
            if target:
                # its re-upload records go with it, or they'd be downloaded again as new
                stubs = [o for o in entry["orders"] if o.get("duplicate_of") and o["duplicate_of"] == target.get("no")
                         and not target.get("duplicate_of")]
                toks |= {o.get("token") for o in stubs}
                out["files"] += _remove_files(target, here)
                out["orders"] += 0 if target.get("duplicate_of") else 1
                entry["orders"] = [o for o in entry["orders"] if o.get("token") not in toks]
                touched.add(k)
        po = d["purged_orders"].setdefault(k, [])
        po.extend(t for t in toks if t and t not in po)
        del d["orders"][oid]
        log.info("Deleted order %s of %s for good", item.get("no"), k)

    if not due and not done:
        return out

    # latest order of each changed case, leaving out what's still in Recently deleted
    recent = deleted_order_tokens(d)
    for k in touched:
        if k in cases:
            entry = dict(cases[k], orders=[o for o in cases[k].get("orders", []) if o.get("token") not in recent.get(k, set())])
            fresh = ow.latest_orders({k: entry})
            if k in fresh:
                latest[k] = fresh[k]
            else:
                latest.pop(k, None)
    _save_json(os.path.join(here, "orders_index.json"), index)
    _save_json(os.path.join(here, "latest_orders.json"), latest)
    _save_json(dpath, d)
    if due:
        _save_json(os.path.join(here, "cases_auto.json"), rows)
        out["dashboard"] = True
    return out


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout)])
    out = purge()
    log.info("Removed for good: %d cases (%d cause-list rows), %d orders, %d files",
             out["cases"], out["rows"], out["orders"], out["files"])
    if out.get("dashboard"):
        import causelist_watcher as cw
        cw.rerender_dashboard()
    return 0


if __name__ == "__main__":
    sys.exit(main())
