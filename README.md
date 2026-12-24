# My Causelist Watcher

Automatically checks the J&K High Court cause list pages for the Srinagar
Wing (https://jkhighcourt.nic.in/causelistk.php), Jammu Wing (causelistj.php)
and Ladakh Bench (causelistl.php), downloads the day-wise / entire /
supplementary / registrar PDFs, searches them for your name, and keeps a
running local file (`cases_auto.json`, each case tagged with its wing) plus a
viewable dashboard (`causelist_dashboard.html`) with a calendar of your
listing dates.

On GitHub Actions it runs every day at about 11:00 am, 6:00 pm and 11:30 pm
IST (`.github/workflows/watch.yml`); GitHub may start a run a few minutes late.

This runs on **your own computer or a free GitHub Actions schedule** — not
inside Claude — because Claude itself currently cannot fetch PDFs from this
particular site (tested directly; the site's HTML pages load fine but PDF
requests get blocked, most likely by bot-protection on their server). A
plain script using your normal internet connection doesn't hit that wall.

## 1. One-time setup

You need Python 3.9+ installed.

```bash
pip install -r requirements.txt
cp config.example.json config.json
```

Edit `config.json` with the name(s) to track, in one of two formats:

**Tracking one person** (with optional alternate spellings as `aliases`):
```json
{
  "name": "Mohd Ashraf Wani",
  "aliases": ["Ashraf Wani", "M.A. Wani"],
  "list_types": ["daywise", "supplementary", "entire", "registrar"]
}
```

**Tracking two or more advocates** — use `people` instead of `name`/`aliases`.
Each match gets tagged with which advocate it belongs to, so the dashboard
can show/filter cases per person instead of lumping everyone together
(this is the format `config.example.json` ships with):
```json
{
  "people": [
    { "name": "Bilal Nazir", "aliases": ["Adv. Bilal Nazir", "B. Nazir"] },
    { "name": "Tanveer Ahmad", "aliases": [] },
    { "name": "Sameer Kaul", "aliases": ["S. Kaul"] }
  ],
  "list_types": ["daywise", "supplementary", "entire", "registrar"]
}
```
Add as many entries to `people` as you need — three, five, however many.
Every docket card in the dashboard shows an "Advocate" field, and the
"All cases" tab gets a filter bar to view one person's cases at a time
once there's more than one person being tracked.

`list_types` controls which PDFs get checked each run — drop any you don't
need (e.g. `"list_types": ["daywise"]` to skip the entire/registrar lists
and go faster). It works the same in both formats above.

## 2. Run it

```bash
python causelist_watcher.py
```

First run creates `cases_auto.json` (your saved matches) and
`causelist_dashboard.html` — open this in any browser (double-click it,
no internet needed to view it). The dashboard has:

- A **sticky "Today's Board"** panel (top-right on a desktop screen, a
  banner at the top on tablet/phone widths) listing today's hearings by
  Sr. No. and Court No. It's ordered by serial number within each court —
  that's usually also the hearing order, but there's no live "now calling"
  feed publicly available for this court, so treat it as a schedule, not
  a real-time queue.
- **Stat cards** — today's count, next 7 days, next hearing date, total tracked.
- A **calendar** — click any highlighted date to see that day's cases.
- An **Upcoming agenda** panel that groups your next hearings by date.
- A **sortable, searchable table** of every case ever found — click any
  column header to sort by it (Date, Court No, Sr No, Case No, Case Name,
  Advocate, Bench).
- If `config.json` tracks more than one advocate, a **filter bar** lets
  you view one advocate's cases at a time everywhere on the page.

Run again any time; it only re-parses PDFs that actually changed since last
time, and never duplicates entries.

Use `python causelist_watcher.py --dry-run` to test without saving anything.

**If a run fails** with "Could not reach the causelist page" — the site may
be down, or (less likely for a real browser-like request, but possible) it's
blocking the request. The script logs this in `watcher.log` and exits
cleanly rather than crashing; just try again later, or fall back to
downloading that day's PDF by hand and using the "My Causelist Docket"
upload app instead.

## 3. Make it run automatically

Pick whichever fits you — both are genuinely automatic, the difference is
where it runs.

### Option A — Your own computer (simplest)

**Windows (Task Scheduler):**
1. Open Task Scheduler → Create Basic Task
2. Trigger: Daily (or a few times a day, on court days)
3. Action: Start a program
   - Program: `python.exe` (or `py.exe`) — full path if needed, e.g. `C:\Python311\python.exe`
   - Arguments: `causelist_watcher.py`
   - Start in: the folder where you put these files
4. Finish. Check `watcher.log` after it runs once to confirm it worked.

**macOS/Linux (cron):**
```bash
crontab -e
```
Add a line to run it, e.g. twice a day on weekdays:
```
0 9,15 * * 1-5 cd /path/to/this/folder && /usr/bin/python3 causelist_watcher.py >> cron.log 2>&1
```

Your computer needs to be on and online at that time for it to run.

### Option B — Free cloud automation (GitHub Actions), so it runs even if your PC is off

1. Create a free GitHub account if you don't have one, and a new **private**
   repository.
2. Push these files to it (including the `.github/workflows/watch.yml`
   file that's already included here) — **do not commit `config.json` to a
   public repo**; if you want the repo public, add `config.json` to a
   `.gitignore` and instead set your name/aliases as GitHub Actions
   "Repository secrets" and adjust the script to read from environment
   variables. For a private repo this isn't a concern.
3. The included workflow (`.github/workflows/watch.yml`) runs the script
   twice a day and commits the updated `causelist_dashboard.html` back to
   the repo automatically. Edit the `cron:` lines if you want a different
   schedule.
4. To actually *view* the dashboard from your phone or computer: enable
   **GitHub Pages** for the repo (Settings → Pages → deploy from the branch,
   `/` root), then bookmark
   `https://<your-username>.github.io/<repo-name>/causelist_dashboard.html`.
   It'll reflect whatever the last automated run found.

## 4. Viewing it on iPad

The dashboard itself is fully responsive — open it in Safari on an iPad and
the sticky corner widget automatically becomes a full-width banner at the
top instead of a floating box, and the layout stacks into a single column.

The catch: an iPad can't run the Python script (it needs a real computer,
or GitHub Actions, to fetch and parse the PDFs). So to view it on iPad:

- **Best option** — set up GitHub Actions + Pages (Option B above). You get
  a normal `https://` URL that stays up to date on its own; just open it in
  Safari and optionally "Add to Home Screen" so it behaves like an app icon.
- **Manual option** — after running the script on your computer, AirDrop or
  email yourself the `causelist_dashboard.html` file and open it in Safari.
  This snapshot won't update on its own; you'd redo this each time you want
  fresh data.

## Searching by case title

The **Search** box next to *Fetch cases* finds cases by title or party name
(e.g. `Abdul Rashid Sofi`) in the same High Court cause list PDFs the watcher
already reads — no eCourts / CAPTCHA involved. It needs the same GitHub
sign-in as Fetch:

1. The term is saved to `title_watches.json` in this repo (written from your
   browser with your GitHub sign-in, like next hearing dates).
2. A fetch is started straight away. The watcher checks the title of *every*
   case in every cause list it downloads against the saved terms (whole
   words, case and punctuation ignored), as well as your advocates from
   `config.json`.
3. When the run finishes (a minute or two) the hits appear in the usual
   cards and table, tagged *Search: …* and filterable by that chip. Each
   saved case records how it was found in `matchedBy`
   (`"advocate"` and/or `"search"`).

Only lists currently published on the site are searched, so a search with no
hits stays saved and is re-checked on every fetch. Removing a saved search
(the × on it) drops the cases it alone found at the next fetch.

## Court orders

`orders_watcher.py` downloads the orders for every case in `cases_auto.json`
from eCourts (hcservices.ecourts.gov.in, Srinagar Wing). It never changes
`cases_auto.json`.

1. **Linking (once per case).** Each case is looked up once with eCourts'
   Case Status → Case Number search to get its CNR. That search is behind
   a captcha, which is read automatically by the ONNX model from
   [Prakash-Bandapalli/Captcha_Solver](https://github.com/Prakash-Bandapalli/Captcha_Solver)
   (`captcha_solver.py`). That repo has no licence, so the ~95 MB model isn't
   kept here: it's downloaded at a pinned commit on first use, checked
   against a SHA-256, and cached in `models/`. A case that isn't on eCourts
   yet is tried again every 14 days.
2. **Checking (every run, no captcha).** For each linked case it reads the
   case history and downloads any order not seen before. An identical PDF
   uploaded again (same SHA-256) isn't stored twice.
3. **Text.** The full text of every order is saved next to its PDF. Scanned
   pages are OCR'd when Tesseract is installed (it is in GitHub Actions).

Run it:

```
python orders_watcher.py                          # all cases
python orders_watcher.py --case "WP(C) 1394/2024" # one case
python orders_watcher.py --no-download            # just list what's new
python orders_watcher.py --manual-captcha         # type captchas yourself
```

The **Fetch new orders** button on the dashboard runs it on GitHub Actions
(`.github/workflows/orders.yml`). It also runs every evening, Mon–Sat. New
orders are marked NEW in the dashboard's Court orders card, which can search
case, party, judge, date and order text.

The dashboard's **All cases** table shows Date, Case (name, with the number
under it), Next Date of Hearing and Order. Cases listed today are pinned at
the top. The Order column shows the latest order's date and gist, with
"Full text" opening the whole order in the cell, its PDF, and "All N
orders" for the case's other orders. Its text comes from
`latest_orders.json`, which the order check writes on every run. Court, Sr
No, bench and advocate aren't columns, but the search box still searches
them (and the order text), and the advocate chips still filter the table.
Scanned orders with no text are flagged.

**Next date from orders.** `order_dates.py` reads the next-hearing date out
of each order ("List on 26.07.2024", "List again on 31st October, 2024", "Put
up again on…", "adjourned to…", and the other phrasings found in the real
orders). The latest order's date only fills an empty Next Date field and
isn't saved unless you edit it. If you've set a different date, the
dashboard asks "Order says next date is X, currently stored as Y. Update?"
and changes nothing unless you click Update. Keep is remembered for that
order.

If eCourts renumbers a case (e.g. an FAO converted to an RFA), add it to
`case_aliases.json` as `"old number": "new number"` so only the new number
is tracked.

Files: `orders/<case>/<NNN>_<date>.pdf` and `.txt`, `orders_index.json`
(every case's CNR and orders), `latest_orders.json` (each case's latest
order with its full text), `orders_status.json` (the last run, for the
dashboard), `orders.log`.

## Deleting cases and orders

On the dashboard (signed in with GitHub, as for next dates), tick cases in
**All cases**, or orders in **Court orders** or a case's orders panel, and
click **Delete selected**. **Select all** ticks everything currently listed.

- Deleted items move to **Recently deleted** at the bottom of the page. They
  are hidden everywhere and can be **restored** for 30 days.
- After 30 days, or straight away with **Delete forever**, they are removed for
  good: a case's cause-list rows and its orders' PDF and text files, or an
  order's files. Cases listed with it as connected matters keep their orders.
- A case deleted for good is never added back, even if it is listed again, and
  a deleted order is never downloaded again.

The list is kept in `deleted.json`. The removal is done by `deletions.py`, run
by the "Apply deletions" workflow (`.github/workflows/cleanup.yml`) when you
click Delete forever and every morning at 5:45 am IST.

## Notes on accuracy

Court No. / Sr. No. / Case No. are extracted heuristically from the text
layout of each PDF — this generally works well but formatting varies. Treat
`cases_auto.json` as a strong first draft; the dashboard shows you the raw
matched text snippet for each entry so you can sanity-check it against the
actual PDF if something looks off.

## Alerts (push notifications)

**Enable alerts** on the dashboard asks for notification permission, subscribes
that device to Web Push and saves the subscription to `push_subscriptions.json`
(same GitHub sign-in as Fetch). On iPad/iPhone this only works from the Home
Screen app, on iOS 16.4 or later.

Nothing sends pushes while the dashboard is closed yet. The sender will need
these GitHub Actions secrets: `VAPID_PRIVATE_KEY` (never commit it),
`VAPID_PUBLIC_KEY` (must match the one in `dashboard_template.py`) and
`VAPID_SUBJECT` (a contact, `mailto:you@example.com`). Changing the key pair
means every device has to turn alerts on again.

## Files

- `causelist_watcher.py` — the script you run
- `causelist_core.py` — parsing/URL logic (shared style with the browser-upload version)
- `dashboard_template.py` — generates `causelist_dashboard.html`
- `config.json` — your name/settings (create this from `config.example.json`)
- `cases_auto.json` — accumulated saved matches (created after first run)
- `title_watches.json` — case-title searches saved from the dashboard's Search box
- `push_subscriptions.json` — devices that turned on alerts (created by the first one)
- `sw.js` — service worker that shows push notifications
- `manifest.json` — tracks which PDFs were already processed (created after first run)
- `causelist_dashboard.html` — the viewable result (created/updated after each run)
- `watcher.log` — run history / errors
