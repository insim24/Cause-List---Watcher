"""Generates a static, self-contained HTML dashboard from the accumulated
matches JSON: stat cards, a month calendar, a day-by-day agenda panel that
updates on click, and a full searchable/filterable case list below.
Visually consistent with the manual-upload 'My Causelist Docket' artifact,
but read-only and pre-populated by the watcher script instead of by hand."""

import json
import html as _html
from datetime import datetime

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
<link rel="manifest" href="site.webmanifest?v=4" />
<link rel="icon" href="icon-32.png?v=4" sizes="32x32" type="image/png" />
<link rel="icon" href="icon-192.png?v=4" sizes="192x192" type="image/png" />
<link rel="apple-touch-icon" href="apple-touch-icon.png?v=4" />
<meta name="theme-color" content="#0B1319" />
<meta name="apple-mobile-web-app-capable" content="yes" />
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
<meta name="apple-mobile-web-app-title" content="Causelist" />
<title>My Causelist Docket</title>
<style>
  :root{{
    --ink-900:#0B1319;--ink-850:#0F1A22;--ink-800:#15222C;--ink-700:#1D2E3A;--ink-650:#243848;
    --line:#2E4353;--line-soft:#243848;
    --parchment:#EFE7D6;--parchment-dim:#93A0A6;--parchment-faint:#5C6B72;
    --seal:#C2503A;--seal-soft:rgba(194,80,58,0.14);--seal-line:rgba(194,80,58,0.45);
    --brass:#CBA135;--brass-soft:rgba(203,161,53,0.14);--brass-line:rgba(203,161,53,0.5);
    --shadow:0 10px 28px rgba(0,0,0,0.35);
    --font-serif:Georgia,'Iowan Old Style','Palatino Linotype','Book Antiqua',serif;
    --font-mono:ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace;
    --font-sans:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
  }}
  *{{box-sizing:border-box;}}
  html,body{{margin:0;padding:0;}}
  body{{
    background:
      radial-gradient(1100px 500px at 8% -8%, rgba(203,161,53,0.07), transparent 55%),
      radial-gradient(900px 500px at 100% 0%, rgba(194,80,58,0.05), transparent 50%),
      var(--ink-900);
    color:var(--parchment);font-family:var(--font-sans);-webkit-font-smoothing:antialiased;
    min-height:100vh;
  }}
  button{{font-family:inherit;}}
  .page{{max-width:1120px;margin:0 auto;padding:22px 24px 60px;}}

  /* ---- hero ---- */
  .hero{{display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:16px;
    padding-bottom:14px;border-bottom:1px solid var(--line);margin-bottom:16px;}}
  .hero-left{{display:flex;gap:16px;align-items:center;}}
  /* no z-index here: only the open panel (z 65) needs to sit above the Today's
     Board widget; the gear itself stays under the widget if it's dragged over it */
  .theme-picker{{position:relative;flex:none;}}
  .theme-gear-btn{{background:transparent;border:1px solid var(--line);
    color:var(--parchment-dim);width:32px;height:32px;border-radius:50%;cursor:pointer;
    font-size:15px;transition:.15s;}}
  .theme-gear-btn:hover{{border-color:var(--brass);color:var(--brass);}}
  .theme-panel{{position:absolute;top:40px;left:0;z-index:65;background:var(--ink-850);
    border:1px solid var(--line);border-radius:9px;box-shadow:var(--shadow);padding:8px;
    display:flex;flex-direction:column;gap:4px;min-width:190px;}}
  .theme-swatch-btn{{display:flex;align-items:center;gap:10px;background:transparent;
    border:1px solid transparent;border-radius:6px;padding:7px 9px;cursor:pointer;
    color:var(--parchment);font-size:12.5px;font-family:inherit;text-align:left;width:100%;transition:.12s;}}
  .theme-swatch-btn:hover{{background:var(--ink-700);}}
  .theme-swatch-btn.active{{border-color:var(--brass);background:var(--brass-soft);}}
  .theme-swatch-dot{{width:16px;height:16px;border-radius:50%;flex:none;border:1px solid rgba(255,255,255,0.15);}}
  .brand-logo{{display:block;height:96px;width:auto;flex:none;border-radius:10px;box-shadow:0 0 0 1px var(--brass-line);}}
  /* the firm's name leads; the app's name and the sync line sit under it */
  .firm-name{{font-family:var(--font-serif);color:var(--brass);font-size:30px;font-weight:700;line-height:1.1;margin:0 0 3px;letter-spacing:.3px;}}
  .seal{{width:54px;height:54px;border-radius:50%;border:1.5px solid var(--brass);
    display:flex;align-items:center;justify-content:center;font-family:var(--font-serif);
    font-size:32px;color:var(--brass);flex:none;box-shadow:0 0 0 4px var(--ink-900), 0 0 0 5px var(--brass-line);}}
  h1{{font-family:var(--font-serif);font-size:19px;margin:0 0 4px;letter-spacing:.2px;font-weight:600;}}
  .hero-sub{{margin:0;color:var(--parchment-dim);font-size:13px;}}
  .chip-row{{display:flex;gap:8px;flex-wrap:wrap;}}
  .chip-btn{{background:var(--ink-800);border:1px solid var(--line);color:var(--parchment-dim);
    padding:8px 15px;border-radius:999px;font-size:12.5px;cursor:pointer;transition:.15s;}}
  .chip-btn:hover{{color:var(--parchment);}}
  .chip-btn.active{{background:var(--brass-soft);border-color:var(--brass);color:var(--brass);font-weight:600;}}

  /* ---- fetch cases ---- */
  .fetch-row{{display:flex;align-items:center;gap:10px;margin-bottom:12px;flex-wrap:wrap;}}
  .fetch-btn{{background:var(--brass);color:var(--ink-900);border:none;font-weight:700;
    padding:8px 16px;border-radius:6px;cursor:pointer;font-size:12.5px;
    display:flex;align-items:center;gap:7px;transition:.15s;}}
  .fetch-btn:hover{{opacity:.85;}}
  .fetch-btn:disabled{{opacity:.55;cursor:default;}}
  .fetch-status{{font-size:12px;color:var(--parchment-dim);order:1;flex-basis:100%;}}
  .fetch-status:empty{{display:none;}}
  /* green pulled toward the theme's text colour: >= 5:1 on every theme */
  .fetch-status.ok{{color:#7FBF7F;color:color-mix(in srgb,#3D9A40 60%,var(--parchment));}}
  .fetch-status.err{{color:var(--seal);}}
  .fetch-status a{{color:inherit;text-decoration:underline;}}
  .fetch-manual-link{{font-size:11px;color:var(--parchment-faint);text-decoration:underline;cursor:pointer;}}

  /* ---- outcome of the last watcher run, when it wasn't a clean success ---- */
  .run-status{{margin:0 0 12px;padding:8px 12px;border-radius:6px;font-size:12px;line-height:1.5;
    background:var(--ink-800);border:1px solid var(--line);border-left:3px solid var(--brass);color:var(--parchment-dim);}}
  .run-status[hidden]{{display:none;}}
  .orders-note{{font-size:12px;color:var(--parchment-dim);margin:0 0 10px;line-height:1.5;}}
  .orders-note:empty{{display:none;}}
  .order-new{{display:inline-block;margin-left:6px;padding:0 6px;border-radius:4px;font-size:10px;font-weight:700;
    background:var(--brass);color:var(--ink-900);vertical-align:middle;}}
  .order-parties{{font-size:11px;color:var(--parchment-dim);}}
  .order-excerpt{{font-size:11px;color:var(--parchment-dim);margin-top:2px;}}
  .order-excerpt mark{{background:var(--brass);color:var(--ink-900);}}
  #ordersCard a{{color:var(--brass);}}
  #ordersMore[hidden]{{display:none;}}
  /* ---- select / delete (deleted.json) ---- */
  .sel-bar{{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 0 10px;font-size:12px;color:var(--parchment-dim);}}
  .sel-btn{{background:var(--ink-800);border:1px solid var(--line);color:var(--parchment);padding:5px 11px;border-radius:6px;
    font-size:12px;cursor:pointer;font-family:inherit;}}
  .sel-btn:hover{{border-color:var(--brass);}}
  .sel-btn.danger{{color:var(--seal);border-color:var(--seal);}}
  .sel-btn:disabled{{opacity:.45;cursor:default;border-color:var(--line);}}
  .sel-count:empty{{display:none;}}
  .sel-box{{width:15px;height:15px;margin:0 7px 0 0;vertical-align:-2px;accent-color:var(--brass);cursor:pointer;}}
  .del-note{{font-size:12px;color:var(--parchment-dim);margin:0 0 10px;line-height:1.5;}}
  .del-actions{{white-space:nowrap;}}
  #deletedCard[hidden]{{display:none;}}
  .clipped{{cursor:help;border-bottom:1px dotted var(--parchment-dim);}}
  .nd-prompt{{margin-top:6px;padding:6px 8px;border-left:3px solid var(--brass);background:var(--ink-700);
    font-size:11px;line-height:1.45;color:var(--parchment);max-width:260px;white-space:normal;}}
  .nd-prompt-btns{{display:flex;gap:6px;margin-top:5px;flex-wrap:wrap;}}
  tr.case-detail > td{{background:var(--ink-850);padding:0 10px 14px;}}
  table.case-table tr.case-detail:hover td{{background:var(--ink-850);}}
  .cd-box{{border:1px solid var(--line);border-radius:8px;padding:12px 14px;background:var(--ink-800);
    position:sticky;left:0;box-sizing:border-box;}}   /* max-width set to the visible width by fitCaseDetails() */
  .cd-head{{margin-bottom:8px;}}
  .cd-title{{font-weight:700;color:var(--parchment);font-size:14px;line-height:1.4;}}
  .cd-meta{{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:12px;color:var(--parchment-dim);margin-top:3px;}}
  .cd-meta b{{color:var(--parchment);}}
  table.cd-orders{{width:100%;border-collapse:collapse;font-size:12px;min-width:520px;}}
  table.cd-orders th{{text-align:left;font-size:10px;letter-spacing:.6px;text-transform:uppercase;color:var(--parchment-dim);
    padding:6px 8px;border-bottom:1px solid var(--line);}}
  table.cd-orders td{{padding:6px 8px;border-bottom:1px solid var(--line-soft);vertical-align:top;}}
  .cd-pdf{{color:var(--brass);font-weight:600;}}
  .cd-flag{{display:inline-block;font-size:11px;color:var(--seal);font-weight:600;}}
  .cd-flag-block{{display:block;margin:6px 0;}}
  .cd-flag a{{color:inherit;}}
  .cd-last-head{{margin:14px 0 6px;font-size:13px;color:var(--parchment);}}
  .cd-last-text{{white-space:pre-wrap;font-size:12px;line-height:1.55;color:var(--parchment);max-height:360px;overflow:auto;
    padding:10px 12px;border:1px solid var(--line-soft);border-radius:6px;background:var(--ink-850);}}
  .run-status.err{{border-left-color:var(--seal);}}
  .run-status a{{color:var(--brass);}}

  /* ---- search the cause lists by case title (saved searches) ---- */
  .title-search{{display:flex;align-items:center;gap:6px;margin:0;flex:0 1 310px;min-width:0;}}
  .title-search input{{background:var(--ink-800);border:1px solid var(--line);color:var(--parchment);
    border-radius:6px;padding:7px 10px;font-size:12.5px;flex:1 1 auto;width:0;min-width:0;font-family:inherit;}}
  .title-search .fetch-btn{{flex-shrink:0;}}
  .title-search input::placeholder{{color:var(--parchment-faint);}}
  .title-search input:focus{{outline:none;border-color:var(--brass);}}
  .title-watch-row{{margin:-2px 0 12px;}}
  .title-watch-row[hidden]{{display:none;}}
  /* the popover itself is the .adv-filter dropdown; these are its rows */
  #watchPop{{width:max-content;max-width:min(340px,calc(100vw - 48px));}}
  .title-watch{{display:flex;align-items:center;justify-content:space-between;gap:9px;padding:4px 4px 4px 9px;border-radius:5px;
    font-size:12.5px;color:var(--parchment);}}
  .title-watch:hover{{background:var(--ink-700);}}
  .title-watch span{{min-width:0;overflow-wrap:anywhere;}}
  .title-watch button{{background:none;border:none;color:var(--parchment-dim);cursor:pointer;font-size:16px;line-height:1;
    width:28px;height:28px;flex:none;padding:0;border-radius:50%;}}
  .title-watch button:hover,.title-watch button:focus-visible{{background:var(--brass-soft);color:var(--brass);outline:none;}}
  .title-watch-note{{font-size:11px;line-height:1.4;color:var(--parchment-faint);padding:4px 9px 5px;}}
  /* which wing/bench a case is listed in: court numbers repeat across them */
  .wing-tag{{display:inline-block;font-family:var(--font-mono);font-size:9.5px;letter-spacing:.5px;text-transform:uppercase;
    padding:1px 6px;border-radius:4px;border:1px solid var(--line);color:var(--parchment-dim);background:var(--ink-700);
    vertical-align:middle;white-space:nowrap;margin-right:6px;}}
  .case-wing{{margin-top:4px;}}
  .found-by{{display:inline-block;font-family:var(--font-mono);font-size:9.5px;letter-spacing:.5px;text-transform:uppercase;
    padding:1px 6px;border-radius:4px;border:1px solid var(--brass-line);color:var(--brass);background:var(--brass-soft);
    vertical-align:middle;white-space:nowrap;}}

  /* ---- case reminders ---- */
  .reminder-row{{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-left:auto;}}
  .reminder-btn{{background:var(--brass);color:var(--ink-900);border:none;font-weight:700;
    padding:8px 16px;border-radius:6px;cursor:pointer;font-size:12.5px;transition:.15s;}}
  .reminder-btn:hover{{opacity:.85;}}
  .reminder-btn:disabled{{opacity:.55;cursor:default;}}
  .reminder-note{{font-size:11.5px;color:var(--parchment-faint);}}
  .reminder-toasts{{position:fixed;bottom:18px;right:18px;z-index:9999;
    display:flex;flex-direction:column;gap:10px;max-width:340px;}}
  .reminder-toast{{position:relative;background:var(--ink-800);border:1px solid var(--brass-line);
    border-radius:8px;padding:12px 34px 12px 14px;box-shadow:var(--shadow);animation:reminderIn .2s ease-out;}}
  .reminder-toast.now{{border-color:var(--seal-line);}}
  .reminder-toast h4{{margin:0 0 4px;font-family:var(--font-serif);font-size:13.5px;color:var(--brass);}}
  .reminder-toast.now h4{{color:var(--seal);}}
  .reminder-toast p{{margin:0;font-size:12px;line-height:1.4;color:var(--parchment-dim);}}
  .reminder-toast .rt-close{{position:absolute;top:6px;right:8px;background:none;border:none;
    color:var(--parchment-faint);font-size:15px;cursor:pointer;line-height:1;padding:4px;}}
  .reminder-toast .rt-close:hover{{color:var(--parchment);}}
  @keyframes reminderIn{{from{{opacity:0;transform:translateY(8px);}}to{{opacity:1;transform:translateY(0);}}}}

  /* ---- stat cards ---- */
  .stats-row{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:14px;}}
  .stat-card{{background:var(--ink-800);border:1px solid var(--line);border-radius:9px;
    padding:12px 16px;box-shadow:var(--shadow);position:relative;overflow:hidden;}}
  .stat-card::before{{content:'';position:absolute;top:0;left:0;right:0;height:3px;background:var(--brass);}}
  .stat-card.hot::before{{background:var(--seal);}}
  .stat-num{{font-family:var(--font-serif);font-size:24px;color:var(--parchment);line-height:1;margin-bottom:6px;font-weight:700;}}
  .stat-num.hot{{color:var(--seal);}}
  .stat-label{{font-family:var(--font-mono);font-size:10px;letter-spacing:1.2px;text-transform:uppercase;color:var(--parchment-faint);}}
  .stat-sub{{font-size:11.5px;color:var(--brass);margin-top:5px;}}

  /* ---- main grid: calendar + agenda ---- */
  /* calendar (and Upcoming, when shown) in a narrow column; All cases fills the rest */
  .main-grid{{display:grid;grid-template-columns:minmax(270px,310px) minmax(0,1fr);gap:16px;margin-bottom:16px;align-items:start;}}
  .side-col{{display:flex;flex-direction:column;gap:16px;min-width:0;position:sticky;top:12px;max-height:calc(100vh - 24px);overflow:auto;}}
  .side-col .card{{padding:14px;}}
  .side-col .cal-grid{{gap:4px;}}
  .side-col .cal-cell{{font-size:12px;}}
  .side-col .stamp{{width:14px;height:14px;font-size:8.5px;top:1px;right:1px;}}
  .side-col .stamp.order{{left:1px;right:auto;}}
  .side-col .docket-meta{{gap:8px 14px;font-size:11.5px;}}
  .main-col{{min-width:0;}}
  #agendaCard.collapsed{{display:none;}}
  /* the optional panels, as one set */
  .panel-bar{{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:14px;}}
  .panel-bar-label{{font-family:var(--font-mono);font-size:10px;letter-spacing:.6px;text-transform:uppercase;color:var(--parchment-faint);margin-right:2px;}}
  .panel-btn[aria-expanded="true"]{{background:var(--brass-soft);}}
  .panel-btn .pb-mark{{display:inline-block;width:8px;height:8px;border-radius:50%;border:1px solid var(--brass);margin-right:7px;vertical-align:0;}}
  .panel-btn[aria-expanded="true"] .pb-mark{{background:var(--brass);}}
  .panel-hide{{background:none;border:none;color:var(--parchment-faint);cursor:pointer;font-size:15px;line-height:1;padding:2px 6px;border-radius:4px;}}
  .panel-hide:hover,.panel-hide:focus-visible{{color:var(--parchment);background:var(--ink-700);outline:none;}}
  #ordersCard{{margin-bottom:16px;}}
  #ordersCard[hidden]{{display:none;}}
  .card{{background:var(--ink-800);border:1px solid var(--line);border-radius:9px;padding:16px;box-shadow:var(--shadow);}}
  .card h2{{font-family:var(--font-serif);font-size:17px;margin:0;}}

  .cal-nav{{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;}}
  .cal-nav button{{background:transparent;border:1px solid var(--line);color:var(--parchment);
    width:30px;height:30px;border-radius:50%;cursor:pointer;font-size:15px;transition:.15s;}}
  .cal-nav button:hover{{border-color:var(--brass);color:var(--brass);}}
  .cal-nav h3{{font-family:var(--font-serif);font-size:16.5px;margin:0;}}
  .cal-grid{{display:grid;grid-template-columns:repeat(7,1fr);gap:6px;}}
  .cal-dow{{text-align:center;font-size:10px;color:var(--parchment-faint);font-family:var(--font-mono);padding-bottom:5px;letter-spacing:.5px;}}
  .cal-cell{{aspect-ratio:1;border:1px solid var(--line);border-radius:6px;display:flex;
    align-items:center;justify-content:center;font-size:13px;background:var(--ink-700);
    position:relative;transition:.13s;}}
  .cal-cell.empty{{border:none;background:transparent;}}
  .cal-cell.has-case{{cursor:pointer;border-color:var(--seal-line);}}
  .cal-cell.has-case:hover{{background:var(--seal-soft);transform:translateY(-1px);}}
  .cal-cell.today{{outline:1.5px solid var(--brass);outline-offset:-1px;}}
  /* a next hearing date known only from the last order, not yet on a cause list */
  .cal-cell.has-order-date{{cursor:pointer;border-style:dashed;border-color:var(--brass);}}
  .cal-cell.has-order-date:hover{{background:var(--brass-soft);transform:translateY(-1px);}}
  .stamp.order{{right:auto;left:2px;background:transparent;color:var(--brass);border:1px solid var(--brass);box-shadow:none;}}
  .cal-legend{{display:flex;gap:16px;flex-wrap:wrap;font-size:11px;color:var(--parchment-dim);margin-top:12px;}}
  .cal-legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:-1px;}}
  .cal-legend .lg-list{{background:var(--seal);}}
  .cal-legend .lg-order{{border:1px solid var(--brass);}}
  .order-date-note{{font-size:11.5px;color:var(--brass);margin:0 0 6px;}}
  .cal-cell.selected{{background:var(--brass-soft);border-color:var(--brass);}}
  .stamp{{position:absolute;top:2px;right:2px;background:var(--seal);color:#F5F0E6;
    font-family:var(--font-mono);font-size:9px;border-radius:50%;width:15px;height:15px;
    display:flex;align-items:center;justify-content:center;box-shadow:0 1px 3px rgba(0,0,0,.4);}}
  .link-btn{{background:transparent;border:none;color:var(--brass);font-size:12.5px;cursor:pointer;
    margin-top:14px;padding:0;font-family:inherit;}}
  .link-btn:hover{{text-decoration:underline;}}

  .agenda-head{{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:6px;}}
  .agenda-head-right{{display:flex;align-items:center;gap:6px;}}
  .collapsible-head{{cursor:pointer;user-select:none;}}
  .panel-toggle{{line-height:1;}}
  /* labelled show/hide buttons (Display Board, Upcoming Cases) */
  .panel-btn{{background:var(--ink-800);border:1px solid var(--brass);color:var(--brass);padding:6px 13px;border-radius:6px;
    font-size:12.5px;font-weight:600;cursor:pointer;font-family:inherit;}}
  .panel-btn:hover{{background:var(--brass-soft);}}
  .board-toggle-row{{display:inline-flex;}}
  .board-toggle-row[hidden]{{display:none;}}
  /* advocate filter: multi-select dropdown */
  /* own line under the title, left: the floating Today's Board covers the hero's right side */
  #personChips{{flex-basis:100%;gap:8px;}}
  .adv-filter{{position:relative;display:inline-block;}}
  .adv-btn{{background:var(--ink-800);border:1px solid var(--line);color:var(--parchment);padding:8px 14px;border-radius:999px;
    font-size:12.5px;cursor:pointer;font-family:inherit;display:flex;align-items:center;gap:8px;}}
  .adv-btn:hover,.adv-btn[aria-expanded="true"]{{border-color:var(--brass);}}
  .adv-btn b{{color:var(--brass);font-weight:600;}}
  .adv-cap{{color:var(--parchment-dim);}}
  .adv-caret{{color:var(--parchment-dim);font-size:10px;}}
  .adv-pop{{position:absolute;z-index:60;top:calc(100% + 6px);left:0;min-width:250px;max-height:340px;overflow:auto;
    background:var(--ink-800);border:1px solid var(--line);border-radius:8px;padding:6px;box-shadow:0 10px 28px rgba(0,0,0,.4);}}
  .adv-pop[hidden]{{display:none;}}
  .adv-opt{{display:flex;align-items:center;gap:9px;padding:7px 9px;border-radius:5px;font-size:12.5px;color:var(--parchment);cursor:pointer;}}
  .adv-opt:hover{{background:var(--ink-700);}}
  .adv-opt input{{accent-color:var(--brass);width:15px;height:15px;margin:0;}}
  .adv-sep{{border-top:1px solid var(--line-soft);margin:4px 2px;}}
  #agendaCard.collapsed #agendaBody{{display:none;}}
  #agendaCard.collapsed .agenda-head{{margin-bottom:0;}}
  .wing-card.collapsed .wing-body{{display:none;}}
  .wing-card.collapsed h3{{margin-bottom:0;}}
  .wing-card h3 .panel-toggle{{margin-left:auto;}}
  .agenda-day-group{{margin-bottom:18px;}}
  .agenda-day-group:last-child{{margin-bottom:0;}}
  .agenda-day-label{{font-family:var(--font-mono);font-size:11px;letter-spacing:1px;text-transform:uppercase;
    color:var(--brass);margin-bottom:9px;padding-bottom:5px;border-bottom:1px dashed var(--line);
    display:flex;justify-content:space-between;}}
  .agenda-day-label .away{{color:var(--parchment-faint);text-transform:none;letter-spacing:0;font-size:11px;}}

  /* ---- docket cards (a single case entry) ---- */
  .docket{{background:var(--ink-700);border:1px solid var(--line);border-radius:6px;padding:13px 15px;
    margin-bottom:10px;border-top:3px double var(--brass);transition:.15s;}}
  .docket:last-child{{margin-bottom:0;}}
  .docket:hover{{transform:translateY(-1px);box-shadow:0 6px 16px rgba(0,0,0,.32);}}
  .docket-meta{{display:flex;flex-wrap:wrap;gap:16px 20px;margin-bottom:9px;font-family:var(--font-mono);font-size:12.5px;}}
  .docket-meta div span{{display:block;font-size:9.5px;color:var(--brass);text-transform:uppercase;letter-spacing:1px;margin-bottom:2px;}}
  .snippet{{background:var(--ink-850);border:1px solid var(--line);border-radius:4px;padding:9px 11px;
    font-family:var(--font-mono);font-size:11.5px;color:var(--parchment-dim);white-space:pre-wrap;
    max-height:110px;overflow:auto;}}

  /* ---- all cases ---- */
  .all-head{{display:flex;justify-content:space-between;align-items:center;gap:14px;margin-bottom:16px;flex-wrap:wrap;}}
  #searchBox{{flex:1;min-width:240px;background:var(--ink-700);border:1px solid var(--line);
    color:var(--parchment);padding:10px 13px;border-radius:6px;font-size:14px;}}
  #searchBox:focus{{outline:2px solid var(--brass);outline-offset:1px;}}
  .date-filter-chip{{display:inline-flex;align-items:center;gap:7px;background:var(--brass-soft);
    border:1px solid var(--brass-line);color:var(--brass);padding:6px 11px;border-radius:999px;
    font-size:12.5px;font-family:var(--font-sans);cursor:pointer;white-space:nowrap;}}
  .date-filter-chip:hover{{background:var(--brass-line);}}
  .date-filter-chip::after{{content:'\\2715';font-size:10px;opacity:0.75;}}

  .empty-state{{text-align:center;padding:34px 10px;color:var(--parchment-dim);}}
  .footer-note{{font-size:11px;color:var(--parchment-faint);text-align:center;margin-top:22px;}}

  /* ---- sticky Today's Hearings widget ---- */
  #todayWidget{{
    position:fixed;top:18px;right:18px;width:300px;max-height:70vh;z-index:40;
    background:var(--ink-850);border:1px solid var(--brass-line);border-radius:9px;
    box-shadow:0 14px 34px rgba(0,0,0,0.5);display:flex;flex-direction:column;overflow:hidden;
  }}
  #todayWidget.collapsed #todayWidgetBody{{display:none;}}
  #todayWidget.collapsed{{max-height:none;}}
  .tw-head{{display:flex;align-items:center;justify-content:space-between;gap:8px;
    padding:11px 13px;border-bottom:1px solid var(--line);background:var(--ink-800);cursor:pointer;}}
  .tw-head-left{{display:flex;align-items:center;gap:8px;}}
  .tw-dot{{width:8px;height:8px;border-radius:50%;background:var(--seal);flex:none;}}
  .tw-dot.idle{{background:var(--parchment-faint);}}
  .tw-title{{font-family:var(--font-serif);font-size:14.5px;}}
  .tw-count{{font-family:var(--font-mono);font-size:10.5px;color:var(--brass);background:var(--brass-soft);
    padding:2px 7px;border-radius:999px;}}
  .tw-toggle{{background:none;border:none;color:var(--parchment-dim);font-size:13px;cursor:pointer;padding:2px 4px;}}
  .tw-head-right{{display:flex;align-items:center;gap:2px;}}
  /* drag by the header (wide screens only; see the Today's Board drag code) */
  .tw-grip{{display:none;width:8px;height:13px;flex:none;margin-right:1px;
    background:radial-gradient(circle,var(--parchment-faint) 1.3px,transparent 1.6px) 0 0/4px 4.4px;}}
  .tw-reset{{display:none;}}
  #todayWidget.tw-draggable .tw-grip{{display:block;}}
  #todayWidget.tw-draggable.tw-moved .tw-reset{{display:inline-block;}}
  #todayWidget.tw-draggable .tw-head{{cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;}}
  #todayWidget.tw-dragging{{z-index:60;box-shadow:0 22px 48px rgba(0,0,0,0.6);border-color:var(--brass);}}
  #todayWidget.tw-dragging .tw-head{{cursor:grabbing;}}
  #todayWidgetBody{{overflow-y:auto;padding:11px 13px;}}
  .tw-row{{display:grid;grid-template-columns:34px 44px 1fr;gap:9px;align-items:start;
    padding:8px 0;border-bottom:1px solid var(--line-soft);}}
  .tw-row:last-child{{border-bottom:none;}}
  .tw-sr{{font-family:var(--font-mono);font-size:12px;color:var(--brass);background:var(--brass-soft);
    border-radius:4px;text-align:center;padding:3px 0;height:fit-content;}}
  .tw-court{{font-family:var(--font-mono);font-size:11px;color:var(--parchment-dim);}}
  .tw-court b{{display:block;color:var(--parchment);font-size:13px;}}
  .tw-case{{font-size:12.5px;line-height:1.35;}}
  .tw-adv{{font-size:10.5px;color:var(--parchment-faint);margin-top:2px;}}
  .tw-note{{font-size:10.5px;color:var(--parchment-faint);padding:9px 13px;border-top:1px dashed var(--line);
    line-height:1.5;}}
  .tw-empty{{padding:16px 13px;color:var(--parchment-dim);font-size:12.5px;text-align:center;}}

  /* ---- live display board ---- */
  .board-row{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:16px;}}
  .wing-card h3{{font-family:var(--font-serif);font-size:15px;margin:0 0 10px;display:flex;align-items:center;gap:8px;}}
  .wing-badge{{font-family:var(--font-mono);font-size:9.5px;letter-spacing:.6px;text-transform:uppercase;
    padding:2px 8px;border-radius:999px;}}
  .wing-badge.idle{{background:var(--ink-700);color:var(--parchment-faint);}}
  .wing-badge.active{{background:var(--seal-soft);color:var(--seal);}}
  .board-court-row{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;
    background:var(--ink-700);border:1px solid var(--line);border-radius:5px;
    padding:8px 11px;margin-bottom:7px;font-family:var(--font-mono);font-size:12.5px;}}
  .board-court-row b{{color:var(--brass);}}
  .board-court-coram{{font-family:var(--font-serif);font-size:11px;color:var(--parchment-dim);
    margin-top:3px;line-height:1.35;}}
  .board-msg{{font-size:11.5px;color:var(--parchment-dim);line-height:1.5;padding:7px 0;
    border-top:1px dashed var(--line);}}
  .board-msg:first-of-type{{border-top:none;}}
  .board-empty{{font-size:12px;color:var(--parchment-faint);}}
  .board-stale-note{{font-size:10.5px;color:var(--parchment-faint);margin-top:6px;}}
  button.board-court-row{{width:100%;text-align:left;color:inherit;cursor:pointer;}}
  button.board-court-row:hover,button.board-court-row:focus-visible{{border-color:var(--brass-line);outline:none;}}
  .board-court-hint{{display:block;font-size:10px;color:var(--parchment-faint);margin-top:4px;}}
  .board-now{{flex-shrink:0;text-align:right;white-space:nowrap;}}
  .board-now .now-list{{display:block;margin:4px 0 0 auto;width:max-content;}}
  /* which list (Regular / Supplementary-N) the court's current Sr No belongs to */
  .now-list{{display:inline-block;font-family:var(--font-mono);font-size:9.5px;letter-spacing:.5px;
    text-transform:uppercase;padding:1px 6px;border-radius:4px;border:1px solid var(--line);
    color:var(--parchment-dim);background:var(--ink-800);line-height:1.4;vertical-align:middle;}}
  .now-list.unsure{{border-style:dashed;}}

  /* ---- court list panel (opened from the live board) ---- */
  .court-modal{{position:fixed;inset:0;z-index:50;background:rgba(5,10,14,.72);display:flex;
    align-items:center;justify-content:center;padding:16px;}}
  .court-modal[hidden]{{display:none;}}
  .court-panel{{background:var(--ink-800);border:1px solid var(--line);border-radius:10px;box-shadow:var(--shadow);
    width:min(960px,100%);max-height:88vh;display:flex;flex-direction:column;}}
  .court-panel-head{{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;
    padding:14px 18px;border-bottom:1px solid var(--line);}}
  .court-panel-head h3{{font-family:var(--font-serif);font-size:17px;margin:0;}}
  .court-panel-sub{{font-size:11.5px;color:var(--parchment-dim);margin-top:3px;line-height:1.4;}}
  .court-panel-actions{{display:flex;gap:8px;flex:none;}}
  .court-panel-body{{overflow:auto;padding:12px 18px 18px;}}
  .court-panel-note{{font-size:12px;color:var(--parchment-dim);margin:4px 0 10px;}}
  .court-panel-err{{font-size:12.5px;color:var(--seal);padding:12px 0;}}
  table.court-list{{width:100%;border-collapse:collapse;font-size:12.5px;margin-bottom:14px;}}
  table.court-list th{{text-align:left;font-family:var(--font-mono);font-size:10px;letter-spacing:.6px;
    text-transform:uppercase;color:var(--brass);padding:7px 8px;border-bottom:1px solid var(--line);}}
  table.court-list td{{padding:7px 8px;border-bottom:1px solid var(--line-soft);vertical-align:top;}}
  table.court-list tr.is-current td{{background:var(--seal-soft);}}
  table.court-list tr.is-current td:first-child{{box-shadow:inset 3px 0 0 var(--seal);}}
  table.court-list tr.is-mine td{{background:var(--brass-soft);}}
  table.court-list th.court-list-title{{text-align:center;text-transform:none;letter-spacing:0;font-size:11px;}}

  /* ---- case statuses from the court page (colours follow the active theme) ---- */
  .st-pill{{display:inline-block;font-family:var(--font-mono);font-size:9.5px;letter-spacing:.5px;
    text-transform:uppercase;padding:2px 7px;border-radius:999px;border:1px solid;white-space:nowrap;
    line-height:1.4;vertical-align:middle;}}
  .st-pill.st-disposed{{background:var(--seal-soft);color:var(--parchment);border-color:var(--seal-line);}}
  .st-pill.st-disposed::before{{content:'';display:inline-block;width:6px;height:6px;border-radius:50%;
    background:var(--seal);margin-right:5px;vertical-align:1px;}}
  .st-pill.st-to_be_heard{{background:var(--brass-soft);color:var(--brass);border-color:var(--brass-line);}}
  .st-pill.st-hearing_complete{{background:var(--ink-700);color:var(--parchment-dim);border-color:var(--line);}}
  .st-pill.st-now{{background:var(--brass);color:var(--ink-900);border-color:var(--brass);}}
  .st-line{{display:flex;flex-wrap:wrap;align-items:center;gap:5px 7px;margin-top:4px;
    font-size:11px;color:var(--parchment-dim);}}
  .board-mine{{margin-top:7px;padding-top:6px;border-top:1px dashed var(--line);font-family:var(--font-serif);}}
  .board-mine-row{{display:flex;flex-wrap:wrap;align-items:center;gap:4px 7px;font-size:11.5px;margin-top:3px;}}
  .nd-note{{font-size:10px;color:var(--parchment-dim);margin-top:3px;white-space:nowrap;}}
  .nd-note.diff{{color:var(--seal);}}
  input.next-date.from-site{{border-style:dashed;}}

  /* ---- sortable table (All cases) ---- */
  .table-scroll{{overflow-x:auto;}}
  table.case-table{{width:100%;border-collapse:collapse;font-size:13px;min-width:860px;}}
  table.all-cases-table{{min-width:700px;}}
  table.case-table th{{text-align:left;font-family:var(--font-mono);font-size:10px;letter-spacing:.8px;
    text-transform:uppercase;color:var(--brass);padding:9px 10px;border-bottom:1px solid var(--line);
    cursor:pointer;white-space:nowrap;user-select:none;}}
  table.case-table th:hover{{color:var(--parchment);}}
  table.case-table th .arrow{{opacity:.6;font-size:9px;margin-left:3px;}}
  table.case-table td{{padding:10px;border-bottom:1px solid var(--line-soft);vertical-align:top;}}
  table.case-table tr:hover td{{background:var(--ink-700);}}
  td.mono{{font-family:var(--font-mono);font-size:12.5px;white-space:nowrap;}}
  td.wrap-cell{{max-width:260px;white-space:normal;overflow-wrap:break-word;}}
  input.next-date{{background:var(--ink-700);border:1px solid var(--line);color:var(--parchment);
    font-family:var(--font-mono);font-size:12px;padding:4px 6px;border-radius:4px;}}
  input.next-date:focus{{outline:2px solid var(--brass);outline-offset:1px;}}
  input.next-date.empty{{color:var(--parchment-faint);}}
  .next-date-sync{{font-size:11.5px;color:var(--parchment-dim);margin:-6px 0 12px;}}
  .next-date-sync:empty{{display:none;}}
  .next-date-sync.err{{color:var(--seal);}}
  .next-date-sync a{{color:var(--brass);}}

  @media (max-width:1180px){{
    #todayWidget{{position:static;width:auto;max-height:none;margin-bottom:20px;box-shadow:var(--shadow);}}
    #todayWidgetBody{{max-height:280px;}}
  }}
  .orders-jump{{font-size:12px;color:var(--brass);align-self:center;}}
  /* All Cases: Case | Next Date | Order */
  table.case-table td.case-cell{{min-width:200px;max-width:340px;}}
  .case-title{{font-weight:600;color:var(--parchment);line-height:1.4;}}
  .case-no{{font-family:var(--font-mono);font-size:11px;color:var(--parchment-dim);margin-top:3px;}}
  /* connected matters can make a 1,000+ character name: clamp until "more" */
  .case-cell:not(.case-open) .case-title{{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;}}
  .case-cell:not(.case-open) .case-no{{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;}}
  .case-more{{font-size:11px;color:var(--brass);text-decoration:underline;cursor:pointer;background:none;border:none;padding:0;margin-top:3px;font-family:inherit;}}
  table.all-cases-table td:first-child{{max-width:130px;}}
  table.all-cases-table td:first-child .nd-note{{white-space:normal;}}
  table.case-table td.order-cell{{min-width:240px;max-width:420px;white-space:normal;}}
  .ord-meta{{font-family:var(--font-mono);font-size:11px;color:var(--parchment-dim);}}
  .ord-gist{{font-size:12px;line-height:1.45;color:var(--parchment);margin-top:3px;}}
  .ord-none{{font-size:12px;color:var(--parchment-faint);}}
  .ord-links{{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:5px;}}
  .ord-link{{font-size:11px;color:var(--brass);text-decoration:underline;cursor:pointer;background:none;border:none;padding:0;font-family:inherit;}}
  .ord-full{{white-space:pre-wrap;font-size:12px;line-height:1.5;color:var(--parchment);max-height:260px;overflow:auto;margin-top:6px;
    padding:8px 10px;border:1px solid var(--line-soft);border-radius:6px;background:var(--ink-850);}}
  tr.group-row td{{font-family:var(--font-mono);font-size:10px;letter-spacing:.8px;text-transform:uppercase;color:var(--parchment-dim);
    background:var(--ink-850);padding:6px 10px;}}
  tr.group-row.group-today td{{color:var(--ink-900);background:var(--brass);font-weight:700;}}
  table.case-table tr.group-row:hover td{{background:var(--ink-850);}}
  table.case-table tr.group-row.group-today:hover td{{background:var(--brass);}}
  tr.today-row > td:first-child{{box-shadow:inset 3px 0 0 var(--brass);}}
  .today-note{{color:var(--brass);font-weight:600;}}
  @media (max-width:900px){{
    table.case-table td .nd-note{{white-space:normal;}}   /* "earlier: ..." no longer widens the Date column */
    .main-grid{{grid-template-columns:1fr;}}
    .side-col{{position:static;max-height:none;overflow:visible;}}
    .stats-row{{grid-template-columns:repeat(2,1fr);}}
    .board-row{{grid-template-columns:1fr;}}
  }}
  @media (max-width:520px){{
    .hero{{align-items:flex-start;}}
    h1{{font-size:15px;}}
    .brand-logo{{height:56px;}}
    .firm-name{{font-size:18px;}}
    .hero-left{{gap:12px;}}
    .stat-num{{font-size:23px;}}
    .docket-meta{{gap:10px 16px;}}
  }}
</style>
</head>
<body>
<div class="page">

  <div id="todayWidget">
    <div class="tw-head" id="twHead">
      <div class="tw-head-left">
        <span class="tw-grip" aria-hidden="true" title="Drag to move"></span>
        <span class="tw-dot idle" id="twDot"></span>
        <span class="tw-title">Today's Board</span>
        <span class="tw-count" id="twCount">0</span>
      </div>
      <div class="tw-head-right">
        <button type="button" class="tw-toggle tw-reset" id="twReset" title="Move back to the top-right corner" aria-label="Reset Today's Board position">&#8634;</button>
        <button type="button" class="tw-toggle" id="twToggle" aria-label="Collapse or expand Today's Board">&#8722;</button>
      </div>
    </div>
    <div id="todayWidgetBody"></div>
    <div class="tw-note">Ordered by serial number within each court. While a court is sitting, each case's status comes from that court's page on the High Court display board, and "court at Sr" is the item the board shows now \u2014 the site notes there can be a time lag, so confirm at the court.</div>
  </div>

  <div class="hero">
    <div class="hero-left">
      <img src="assets/logo.png" class="brand-logo" alt="SMA Law Associates" width="124" height="96" />
      <div>
        <p class="firm-name">SMA Law Associates</p>
        <h1>My Causelist Docket</h1>
        <p class="hero-sub">{name} &middot; <span id="lastChecked">last checked {generated_at}</span></p>
      </div>
      <div class="theme-picker">
        <button class="theme-gear-btn" id="themeGearBtn" title="Choose theme" aria-label="Choose theme">&#9881;</button>
        <div class="theme-panel" id="themePanel" style="display:none"></div>
      </div>
    </div>
    <div class="chip-row" id="personChips"></div>
  </div>

  <div class="fetch-row">
    <button class="fetch-btn" id="fetchBtn"><span>&#8635;</span><span>Fetch cases</span></button>
    <button class="fetch-btn" id="ordersBtn" title="Check every case on eCourts for newly uploaded orders"><span>&#8635;</span><span>Fetch new orders</span></button>
    <form class="title-search" id="titleSearchForm" autocomplete="off">
      <input type="search" id="titleSearchInput" placeholder="Case title or party name" aria-label="Case title or party name to search the cause lists for" />
      <button type="submit" class="fetch-btn" id="titleSearchBtn"><span>Search</span></button>
    </form>
    <span class="fetch-status" id="fetchStatus"></span>
    <a href="#" class="fetch-manual-link" id="manualTokenLink">or paste a token manually</a>
  </div>
  <div class="title-watch-row" id="titleWatchRow" hidden>
    <div class="adv-filter" data-filter="watch">
      <button type="button" class="adv-btn" id="watchBtn" aria-haspopup="true" aria-controls="watchPop" aria-expanded="false"><span class="adv-cap">Saved searches</span><b id="watchCount"></b><span class="adv-caret">&#9662;</span></button>
      <div class="adv-pop" id="watchPop" role="group" aria-label="Saved searches" hidden>
        <div id="titleWatchList"></div>
        <div class="adv-sep"></div>
        <div class="title-watch-note">Checked against every cause list on each fetch (whole words, any case).</div>
      </div>
    </div>
  </div>
  <div class="run-status" id="runStatus" role="status" hidden></div>

  <div class="stats-row" id="statsRow"></div>

  <div class="panel-bar" id="panelBar">
    <span class="panel-bar-label">Panels</span>
    <span class="board-toggle-row" id="boardToggleRow" hidden>
      <button type="button" class="panel-btn" id="boardToggleBtn" aria-controls="boardRow" aria-expanded="false">Show Display Board</button>
    </span>
    <button type="button" class="panel-btn" id="agendaToggle" aria-expanded="false" aria-controls="agendaCard">Show Upcoming Cases</button>
    <button type="button" class="panel-btn" id="ordersToggleBtn" aria-expanded="false" aria-controls="ordersCard">Show Court Orders</button>
    <div class="reminder-row" id="reminderRow" style="display:none">
      <span class="reminder-note" id="reminderNote">Get notified when your case is a few items from being called.</span>
      <button class="reminder-btn" id="reminderBtn"></button>
    </div>
  </div>
  <div class="board-row" id="boardRow" style="display:none"></div>

  <div class="court-modal" id="courtModal" hidden role="dialog" aria-modal="true" aria-labelledby="courtModalTitle">
    <div class="court-panel">
      <div class="court-panel-head">
        <div>
          <h3 id="courtModalTitle"></h3>
          <div class="court-panel-sub" id="courtModalSub"></div>
        </div>
        <div class="court-panel-actions">
          <button class="chip-btn" id="courtModalRefresh" type="button">Refresh</button>
          <button class="chip-btn" id="courtModalClose" type="button" aria-label="Close">&#10005;</button>
        </div>
      </div>
      <div class="court-panel-body" id="courtModalBody"></div>
    </div>
  </div>

  <div class="reminder-toasts" id="reminderToasts"></div>

  <div class="main-grid">
   <div class="side-col">
    <div class="card">
      <div class="cal-nav">
        <button data-calnav="prev">&#8249;</button>
        <h3 id="calTitle"></h3>
        <button data-calnav="next">&#8250;</button>
      </div>
      <div class="cal-grid" id="calGrid"></div>
      <div class="cal-legend"><span><i class="lg-list"></i>Listed in a cause list</span><span><i class="lg-order"></i>Next date from the last order (not listed yet)</span></div>
      <button class="link-btn" id="todayBtn">Jump to today</button>
    </div>

    <div class="card" id="agendaCard">
      <div class="agenda-head collapsible-head" id="agendaHead" title="Click to hide">
        <h2 id="agendaTitle">Upcoming</h2>
        <span class="agenda-head-right">
          <button class="link-btn" id="backToUpcoming" style="display:none">&larr; back to upcoming</button>
          <button type="button" class="panel-hide" id="agendaHide" aria-label="Hide Upcoming Cases" title="Hide">&#10005;</button>
        </span>
      </div>
      <div id="agendaBody"></div>
    </div>
   </div>

   <div class="main-col">
  <div class="card" id="allCard">
    <div class="all-head">
      <h2>All cases (<span id="allCount">{count}</span>)</h2>
      <button type="button" class="date-filter-chip" id="allDateFilter" style="display:none" title="Show all dates"></button>
      <input type="text" id="searchBox" placeholder="Search by court no., case no., date&hellip;" />
    </div>
    <div class="next-date-sync" id="nextDateSync"></div>
    <div class="sel-bar" id="caseSelBar">
      <button type="button" class="sel-btn" id="caseSelAll">Select all</button>
      <button type="button" class="sel-btn danger" id="caseDelBtn" disabled>Delete selected</button>
      <span class="sel-count" id="caseSelCount"></span>
    </div>
    <div class="table-scroll">
      <table class="case-table all-cases-table">
        <thead><tr id="tableHead"></tr></thead>
        <tbody id="tableBody"></tbody>
      </table>
    </div>
  </div>
   </div>
  </div>

  <div class="card" id="ordersCard" hidden>
    <div class="all-head">
      <h2>Court orders (<span id="ordersCount">0</span>)</h2>
      <span class="agenda-head-right">
        <input type="text" id="ordersSearch" placeholder="Search case, party, judge, date or order text&hellip;" />
        <button type="button" class="panel-hide" id="ordersHide" aria-label="Hide Court Orders" title="Hide">&#10005;</button>
      </span>
    </div>
    <div class="orders-note" id="ordersNote"></div>
    <div class="sel-bar" id="orderSelBar">
      <button type="button" class="sel-btn" id="orderSelAll">Select all</button>
      <button type="button" class="sel-btn danger" id="orderDelBtn" disabled>Delete selected</button>
      <span class="sel-count" id="orderSelCount"></span>
    </div>
    <div class="table-scroll">
      <table class="case-table">
        <thead><tr><th>Order date</th><th>Case</th><th>No.</th><th>Judge</th><th>Order</th></tr></thead>
        <tbody id="ordersBody"></tbody>
      </table>
    </div>
    <button class="link-btn" id="ordersMore" hidden></button>
  </div>

  <div class="card" id="deletedCard" hidden>
    <div class="all-head">
      <h2>Recently deleted (<span id="deletedCount">0</span>)</h2>
    </div>
    <p class="del-note">Deleted cases and orders stay here for 30 days and can be restored, then they are removed for good.
      A case removed for good stays deleted even if it is listed again.</p>
    <div class="sel-bar">
      <button type="button" class="sel-btn" id="delSelAll">Select all</button>
      <button type="button" class="sel-btn" id="delRestoreBtn" disabled>Restore selected</button>
      <button type="button" class="sel-btn danger" id="delPurgeBtn" disabled>Delete forever</button>
      <span class="sel-count" id="delSelCount"></span>
    </div>
    <div class="table-scroll">
      <table class="case-table">
        <thead><tr><th>Deleted on</th><th>What</th><th>Removed for good</th><th></th></tr></thead>
        <tbody id="deletedBody"></tbody>
      </table>
    </div>
  </div>

  <p class="footer-note">Generated by your local causelist_watcher.py script &middot; {source_note}</p>
</div>

<script>
var THEMES = {{
  'Midnight Ink': {{ink900:'#0B1319',ink850:'#0F1A22',ink800:'#15222C',ink700:'#1D2E3A',ink650:'#243848',line:'#2E4353',linesoft:'#243848',parchment:'#EFE7D6',parchdim:'#93A0A6',parchfaint:'#7E8D94',seal:'#C2503A',sealAlpha:0.14,brass:'#CBA135',brassAlpha:0.14}},
  'Chambers Green': {{ink900:'#0A1410',ink850:'#0E1D17',ink800:'#14281F',ink700:'#1C3A2B',ink650:'#254A37',line:'#2E5340',linesoft:'#254A37',parchment:'#E9EDE2',parchdim:'#94A896',parchfaint:'#7E9080',seal:'#C2503A',sealAlpha:0.14,brass:'#C9A227',brassAlpha:0.14}},
  'Parchment Light': {{ink900:'#F6F1E4',ink850:'#EFE8D5',ink800:'#EAE2CC',ink700:'#E2D8BD',ink650:'#D8CBA9',line:'#C9B98D',linesoft:'#D8CBA9',parchment:'#2A2116',parchdim:'#6B5D45',parchfaint:'#5E5340',seal:'#A8402E',sealAlpha:0.14,brass:'#6B4E0D',brassAlpha:0.18}},
  'Frost Silver': {{ink900:'#F1F3F5',ink850:'#EAEDF0',ink800:'#E3E7EB',ink700:'#D9DEE4',ink650:'#CCD3DB',line:'#B8C2CC',linesoft:'#CCD3DB',parchment:'#1B222A',parchdim:'#4F5A64',parchfaint:'#485560',seal:'#A8402E',sealAlpha:0.14,brass:'#3D5A73',brassAlpha:0.16}},
  'Willow Light': {{ink900:'#F3F6EF',ink850:'#ECF0E5',ink800:'#E4EADB',ink700:'#D8E0CB',ink650:'#C9D4B8',line:'#B8C7A0',linesoft:'#C9D4B8',parchment:'#1F2A18',parchdim:'#4E6140',parchfaint:'#485C3B',seal:'#A8402E',sealAlpha:0.14,brass:'#3F5824',brassAlpha:0.19}},
  'Slate & Silver': {{ink900:'#12161C',ink850:'#171C24',ink800:'#1E252F',ink700:'#28323F',ink650:'#333F4E',line:'#3B4756',linesoft:'#333F4E',parchment:'#E7EAEE',parchdim:'#98A2AF',parchfaint:'#80899A',seal:'#C2503A',sealAlpha:0.14,brass:'#B9C4CE',brassAlpha:0.14}},
  'Deep Burgundy': {{ink900:'#1A0E12',ink850:'#241319',ink800:'#301A22',ink700:'#40232E',ink650:'#502D3A',line:'#5C3040',linesoft:'#502D3A',parchment:'#F0E6E4',parchdim:'#A38E92',parchfaint:'#8F7A7D',seal:'#E2664A',sealAlpha:0.16,brass:'#D4A94A',brassAlpha:0.14}}
}};
var THEME_ORDER = ['Midnight Ink', 'Chambers Green', 'Parchment Light', 'Frost Silver', 'Willow Light', 'Slate & Silver', 'Deep Burgundy'];
var THEME_STORAGE_KEY = 'dashboard_theme';

function hexToRgbTriplet(hex){{
  var h = hex.replace('#', '');
  var r = parseInt(h.substring(0, 2), 16);
  var g = parseInt(h.substring(2, 4), 16);
  var b = parseInt(h.substring(4, 6), 16);
  return r + ',' + g + ',' + b;
}}
function applyTheme(name){{
  var t = THEMES[name] || THEMES['Midnight Ink'];
  var root = document.documentElement.style;
  root.setProperty('--ink-900', t.ink900);
  root.setProperty('--ink-850', t.ink850);
  root.setProperty('--ink-800', t.ink800);
  root.setProperty('--ink-700', t.ink700);
  root.setProperty('--ink-650', t.ink650);
  root.setProperty('--line', t.line);
  root.setProperty('--line-soft', t.linesoft);
  root.setProperty('--parchment', t.parchment);
  root.setProperty('--parchment-dim', t.parchdim);
  root.setProperty('--parchment-faint', t.parchfaint);
  root.setProperty('--seal', t.seal);
  root.setProperty('--seal-soft', 'rgba(' + hexToRgbTriplet(t.seal) + ',' + t.sealAlpha + ')');
  root.setProperty('--seal-line', 'rgba(' + hexToRgbTriplet(t.seal) + ',0.45)');
  root.setProperty('--brass', t.brass);
  root.setProperty('--brass-soft', 'rgba(' + hexToRgbTriplet(t.brass) + ',' + t.brassAlpha + ')');
  root.setProperty('--brass-line', 'rgba(' + hexToRgbTriplet(t.brass) + ',0.5)');
}}
function saveTheme(name){{
  localStorage.setItem(THEME_STORAGE_KEY, name);
}}
function loadSavedTheme(){{
  var saved = localStorage.getItem(THEME_STORAGE_KEY);
  return (saved && THEMES[saved]) ? saved : 'Midnight Ink';
}}
function renderThemePanel(activeName){{
  var panel = document.getElementById('themePanel');
  panel.innerHTML = THEME_ORDER.map(function(name){{
    var t = THEMES[name];
    var activeCls = name === activeName ? ' active' : '';
    var dotStyle = 'background:linear-gradient(135deg,' + t.ink900 + ' 50%,' + t.brass + ' 50%);';
    return '<button class="theme-swatch-btn' + activeCls + '" data-theme-name="' + name + '">' +
      '<span class="theme-swatch-dot" style="' + dotStyle + '"></span><span>' + name + '</span></button>';
  }}).join('');
  panel.querySelectorAll('[data-theme-name]').forEach(function(btn){{
    btn.addEventListener('click', function(){{
      var name = btn.getAttribute('data-theme-name');
      applyTheme(name);
      saveTheme(name);
      renderThemePanel(name);
      document.getElementById('themePanel').style.display = 'none';
    }});
  }});
}}

applyTheme(loadSavedTheme());

var ALL_MATCHES = {matches_json};
var MATCHES = ALL_MATCHES;   // ALL_MATCHES less the cases in deleted.json (applyDeleted)
var BOARD = {board_json};
var selectedPeople = {{}};   // advocate / saved-search labels ticked in the filter; none ticked = all cases
var selectedDate = null;

function esc(s){{ return String(s==null?'':s).replace(/[&<>"']/g,function(c){{return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c];}}); }}
function todayIso(){{ var d=new Date(); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); }}
function daysInMonth(y,m){{ return new Date(y,m+1,0).getDate(); }}
function fmtDate(iso){{ return new Date(iso+'T00:00:00').toLocaleDateString('en-IN',{{day:'numeric',month:'short',year:'numeric'}}); }}
function fmtDateShort(iso){{ return new Date(iso+'T00:00:00').toLocaleDateString('en-IN',{{day:'numeric',month:'short'}}); }}
function daysAway(iso){{
  var d1=new Date(todayIso()+'T00:00:00'), d2=new Date(iso+'T00:00:00');
  return Math.round((d2-d1)/86400000);
}}
function daysAwayLabel(n){{
  if(n===0) return 'today';
  if(n===1) return 'tomorrow';
  if(n===-1) return 'yesterday';
  if(n>1) return 'in '+n+' days';
  return Math.abs(n)+' days ago';
}}

var calCursor = (function(){{
  var future = MATCHES.map(function(m){{return m.date;}}).filter(function(d){{return d && d>=todayIso();}}).sort();
  if (future.length) return new Date(future[0]+'T00:00:00');
  var any = MATCHES.map(function(m){{return m.date;}}).filter(Boolean).sort();
  if (any.length) return new Date(any[any.length-1]+'T00:00:00');
  return new Date();
}})();

// A case is saved because it names a tracked advocate (config.json "people")
// and/or because its title matched a search saved from the Search box ("titles").
function searchLabel(t){{ return 'Search: ' + t; }}
function matchLabels(m){{
  return (m.people||[]).concat((m.titles||[]).map(searchLabel));
}}
// "Syed Mohtasim" / "Search: Abdul Rashid Sofi" / both, for the who-column.
function foundByText(e){{
  return matchLabels(e).join(', ');
}}
function foundByHtml(e){{
  var parts = [];
  if (e.person) parts.push(esc(e.person));
  (e.titles||[]).forEach(function(t){{ parts.push('<span class="found-by" title="Found by your saved search">Search: '+esc(t)+'</span>'); }});
  return parts.join(' ');
}}

// Each dropdown (FILTER_GROUPS) narrows only its own cases. A case shows if any
// dropdown it belongs to lets it through: nothing ticked there ("All"), or one
// of its own labels there ticked. So picking an advocate leaves the cases found
// by a search alone, and the other way round.
function filtered(){{
  if (!Object.keys(selectedPeople).length) return MATCHES;
  var active = FILTER_GROUPS.map(function(g){{ return anyTicked(groupChoices(g)); }});
  return MATCHES.filter(function(m){{
    var inAny = false;
    return FILTER_GROUPS.some(function(g, i){{
      var labels = g.labels(m);
      if (!labels.length) return false;
      inAny = true;
      return !active[i] || anyTicked(labels);
    }}) || !inAny;
  }});
}}

// Two independent dropdowns, their ticks kept in one map (selectedPeople; the
// "Search: " prefix keeps the labels apart): the tracked advocates, and the cases found by a saved
// title/party search. Each shows once it has 2+ choices, or while one of its
// choices is ticked, so an active filter always has a visible way out.
var FILTER_GROUPS = [
  {{id: 'adv', cap: 'Advocates', labels: function(m){{ return m.people || []; }}}},
  {{id: 'srch', cap: 'Found by search', labels: function(m){{ return (m.titles || []).map(searchLabel); }}}}
];
// The Saved searches popover (renderTitleWatches) is not a filter, but opens
// and closes with these, so only one dropdown is ever open.
var POP_IDS = FILTER_GROUPS.map(function(g){{ return g.id; }}).concat('watch');
var openFilter = null;   // one of POP_IDS, or null
var advPopOpen = false;  // kept in step with openFilter (older callers)
function groupChoices(g){{
  return Array.from(new Set(MATCHES.reduce(function(acc, m){{ return acc.concat(g.labels(m)); }}, [])));
}}
function anyTicked(labels){{ return labels.some(function(p){{ return selectedPeople[p]; }}); }}
function groupLabelText(choices){{
  var mine = choices.filter(function(p){{ return selectedPeople[p]; }});
  return !mine.length ? 'All' : mine.length === 1 ? mine[0] : mine.length + ' selected';
}}
function advLabelText(){{ return groupLabelText(groupChoices(FILTER_GROUPS[0])); }}
function renderChips(){{
  var box = document.getElementById('personChips');
  var lists = FILTER_GROUPS.map(groupChoices);
  var every = [].concat.apply([], lists);
  Object.keys(selectedPeople).forEach(function(p){{ if (every.indexOf(p) === -1) delete selectedPeople[p]; }});
  var html = '';
  FILTER_GROUPS.forEach(function(g, i){{
    var choices = lists[i];
    var active = anyTicked(choices);
    if (choices.length < 2 && !active) return;
    var open = openFilter === g.id;
    html += '<div class="adv-filter" data-filter="'+g.id+'">'+
      '<button type="button" class="adv-btn" id="'+g.id+'Btn" aria-haspopup="true" aria-controls="'+g.id+'Pop" aria-expanded="'+(open ? 'true' : 'false')+'">'+
        '<span class="adv-cap">'+esc(g.cap)+'</span><b id="'+g.id+'Label">'+esc(groupLabelText(choices))+'</b><span class="adv-caret">&#9662;</span></button>'+
      '<div class="adv-pop" id="'+g.id+'Pop" role="group" aria-label="'+esc(g.cap)+': show the cases of"'+(open ? '' : ' hidden')+'>'+
        '<label class="adv-opt"><input type="checkbox" data-adv-all'+(active ? '' : ' checked')+'> All cases</label>'+
        '<div class="adv-sep"></div>'+
        choices.map(function(p){{
          return '<label class="adv-opt"><input type="checkbox" data-adv="'+esc(p)+'"'+(selectedPeople[p] ? ' checked' : '')+'> '+esc(p)+'</label>';
        }}).join('')+
      '</div></div>';
  }});
  if (openFilter && openFilter !== 'watch' && html.indexOf('id="'+openFilter+'Pop"') === -1) openFilter = null;   // its dropdown went away
  advPopOpen = openFilter === 'adv';
  if (!html){{ box.style.display = 'none'; box.innerHTML = ''; return; }}
  box.style.display = 'flex';
  box.innerHTML = html;
}}
function setFilterPop(id){{   // open one dropdown (closing the others), or none
  openFilter = id;
  advPopOpen = id === 'adv';
  POP_IDS.forEach(function(p){{
    var pop = document.getElementById(p + 'Pop'), btn = document.getElementById(p + 'Btn');
    if (pop) pop.hidden = p !== id;
    if (btn) btn.setAttribute('aria-expanded', p === id ? 'true' : 'false');
  }});
}}
function setAdvPop(open){{ setFilterPop(open ? 'adv' : null); }}

function statCardHtml(num, label, sub, hot){{
  return '<div class="stat-card'+(hot?' hot':'')+'"><div class="stat-num'+(hot?' hot':'')+'">'+esc(num)+'</div>'+
    '<div class="stat-label">'+esc(label)+'</div>'+(sub?'<div class="stat-sub">'+esc(sub)+'</div>':'')+'</div>';
}}

function renderStats(){{
  var list = filtered();
  var today = todayIso();
  var todayCount = list.filter(function(m){{return m.date===today;}}).length;
  var weekEnd = new Date(); weekEnd.setDate(weekEnd.getDate()+6);
  var weekEndIso = weekEnd.getFullYear()+'-'+String(weekEnd.getMonth()+1).padStart(2,'0')+'-'+String(weekEnd.getDate()).padStart(2,'0');
  var weekCount = list.filter(function(m){{return m.date && m.date>=today && m.date<=weekEndIso;}}).length;
  var future = list.map(function(m){{return m.date;}}).filter(function(d){{return d && d>=today;}}).sort();
  var next = future.length ? future[0] : null;

  var html = '';
  html += statCardHtml(todayCount, "Today", todayCount>0?'has a hearing':'', todayCount>0);
  html += statCardHtml(weekCount, 'Next 7 Days', '', false);
  html += statCardHtml(next?fmtDateShort(next):'\\u2014', 'Next Hearing', next?daysAwayLabel(daysAway(next)):'none scheduled', false);
  html += statCardHtml(list.length, 'Total Tracked', '', false);
  document.getElementById('statsRow').innerHTML = html;
}}

function docketHtml(e){{
  var personRow = e.person ? '<div><span>Advocate</span>'+esc(e.person)+'</div>' : '';
  if ((e.titles||[]).length) personRow += '<div><span>Found by</span>'+(e.titles||[]).map(function(t){{
    return '<span class="found-by">Search: '+esc(t)+'</span>';
  }}).join(' ')+'</div>';
  var benchText = e.bench || '';
  if (e.benchType) benchText = (benchText ? benchText+' ' : '') + '('+e.benchType+')';
  var benchRow = benchText ? '<div><span>Bench</span>'+esc(benchText)+'</div>' : '';
  var listRow = e.listType ? '<div><span>List</span>'+esc(e.listType)+'</div>' : '';
  var caseNameLine = e.caseName ? '<div style="margin-bottom:8px;font-size:13px">'+esc(e.caseName)+'</div>' : '';
  return '<div class="docket"><div class="docket-meta">'+
    personRow+
    '<div><span>Wing</span>'+esc(WING_NAMES[caseWing(e)] || caseWing(e))+'</div>'+
    '<div><span>Court No</span>'+esc(e.court||'\\u2014')+'</div>'+
    '<div><span>Sr No</span>'+shortCellHtml(e.sr, 8)+'</div>'+
    '<div><span>Case No</span>'+esc(e.caseNo||'\\u2014')+'</div>'+
    '<div><span>Date</span>'+esc(e.date||'\\u2014')+'</div>'+
    benchRow+listRow+
    '</div>'+caseNameLine+'<div class="snippet">'+esc(e.snippet||'')+'</div></div>';
}}

function renderCalendar(){{
  var y=calCursor.getFullYear(), m=calCursor.getMonth();
  document.getElementById('calTitle').textContent = calCursor.toLocaleDateString('en-IN',{{month:'long',year:'numeric'}});
  var counts = {{}};
  filtered().forEach(function(mt){{ if(mt.date) counts[mt.date]=(counts[mt.date]||0)+1; }});
  // plus each case's next hearing date from its last order, when that day
  // isn't already one of its cause-list listings
  var orderCounts = {{}};
  groupByCase(filtered()).forEach(function(e){{
    var nd = orderNextDateOf(e);
    if (nd && !caseListedOn(e, nd)) orderCounts[nd] = (orderCounts[nd]||0) + 1;
  }});
  var first=new Date(y,m,1), startDow=first.getDay(), total=daysInMonth(y,m);
  var html='';
  ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].forEach(function(d){{ html+='<div class="cal-dow">'+d+'</div>'; }});
  for (var i=0;i<startDow;i++) html += '<div class="cal-cell empty"></div>';
  for (var d=1; d<=total; d++){{
    var iso=y+'-'+String(m+1).padStart(2,'0')+'-'+String(d).padStart(2,'0');
    var cnt=counts[iso]||0, oc=orderCounts[iso]||0;
    var cls='cal-cell'+(cnt>0?' has-case':oc>0?' has-order-date':'')+(iso===todayIso()?' today':'')+(iso===selectedDate?' selected':'');
    var tip = [cnt ? cnt+' listed in a cause list' : '', oc ? oc+' with this next date in the last order' : ''].filter(Boolean).join(', ');
    html += '<div class="'+cls+'" data-day="'+iso+'"'+(tip ? ' title="'+esc(tip)+'"' : '')+'>'+d+
      (cnt>0?'<span class="stamp">'+cnt+'</span>':'')+(oc>0?'<span class="stamp order">'+oc+'</span>':'')+'</div>';
  }}
  document.getElementById('calGrid').innerHTML = html;
  document.querySelectorAll('[data-day]').forEach(function(cell){{
    cell.addEventListener('click', function(){{
      var iso = cell.getAttribute('data-day');
      if (!counts[iso] && !orderCounts[iso]) return;
      selectedDate = iso;
      showAgendaForNow();
      renderCalendar();
      renderAgenda();
      renderAllTable(document.getElementById('searchBox').value);
    }});
  }});
}}

// The next hearing date the case's last order gives (latest_orders.json),
// for the calendar and the date filter.
function orderNextDateOf(e){{ return (e && e.latestOrder && e.latestOrder.next_date) || ''; }}
// Cases whose last order sets this date, but that aren't on a cause list for it.
function orderDateCases(iso){{
  return groupByCase(filtered()).filter(function(e){{ return orderNextDateOf(e) === iso && !caseListedOn(e, iso); }});
}}

// Clears the calendar's date selection everywhere it applies: the agenda
// panel, the calendar grid highlight, and the All Cases filter chip.
function clearDateFilter(){{
  selectedDate = null;
  renderCalendar();
  renderAgenda();
  renderAllTable(document.getElementById('searchBox').value);
}}

function groupByDate(list){{
  var map = {{}};
  list.forEach(function(m){{ if(!m.date) return; (map[m.date]=map[m.date]||[]).push(m); }});
  return map;
}}

function agendaGroupHtml(d, entries){{
  return '<div class="agenda-day-group"><div class="agenda-day-label"><span>'+esc(fmtDate(d))+'</span>'+
    '<span class="away">'+esc(daysAwayLabel(daysAway(d)))+'</span></div>'+
    entries.map(docketHtml).join('')+'</div>';
}}

function renderAgenda(){{
  var list = filtered();
  var body = document.getElementById('agendaBody');
  var title = document.getElementById('agendaTitle');
  var backBtn = document.getElementById('backToUpcoming');

  if (selectedDate){{
    title.textContent = fmtDate(selectedDate);
    backBtn.style.display = 'inline-block';
    var entries = list.filter(function(m){{return m.date===selectedDate;}});
    var fromOrders = orderDateCases(selectedDate);
    var html = entries.map(docketHtml).join('');
    if (fromOrders.length){{
      html += '<div class="agenda-day-label">Next date from the last order \\u00b7 not on a cause list yet</div>' +
        fromOrders.map(function(e){{
          return '<p class="order-date-note">The order of '+esc(fmtOrderDate(e.latestOrder.date))+' gives this as the next date.</p>'+docketHtml(e);
        }}).join('');
    }}
    body.innerHTML = html || '<div class="empty-state">No saved cases on this date.</div>';
    return;
  }}
  backBtn.style.display = 'none';
  var today = todayIso();
  var upcoming = list.filter(function(m){{return m.date && m.date>=today;}});
  var groups = groupByDate(upcoming);
  var dates = Object.keys(groups).sort();

  if (!dates.length){{
    var past = list.filter(function(m){{return m.date && m.date<today;}});
    var pgroups = groupByDate(past);
    var pdates = Object.keys(pgroups).sort().reverse().slice(0,5);
    if (!pdates.length){{
      title.textContent = 'Upcoming';
      body.innerHTML = '<div class="empty-state">No cases saved yet.</div>';
      return;
    }}
    title.textContent = 'No upcoming hearings \\u2014 recent';
    body.innerHTML = pdates.map(function(d){{return agendaGroupHtml(d, pgroups[d]);}}).join('');
    return;
  }}
  title.textContent = 'Upcoming';
  body.innerHTML = dates.slice(0,7).map(function(d){{return agendaGroupHtml(d, groups[d]);}}).join('');
}}

// All Cases shows only these; court, Sr No, bench and advocate are still
// searched (renderAllTable) and the advocate chips still filter the rows.
var TABLE_COLS = [
  {{key:'date', label:'Date'}},
  {{key:'caseTitle', label:'Case'}},           // case name (case number under it)
  {{key:'nextDate', label:'Next Date of Hearing'}},
  {{key:'orderDate', label:'Order'}}           // latest order: date, gist, full text
];
// Date starts in calendar order ('cal'): upcoming hearings soonest first,
// like the calendar, then past ones most recent first. Clicking Date cycles
// calendar order -> oldest first -> newest first -> calendar order.
var sortState = {{key:'date', dir:'cal'}};

// A number only if the whole value is one ("106"), never just its first
// part: parseFloat read every date "2026-11-27" as 2026, so all dates sorted
// as equal and the Date column was never actually in date order.
function numOrText(v){{
  var s = String(v == null ? '' : v).trim();
  if (!s || !/^-?\\d+(\\.\\d+)?$/.test(s)) return null;
  return Number(s);
}}
function cmpBy(key, dir){{
  if (dir === 'cal'){{
    var today = todayIso();
    return function(a, b){{
      var ad = a[key] || '', bd = b[key] || '';
      var au = ad >= today, bu = bd >= today;
      if (au !== bu) return au ? -1 : 1;            // upcoming before past
      return au ? ad.localeCompare(bd) : bd.localeCompare(ad);
    }};
  }}
  var mul = dir==='asc' ? 1 : -1;
  return function(a,b){{
    var av = key==='person' ? foundByText(a) : (a[key]||''), bv = key==='person' ? foundByText(b) : (b[key]||'');
    var an = numOrText(av), bn = numOrText(bv);
    if (an!==null && bn!==null) return (an-bn)*mul;
    return String(av).localeCompare(String(bv)) * mul;
  }};
}}

function renderTableHead(){{
  var html = TABLE_COLS.map(function(c){{
    var on = sortState.key===c.key;
    var arrow = !on ? '' : sortState.dir==='cal' ? '&#9670;' : sortState.dir==='asc' ? '&#9650;' : '&#9660;';
    var tip = !on ? 'Sort by ' + c.label : sortState.dir==='cal' ? 'Calendar order: upcoming soonest first, then past (click: oldest first)' :
      sortState.dir==='asc' ? (c.key==='date' ? 'Oldest first (click: newest first)' : 'Ascending (click: descending)') :
      (c.key==='date' ? 'Newest first (click: calendar order)' : 'Descending (click: ascending)');
    return '<th data-sortkey="'+c.key+'" title="'+tip+'">'+c.label+' <span class="arrow">'+arrow+'</span></th>';
  }}).join('');
  document.getElementById('tableHead').innerHTML = html;
  document.querySelectorAll('[data-sortkey]').forEach(function(th){{
    th.addEventListener('click', function(){{
      var k = th.getAttribute('data-sortkey');
      if (sortState.key===k && k==='date') sortState.dir = {{cal:'asc', asc:'desc', desc:'cal'}}[sortState.dir];
      else if (sortState.key===k) sortState.dir = sortState.dir==='asc' ? 'desc' : 'asc';
      else sortState = {{key:k, dir: k==='date' ? 'cal' : 'asc'}};
      renderTableHead();
      renderAllTable(document.getElementById('searchBox').value);
    }});
  }});
}}

// Next Date of Hearing is entered by hand and synced across devices through
// next_dates.json in the repo (written with the same GitHub sign-in as Fetch
// cases). Keyed per hearing row so it survives the dashboard being regenerated.
// localStorage holds a cache plus any edits not yet saved to GitHub.
var NEXT_DATES_PATH = 'next_dates.json';
var NEXT_DATE_KEY = 'next_hearing_dates';
var NEXT_DATE_PENDING_KEY = 'next_hearing_dates_pending';
function readLocalJson(key){{
  try {{ return JSON.parse(localStorage.getItem(key) || '{{}}') || {{}}; }} catch (e){{ return {{}}; }}
}}
function writeLocalJson(key, obj){{
  try {{ localStorage.setItem(key, JSON.stringify(obj)); }} catch (e){{}}
}}
var nextDates = readLocalJson(NEXT_DATE_KEY);
var nextDatesPending = readLocalJson(NEXT_DATE_PENDING_KEY);  // id -> date, or '' to clear
var nextDatesSaveTimer = null;
var nextDatesSaving = false;

function nextDateId(e){{
  var id = [e.date||'', e.court||'', e.caseNo||e.caseName||'', e.sr||''].join('|');
  // Srinagar ids are unchanged from before Jammu/Ladakh were read, so dates
  // already saved in next_dates.json still apply
  return caseWing(e) === 'Srinagar' ? id : caseWing(e) + '|' + id;
}}
function applyPending(base){{
  var out = Object.assign({{}}, base);
  Object.keys(nextDatesPending).forEach(function(id){{
    if (nextDatesPending[id]) out[id] = nextDatesPending[id]; else delete out[id];
  }});
  return out;
}}
function nextDateSyncStatus(msg, kind){{
  var el = document.getElementById('nextDateSync');
  if (!el) return;
  el.innerHTML = msg;
  el.className = 'next-date-sync' + (kind ? ' ' + kind : '');
  var btn = el.querySelector('[data-nd-signin]');
  if (btn) btn.addEventListener('click', function(ev){{ ev.preventDefault(); startGithubSignIn(false); }});
}}
function setNextDate(id, val){{
  nextDatesPending[id] = val || '';
  writeLocalJson(NEXT_DATE_PENDING_KEY, nextDatesPending);
  nextDates = applyPending(nextDates);
  writeLocalJson(NEXT_DATE_KEY, nextDates);
  clearTimeout(nextDatesSaveTimer);
  nextDatesSaveTimer = setTimeout(saveNextDates, 800);
}}
function utf8ToB64(s){{
  var bytes = new TextEncoder().encode(s), bin = '';
  for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}}
// A JSON file the dashboard keeps in the repo (next_dates.json,
// title_watches.json). Returns {{data, sha}}; sha is null when the file doesn't
// exist yet or there's no token (read anonymously, read-only).
function fetchSyncedFile(path, empty){{
  if (ghToken()){{
    return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/contents/' + path + '?ref=' + GH_BRANCH, {{cache: 'no-store'}})
      .then(function(resp){{
        if (resp.status === 404) return {{data: empty, sha: null}};
        if (!resp.ok) throw new Error('status ' + resp.status);
        return resp.json().then(function(data){{
          var text = b64ToUtf8(data.content);
          return {{data: text ? JSON.parse(text) : empty, sha: data.sha}};
        }});
      }});
  }}
  return fetch('https://raw.githubusercontent.com/' + GH_OWNER + '/' + GH_REPO + '/' + GH_BRANCH + '/' + path + '?t=' + Date.now(), {{cache: 'no-store'}})
    .then(function(resp){{
      if (resp.status === 404) return {{data: empty, sha: null}};
      if (!resp.ok) throw new Error('status ' + resp.status);
      return resp.json().then(function(d){{ return {{data: d, sha: null}}; }});
    }});
}}
// Writes a synced file back with the signed-in user's token. `change` gets the
// latest content and returns the new content; on a conflict (someone else
// saved in between) it's re-read and `change` applied again.
function saveSyncedFile(path, empty, message, change, attempt){{
  attempt = attempt || 0;
  return fetchSyncedFile(path, empty).then(function(f){{
    var next = change(f.data);
    var body = {{message: message, content: utf8ToB64(JSON.stringify(next, null, 2) + '\\n'), branch: GH_BRANCH}};
    if (f.sha) body.sha = f.sha;
    return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/contents/' + path, {{
      method: 'PUT',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify(body)
    }}).then(function(resp){{
      if ((resp.status === 409 || resp.status === 422) && attempt < 3) return saveSyncedFile(path, empty, message, change, attempt + 1);
      if (resp.status === 401 || resp.status === 403 || resp.status === 404){{
        throw new Error('GitHub refused the save (status ' + resp.status + '). Sign in again with GitHub \\u2014 a pasted token needs Contents: write.');
      }}
      if (!resp.ok) throw new Error('GitHub returned status ' + resp.status);
      return next;
    }});
  }});
}}
function fetchNextDatesFile(){{
  return fetchSyncedFile(NEXT_DATES_PATH, {{}}).then(function(f){{ return {{dates: f.data || {{}}, sha: f.sha}}; }});
}}
function loadNextDates(){{
  if (nextDatesSaving) return Promise.resolve();
  return fetchNextDatesFile().then(function(f){{
    nextDates = applyPending(f.dates || {{}});
    writeLocalJson(NEXT_DATE_KEY, nextDates);
    renderAllTable(document.getElementById('searchBox').value);
    if (Object.keys(nextDatesPending).length) saveNextDates();
    else if (ghToken()) nextDateSyncStatus('Next dates synced across your devices.', 'ok');
    else nextDateSyncStatus('Showing synced next dates. <a href="#" data-nd-signin>Sign in with GitHub</a> to edit them on this device.', '');
  }}).catch(function(err){{
    console.warn('Next dates load failed:', err.message);
  }});
}}
function saveNextDates(attempt){{
  attempt = attempt || 0;
  if (!Object.keys(nextDatesPending).length) return;
  if (!ghToken()){{
    nextDateSyncStatus('Saved on this device only. <a href="#" data-nd-signin>Sign in with GitHub</a> to sync to your other devices.', 'err');
    return;
  }}
  if (nextDatesSaving && !attempt) return;
  nextDatesSaving = true;
  nextDateSyncStatus('Saving next dates\\u2026', '');
  var sending = Object.assign({{}}, nextDatesPending);
  fetchNextDatesFile().then(function(f){{
    // Apply only this device's edits on top of the latest file, so edits made
    // on another device in the meantime aren't overwritten.
    var merged = applyPending(f.dates || {{}});
    var body = {{
      message: 'Update next hearing dates',
      content: utf8ToB64(JSON.stringify(merged, null, 2) + '\\n'),
      branch: GH_BRANCH
    }};
    if (f.sha) body.sha = f.sha;
    return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/contents/' + NEXT_DATES_PATH, {{
      method: 'PUT',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify(body)
    }}).then(function(resp){{
      if ((resp.status === 409 || resp.status === 422) && attempt < 3) return 'retry';
      if (resp.status === 401 || resp.status === 403 || resp.status === 404){{
        throw new Error('GitHub refused the save (status ' + resp.status + '). Sign in again with GitHub \\u2014 a pasted token needs Contents: write.');
      }}
      if (!resp.ok) throw new Error('GitHub returned status ' + resp.status);
      // Drop the edits we just sent, keeping any made while the save was in flight.
      Object.keys(sending).forEach(function(id){{
        if (nextDatesPending[id] === sending[id]) delete nextDatesPending[id];
      }});
      writeLocalJson(NEXT_DATE_PENDING_KEY, nextDatesPending);
      nextDates = applyPending(merged);
      writeLocalJson(NEXT_DATE_KEY, nextDates);
      return 'ok';
    }});
  }}).then(function(result){{
    if (result === 'retry') return saveNextDates(attempt + 1);
    nextDatesSaving = false;
    if (Object.keys(nextDatesPending).length) return saveNextDates();
    nextDateSyncStatus('Saved \\u2014 synced across your devices.', 'ok');
  }}).catch(function(err){{
    nextDatesSaving = false;
    nextDateSyncStatus('Not synced yet: ' + esc(err.message) + ' <a href="#" data-nd-signin>Sign in with GitHub</a>', 'err');
  }});
}}

// Your own entry always wins; the court site's date only fills an empty field,
// and if the two disagree the site's is shown underneath so a change is visible.
// The latest order's "List on ..." date (orderNext) also only fills an empty
// field, and isn't saved unless you edit it. If it disagrees with a stored
// date you're asked; Keep remembers that answer (as "order-kept:<id>" in
// next_dates.json) until a newer order gives a different date.
function nextDateCellHtml(e){{
  var nd = e.nextDate || '';
  var id = nextDateId(e);
  var auto = e.nextDateFromSite || e.nextDateFromOrder;
  var cls = 'next-date' + (nd ? '' : ' empty') + (auto ? ' from-site' : '');
  var note = '';
  if (e.nextDateFromOrder) note = '<div class="nd-note">from order of '+esc(fmtOrderDate(e.orderNext.orderDate))+'</div>';
  else if (e.nextDateFromSite) note = '<div class="nd-note">from court site</div>';
  else if (e.siteNextDate && e.siteNextDate !== nd) note = '<div class="nd-note diff">Court site: '+esc(fmtDate(e.siteNextDate))+'</div>';
  var on = e.orderNext;
  if (on && nd && !e.nextDateFromOrder && on.date !== nd && nextDates['order-kept:' + id] !== on.date){{
    note += '<div class="nd-prompt" title="'+esc(on.phrase)+'">Order of '+esc(fmtOrderDate(on.orderDate))+' says next date is <b>'+
      esc(fmtOrderDate(on.date))+'</b>, currently stored as '+esc(fmtOrderDate(nd))+'. Update?'+
      '<span class="nd-prompt-btns"><button type="button" class="chip-btn" data-nd-accept="'+esc(id)+'" data-nd-date="'+esc(on.date)+'">Update</button>'+
      '<button type="button" class="chip-btn" data-nd-keep="'+esc(id)+'" data-nd-date="'+esc(on.date)+'">Keep '+esc(fmtOrderDate(nd))+'</button></span></div>';
  }}
  return '<td><input type="date" class="'+cls+'" data-nextid="'+esc(id)+'" value="'+esc(nd)+'" aria-label="Next date of hearing" />'+note+'</td>';
}}
// The next date the case's most recent order gives, if it's after the hearing
// this row is for (an older order's date has already passed).
function orderNextFor(e){{
  var info = ORDERS_BY_CASE[entryCaseKey(e)];
  if (!info || !info.orders.length) return null;
  var newest = info.orders[0].date;
  var o = info.orders.filter(function(x){{ return x.date === newest && x.nextDate; }})[0];
  if (!o || o.nextDate <= (e.date || '')) return null;
  return {{date: o.nextDate, orderDate: o.date, phrase: o.nextDateText}};
}}

// Sr No and Court No are a few characters; a value much longer than that is
// a misread cause-list page (one once ran to 19,000 characters and, being
// unwrapped, pushed every column after it ~130,000px off-screen). Shorten
// it, keeping the full text on hover.
function shortCellHtml(v, max){{
  var s = String(v == null || v === '' ? '\\u2014' : v);
  if (s.length <= max) return esc(s);
  return '<span class="clipped" title="'+esc(s.slice(0, 2000))+'">'+esc(s.slice(0, max))+'\\u2026</span>';
}}

function tableRowHtml(e, pinned){{
  var earlier = (e.earlierDates && e.earlierDates.length) ?
    '<div class="nd-note">earlier: '+e.earlierDates.map(function(d){{ return esc(fmtDateShort(d)); }}).join(', ')+'</div>' : '';
  var alsoToday = e.hasToday && e.date !== todayIso() ? '<div class="nd-note today-note">also listed today</div>' : '';
  var title = e.caseName || e.caseNo || '\\u2014';
  return '<tr'+((e.hasToday || pinned) ? ' class="today-row"' : '')+'>'+
    '<td class="mono">'+selBoxHtml('case', e.caseId, selectedCases[e.caseId], 'Select this case')+esc(e.date||'\\u2014')+alsoToday+earlier+'</td>'+
    '<td class="wrap-cell case-cell" title="'+esc(title)+'"><div class="case-title">'+esc(title)+'</div>'+
      (e.caseName && e.caseNo ? '<div class="case-no">'+esc(e.caseNo)+'</div>' : '')+
      '<div class="case-wing">'+wingTagHtml(e)+'</div>'+
      (title.length + (e.caseNo||'').length > 160 ? '<button type="button" class="case-more" data-case-more>more</button>' : '')+'</td>'+
    nextDateCellHtml(e)+
    '<td class="order-cell">'+orderCellHtml(e)+'</td>'+
    '</tr>'+caseDetailRowHtml(e);
}}

// The Order column: the latest order's date and the gist of what it says,
// with its full text one click away (opened inside the cell, scrollable,
// so a long order can't stretch the table), its PDF, and the case's other
// orders. Full texts come from latest_orders.json.
var expandedOrderText = {{}};   // caseKey() -> true while the full text is shown
function orderGist(text){{
  var t = String(text || '');
  // the operative part follows the last "ORDER" heading (often spaced
  // "O R D E R") and its date; fall back to the start of the text
  var re = /\\bO\\s?R\\s?D\\s?E\\s?R\\b/g, m, at = -1;
  while ((m = re.exec(t)) !== null) at = re.lastIndex;
  var s = at >= 0 ? t.slice(at) : t;
  // "(ORDER)\\n21.09.2026\\n01. ..." : drop the heading's ")" and the order date
  s = s.replace(/^[\\s:.()\\-]*(\\d{{1,2}}[.\\-\\/]\\d{{1,2}}[.\\-\\/]\\d{{2,4}})?[\\s:.()\\-]*/, '');
  // stop at the signature: "(YASH PAUL BOURNEY) JUDGE SRINAGAR 05.10.2026"
  // (or "JAMMU (SANJAY DHAR) (TASHI RABSTAN) 28.01.2021 JUDGE")
  var sig = /(?:\\b(?:SRINAGAR|JAMMU)\\b\\s*:?\\s*)?\\(\\s*[A-Z][^()]{{2,60}}\\)\\s*(?:\\(\\s*[A-Z][^()]{{2,60}}\\)\\s*)*(?:\\d{{1,2}}[.\\-\\/]\\d{{1,2}}[.\\-\\/]\\d{{2,4}}\\s*)?(?:JUDGE|CHIEF\\s+JUSTICE|REGISTRAR)/i.exec(s);
  if (sig && sig.index > 0) s = s.slice(0, sig.index);
  s = s.replace(/\\s+/g, ' ').trim();
  return s.length > 180 ? s.slice(0, 180).replace(/\\s\\S*$/, '') + '\\u2026' : s;
}}
// No latest_orders.json entry (e.g. before the first order run writes it):
// date, PDF and the case's orders from orders_index.json, without the text.
function latestFromIndex(ck){{
  var info = ORDERS_BY_CASE[ck];
  if (!info || !info.orders.length) return null;
  var o = info.orders[0];
  return {{date: o.date, no: o.no, judge: o.judge, pdf: o.pdf, next_date: o.nextDate, text: '', no_text: o.noText, textMissing: !o.noText}};
}}
function orderCellHtml(e){{
  var ck = entryCaseKey(e), lo = e.latestOrder, info = ORDERS_BY_CASE[ck];
  if (!lo) return '<span class="ord-none">No orders yet</span>';
  var html = '<div class="ord-meta">'+esc(fmtOrderDate(lo.date))+(lo.no != null ? ' \\u00b7 No. '+esc(lo.no) : '')+'</div>';
  if (lo.textMissing){{
    html += '<div class="ord-none">Text appears after the next order check \\u2014 open the PDF meanwhile.</div>';
  }} else if (lo.no_text || !lo.text){{
    html += '<div class="cd-flag">Scanned image \\u2014 no text extracted yet</div>';
  }} else {{
    html += '<div class="ord-gist">'+esc(orderGist(lo.text))+'</div>';
  }}
  var links = [];
  if (lo.text && !lo.no_text) links.push('<button type="button" class="ord-link" data-order-text="'+esc(ck)+'" aria-expanded="'+(expandedOrderText[ck] ? 'true' : 'false')+'">'+
    (expandedOrderText[ck] ? 'Hide full text \\u25b4' : 'Full text \\u25be')+'</button>');
  if (lo.pdf) links.push('<a class="ord-link" href="'+esc(lo.pdf)+'" target="_blank" rel="noopener">PDF</a>');
  if (info) links.push('<button type="button" class="ord-link" data-orders-case="'+esc(ck)+'" aria-expanded="'+(expandedCases[ck] ? 'true' : 'false')+'">'+
    (expandedCases[ck] ? '\\u25be ' : '\\u25b8 ')+'All '+info.count+' order'+(info.count === 1 ? '' : 's')+'</button>');
  html += '<div class="ord-links">'+links.join('')+'</div>';
  if (expandedOrderText[ck] && lo.text) html += '<div class="ord-full">'+esc(lo.text)+'</div>';
  return html;
}}

// All cases shows each case once, on its latest hearing. A case is identified
// by its first main case number: the number sits outside round brackets
// ("WP(C) 1319/2025"; "CM(5339/2026)" is an application inside it), and
// anything in square brackets is a related lower-court case, so it's skipped.
function caseKey(caseNo){{
  var s = String(caseNo||'').replace(/\\[[^\\]]*\\]/g, ' ');
  var re = /([A-Za-z][A-Za-z.]*(?:\\([A-Za-z]+\\))?)[\\s-]*(\\d+)\\s*\\/\\s*(\\d{{4}})/g, m;
  while ((m = re.exec(s)) !== null){{
    var before = s.slice(0, m.index);
    if ((before.match(/\\(/g) || []).length > (before.match(/\\)/g) || []).length) continue;
    return m[1].toUpperCase().replace(/[^A-Z]/g, '') + parseInt(m[2], 10) + '/' + m[3];
  }}
  return null;
}}
// The wing/bench a hearing is listed in. Rows saved before Jammu and Ladakh
// were read have no wing: they all came from the Srinagar list.
var WING_NAMES = {{Srinagar: 'Srinagar Wing', Jammu: 'Jammu Wing', Ladakh: 'Ladakh Bench'}};
function caseWing(e){{ return (e && e.wing) || 'Srinagar'; }}
function wingTagHtml(e){{
  var w = caseWing(e);
  return '<span class="wing-tag" title="'+esc(WING_NAMES[w] || w)+'">'+esc(w)+'</span>';
}}
// Case numbers are per wing (a Jammu WP(C) 1/2026 is not the Srinagar one),
// so the wing is part of a case's identity. Srinagar keys stay bare.
function wingKey(k, wing){{
  if (!k) return k;
  return (!wing || wing === 'Srinagar') ? k : wing.toUpperCase() + ':' + k;
}}
function entryCaseKey(e){{ return wingKey(caseKey(e.caseNo), caseWing(e)); }}
// orders_index.json / latest_orders.json name Jammu and Ladakh cases
// "WP(C) 1/2026 [Jammu]"; show them without the suffix, next to a wing tag.
function plainCaseKey(key){{ return String(key||'').replace(/\s*\[[^\]]*\]\s*$/, ''); }}
function effectiveNextDate(e){{
  var id = nextDateId(e);
  var mine = nextDates[id] || '', site = nextDates['site:' + id] || '';
  return {{nextDate: mine || site, siteNextDate: site, nextDateFromSite: !mine && !!site}};
}}
// A caveat is lodged for one matter and stays with it when the case is
// renumbered (e.g. FAO 26/2026 converted to RFA 92/2026), so hearings that
// share a caveat number are the same case even if the case number changed.
function caveatKeys(caseNo){{
  var s = String(caseNo||'').replace(/\\[[^\\]]*\\]/g, ' ');
  var re = /caveat\\s*(\\d+)\\s*\\/\\s*(\\d{{4}})/gi, m, keys = [];
  while ((m = re.exec(s)) !== null) keys.push('CAVEAT' + parseInt(m[1], 10) + '/' + m[2]);
  return keys;
}}
function caseLinkKeys(e){{
  var w = caseWing(e);
  var k = caseKey(e.caseNo) || ('name:' + String(e.caseName||'').toUpperCase().replace(/[^A-Z]/g, ''));
  return [k].concat(caveatKeys(e.caseNo)).map(function(x){{ return wingKey(x, w); }});
}}
function groupByCase(list){{
  // union-find over hearings: any shared case number or caveat links them
  var parent = list.map(function(_, i){{ return i; }});
  function find(i){{ while (parent[i] !== i){{ parent[i] = parent[parent[i]]; i = parent[i]; }} return i; }}
  var owner = {{}};
  list.forEach(function(e, i){{
    caseLinkKeys(e).forEach(function(k){{
      if (k in owner) parent[find(i)] = find(owner[k]); else owner[k] = i;
    }});
  }});
  var groups = {{}}, order = [];
  list.forEach(function(e, i){{
    var k = find(i);
    if (!groups[k]){{ groups[k] = []; order.push(k); }}
    groups[k].push(e);
  }});
  return order.map(function(k){{
    var rows = groups[k].slice().sort(function(a,b){{ return String(b.date||'').localeCompare(String(a.date||'')); }});
    var latest = Object.assign({{}}, rows[0], effectiveNextDate(rows[0]));
    var people = [];
    rows.forEach(function(r){{
      (r.people || (r.person ? [r.person] : [])).forEach(function(p){{ if (people.indexOf(p) === -1) people.push(p); }});
    }});
    latest.people = people;
    latest.person = people.join(', ');
    var linkKeys = [];
    rows.forEach(function(r){{ caseLinkKeys(r).forEach(function(k){{ if (linkKeys.indexOf(k) === -1) linkKeys.push(k); }}); }});
    latest.linkKeys = linkKeys;
    latest.caseId = caseLinkKeys(rows[0])[0];
    var titles = [];
    rows.forEach(function(r){{ (r.titles||[]).forEach(function(t){{ if (titles.indexOf(t) === -1) titles.push(t); }}); }});
    latest.titles = titles;
    // case names sometimes pick up page-header text from the PDF; the shortest is the clean one
    rows.forEach(function(r){{
      if (r.caseName && (!latest.caseName || r.caseName.length < latest.caseName.length)) latest.caseName = r.caseName;
    }});
    // no next date on the latest hearing: use one set on an earlier hearing, if it's still ahead of it
    if (!latest.nextDate){{
      rows.slice(1).forEach(function(r){{
        var nd = effectiveNextDate(r);
        if (nd.nextDate && nd.nextDate > (latest.date||'') && nd.nextDate > (latest.nextDate||'')) Object.assign(latest, nd);
      }});
    }}
    latest.earlierDates = rows.slice(1).map(function(r){{ return r.date; }}).filter(Boolean);
    var today = todayIso();
    latest.hasToday = rows.some(function(r){{ return r.date === today; }});
    latest.caseTitle = latest.caseName || latest.caseNo || '';
    latest.latestOrder = LATEST_ORDERS[entryCaseKey(latest)] || latestFromIndex(entryCaseKey(latest));
    latest.orderDate = latest.latestOrder ? latest.latestOrder.date || '' : '';
    latest.orderNext = orderNextFor(latest);
    if (latest.orderNext && !latest.nextDate){{   // pre-fill only; nothing is saved
      latest.nextDate = latest.orderNext.date;
      latest.nextDateFromOrder = true;
    }}
    return latest;
  }});
}}

// A case can be grouped around several hearing dates (see groupByCase):
// e.date is only the latest one, so matching a calendar day has to check
// earlierDates too, or a case listed that day under an older sitting would
// silently disappear from the filtered All Cases view.
function caseListedOn(e, iso){{
  return e.date === iso || (e.earlierDates || []).indexOf(iso) !== -1;
}}
function caseOnCalendarDay(e, iso){{ return caseListedOn(e, iso) || orderNextDateOf(e) === iso; }}
function updateAllDateFilterChip(n){{
  var chip = document.getElementById('allDateFilter');
  if (!selectedDate){{ chip.style.display = 'none'; return; }}
  chip.style.display = 'inline-flex';
  chip.textContent = fmtDate(selectedDate)+' \\u00b7 '+n+' case'+(n === 1 ? '' : 's');
}}
function renderAllTable(q){{
  var list = groupByCase(filtered());
  if (selectedDate) list = list.filter(function(e){{ return caseOnCalendarDay(e, selectedDate); }});
  document.getElementById('allCount').textContent = list.length;
  updateAllDateFilterChip(list.length);
  if (q){{
    q = q.toLowerCase();
    // every field, shown or not: court, Sr No, bench and advocate aren't
    // columns any more, and the latest order's full text is searched too
    list = list.filter(function(e){{
      return ((WING_NAMES[caseWing(e)]||'')+' '+(e.court||'')+(e.sr||'')+(e.caseNo||'')+(e.caseName||'')+(e.date||'')+(e.snippet||'')+foundByText(e)+(e.bench||'')+(e.nextDate||'')+(e.earlierDates||[]).join(' ')+
        ' '+(e.latestOrder ? (e.latestOrder.date||'')+' '+(e.latestOrder.text||'') : '')).toLowerCase().indexOf(q)!==-1;
    }});
  }}
  list.sort(cmpBy(sortState.key, sortState.dir));
  CASES_SHOWN = list;
  list.forEach(function(e){{ CASE_BY_ID[e.caseId] = e; }});
  var cols = TABLE_COLS.length, html = '';
  var row = function(e){{ return tableRowHtml(e); }};   // not .map(tableRowHtml): map's index would land in "pinned"
  if (selectedDate){{
    // already narrowed to one calendar day: a pinned group would just repeat it
    html += list.map(row).join('');
  }} else {{
    // Pin the date the calendar and the "Next Hearing" card point at: today
    // if today has cases, otherwise the nearest upcoming date that does
    // (today 0 and tomorrow 3: those 3 go on top, whatever the sort).
    var today = todayIso();
    var future = filtered().map(function(m){{ return m.date; }}).filter(function(d){{ return d && d >= today; }}).sort();
    var pinDate = future.length ? future[0] : null;
    var pinned = pinDate ? list.filter(function(e){{ return caseListedOn(e, pinDate); }}) : [];
    var rest = pinned.length ? list.filter(function(e){{ return !caseListedOn(e, pinDate); }}) : list;
    if (pinned.length){{
      var pinLabel = (pinDate === today ? 'Today' : 'Next hearing') + ' \\u00b7 ' + esc(fmtOrderDate(pinDate));
      html += '<tr class="group-row group-today"><td colspan="'+cols+'">'+pinLabel+
        ' \\u00b7 '+pinned.length+' case'+(pinned.length === 1 ? '' : 's')+'</td></tr>' +
        pinned.map(function(e){{ return tableRowHtml(e, true); }}).join('');
      if (rest.length) html += '<tr class="group-row"><td colspan="'+cols+'">All other cases</td></tr>';
    }}
    html += rest.map(row).join('');
  }}
  var body = document.getElementById('tableBody');
  body.innerHTML = list.length ? html :
    '<tr><td colspan="'+cols+'"><div class="empty-state">No cases found.</div></td></tr>';
  body.querySelectorAll('[data-nextid]').forEach(function(inp){{
    inp.addEventListener('change', function(){{
      setNextDate(inp.getAttribute('data-nextid'), inp.value);
      inp.classList.toggle('empty', !inp.value);
    }});
  }});
  fitCaseDetails();
  loadLastOrderTexts();
  renderCaseSelBar();
}}

function courtSortKey(e){{
  var n = parseFloat(e.court);
  return isNaN(n) ? 9999 : n;
}}
function srSortKey(e){{
  var n = parseFloat(e.sr);
  return isNaN(n) ? 9999 : n;
}}

function renderTodayWidget(){{
  var today = todayIso();
  var list = filtered().filter(function(m){{return m.date===today;}});
  list = list.slice().sort(function(a,b){{
    var c = caseWing(a).localeCompare(caseWing(b)) || courtSortKey(a)-courtSortKey(b);
    return c!==0 ? c : srSortKey(a)-srSortKey(b);
  }});
  document.getElementById('twCount').textContent = list.length;
  document.getElementById('twDot').className = 'tw-dot' + (list.length ? '' : ' idle');
  var body = document.getElementById('todayWidgetBody');
  if (!list.length){{
    body.innerHTML = '<div class="tw-empty">No hearings found for today.</div>';
    return;
  }}
  body.innerHTML = list.map(function(e){{
    var advLine = foundByHtml(e) ? '<div class="tw-adv">'+foundByHtml(e)+'</div>' : '';
    return '<div class="tw-row">'+
      '<div class="tw-sr">'+shortCellHtml(e.sr, 8)+'</div>'+
      '<div class="tw-court">Crt<b>'+esc(e.court||'\\u2014')+'</b></div>'+
      '<div class="tw-case">'+wingTagHtml(e)+esc(e.caseName||e.caseNo||'\\u2014')+advLine+liveCaseLineHtml(liveCaseInfo(e))+'</div>'+
      '</div>';
  }}).join('');
}}

// Hidden/minimized panels (the Display Board, Upcoming Cases, each wing of
// the board) stay as you left them across visits; saved per panel in
// localStorage like the theme ('1' hidden, '0' shown). `dflt` is used until
// you've chosen: the Display Board and Upcoming Cases start hidden.
function isMinimized(key, dflt){{
  try {{
    var v = localStorage.getItem('minimized:' + key);
    return v === '1' ? true : v === '0' ? false : !!dflt;
  }} catch (e){{ return !!dflt; }}
}}
function setMinimized(key, on){{
  try {{ localStorage.setItem('minimized:' + key, on ? '1' : '0'); }} catch (e){{}}
}}
function toggleIconHtml(collapsed){{ return collapsed ? '&#9633;' : '&#8722;'; }}
function setPanelBtn(btn, shown, name){{
  btn.innerHTML = '<span class="pb-mark" aria-hidden="true"></span>' + (shown ? 'Hide ' : 'Show ') + name;
  btn.setAttribute('aria-expanded', shown ? 'true' : 'false');
}}
function setAgendaShown(shown){{
  document.getElementById('agendaCard').classList.toggle('collapsed', !shown);
  setPanelBtn(document.getElementById('agendaToggle'), shown, 'Upcoming Cases');
}}
function agendaShown(){{ return !document.getElementById('agendaCard').classList.contains('collapsed'); }}
// show/hide from its button or header: saved, and from what's on screen now
function toggleAgenda(){{ var on = !agendaShown(); setMinimized('agenda', !on); setAgendaShown(on); }}
// Court orders (every order of every case, with search and bulk delete):
// hidden until opened. A case's own orders open from its row in All cases.
function setOrdersShown(shown){{
  document.getElementById('ordersCard').hidden = !shown;
  setPanelBtn(document.getElementById('ordersToggleBtn'), shown, 'Court Orders');
}}
function applyOrdersMinimized(){{ setOrdersShown(!isMinimized('orders', true)); }}
function toggleOrders(){{
  var on = document.getElementById('ordersCard').hidden;
  setMinimized('orders', !on); setOrdersShown(on);
  if (on) document.getElementById('ordersCard').scrollIntoView({{behavior: 'smooth', block: 'start'}});
}}
function applyAgendaMinimized(){{ setAgendaShown(!isMinimized('agenda', true)); }}
// a calendar day was picked: show its cases, without changing the saved choice
function showAgendaForNow(){{ setAgendaShown(true); }}

function renderBoard(){{
  var row = document.getElementById('boardRow');
  var toggleRow = document.getElementById('boardToggleRow');
  var wings = (BOARD && typeof BOARD === 'object') ? Object.keys(BOARD) : [];
  if (!wings.length){{ row.style.display = 'none'; toggleRow.hidden = true; return; }}
  // the whole board sits behind one button, hidden until you open it
  var shown = !isMinimized('board', true);
  toggleRow.hidden = false;
  setPanelBtn(document.getElementById('boardToggleBtn'), shown, 'Display Board');
  row.style.display = shown ? 'grid' : 'none';
  row.innerHTML = wings.map(function(name){{
    var w = BOARD[name];
    var badge = w.idle
      ? '<span class="wing-badge idle">No cases now</span>'
      : '<span class="wing-badge active">Live</span>';
    var body = '';
    if (!w.idle && w.courts && w.courts.length){{
      body += w.courts.map(function(c){{
        var coram = c.coram ? '<div class="board-court-coram">'+esc(c.coram)+'</div>' : '';
        var mine = myCasesToday(c.court, name).slice().sort(function(a,b){{ return srSortKey(a)-srSortKey(b); }});
        var mineHtml = '';
        if (mine.length){{
          var cd = myCourtData[courtDataKey(name, c.court)];
          mineHtml = '<div class="board-mine">' + mine.map(function(m){{
            return '<div class="board-mine-row"><span>Your Sr <b>'+shortCellHtml(m.sr, 8)+'</b></span>'+
              liveCaseParts(liveCaseInfo(m), false)+'</div>';
          }}).join('') +
          (cd && cd.error && !cd.data ? '<div class="board-court-hint">Couldn\\u2019t load case statuses: '+esc(cd.error)+'</div>' :
           !cd ? '<div class="board-court-hint">Loading case statuses\\u2026</div>' : '') +
          '</div>';
        }}
        return '<button type="button" class="board-court-row" data-wing="'+esc(name)+'" data-court="'+esc(c.court)+'">'+
          '<div><span>Court <b>'+esc(c.court)+'</b></span>'+coram+mineHtml+
          '<span class="board-court-hint">View today\\u2019s list \\u203A</span></div>'+
          '<span class="board-now">Now at Sr <b>'+esc(c.item)+'</b>'+nowAtListHtml(courtPageData(name, c.court), c.item)+'</span></button>';
      }}).join('');
    }} else if (!w.idle && w.raw_status_rows && w.raw_status_rows.length){{
      body += w.raw_status_rows.map(function(l){{ return '<div class="board-court-row">'+esc(l)+'</div>'; }}).join('');
    }} else if (w.idle) {{
      body += '<div class="board-empty">No courts currently in session on this board.</div>';
    }}
    if (w.messages && w.messages.length){{
      body += w.messages.map(function(m){{
        return '<div class="board-msg">'+esc(m.text)+'</div>';
      }}).join('');
    }}
    var min = isMinimized('wing:' + name);
    return '<div class="card wing-card'+(min ? ' collapsed' : '')+'">'+
      '<h3 class="collapsible-head" data-wing-head="'+esc(name)+'" title="Click to minimize or expand">'+esc(name)+' '+badge+
      '<button type="button" class="tw-toggle panel-toggle" aria-expanded="'+(min ? 'false' : 'true')+'" aria-label="Minimize or expand '+esc(name)+'">'+
      toggleIconHtml(min)+'</button></h3>'+
      '<div class="wing-body">'+body+'<div class="board-stale-note">'+boardStatusText()+'</div></div></div>';
  }}).join('');
}}

var BOARD_ENDPOINT = 'https://causelist-watcher-oauth.vercel.app/api/display-board';
var BOARD_POLL_MS = 15000;
var boardUpdatedAt = null;
var boardPollTimer = null;

function boardStatusText(){{
  if (boardUpdatedAt === null) return 'Live board \\u2014 connecting for live updates\\u2026';
  var secs = Math.max(0, Math.round((Date.now() - boardUpdatedAt) / 1000));
  var age = secs < 60 ? (secs + 's ago') : (Math.floor(secs / 60) + 'm ago');
  var stale = secs > 45 ? ' (retrying\\u2026)' : '';
  return 'Live board \\u2014 updated ' + age + stale;
}}

function tickBoardStatus(){{
  var notes = document.querySelectorAll('#boardRow .board-stale-note');
  for (var i = 0; i < notes.length; i++) notes[i].textContent = boardStatusText();
}}

function pollBoard(){{
  if (document.hidden) return;
  fetch(BOARD_ENDPOINT, {{cache: 'no-store'}})
    .then(function(resp){{
      if (!resp.ok) throw new Error('status ' + resp.status);
      return resp.json();
    }})
    .then(function(data){{
      if (!data || typeof data !== 'object' || data.error) throw new Error(data && data.error || 'bad response');
      BOARD = data;
      boardUpdatedAt = Date.now();
      renderBoard();
      renderTodayWidget();   // its "court at Sr" line follows the board
      if (openCourt && openCourtData) renderCourtList(openCourtData);
      else if (openCourt) renderCourtListHeader();
      checkCaseReminders();
      refreshMyCourts();
    }})
    .catch(function(err){{
      // keep showing the last good board data; just note the failure
      console.warn('Live board poll failed:', err.message);
    }});
}}

// ---- court list panel: click a court on the live board to see its whole list ----
var COURT_LIST_ENDPOINT = 'https://causelist-watcher-oauth.vercel.app/api/court-list';
var openCourt = null;
var openCourtData = null;

function boardCourt(wing, court){{
  var w = BOARD && BOARD[wing];
  var list = (w && w.courts) || [];
  for (var i = 0; i < list.length; i++) if (String(list[i].court) === String(court)) return list[i];
  return null;
}}

function normCaseNo(s){{ return String(s||'').toUpperCase().replace(/[^A-Z0-9]/g, ''); }}

// ---- live status of my own cases today ----
// Court pages are fetched only for courts where a tracked case is listed
// today and that are on the live board right now. The status per case comes
// from the court page's row colour (parsed server-side); "where the court is
// now" comes only from the Sr No on the main board.
var STATUS_LABELS = {{disposed: 'Disposed', to_be_heard: 'To Be Heard', hearing_complete: 'Hearing Complete'}};
var MY_COURT_REFRESH_MS = 60000;
var myCourtData = {{}};      // courtDataKey(board wing, court) -> {{data, at, error}}
var myCourtInflight = {{}};

function statusPill(status){{
  if (!STATUS_LABELS[status]) return '';
  return '<span class="st-pill st-'+status+'">'+STATUS_LABELS[status]+'</span>';
}}
// Court numbers repeat across wings, so a case is only ever looked up on its
// own wing's part of the board ("Srinagar Wing", "Jammu Wing"). The board has
// no Ladakh section, so a Ladakh case has no live status rather than a wrong one.
function boardWingFor(m){{
  if (!BOARD) return null;
  var w = caseWing(m).toLowerCase();
  var names = Object.keys(BOARD);
  for (var i = 0; i < names.length; i++) if (names[i].toLowerCase().indexOf(w) === 0) return names[i];
  return null;
}}
function boardEntryFor(m){{
  var wing = boardWingFor(m);
  var c = wing ? boardCourt(wing, m.court) : null;
  return c ? {{wing: wing, court: c}} : null;
}}
function courtDataKey(boardWing, court){{ return boardWing + '|' + String(court); }}
// Today's tracked cases, optionally only those in one court of one board wing.
function myCasesToday(court, boardWing){{
  var today = todayIso();
  return MATCHES.filter(function(m){{
    return m.date === today && (court == null || (String(m.court) === String(court) && boardWingFor(m) === boardWing));
  }});
}}
// "CRM(M) 333/2022 CrlM(226/2025)" -> "CRMM3332022": just the main case number.
function mainCaseNo(s){{
  var m = /^.*?\\d+\\s*\\/\\s*\\d{{4}}/.exec(String(s||''));
  return normCaseNo(m ? m[0] : s);
}}
function caseRows(data){{
  var rows = [];
  ((data && data.tables) || []).forEach(function(t){{
    t.rows.forEach(function(r){{ if (r.sr) rows.push(r); }});
  }});
  return rows;
}}
// Finds this tracked case's row on the court page: by case number first,
// then by Sr No (narrowed to the same list section if Sr Nos repeat).
function courtRowForMatch(m, data){{
  var rows = caseRows(data);
  var mc = mainCaseNo(m.caseNo);
  if (mc.length > 3){{
    var byCase = rows.filter(function(r){{ return mainCaseNo(r.caseNo) === mc; }});
    if (byCase.length === 1) return byCase[0];
    if (byCase.length > 1){{
      var same = byCase.filter(function(r){{ return r.sr === String(m.sr); }});
      return same[0] || byCase[0];
    }}
  }}
  var bySr = rows.filter(function(r){{ return r.sr === String(m.sr||''); }});
  if (bySr.length > 1 && m.listType){{
    bySr = bySr.filter(function(r){{ return String(r.section||'').toLowerCase() === m.listType.toLowerCase(); }});
  }}
  return bySr.length === 1 ? bySr[0] : null;
}}
// The court page's data for this court, from the status fetch or the open panel.
function courtPageData(wing, court){{
  var cd = myCourtData[courtDataKey(wing, court)];
  if (cd && cd.data) return cd.data;
  if (openCourt && openCourtData && openCourt.wing === wing && String(openCourt.court) === String(court)) return openCourtData;
  return null;
}}
// Which list(s) the court page puts this Sr No in ("Regular", "Supplementary-1", ...).
// The board only gives a bare Sr No; it is unambiguous while numbering runs on
// across lists (as on the court pages seen so far), but if a page ever repeats
// a number in two lists both names are returned rather than guessing.
function listsForSr(data, sr){{
  var lists = [];
  if (!data || sr == null) return lists;
  caseRows(data).forEach(function(r){{
    if (r.sr === String(sr) && r.section && lists.indexOf(r.section) === -1) lists.push(r.section);
  }});
  return lists;
}}
function nowAtListHtml(data, sr){{
  var lists = listsForSr(data, sr);
  if (!lists.length) return '';
  return '<span class="now-list'+(lists.length > 1 ? ' unsure' : '')+'"'+
    (lists.length > 1 ? ' title="This Sr No appears in more than one list on the court\\u2019s page"' : '')+'>'+
    esc(lists.join(' or '))+'</span>';
}}

// {{status, row, nowAt, nowList, ahead}} for a tracked case today; fields are null when unknown.
function liveCaseInfo(m){{
  var entry = boardEntryFor(m);
  var nowAt = entry && entry.court.item ? String(entry.court.item) : null;
  var cd = entry ? myCourtData[courtDataKey(entry.wing, m.court)] : null;
  var row = cd && cd.data ? courtRowForMatch(m, cd.data) : null;
  var status = row ? row.status : null;
  var ahead = null;
  if (nowAt && status === 'to_be_heard'){{
    var a = parseFloat(m.sr), n = parseFloat(nowAt);
    if (!isNaN(a) && !isNaN(n) && a >= n) ahead = a - n;
  }}
  var nowList = nowAt && cd && cd.data ? nowAtListHtml(cd.data, nowAt) : '';
  return {{status: status, row: row, nowAt: nowAt, nowList: nowList, ahead: ahead, onBoard: !!entry}};
}}
function liveCaseParts(info, withNowAt){{
  var parts = [];
  if (info.status) parts.push(statusPill(info.status));
  if (info.ahead === 0) parts.push('<span class="st-pill st-now">Now</span>');
  else if (info.ahead != null) parts.push('<span>'+info.ahead+' ahead</span>');
  if (withNowAt && info.nowAt) parts.push('<span>court at Sr '+esc(info.nowAt)+'</span>'+info.nowList);
  return parts.join('');
}}
function liveCaseLineHtml(info){{
  var inner = liveCaseParts(info, true);
  return inner ? '<div class="st-line">'+inner+'</div>' : '';
}}

// The court page lists each case's next date once it's been heard. Keep it
// (synced like manual dates, under a "site:" key) unless it's no later than
// the hearing itself, which just means the date hasn't been updated yet.
function recordSiteNextDates(boardWing, court, data){{
  myCasesToday(court, boardWing).forEach(function(m){{
    var row = courtRowForMatch(m, data);
    var site = row && row.nextDate;
    if (!site || site <= m.date) return;
    var key = 'site:' + nextDateId(m);
    if (nextDates[key] !== site) setNextDate(key, site);
  }});
}}

function refreshMyCourts(force){{
  if (document.hidden) return;
  var seen = {{}};
  myCasesToday().forEach(function(m){{
    var court = String(m.court||'');
    var entry = court && boardEntryFor(m);
    if (!entry) return;   // not in session, or its wing isn't on the board
    var key = courtDataKey(entry.wing, court);
    if (seen[key] || myCourtInflight[key]) return;   // already handled, or already loading
    seen[key] = true;
    var prev = myCourtData[key];
    if (!force && prev && Date.now() - prev.at < MY_COURT_REFRESH_MS) return;
    myCourtInflight[key] = true;
    var url = COURT_LIST_ENDPOINT + '?wing=' + encodeURIComponent(entry.wing) + '&court=' + encodeURIComponent(court);
    fetch(url, {{cache: 'no-store'}})
      .then(function(resp){{ return resp.json().catch(function(){{ return {{error: 'status ' + resp.status}}; }}); }})
      .then(function(data){{
        if (!data || data.error) throw new Error(data && data.error || 'bad response');
        myCourtData[key] = {{data: data, at: Date.now()}};
        recordSiteNextDates(entry.wing, court, data);
      }})
      .catch(function(err){{
        console.warn(entry.wing + ' court ' + court + ' status fetch failed:', err.message);
        myCourtData[key] = {{data: prev && prev.data, at: Date.now(), error: err.message}};
      }})
      .then(function(){{
        myCourtInflight[key] = false;
        renderBoard();
        renderTodayWidget();
        renderAllTable(document.getElementById('searchBox').value);
      }});
  }});
}}

function firstNumber(cells){{
  for (var i = 0; i < cells.length; i++) if (/^\\d+$/.test(cells[i])) return cells[i];
  return null;
}}

function renderCourtListHeader(){{
  var c = boardCourt(openCourt.wing, openCourt.court);
  document.getElementById('courtModalTitle').textContent = 'Court ' + openCourt.court + ' \\u2014 ' + openCourt.wing;
  var sub = [];
  if (c && c.coram) sub.push(c.coram);
  if (c && c.item){{
    var lists = listsForSr(openCourtData, c.item);
    sub.push('Now calling item ' + c.item + (lists.length ? ' (' + lists.join(' or ') + ' list)' : ''));
  }}
  else sub.push('Not on the live board right now');
  document.getElementById('courtModalSub').textContent = sub.join(' \\u00B7 ');
  return c;
}}

function renderCourtList(data, scrollToCurrent){{
  var c = renderCourtListHeader();
  var current = c && c.item ? String(c.item) : null;
  var today = todayIso();
  var mine = myCasesToday(openCourt.court, openCourt.wing);
  var mineSr = mine.map(function(m){{ return String(m.sr||''); }}).filter(Boolean);
  var mineCase = mine.map(function(m){{ return normCaseNo(m.caseNo); }}).filter(function(s){{ return s.length > 3; }});

  var html = '';
  if (data.notice) html += '<div class="court-panel-note">'+esc(data.notice)+'</div>';
  if (!data.tables || !data.tables.length){{
    html += '<div class="court-panel-err">The court\\u2019s page loaded but had no case list in it.</div>';
  }}
  (data.tables || []).forEach(function(t){{
    html += '<div class="table-scroll"><table class="court-list">';
    var hasStatus = t.rows.some(function(r){{ return r.status; }});
    var width = t.rows.reduce(function(n, r){{ return Math.max(n, r.cells.length); }}, 0) + (hasStatus ? 1 : 0);
    t.rows.forEach(function(r){{
      if (r.header){{
        if (r.cells.length === 1){{
          html += '<tr><th class="court-list-title" colspan="'+width+'">'+esc(r.cells[0])+'</th></tr>';
          return;
        }}
        html += '<tr>' + r.cells.map(function(x){{ return '<th>'+esc(x)+'</th>'; }}).join('') +
          (hasStatus ? '<th>Status</th>' : '') + '</tr>';
        return;
      }}
      var sr = r.sr || firstNumber(r.cells);
      var rowText = normCaseNo(r.cells.join(' '));
      var cls = [];
      if (r.status) cls.push('st-' + r.status);
      if (current && sr === current) cls.push('is-current');
      if ((sr && mineSr.indexOf(sr) !== -1) || mineCase.some(function(n){{ return rowText.indexOf(n) !== -1; }})) cls.push('is-mine');
      var cells = r.cells.map(function(x, i){{
        // 01/01/5000 is the court site's "no date set"
        if (r.sr && i === r.cells.length - 1 && !r.nextDate) x = '';
        return '<td>'+esc(x)+'</td>';
      }}).join('');
      var statusCell = hasStatus ? '<td>'+statusPill(r.status)+
        (current && sr === current ? ' <span class="st-pill st-now">Now</span>' : '')+'</td>' : '';
      html += '<tr'+(cls.length ? ' class="'+cls.join(' ')+'"' : '')+'>' + cells + statusCell + '</tr>';
    }});
    html += '</table></div>';
  }});
  var body = document.getElementById('courtModalBody');
  body.innerHTML = html;
  var cur = scrollToCurrent && body.querySelector('tr.is-current');
  if (cur) cur.scrollIntoView({{block: 'center'}});
}}

function loadCourtList(){{
  if (!openCourt) return;
  var req = openCourt;
  openCourtData = null;
  renderCourtListHeader();
  document.getElementById('courtModalBody').innerHTML = '<div class="court-panel-note">Loading the court\\u2019s list from the High Court site\\u2026</div>';
  var url = COURT_LIST_ENDPOINT + '?wing=' + encodeURIComponent(req.wing) + '&court=' + encodeURIComponent(req.court);
  fetch(url, {{cache: 'no-store'}})
    .then(function(resp){{ return resp.json().catch(function(){{ return {{error: 'status ' + resp.status}}; }}); }})
    .then(function(data){{
      if (openCourt !== req) return;
      if (!data || data.error) throw new Error(data && data.error || 'bad response');
      openCourtData = data;
      renderCourtList(data, true);
      renderBoard();   // the board card can now say which list "Now at Sr" is in
      if (myCasesToday(req.court, req.wing).length){{
        myCourtData[courtDataKey(req.wing, req.court)] = {{data: data, at: Date.now()}};
        recordSiteNextDates(req.wing, req.court, data);
        renderBoard();
        renderTodayWidget();
        renderAllTable(document.getElementById('searchBox').value);
      }}
    }})
    .catch(function(err){{
      if (openCourt !== req) return;
      document.getElementById('courtModalBody').innerHTML =
        '<div class="court-panel-err">Couldn\\u2019t load this court\\u2019s list: '+esc(err.message)+'</div>';
    }});
}}

function openCourtList(wing, court){{
  openCourt = {{wing: wing, court: court}};
  document.getElementById('courtModal').hidden = false;
  loadCourtList();
}}

function closeCourtList(){{
  openCourt = null;
  openCourtData = null;
  document.getElementById('courtModal').hidden = true;
}}

document.getElementById('boardRow').addEventListener('click', function(ev){{
  var btn = ev.target.closest('button.board-court-row');
  if (btn) openCourtList(btn.getAttribute('data-wing'), btn.getAttribute('data-court'));
}});
document.getElementById('courtModalClose').addEventListener('click', closeCourtList);
document.getElementById('courtModalRefresh').addEventListener('click', loadCourtList);
document.getElementById('courtModal').addEventListener('click', function(ev){{
  if (ev.target === this) closeCourtList();
}});
document.addEventListener('keydown', function(ev){{
  if (ev.key === 'Escape' && openCourt) closeCourtList();
}});

function startBoardPolling(){{
  pollBoard();
  if (boardPollTimer) clearInterval(boardPollTimer);
  boardPollTimer = setInterval(pollBoard, BOARD_POLL_MS);
  setInterval(tickBoardStatus, 1000);
  document.addEventListener('visibilitychange', function(){{
    if (!document.hidden) pollBoard();
  }});
}}

var GH_OWNER = 'insim24';
var GH_REPO = 'Cause-List---Watcher';
var GH_WORKFLOW = 'watch.yml';
var GH_BRANCH = 'main';
var GH_API = 'https://api.github.com';
var GH_OAUTH_CLIENT_ID = 'Ov23li1if38IxNLXEcFz';
var OAUTH_REDIRECT_URI = 'https://insim24.github.io/Cause-List---Watcher/causelist_dashboard.html';
var OAUTH_EXCHANGE_URL = 'https://causelist-watcher-oauth.vercel.app/api/github-oauth-exchange';

function ghToken(){{ return localStorage.getItem('gh_pat') || ''; }}
function setGhToken(t){{ if (t) localStorage.setItem('gh_pat', t); }}
function clearGhToken(){{ localStorage.removeItem('gh_pat'); }}
function ensureGhToken(){{
  return ghToken() || null;
}}
function randomOauthState(){{
  var arr = new Uint8Array(16);
  crypto.getRandomValues(arr);
  return Array.prototype.map.call(arr, function(b){{ return b.toString(16).padStart(2, '0'); }}).join('');
}}
function startGithubSignIn(pendingFetch){{
  var state = randomOauthState();
  sessionStorage.setItem('gh_oauth_state', state);
  sessionStorage.setItem('gh_oauth_pending_fetch', pendingFetch ? '1' : '');
  ghStatus('Redirecting to GitHub to sign in\\u2026', '');
  var qs = 'client_id=' + encodeURIComponent(GH_OAUTH_CLIENT_ID) +
    '&scope=' + encodeURIComponent('public_repo,workflow') +
    '&redirect_uri=' + encodeURIComponent(OAUTH_REDIRECT_URI) +
    '&state=' + encodeURIComponent(state);
  window.location.href = 'https://github.com/login/oauth/authorize?' + qs;
}}
function promptForManualToken(){{
  var t = window.prompt('Paste a GitHub personal access token to trigger a fetch.\\n\\nNeeds "repo" + "workflow" scope (classic token), or Actions:write + Contents:write (fine-grained, scoped to this repo).\\n\\nStored ONLY in this browser\\'s local storage \\u2014 never written into this file or committed anywhere.');
  if (t){{
    setGhToken(t.trim());
    triggerFetch();
  }}
}}
function completeGithubOauthIfNeeded(){{
  var params = new URLSearchParams(window.location.search);
  var code = params.get('code');
  var state = params.get('state');
  if (!code || !state) return;

  var expectedState = sessionStorage.getItem('gh_oauth_state') || '';
  sessionStorage.removeItem('gh_oauth_state');
  var pendingFetch = sessionStorage.getItem('gh_oauth_pending_fetch') === '1';
  sessionStorage.removeItem('gh_oauth_pending_fetch');

  var cleanUrl = window.location.origin + window.location.pathname;
  window.history.replaceState({{}}, document.title, cleanUrl);

  if (state !== expectedState){{
    ghStatus('Sign-in failed: state mismatch (possible CSRF). Please try again.', 'err');
    return;
  }}

  ghStatus('Finishing sign-in\\u2026', '');
  fetch(OAUTH_EXCHANGE_URL, {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{code: code}})
  }}).then(function(resp){{
    return resp.json().then(function(data){{
      if (!resp.ok || data.error){{
        throw new Error(data.error || ('exchange failed with status ' + resp.status));
      }}
      return data;
    }});
  }}).then(function(data){{
    setGhToken(data.access_token);
    ghStatus('Signed in.', 'ok');
    loadNextDates();
    syncPushSubscription();   // finishes turning on alerts, if that's what the sign-in was for
    var pendingSearch = sessionStorage.getItem('pending_title_search');
    sessionStorage.removeItem('pending_title_search');
    if (pendingSearch){{
      loadTitleWatches().then(function(){{ runTitleSearch(pendingSearch); }});
    }} else if (pendingFetch){{
      triggerFetch();
    }}
  }}).catch(function(err){{
    ghStatus('Sign-in error: ' + err.message, 'err');
  }});
}}
var ghStatusLead = '';   // prefixed to fetch progress while a search runs it
function ghStatus(msg, kind, link){{
  var el = document.getElementById('fetchStatus');
  el.textContent = ghStatusLead + msg;
  el.className = 'fetch-status' + (kind ? ' ' + kind : '');
  if (link){{
    var a = document.createElement('a');
    a.href = link; a.target = '_blank'; a.rel = 'noopener'; a.textContent = 'View run on GitHub';
    el.appendChild(document.createTextNode(' '));
    el.appendChild(a);
  }}
}}
function ghApi(path, opts){{
  opts = opts || {{}};
  var headers = opts.headers || {{}};
  headers['Authorization'] = 'Bearer ' + ghToken();
  headers['Accept'] = 'application/vnd.github+json';
  opts.headers = headers;
  return fetch(GH_API + path, opts);
}}
function b64ToUtf8(b64){{
  var binary = atob(b64.replace(/\\n/g, ''));
  var bytes = new Uint8Array(binary.length);
  for (var i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return new TextDecoder('utf-8').decode(bytes);
}}
function fetchRepoJson(path){{
  return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/contents/' + path + '?ref=' + GH_BRANCH)
    .then(function(resp){{
      if (!resp.ok) throw new Error('Could not read ' + path + ' (status ' + resp.status + ')');
      return resp.json();
    }})
    .then(function(data){{ return JSON.parse(b64ToUtf8(data.content)); }});
}}
function pollForRun(afterMs, attempt, workflow){{
  attempt = attempt || 0;
  workflow = workflow || GH_WORKFLOW;
  if (attempt > 30) return Promise.reject(new Error('Timed out waiting for the run to appear in the Actions list.'));
  return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/actions/workflows/' + workflow + '/runs?event=workflow_dispatch&per_page=5')
    .then(function(resp){{ return resp.json(); }})
    .then(function(data){{
      var runs = (data.workflow_runs || []).filter(function(r){{ return new Date(r.created_at).getTime() >= afterMs - 5000; }});
      if (runs.length) return runs[runs.length - 1];
      return new Promise(function(resolve){{ setTimeout(resolve, 4000); }}).then(function(){{ return pollForRun(afterMs, attempt + 1, workflow); }});
    }});
}}
function pollRunUntilDone(run, attempt, maxAttempts){{
  attempt = attempt || 0;
  maxAttempts = maxAttempts || 60;
  if (run.status === 'completed') return run;
  if (attempt > maxAttempts) return Promise.reject(new Error('Timed out waiting for the run to finish.'));
  ghStatus('Run is ' + run.status + '\\u2026', '');
  return new Promise(function(resolve){{ setTimeout(resolve, 5000); }})
    .then(function(){{ return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/actions/runs/' + run.id); }})
    .then(function(resp){{ return resp.json(); }})
    .then(function(fresh){{ return pollRunUntilDone(fresh, attempt + 1, maxAttempts); }});
}}
// ---- outcome of the last watcher run (run_status.json, written by the watcher) ----
// A run that couldn't reach the site still "succeeds" (last good data kept,
// retried next time); anything else that goes wrong fails the run, and the
// auto-fix workflow opens a GitHub issue or pull request labelled "autofix".
var RUN_PROBLEMS = {{
  site_unreachable: 'the High Court site wasn\\u2019t responding',
  certificate: 'it couldn\\u2019t connect securely to the High Court site',
  site_error: 'the cause list page returned an error',
  no_links: 'the cause list page had no lists on it (the site may have changed)',
  nothing_parsed: 'the cause list PDFs couldn\\u2019t be read (their layout may have changed)',
  downloads_failed: 'none of the cause list PDFs could be downloaded',
  crash: 'the watcher hit an unexpected error'
}};
var AUTOFIX_URL = 'https://github.com/' + GH_OWNER + '/' + GH_REPO + '/issues?q=label%3Aautofix';
var runStatus = null;

function fmtWhen(iso){{
  var d = new Date(iso);
  return isNaN(d.getTime()) ? '' : d.toLocaleString('en-IN', {{day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit'}});
}}
function runProblemText(st){{
  var p = (st && st.problem) || {{}};
  return RUN_PROBLEMS[p.kind] || 'something went wrong';
}}
// {{html, cls, title}} for the note under the Fetch row, or null when all is well.
function runStatusInfo(st){{
  if (!st || !st.last_run) return null;
  var when = esc(fmtWhen(st.last_run));
  if (st.ok){{
    if (!st.warnings || !st.warnings.length) return null;
    return {{html: 'Last check (' + when + '): ' + esc(st.warnings.join('; ')) + '. Everything else was updated.', cls: ''}};
  }}
  var since = st.last_success ? ' Cases shown are from the last successful check (' + esc(fmtWhen(st.last_success)) + ').' : '';
  var title = st.problem && st.problem.message || '';
  if (st.problem && st.problem.kind === 'site_unreachable'){{
    return {{html: 'At the last check (' + when + ') ' + runProblemText(st) + '.' + since +
      ' It will try again at the next scheduled check, or click Fetch cases to retry now.', cls: '', title: title}};
  }}
  return {{html: 'The last check (' + when + ') failed: ' + runProblemText(st) + '.' + since +
    ' <a href="' + AUTOFIX_URL + '" target="_blank" rel="noopener">Details and fix on GitHub</a>', cls: 'err', title: title}};
}}
function renderRunStatus(){{
  var el = document.getElementById('runStatus');
  var info = runStatusInfo(runStatus);
  el.hidden = !info;
  if (!info) return;
  el.className = 'run-status' + (info.cls ? ' ' + info.cls : '');
  el.innerHTML = info.html;
  el.title = info.title || '';
}}
function loadRunStatus(){{
  return fetchSyncedFile('run_status.json', null).then(function(f){{
    runStatus = f.data;
    renderRunStatus();
    return runStatus;
  }}).catch(function(err){{
    console.warn('Run status load failed:', err.message);
    return null;
  }});
}}

function refreshDataFromRepo(){{
  return fetchRepoJson('cases_auto.json').then(function(matches){{
    ALL_MATCHES = matches;
    applyDeleted();
    return fetchRepoJson('display_board.json').catch(function(){{ return null; }});
  }}).then(function(board){{
    BOARD = board || {{}};
    matchesUpdatedAt = Date.now();
    renderEverything();
    checkCaseReminders();
    return loadRunStatus();
  }}).then(function(st){{
    if (st && st.ok === false){{
      // the run finished but couldn't fetch new data (e.g. site not responding)
      ghStatus('Checked, but ' + runProblemText(st) + ' \\u2014 showing the last good data (see the note below).', 'err');
      return;
    }}
    var lc = document.getElementById('lastChecked');
    if (lc) lc.textContent = 'fetched just now via GitHub Actions';
    ghStatus('Done \\u2014 dashboard updated with the latest data.', 'ok');
  }});
}}
function triggerFetch(){{
  var token = ensureGhToken();
  if (!token){{ startGithubSignIn(true); return Promise.resolve(false); }}
  var btn = document.getElementById('fetchBtn');
  btn.disabled = true;
  var startedAt = Date.now();
  ghStatus('Triggering a fresh fetch\\u2026', '');
  // resolves true once the run succeeded and fresh data is on the page
  return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/actions/workflows/' + GH_WORKFLOW + '/dispatches', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ref: GH_BRANCH}})
  }}).then(function(resp){{
    if (resp.status === 401 || resp.status === 403){{
      clearGhToken();
      throw new Error('That token was rejected (status ' + resp.status + '). Click Fetch cases again to re-enter it.');
    }}
    if (resp.status !== 204){{
      throw new Error('GitHub returned status ' + resp.status + ' when triggering the workflow.');
    }}
    ghStatus('Triggered \\u2014 waiting for the run to start\\u2026', '');
    return pollForRun(startedAt);
  }}).then(function(run){{
    return pollRunUntilDone(run);
  }}).then(function(run){{
    if (!run) return false;
    if (run.conclusion !== 'success'){{
      // a failed run records why in run_status.json before it ends
      return loadRunStatus().then(function(st){{
        var why = st && st.ok === false && Date.parse(st.last_run) >= startedAt - 60000
          ? 'The check failed: ' + runProblemText(st) + '. A fix is being looked into on GitHub.'
          : 'Run finished with status: ' + run.conclusion + '.';
        ghStatus(why, 'err', run.html_url);
        return false;
      }});
    }}
    ghStatus('Run succeeded \\u2014 pulling fresh data\\u2026', '');
    return refreshDataFromRepo().then(function(){{ return true; }});
  }}).catch(function(err){{
    ghStatus('Error: ' + err.message, 'err');
    return false;
  }}).then(function(ok){{
    btn.disabled = false;
    return ok;
  }});
}}

// ---- court orders (orders_index.json / orders_status.json, written by orders_watcher.py) ----
// Read straight from raw.githubusercontent.com: the index outgrows the 1 MB
// the contents API will return inline. PDF and text links are relative, so
// they resolve next to this page on GitHub Pages.
var ORDERS_WORKFLOW = 'orders.yml';
var ORDERS_PAGE = 50;
var ORDERS = [];
var ORDERS_BY_CASE = {{}};  // caseKey() -> {{key, count, latest}}, for the links in All cases
var LATEST_ORDERS = {{}};   // caseKey() -> latest order with full text (latest_orders.json)
var ordersStatus = null;
var ordersShowAll = false;

var expandedCases = {{}};   // caseKey() -> true while its orders panel is open
var lastOrderText = {{}};   // .txt path -> text (or null while loading)

function toggleCaseOrders(ck){{
  if (expandedCases[ck]) delete expandedCases[ck]; else expandedCases[ck] = true;
  renderAllTable(document.getElementById('searchBox').value);
}}
// The panel under a case in All cases: its orders (newest first) and the
// text of the most recent one. A scanned order with no text layer is
// flagged rather than left blank.
function caseDetailRowHtml(e){{
  var ck = entryCaseKey(e), info = ORDERS_BY_CASE[ck];
  if (!info || !expandedCases[ck]) return '';
  var last = info.orders[0];
  var nd = e.nextDate ? esc(fmtOrderDate(e.nextDate)) + (e.nextDateFromOrder ? ' (from the last order)' : e.nextDateFromSite ? ' (from court site)' : '') : 'not set';
  var nSel = info.orders.filter(function(o){{ return selectedOrders[o.oid]; }}).length;
  var selBar = '<div class="sel-bar"><button type="button" class="sel-btn" data-panel-selall="'+esc(ck)+'">'+
    (nSel === info.orders.length ? 'Clear selection' : 'Select all')+'</button>'+
    '<button type="button" class="sel-btn danger" data-panel-del="'+esc(ck)+'"'+(nSel ? '' : ' disabled')+'>Delete selected'+(nSel ? ' ('+nSel+')' : '')+'</button></div>';
  var rows = info.orders.map(function(o){{
    return '<tr><td class="mono">'+selBoxHtml('order', o.oid, selectedOrders[o.oid], 'Select this order')+esc(fmtOrderDate(o.date))+'</td><td class="mono">'+esc(o.no == null ? '' : o.no)+'</td><td>'+esc(o.judge)+'</td>'+
      '<td><a class="cd-pdf" href="'+esc(o.pdf)+'" target="_blank" rel="noopener">Open PDF</a>'+
      (o.noText ? ' <span class="cd-flag">scanned image, no text extracted yet</span>' : '')+'</td>'+
      '<td>'+(o.nextDate ? 'next: '+esc(fmtOrderDate(o.nextDate)) : '')+'</td></tr>';
  }}).join('');
  var lastHtml;
  if (last.noText || !last.text){{
    lastHtml = '<div class="cd-flag cd-flag-block">This order is a scanned image \\u2014 no text has been extracted from it yet. '+
      '<a href="'+esc(last.pdf)+'" target="_blank" rel="noopener">Open the PDF</a> to read it.</div>';
  }} else {{
    var t = lastOrderText[last.text];
    lastHtml = '<div class="cd-last-text" data-last-text="'+esc(last.text)+'">'+(typeof t === 'string' ? esc(t) : 'Loading\\u2026')+'</div>';
  }}
  return '<tr class="case-detail"><td colspan="'+TABLE_COLS.length+'"><div class="cd-box">'+
    '<div class="cd-head"><div class="cd-title">'+esc(e.caseName || plainCaseKey(info.key))+'</div>'+
    '<div class="cd-meta"><span>'+wingTagHtml(e)+esc(plainCaseKey(info.key))+'</span><span>Next date of hearing: <b>'+nd+'</b></span></div></div>'+
    (info.noText ? '<div class="cd-flag cd-flag-block">'+info.noText+' of these orders '+(info.noText === 1 ? 'is a scanned image' : 'are scanned images')+
      ' with no text extracted yet.</div>' : '')+
    selBar+
    '<div class="table-scroll"><table class="cd-orders"><thead><tr><th>Order date</th><th>No.</th><th>Judge</th><th>Order</th><th>Next date in order</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
    '<h4 class="cd-last-head">Last order \\u2014 '+esc(fmtOrderDate(last.date))+'</h4>'+lastHtml+
    '</div></td></tr>';
}}
// An open panel spans all 8 columns, which is wider than the screen on a
// phone or iPad; keep it to the visible part of the table (it stays pinned
// left while the table scrolls sideways).
function fitCaseDetails(){{
  var box = document.querySelector('#tableBody') && document.querySelector('#tableBody').closest('.table-scroll');
  if (!box) return;
  var w = Math.max(280, box.clientWidth - 22) + 'px';
  document.querySelectorAll('#tableBody .cd-box').forEach(function(el){{ el.style.maxWidth = w; }});
}}
window.addEventListener('resize', fitCaseDetails);
// Fills in the "Last order" text of open panels (fetched once per order).
function loadLastOrderTexts(){{
  document.querySelectorAll('[data-last-text]').forEach(function(el){{
    var path = el.getAttribute('data-last-text');
    if (typeof lastOrderText[path] === 'string'){{ el.textContent = lastOrderText[path]; return; }}
    if (lastOrderText[path] === null) return;
    lastOrderText[path] = null;
    fetch(path, {{cache: 'no-store'}}).then(function(r){{
      if (!r.ok) throw new Error('status ' + r.status);
      return r.text();
    }}).then(function(t){{
      lastOrderText[path] = t.trim() || '(The order\\u2019s text file is empty.)';
    }}).catch(function(err){{
      delete lastOrderText[path];
      document.querySelectorAll('[data-last-text="' + path.replace(/"/g, '') + '"]').forEach(function(x){{
        x.textContent = 'Could not load the order text (' + err.message + '). Open the PDF instead.';
      }});
      return;
    }}).then(function(){{
      if (typeof lastOrderText[path] !== 'string') return;
      document.querySelectorAll('[data-last-text]').forEach(function(x){{
        if (x.getAttribute('data-last-text') === path) x.textContent = lastOrderText[path];
      }});
    }});
  }});
}}

function fetchRawJson(path, empty){{
  return fetch('https://raw.githubusercontent.com/' + GH_OWNER + '/' + GH_REPO + '/' + GH_BRANCH + '/' + path + '?t=' + Date.now(), {{cache: 'no-store'}})
    .then(function(resp){{
      if (resp.status === 404) return empty;
      if (!resp.ok) throw new Error('Could not read ' + path + ' (status ' + resp.status + ')');
      return resp.json();
    }});
}}
function fmtOrderDate(iso){{
  var m = /^(\\d{{4}})-(\\d{{2}})-(\\d{{2}})$/.exec(iso || '');
  if (!m) return iso || '';
  return new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString('en-IN', {{day: 'numeric', month: 'short', year: 'numeric'}});
}}
var ordersLoading = false, ordersLoadedOnce = false;
function loadOrders(){{
  ordersLoading = true;
  return Promise.all([fetchRawJson('orders_index.json', {{}}), fetchRawJson('orders_status.json', null),
                      // optional: without it the Order column just shows no text
                      fetchRawJson('latest_orders.json', {{}}).catch(function(){{ return {{}}; }})]).then(function(res){{
    ORDERS_RAW = {{cases: (res[0] && res[0].cases) || {{}}, latest: res[2] || {{}}}};
    ordersStatus = res[1];
    buildOrders();
    ordersLoadedOnce = true;
    return ordersStatus;
  }}).catch(function(err){{
    console.warn('Orders load failed:', err.message);
    return null;
  }}).then(function(st){{
    ordersLoading = false;
    return st;
  }});
}}
// ORDERS, ORDERS_BY_CASE and LATEST_ORDERS from the loaded files, without
// the cases and orders in deleted.json.
function buildOrders(){{
    if (!ORDERS_RAW) return;
    var cases = ORDERS_RAW.cases, latest = ORDERS_RAW.latest;
    var gone = deletedKeySet();
    var caseGone = function(key, wing){{ var ck = wingKey(caseKey(key), wing || 'Srinagar'); return !!(ck && gone[ck]); }};
    var orderGone = function(key, token){{
      return !!DELETED.orders[key + '#' + token] || (DELETED.purged_orders[key] || []).indexOf(token) !== -1;
    }};
    var goneNos = {{}};
    Object.keys(DELETED.orders).forEach(function(id){{ var o = DELETED.orders[id]; goneNos[o.case + '#' + o.no] = true; }});
    LATEST_ORDERS = {{}};
    Object.keys(latest).forEach(function(key){{
      if (caseGone(key, latest[key].wing) || goneNos[key + '#' + latest[key].no]) return;   // falls back to the index
      var ck = wingKey(caseKey(key), latest[key].wing);
      if (ck) LATEST_ORDERS[ck] = latest[key];
    }});
    var fresh = {{}};
    ((ordersStatus && ordersStatus.new_orders) || []).forEach(function(o){{ fresh[o.case + '#' + o.no] = true; }});
    ORDERS = [];
    ORDER_BY_ID = {{}};
    Object.keys(cases).forEach(function(key){{
      var c = cases[key];
      if (caseGone(key, c.wing)) return;
      (c.orders || []).forEach(function(o){{
        if (o.duplicate_of || !o.pdf || orderGone(key, o.token)) return;
        ORDERS.push({{caseKey: key, token: o.token, oid: key + '#' + o.token, wing: c.wing || 'Srinagar', parties: c.parties || c.title || '', no: o.no, date: o.date || '',
          judge: o.judge || '', pdf: o.pdf, text: o.text, excerpt: o.excerpt || '', ocr: !!o.ocr,
          noText: !!o.no_text, isNew: !!fresh[key + '#' + o.no],
          nextDate: o.next_date || '', nextDateText: o.next_date_text || ''}});
      }});
    }});
    ORDERS.sort(function(a, b){{ return b.date.localeCompare(a.date) || a.caseKey.localeCompare(b.caseKey) || (b.no - a.no); }});
    ORDERS.forEach(function(o){{ ORDER_BY_ID[o.oid] = o; }});
    Object.keys(selectedOrders).forEach(function(id){{ if (!ORDER_BY_ID[id]) delete selectedOrders[id]; }});
    ORDERS_BY_CASE = {{}};
    ORDERS.forEach(function(o){{
      var ck = wingKey(caseKey(o.caseKey), o.wing);
      if (!ck) return;
      var info = ORDERS_BY_CASE[ck] || (ORDERS_BY_CASE[ck] = {{key: o.caseKey, count: 0, latest: '', orders: [], noText: 0}});
      info.count++;
      info.orders.push(o);   // ORDERS is newest first, so this is too
      if (o.noText) info.noText++;
      if (o.date > info.latest) info.latest = o.date;
    }});
    renderOrders();
    renderCalendar();   // next hearing dates from the orders
    if (selectedDate) renderAgenda();
    renderAllTable(document.getElementById('searchBox').value);  // adds the "N orders" links
}}
function renderOrdersNote(){{
  var st = ordersStatus, el = document.getElementById('ordersNote');
  if (!st || !st.last_run){{
    el.textContent = 'No order check has run yet. Click \\u201cFetch new orders\\u201d to download the orders for every case.';
    return;
  }}
  var parts = ['Last checked ' + fmtWhen(st.last_run),
    (st.cases_linked || 0) + ' of ' + (st.cases_total || 0) + ' cases found on eCourts'];
  var n = (st.new_orders || []).length;
  parts.push(n ? n + ' new order' + (n === 1 ? '' : 's') + ' in that check' : 'no new orders in that check');
  var html = esc(parts.join(' \\u00b7 ')) + '.';
  if (st.ok === false) html += ' <span style="color:var(--seal)">That check had a problem: ' + esc((st.problem && st.problem.message) || 'unknown') + '.</span>';
  var un = st.unlinked || [];
  if (un.length){{
    html += ' Not on eCourts yet: <span title="' + esc(un.map(function(u){{ return u.case + ' \\u2014 ' + (u.why || u.status); }}).join('\\n')) + '">' +
      esc(un.map(function(u){{ return u.case; }}).join(', ')) + '</span> (retried automatically).';
  }}
  el.innerHTML = html;
}}
function highlight(text, words){{
  var out = esc(text);
  words.forEach(function(w){{
    if (w.length < 2) return;
    out = out.replace(new RegExp('(' + esc(w).replace(/[.*+?^${{}}()|[\\]\\\\]/g, '\\\\$&') + ')', 'gi'), '<mark>$1</mark>');
  }});
  return out;
}}
function renderOrders(){{
  renderOrdersNote();
  var q = normWords(document.getElementById('ordersSearch').value);
  var words = q ? q.split(' ') : [];
  var list = !words.length ? ORDERS : ORDERS.filter(function(o){{
    var hay = normWords([o.caseKey, WING_NAMES[o.wing] || o.wing, o.parties, o.judge, o.date, fmtOrderDate(o.date), o.excerpt].join(' '));
    return words.every(function(w){{ return hay.indexOf(w) !== -1; }});
  }});
  document.getElementById('ordersCount').textContent = ORDERS.length;
  var shown = ordersShowAll || words.length ? list : list.slice(0, ORDERS_PAGE);
  ORDERS_SHOWN = shown;
  var body = document.getElementById('ordersBody');
  if (!shown.length){{
    body.innerHTML = '<tr><td colspan="5">' + (ORDERS.length ? 'No orders match that search.' : 'No orders downloaded yet.') + '</td></tr>';
  }} else {{
    body.innerHTML = shown.map(function(o){{
      var links = '<a href="' + esc(o.pdf) + '" target="_blank" rel="noopener">PDF</a>' +
        (o.text && !o.noText ? ' &middot; <a href="' + esc(o.text) + '" target="_blank" rel="noopener">Text</a>' : ' &middot; <span title="No text could be read from this PDF">no text</span>') +
        (o.ocr ? ' <span title="Text read by OCR from a scanned page">(OCR)</span>' : '');
      var excerpt = words.length && o.excerpt ? '<div class="order-excerpt">' + highlight(o.excerpt.slice(0, 220), words) + '\\u2026</div>' : '';
      return '<tr><td>' + selBoxHtml('order', o.oid, selectedOrders[o.oid], 'Select this order') + esc(fmtOrderDate(o.date)) + (o.isNew ? '<span class="order-new">NEW</span>' : '') + '</td>' +
        '<td>' + wingTagHtml(o) + esc(plainCaseKey(o.caseKey)) + '<div class="order-parties">' + esc(o.parties) + '</div>' + excerpt + '</td>' +
        '<td>' + esc(o.no == null ? '' : o.no) + '</td>' +
        '<td>' + esc(o.judge) + '</td><td>' + links + '</td></tr>';
    }}).join('');
  }}
  var more = document.getElementById('ordersMore');
  more.hidden = words.length > 0 || list.length <= ORDERS_PAGE;
  more.textContent = ordersShowAll ? 'Show latest ' + ORDERS_PAGE + ' only' : 'Show all ' + list.length + ' orders';
  renderOrderSelBar();
}}
function triggerOrdersFetch(){{
  var token = ensureGhToken();
  if (!token){{ startGithubSignIn(false); return Promise.resolve(false); }}
  var btn = document.getElementById('ordersBtn');
  btn.disabled = true;
  var startedAt = Date.now();
  ghStatus('Starting an order check on eCourts\\u2026', '');
  return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/actions/workflows/' + ORDERS_WORKFLOW + '/dispatches', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ref: GH_BRANCH}})
  }}).then(function(resp){{
    if (resp.status === 401 || resp.status === 403){{
      clearGhToken();
      throw new Error('That token was rejected (status ' + resp.status + '). Click Fetch new orders again to sign in.');
    }}
    if (resp.status !== 204) throw new Error('GitHub returned status ' + resp.status + ' when starting the order check.');
    ghStatus('Started \\u2014 waiting for the run to begin\\u2026', '');
    return pollForRun(startedAt, 0, ORDERS_WORKFLOW);
  }}).then(function(run){{
    ghStatus('Checking every case for new orders (a few minutes)\\u2026', '');
    return pollRunUntilDone(run, 0, 360);   // up to 30 min: the first run downloads every past order
  }}).then(function(run){{
    if (run.conclusion !== 'success'){{
      ghStatus('The order check finished with status: ' + run.conclusion + '.', 'err', run.html_url);
      return false;
    }}
    ghStatus('Order check done \\u2014 loading orders\\u2026', '');
    return loadOrders().then(function(st){{
      var n = ((st && st.new_orders) || []).length;
      ghStatus(n ? n + ' new order' + (n === 1 ? '' : 's') + ' downloaded \\u2014 marked NEW below.' : 'Checked every case \\u2014 no new orders.', 'ok');
      if (n){{ setOrdersShown(true); document.getElementById('ordersCard').scrollIntoView({{behavior: 'smooth'}}); }}   // shown now, your saved choice kept
      return true;
    }});
  }}).catch(function(err){{
    ghStatus('Error: ' + err.message, 'err');
    return false;
  }}).then(function(ok){{
    btn.disabled = false;
    return ok;
  }});
}}

// ---- deleting cases and orders (deleted.json) ----
// Delete moves cases/orders to Recently deleted: saved in deleted.json (same
// signed-in GitHub write as next dates), hidden everywhere on the dashboard,
// and restorable for 30 days. "Delete forever", or 30 days passing, has the
// "Apply deletions" workflow (deletions.py) remove them and their files for
// good; the watchers never add them back.
var DELETED_PATH = 'deleted.json';
var CLEANUP_WORKFLOW = 'cleanup.yml';
var KEEP_DELETED_DAYS = 30;
function emptyDeleted(){{ return {{cases: {{}}, orders: {{}}, purged_cases: [], purged_orders: {{}}}}; }}
function normDeleted(d){{
  d = (d && typeof d === 'object' && !Array.isArray(d)) ? d : {{}};
  var e = emptyDeleted();
  Object.keys(e).forEach(function(k){{
    var ok = Array.isArray(e[k]) ? Array.isArray(d[k]) : (d[k] && typeof d[k] === 'object' && !Array.isArray(d[k]));
    if (!ok) d[k] = e[k];
  }});
  return d;
}}
var DELETED = emptyDeleted();
var ORDERS_RAW = null;            // orders_index.json cases + latest_orders.json, as loaded
var ORDER_BY_ID = {{}};           // "<index key>#<token>" -> order
var CASE_BY_ID = {{}};            // group id (caseLinkKeys()[0]) -> All cases row
var CASES_SHOWN = [], ORDERS_SHOWN = [];
var selectedCases = {{}}, selectedOrders = {{}}, selectedDeleted = {{}};

function selBoxHtml(kind, id, on, label){{
  return '<input type="checkbox" class="sel-box" data-sel-'+kind+'="'+esc(id)+'"'+(on ? ' checked' : '')+' aria-label="'+esc(label)+'">';
}}
function deletedKeySet(){{
  var set = {{}};
  DELETED.purged_cases.forEach(function(k){{ set[k] = true; }});
  Object.keys(DELETED.cases).forEach(function(id){{
    (DELETED.cases[id].keys || [id]).forEach(function(k){{ set[k] = true; }});
  }});
  return set;
}}
function applyDeleted(){{
  var gone = deletedKeySet();
  MATCHES = ALL_MATCHES.filter(function(m){{ return !caseLinkKeys(m).some(function(k){{ return gone[k]; }}); }});
  Object.keys(selectedCases).forEach(function(id){{ if (gone[id]) delete selectedCases[id]; }});
}}
function afterDeletedChange(){{
  applyDeleted();
  renderEverything();
  buildOrders();
  renderDeleted();
}}
function loadDeleted(){{
  return fetchSyncedFile(DELETED_PATH, emptyDeleted()).then(function(f){{
    var next = normDeleted(f.data);
    if (JSON.stringify(next) === JSON.stringify(DELETED)) return;
    DELETED = next;
    afterDeletedChange();
  }}).catch(function(err){{
    console.warn('Deleted list load failed:', err.message);
  }});
}}
function saveDeleted(message, change){{
  return saveSyncedFile(DELETED_PATH, emptyDeleted(), message, function(d){{ return change(normDeleted(d)); }})
    .then(function(d){{
      DELETED = normDeleted(d);
      afterDeletedChange();
      return d;
    }});
}}
function needSignIn(){{
  if (ghToken()) return false;
  ghStatus('Deleting saves to GitHub: sign in first, then select again.', 'err');
  startGithubSignIn(false);
  return true;
}}
function plural(n, word){{ return n + ' ' + word + (n === 1 ? '' : 's'); }}

function deleteCases(ids){{
  ids = ids.filter(function(id){{ return CASE_BY_ID[id]; }});
  if (!ids.length || needSignIn()) return Promise.resolve(false);
  var now = new Date().toISOString();
  ghStatus('Deleting ' + plural(ids.length, 'case') + '\\u2026', '');
  return saveDeleted('Delete ' + plural(ids.length, 'case') + ' from the dashboard', function(d){{
    ids.forEach(function(id){{
      var e = CASE_BY_ID[id];
      d.cases[id] = {{keys: e.linkKeys || [id], label: [e.caseNo, e.caseName].filter(Boolean).join(' \\u00b7 ') || id,
        wing: caseWing(e), deleted_at: now, purge: false}};
    }});
    return d;
  }}).then(function(){{
    ids.forEach(function(id){{ delete selectedCases[id]; }});
    renderAllTable(document.getElementById('searchBox').value);
    ghStatus('Moved ' + plural(ids.length, 'case') + ' to Recently deleted (at the bottom of the page). You can restore them there for 30 days.', 'ok');
    return true;
  }}, function(err){{
    ghStatus('Could not delete: ' + err.message, 'err');
    return false;
  }});
}}
function deleteOrders(ids){{
  ids = ids.filter(function(id){{ return ORDER_BY_ID[id]; }});
  if (!ids.length || needSignIn()) return Promise.resolve(false);
  var now = new Date().toISOString();
  ghStatus('Deleting ' + plural(ids.length, 'order') + '\\u2026', '');
  return saveDeleted('Delete ' + plural(ids.length, 'order') + ' from the dashboard', function(d){{
    ids.forEach(function(id){{
      var o = ORDER_BY_ID[id];
      d.orders[id] = {{case: o.caseKey, token: o.token, no: o.no, date: o.date, wing: o.wing,
        label: plainCaseKey(o.caseKey) + ' \\u00b7 order ' + (o.no == null ? '' : 'No. ' + o.no + ' of ') + fmtOrderDate(o.date),
        deleted_at: now, purge: false}};
    }});
    return d;
  }}).then(function(){{
    ids.forEach(function(id){{ delete selectedOrders[id]; }});
    renderOrders();
    renderAllTable(document.getElementById('searchBox').value);
    ghStatus('Moved ' + plural(ids.length, 'order') + ' to Recently deleted (at the bottom of the page). You can restore them there for 30 days.', 'ok');
    return true;
  }}, function(err){{
    ghStatus('Could not delete: ' + err.message, 'err');
    return false;
  }});
}}
// "case:<id>" / "order:<id>" -> [kind, id]; ids can contain ":" (JAMMU:...)
function splitSel(sel){{ var i = sel.indexOf(':'); return [sel.slice(0, i), sel.slice(i + 1)]; }}
function restoreDeleted(sels){{
  if (!sels.length || needSignIn()) return Promise.resolve(false);
  ghStatus('Restoring\\u2026', '');
  return saveDeleted('Restore ' + plural(sels.length, 'item') + ' on the dashboard', function(d){{
    sels.forEach(function(sel){{ var p = splitSel(sel); delete d[p[0] === 'case' ? 'cases' : 'orders'][p[1]]; }});
    return d;
  }}).then(function(){{
    sels.forEach(function(sel){{ delete selectedDeleted[sel]; }});
    renderDeleted();
    ghStatus('Restored ' + plural(sels.length, 'item') + '.', 'ok');
    return true;
  }}, function(err){{
    ghStatus('Could not restore: ' + err.message, 'err');
    return false;
  }});
}}
function purgeDeleted(sels){{
  if (!sels.length) return Promise.resolve(false);
  if (!window.confirm('Delete ' + plural(sels.length, 'item') + ' for good? Their PDFs and order texts are removed and cannot be restored from the dashboard. A case deleted for good is not added again, even if it is listed again.')) return Promise.resolve(false);
  if (needSignIn()) return Promise.resolve(false);
  ghStatus('Deleting for good\\u2026', '');
  var startedAt = Date.now();
  return saveDeleted('Delete ' + plural(sels.length, 'item') + ' for good', function(d){{
    sels.forEach(function(sel){{
      var p = splitSel(sel), item = d[p[0] === 'case' ? 'cases' : 'orders'][p[1]];
      if (item) item.purge = true;
    }});
    return d;
  }}).then(function(){{
    sels.forEach(function(sel){{ delete selectedDeleted[sel]; }});
    renderDeleted();
    return ghApi('/repos/' + GH_OWNER + '/' + GH_REPO + '/actions/workflows/' + CLEANUP_WORKFLOW + '/dispatches', {{
      method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: JSON.stringify({{ref: GH_BRANCH}})
    }}).then(function(resp){{
      if (resp.status !== 204) throw new Error('marked');
      ghStatus('Removing the files on GitHub (about a minute)\\u2026', '');
      return pollForRun(startedAt, 0, CLEANUP_WORKFLOW).then(function(run){{ return pollRunUntilDone(run, 0, 60); }})
        .then(function(run){{
          if (run.conclusion !== 'success'){{
            ghStatus('The removal finished with status: ' + run.conclusion + '. The items stay hidden, and it is retried every morning.', 'err', run.html_url);
            return false;
          }}
          return Promise.all([loadDeleted(), loadOrders(), refreshMatchesAfterCleanup()]).then(function(){{
            ghStatus('Deleted ' + plural(sels.length, 'item') + ' for good.', 'ok');
            return true;
          }});
        }});
    }}).catch(function(err){{
      var marked = err.message === 'marked';
      ghStatus(marked ? 'Marked for deletion: the files are removed by the next daily cleanup (5:45 am). They stay hidden until then.' :
        'Marked for deletion, but checking the removal failed (' + err.message + '). It is retried every morning.', marked ? '' : 'err');
      return false;
    }});
  }}, function(err){{
    ghStatus('Could not delete: ' + err.message, 'err');
    return false;
  }});
}}
function refreshMatchesAfterCleanup(){{
  return fetchRawJson('cases_auto.json', null).then(function(data){{
    if (!Array.isArray(data)) return;
    ALL_MATCHES = data;
    applyDeleted();
    renderEverything();
  }}).catch(function(){{}});
}}

function renderCaseSelBar(){{
  var shown = CASES_SHOWN.map(function(e){{ return e.caseId; }});
  var n = Object.keys(selectedCases).length;
  var all = shown.length > 0 && shown.every(function(id){{ return selectedCases[id]; }});
  var btn = document.getElementById('caseSelAll');
  btn.textContent = all ? 'Clear selection' : 'Select all';
  btn.disabled = !shown.length;
  var del = document.getElementById('caseDelBtn');
  del.disabled = !n;
  del.textContent = n ? 'Delete selected (' + n + ')' : 'Delete selected';
  document.getElementById('caseSelCount').textContent = n ? plural(n, 'case') + ' selected' : '';
}}
function renderOrderSelBar(){{
  var shown = ORDERS_SHOWN.map(function(o){{ return o.oid; }});
  var n = Object.keys(selectedOrders).length;
  var all = shown.length > 0 && shown.every(function(id){{ return selectedOrders[id]; }});
  var btn = document.getElementById('orderSelAll');
  btn.textContent = all ? 'Clear selection' : 'Select all';
  btn.disabled = !shown.length;
  var del = document.getElementById('orderDelBtn');
  del.disabled = !n;
  del.textContent = n ? 'Delete selected (' + n + ')' : 'Delete selected';
  document.getElementById('orderSelCount').textContent = n ? plural(n, 'order') + ' selected' : '';
}}
function deletedItems(){{
  var out = [];
  Object.keys(DELETED.cases).forEach(function(id){{
    var c = DELETED.cases[id];
    out.push({{sel: 'case:' + id, kind: 'Case', label: c.label || id, wing: c.wing, at: c.deleted_at || '', purge: !!c.purge}});
  }});
  Object.keys(DELETED.orders).forEach(function(id){{
    var o = DELETED.orders[id];
    out.push({{sel: 'order:' + id, kind: 'Order', label: o.label || id, wing: o.wing, at: o.deleted_at || '', purge: !!o.purge}});
  }});
  out.sort(function(a, b){{ return b.at.localeCompare(a.at) || a.label.localeCompare(b.label); }});
  return out;
}}
function renderDeleted(){{
  var items = deletedItems();
  document.getElementById('deletedCard').hidden = !items.length;
  document.getElementById('deletedCount').textContent = items.length;
  Object.keys(selectedDeleted).forEach(function(k){{
    if (!items.some(function(i){{ return i.sel === k && !i.purge; }})) delete selectedDeleted[k];
  }});
  document.getElementById('deletedBody').innerHTML = items.map(function(i){{
    var t = Date.parse(i.at);
    var until = i.purge ? 'being removed now' : isNaN(t) ? '' :
      fmtOrderDate(new Date(t + KEEP_DELETED_DAYS * 86400000).toISOString().slice(0, 10));
    var off = i.purge ? ' disabled' : '';
    return '<tr><td class="mono">' + (i.purge ? '' : selBoxHtml('del', i.sel, selectedDeleted[i.sel], 'Select')) +
      esc(isNaN(t) ? '' : fmtOrderDate(new Date(t).toISOString().slice(0, 10))) + '</td>' +
      '<td>' + esc(i.kind) + ' &middot; ' + wingTagHtml({{wing: i.wing}}) + ' ' + esc(i.label) + '</td>' +
      '<td>' + esc(until) + '</td>' +
      '<td class="del-actions"><button type="button" class="sel-btn" data-del-restore="' + esc(i.sel) + '"' + off + '>Restore</button> ' +
      '<button type="button" class="sel-btn danger" data-del-purge="' + esc(i.sel) + '"' + off + '>Delete forever</button></td></tr>';
  }}).join('');
  var selectable = items.filter(function(i){{ return !i.purge; }}).map(function(i){{ return i.sel; }});
  var n = Object.keys(selectedDeleted).length;
  var all = selectable.length > 0 && selectable.every(function(k){{ return selectedDeleted[k]; }});
  var btn = document.getElementById('delSelAll');
  btn.textContent = all ? 'Clear selection' : 'Select all';
  btn.disabled = !selectable.length;
  document.getElementById('delRestoreBtn').disabled = !n;
  document.getElementById('delPurgeBtn').disabled = !n;
  document.getElementById('delSelCount').textContent = n ? plural(n, 'item') + ' selected' : '';
}}

// ---- saved case-title searches ----
// Search saves the term to title_watches.json in the repo (same signed-in
// GitHub write as next dates), then runs a fetch: the watcher checks the title
// of every case in every cause list it reads against the saved terms and keeps
// the hits in cases_auto.json, tagged with the search that found them. So
// results only exist after that run, and only for lists published right now;
// the search stays saved and is re-checked on every later fetch.
var TITLE_WATCHES_PATH = 'title_watches.json';
var MIN_SEARCH_LEN = 3;   // same rule as build_title_watches() in the watcher
var titleWatches = [];    // [{{term, added}}]

function normWords(s){{ return String(s||'').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(); }}
function sameTerm(a, b){{ return normWords(a) === normWords(b); }}

function renderTitleWatches(){{
  var row = document.getElementById('titleWatchRow'), listEl = document.getElementById('titleWatchList');
  var hadFocus = listEl.contains(document.activeElement);
  row.hidden = !titleWatches.length;
  if (row.hidden && openFilter === 'watch') setFilterPop(null);
  document.getElementById('watchCount').textContent = '(' + titleWatches.length + ')';
  listEl.innerHTML = titleWatches.map(function(w, i){{
    return '<div class="title-watch"><span>'+esc(w.term)+'</span>'+
      '<button type="button" data-unwatch="'+i+'" title="Remove this saved search" aria-label="Remove saved search '+esc(w.term)+'">&times;</button></div>';
  }}).join('');
  if (hadFocus && !row.hidden) document.getElementById('watchBtn').focus();   // the button in focus was redrawn
  row.querySelectorAll('[data-unwatch]').forEach(function(btn){{
    btn.addEventListener('click', function(){{
      var w = titleWatches[Number(btn.getAttribute('data-unwatch'))];
      if (w) removeTitleWatch(w.term);
    }});
  }});
}}
function loadTitleWatches(){{
  return fetchSyncedFile(TITLE_WATCHES_PATH, []).then(function(f){{
    titleWatches = Array.isArray(f.data) ? f.data.filter(function(w){{ return w && w.term; }}) : [];
    renderTitleWatches();
  }}).catch(function(err){{
    console.warn('Saved searches load failed:', err.message);
  }});
}}
function saveTitleWatches(message, change){{
  return saveSyncedFile(TITLE_WATCHES_PATH, [], message, function(list){{
    return change(Array.isArray(list) ? list.slice() : []);
  }}).then(function(list){{
    titleWatches = list;
    renderTitleWatches();
  }});
}}

function searchOutcome(term){{
  var hits = MATCHES.filter(function(m){{ return (m.titles||[]).some(function(t){{ return sameTerm(t, term); }}); }});
  if (!hits.length){{
    ghStatus('No case titled \\u201C' + term + '\\u201D in the cause lists published right now. The search stays saved and is checked on every fetch (twice a day, Mon\\u2013Sat).', '');
    return;
  }}
  selectedPeople = {{}};
  selectedPeople[searchLabel(hits[0].titles.filter(function(t){{ return sameTerm(t, term); }})[0])] = true;
  renderEverything();
  ghStatus('Found ' + hits.length + ' case' + (hits.length === 1 ? '' : 's') + ' for \\u201C' + term + '\\u201D \\u2014 shown below.', 'ok');
}}

function runTitleSearch(term){{
  term = String(term||'').replace(/\\s+/g, ' ').trim();
  if (normWords(term).length < MIN_SEARCH_LEN){{
    ghStatus('Type at least ' + MIN_SEARCH_LEN + ' letters of a case title or party name.', 'err');
    return;
  }}
  if (!ghToken()){{
    // saving needs the same GitHub sign-in as Fetch; pick up again after it
    sessionStorage.setItem('pending_title_search', term);
    startGithubSignIn(false);
    return;
  }}
  var btn = document.getElementById('titleSearchBtn');
  btn.disabled = true;
  var already = titleWatches.some(function(w){{ return sameTerm(w.term, term); }});
  ghStatus('Saving search\\u2026', '');
  saveTitleWatches('Search cause lists for "' + term + '"', function(list){{
    if (!list.some(function(w){{ return sameTerm(w.term, term); }})) list.push({{term: term, added: todayIso()}});
    return list;
  }}).then(function(){{
    document.getElementById('titleSearchInput').value = '';
    // the fetch reports its own progress; keep it clear the search is saved
    ghStatusLead = (already ? 'Search already saved' : 'Search saved') + ', looking for it now (a minute or two) \\u00B7 ';
    return triggerFetch().then(function(ok){{
      ghStatusLead = '';
      if (ok) searchOutcome(term);
      else document.getElementById('fetchStatus').appendChild(document.createTextNode(
        ' Your search for \\u201C' + term + '\\u201D is saved and will be checked on the next fetch.'));
    }});
  }}, function(err){{
    ghStatus('Couldn\\u2019t save the search: ' + err.message, 'err');
  }}).then(function(){{
    ghStatusLead = '';
    btn.disabled = false;
  }});
}}
function removeTitleWatch(term){{
  ghStatus('Removing saved search\\u2026', '');
  saveTitleWatches('Remove cause list search "' + term + '"', function(list){{
    return list.filter(function(w){{ return !sameTerm(w.term, term); }});
  }}).then(function(){{
    ghStatus('Removed \\u201C' + term + '\\u201D. Cases found only by it drop off at the next fetch.', 'ok');
  }}, function(err){{
    ghStatus('Couldn\\u2019t remove the search: ' + err.message, 'err');
  }});
}}

var MATCHES_ENDPOINT = 'https://raw.githubusercontent.com/insim24/Cause-List---Watcher/main/cases_auto.json';
var MATCHES_POLL_MS = 5 * 60 * 1000;
var matchesUpdatedAt = null;

function matchesStatusText(){{
  if (matchesUpdatedAt === null) return null;
  var secs = Math.max(0, Math.round((Date.now() - matchesUpdatedAt) / 1000));
  var age = secs < 60 ? (secs + 's ago') : (Math.floor(secs / 60) + 'm ago');
  return 'auto-synced ' + age;
}}
function tickMatchesStatus(){{
  var text = matchesStatusText();
  if (text === null) return;
  var el = document.getElementById('lastChecked');
  if (el) el.textContent = text;
}}
function pollMatches(){{
  if (document.hidden) return;
  loadNextDates();
  loadTitleWatches();
  loadDeleted();
  loadRunStatus();
  fetch(MATCHES_ENDPOINT, {{cache: 'no-store'}})
    .then(function(resp){{
      if (!resp.ok) throw new Error('status ' + resp.status);
      return resp.json();
    }})
    .then(function(data){{
      if (!Array.isArray(data)) throw new Error('bad response');
      ALL_MATCHES = data;
      applyDeleted();
      matchesUpdatedAt = Date.now();
      renderEverything();
      checkCaseReminders();
    }})
    .catch(function(err){{
      console.warn('Matches refresh failed:', err.message);
    }});
  refreshOrdersIfChanged();
}}
// The orders data was only loaded once, so new orders (and the Order column,
// "N orders" links and next dates read from orders) stayed stale until a
// reload. orders_status.json is small: re-read the ~1 MB index only when
// it shows a newer order run.
function refreshOrdersIfChanged(){{
  if (ordersLoading) return Promise.resolve();
  return fetchRawJson('orders_status.json', null).then(function(st){{
    var seen = ordersStatus && ordersStatus.last_run;
    if (!ordersLoadedOnce || (st && st.last_run && st.last_run !== seen)) return loadOrders();
  }}).catch(function(err){{
    console.warn('Orders refresh failed:', err.message);
  }});
}}
// "Today" (stats, agenda, today's cases at the top of All Cases) must roll
// over at midnight even if a poll fails or brings nothing new.
var renderedDay = null;
function rerenderIfDayChanged(){{
  if (renderedDay !== null && renderedDay !== todayIso()) renderEverything();
}}
function startMatchesPolling(){{
  pollMatches();
  setInterval(pollMatches, MATCHES_POLL_MS);
  setInterval(tickMatchesStatus, 1000);
  setInterval(rerenderIfDayChanged, 60 * 1000);
  document.addEventListener('visibilitychange', function(){{
    if (!document.hidden) pollMatches();
  }});
}}

/* ---- case-coming-up reminders ---- */
var REMINDER_LOOKAHEAD = 3;

function reminderKey(match, tier){{
  return 'reminder:' + todayIso() + ':' + match.id + ':' + tier;
}}
function reminderSeen(key){{
  try {{ return !!localStorage.getItem(key); }} catch (e){{ return false; }}
}}
function markReminderSeen(key){{
  try {{ localStorage.setItem(key, String(Date.now())); }} catch (e){{}}
}}
function pruneOldReminderKeys(){{
  try {{
    var prefix = 'reminder:' + todayIso() + ':';
    var toRemove = [];
    for (var i = 0; i < localStorage.length; i++){{
      var k = localStorage.key(i);
      if (k && k.indexOf('reminder:') === 0 && k.indexOf(prefix) !== 0) toRemove.push(k);
    }}
    toRemove.forEach(function(k){{ localStorage.removeItem(k); }});
  }} catch (e){{}}
}}
function checkCaseReminders(){{
  if (!Array.isArray(MATCHES) || !MATCHES.length) return;
  var today = todayIso();
  MATCHES.filter(function(m){{ return m.date === today; }}).forEach(function(m){{
    var entry = boardEntryFor(m);   // this case's own wing on the board
    var courtItem = entry ? parseFloat(entry.court.item) : undefined;
    var caseSr = parseFloat(m.sr);
    if (courtItem === undefined || isNaN(courtItem) || isNaN(caseSr)) return;
    var diff = caseSr - courtItem;
    if (diff <= 0 && diff > -20){{
      var nowKey = reminderKey(m, 'now');
      if (!reminderSeen(nowKey)){{
        markReminderSeen(nowKey);
        fireReminder(m, 'now', 'Being called now',
          'Court ' + m.court + ' is at item ' + courtItem + ' \\u2014 your case (Sr ' + m.sr + ') may be up.');
      }}
    }} else if (diff > 0 && diff <= REMINDER_LOOKAHEAD){{
      var soonKey = reminderKey(m, 'soon');
      if (!reminderSeen(soonKey)){{
        markReminderSeen(soonKey);
        fireReminder(m, 'soon', 'Coming up soon',
          'Court ' + m.court + ' is at item ' + courtItem + ', ' + diff + ' before your case (Sr ' + m.sr + ').');
      }}
    }}
  }});
}}
function fireReminder(match, tier, title, body){{
  showReminderToast(match, tier, title, body);
  showSystemNotification(title, body, reminderKey(match, tier));
}}
function showReminderToast(match, tier, title, body){{
  var container = document.getElementById('reminderToasts');
  if (!container) return;
  var el = document.createElement('div');
  el.className = 'reminder-toast' + (tier === 'now' ? ' now' : '');
  var caseLabel = esc(match.caseName || match.caseNo || 'Your case');
  var personLabel = match.person ? esc(match.person) + ' \\u00b7 ' : '';
  el.innerHTML = '<button class="rt-close" aria-label="Dismiss">&times;</button>' +
    '<h4>' + esc(title) + '</h4>' +
    '<p>' + esc(body) + '</p>' +
    '<p style="margin-top:5px;font-family:var(--font-mono);font-size:11px;">' + personLabel + caseLabel + '</p>';
  el.querySelector('.rt-close').addEventListener('click', function(){{ el.remove(); }});
  container.appendChild(el);
  setTimeout(function(){{ if (el.parentNode) el.remove(); }}, 30000);
}}
/* ---- push notifications ---- */
// The button subscribes this device to Web Push and saves the subscription to
// push_subscriptions.json in the repo (same signed-in GitHub write as the saved
// searches). The matching private key is never in the repo: it belongs in the
// VAPID_PRIVATE_KEY Actions secret, for whatever sends the pushes.
var VAPID_PUBLIC_KEY = 'BFlKTrr3QMFT4st1DXDLlW9fuRuYjm4z7wx-AE-RlmmjE1v35mjgfOsEDj7r8WU1B2StD7U1CZQ4qC6fDU1X1lE';
var PUSH_SUBS_PATH = 'push_subscriptions.json';
var PUSH_SAVED_KEY = 'push_saved_endpoint';   // endpoint of this device's entry in the repo file
var swRegistered = null;   // promise from serviceWorker.register()
var pushSub = null;        // this device's PushSubscription, or null
var pushBusy = '';         // progress text while subscribing / saving
var pushError = '';

function registerServiceWorker(){{
  if (!('serviceWorker' in navigator)) return;
  swRegistered = navigator.serviceWorker.register('sw.js');
  swRegistered.catch(function(err){{ console.warn('Service worker registration failed:', err.message); }});
}}
// `ready` never settles if registration failed, so wait for register() first.
function swReady(){{
  return swRegistered.then(function(){{ return navigator.serviceWorker.ready; }});
}}
function pushSupported(){{
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}}
function pushUnsupportedText(){{
  // iPadOS Safari calls itself a Mac; touch points tell them apart
  var ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  if (ios && !navigator.standalone) return 'On iPad and iPhone, alerts only work from the Home Screen app: tap Share, then Add to Home Screen, and open it from that icon (needs iOS 16.4 or later).';
  if (ios) return 'Alerts need iOS 16.4 or later. Update this device to use them.';
  return 'This browser doesn\\u2019t support push notifications. Try an up-to-date Chrome, Edge, Firefox or Safari.';
}}
function urlB64ToBytes(s){{
  var b64 = s.replace(/-/g, '+').replace(/_/g, '/');
  while (b64.length % 4) b64 += '=';
  var bin = atob(b64), bytes = new Uint8Array(bin.length);
  for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes;
}}
function savedPushEndpoint(){{
  try {{ return localStorage.getItem(PUSH_SAVED_KEY) || ''; }} catch (e){{ return ''; }}
}}
function setSavedPushEndpoint(endpoint){{
  try {{
    if (endpoint) localStorage.setItem(PUSH_SAVED_KEY, endpoint);
    else localStorage.removeItem(PUSH_SAVED_KEY);
  }} catch (e){{}}
}}
function pushSaved(){{ return !!pushSub && savedPushEndpoint() === pushSub.endpoint; }}

function subscribeToPush(){{
  return swReady().then(function(reg){{
    var opts = {{userVisibleOnly: true, applicationServerKey: urlB64ToBytes(VAPID_PUBLIC_KEY)}};
    return reg.pushManager.subscribe(opts).catch(function(err){{
      if (err.name !== 'InvalidStateError') throw err;
      // still subscribed with an older VAPID key: drop that one and start again
      return reg.pushManager.getSubscription().then(function(old){{
        return old && old.unsubscribe();
      }}).then(function(){{ return reg.pushManager.subscribe(opts); }});
    }});
  }}).then(function(sub){{ pushSub = sub; }});
}}
// One entry per endpoint; also replaces this device's previous entry if the
// browser has given it a new endpoint since.
function savePushSubscription(){{
  var entry = pushSub.toJSON(), previous = savedPushEndpoint();
  return saveSyncedFile(PUSH_SUBS_PATH, [], 'Add a push notification subscription', function(list){{
    return (Array.isArray(list) ? list : []).filter(function(s){{
      return s && s.endpoint !== entry.endpoint && s.endpoint !== previous;
    }}).concat([entry]);
  }}).then(function(){{ setSavedPushEndpoint(entry.endpoint); }});
}}
function removePushSubscription(endpoint){{
  return saveSyncedFile(PUSH_SUBS_PATH, [], 'Remove a push notification subscription', function(list){{
    return (Array.isArray(list) ? list : []).filter(function(s){{ return s && s.endpoint !== endpoint; }});
  }});
}}
// Shows `text` on the button while `work` runs, then the result or the error.
function pushTask(text, work){{
  pushBusy = text;
  pushError = '';
  updateReminderButton();
  return work().catch(function(err){{
    pushError = err.message || String(err);
  }}).then(function(){{
    pushBusy = '';
    updateReminderButton();
  }});
}}
function enablePush(){{
  // Must be called straight from the click: iOS ignores it otherwise.
  var asked = Notification.requestPermission();
  return pushTask('Turning on\\u2026', function(){{
    return asked.then(function(perm){{
      if (perm !== 'granted') return;   // the button text says blocked / not enabled
      return subscribeToPush().then(function(){{
        if (ghToken()) return savePushSubscription();
        startGithubSignIn(false);       // saved by syncPushSubscription() on return
      }});
    }});
  }});
}}
function disablePush(){{
  return pushTask('Turning off\\u2026', function(){{
    var endpoint = pushSub.endpoint;
    return pushSub.unsubscribe().then(function(){{
      pushSub = null;
      setSavedPushEndpoint('');
      // signed out: the entry stays in the file, but pushes to it are now refused
      if (ghToken()) return removePushSubscription(endpoint);
    }});
  }});
}}
// On load and after signing in: pick up this device's subscription, and save it
// if the repo doesn't have it yet (sign-in was needed, or the endpoint changed).
function syncPushSubscription(){{
  if (!pushSupported() || pushBusy) return Promise.resolve();
  return swReady().then(function(reg){{ return reg.pushManager.getSubscription(); }}).then(function(sub){{
    if (pushBusy) return;   // the button was clicked meanwhile
    pushSub = sub;
    updateReminderButton();
    if (sub && Notification.permission === 'granted' && !pushSaved() && ghToken()){{
      return pushTask('Saving\\u2026', savePushSubscription);
    }}
  }}).catch(function(err){{ console.warn('Push subscription check failed:', err.message); }});
}}
// Reminders raised by the open page itself. Goes through the service worker
// because `new Notification()` doesn't exist on iOS and throws on Android.
function showSystemNotification(title, body, tag){{
  if (!pushSub || Notification.permission !== 'granted') return;
  swReady().then(function(reg){{
    return reg.showNotification(title, {{body: body, icon: 'icon-192.png', badge: 'icon-192.png', vibrate: [200, 100, 200], tag: tag}});
  }}).catch(function(err){{ console.warn('Notification failed:', err.message); }});
}}
function updateReminderButton(){{
  var btn = document.getElementById('reminderBtn');
  var note = document.getElementById('reminderNote');
  btn.hidden = !pushSupported();
  if (!pushSupported()){{
    note.textContent = pushUnsupportedText();
    return;
  }}
  var text = '\\ud83d\\udd14 Enable alerts', info = 'Get notified when your case is a few items from being called.';
  var blocked = Notification.permission === 'denied';
  if (blocked){{
    text = '\\ud83d\\udd15 Alerts blocked';
    info = 'Notifications are blocked for this site. Allow them in your browser or device settings, then reload.';
  }} else if (Notification.permission === 'granted' && pushSaved()){{
    text = '\\ud83d\\udd14 Alerts on (tap to turn off)';
    info = 'This device is registered for alerts.';
  }} else if (Notification.permission === 'granted' && pushSub){{
    text = '\\ud83d\\udd14 Finish turning on alerts';
    info = 'Notifications are allowed, but this device isn\\u2019t registered yet. Sign in with GitHub to finish.';
  }}
  if (pushError) info = 'Something went wrong: ' + pushError;
  btn.textContent = pushBusy || text;
  btn.disabled = blocked || !!pushBusy;
  note.textContent = info;
}}
function initReminders(){{
  pruneOldReminderKeys();
  registerServiceWorker();
  document.getElementById('reminderRow').style.display = 'flex';
  updateReminderButton();
  document.getElementById('reminderBtn').addEventListener('click', function(){{
    if (Notification.permission === 'granted' && pushSaved()) disablePush();
    else enablePush();
  }});
  syncPushSubscription();
  checkCaseReminders();
}}

function renderEverything(){{
  renderedDay = todayIso();
  renderChips();
  renderStats();
  renderBoard();
  renderCalendar();
  renderAgenda();
  renderTodayWidget();
  renderTableHead();
  renderAllTable(document.getElementById('searchBox').value);
}}

document.getElementById('agendaHead').addEventListener('click', function(e){{
  if (e.target.closest('#backToUpcoming')) return;   // that button does its own thing
  toggleAgenda();
}});
document.getElementById('agendaToggle').addEventListener('click', toggleAgenda);
applyAgendaMinimized();
document.getElementById('ordersToggleBtn').addEventListener('click', toggleOrders);
document.getElementById('ordersHide').addEventListener('click', toggleOrders);
applyOrdersMinimized();
document.getElementById('boardToggleBtn').addEventListener('click', function(){{
  setMinimized('board', !isMinimized('board', true));
  renderBoard();
}});
// advocate / search filters, and the Saved searches popover
function onPopBtnClick(e){{
  var btn = e.target.closest('.adv-btn');
  if (!btn) return;
  var id = btn.closest('.adv-filter').getAttribute('data-filter');
  setFilterPop(openFilter === id ? null : id);
}}
document.getElementById('personChips').addEventListener('click', onPopBtnClick);
document.getElementById('titleWatchRow').addEventListener('click', onPopBtnClick);
document.getElementById('personChips').addEventListener('change', function(e){{
  var t = e.target, name = t.getAttribute('data-adv');
  if (t.hasAttribute('data-adv-all')){{
    var gid = t.closest('.adv-filter').getAttribute('data-filter');
    var own = groupChoices(FILTER_GROUPS.filter(function(g){{ return g.id === gid; }})[0]);
    if (t.checked) own.forEach(function(p){{ delete selectedPeople[p]; }});   // this dropdown only
    else if (!anyTicked(own)){{ t.checked = true; return; }}   // "All" stays ticked until a name is
  }} else if (name != null){{
    if (t.checked) selectedPeople[name] = true; else delete selectedPeople[name];
  }} else return;
  var pop = t.closest('.adv-pop').id;
  renderEverything();
  // keep the keyboard on the box just ticked (the list was redrawn)
  var again = [].filter.call(document.querySelectorAll('#' + pop + ' input'), function(x){{
    return name != null ? x.getAttribute('data-adv') === name : x.hasAttribute('data-adv-all');
  }})[0];
  if (again) again.focus();
}});
document.addEventListener('click', function(e){{
  if (openFilter && !e.target.closest('.adv-filter')) setFilterPop(null);
}});
document.addEventListener('keydown', function(e){{
  if (e.key === 'Escape' && openFilter){{ var b = document.getElementById(openFilter + 'Btn'); setFilterPop(null); if (b) b.focus(); }}
}});
document.getElementById('boardRow').addEventListener('click', function(e){{
  var head = e.target.closest('[data-wing-head]');
  if (!head) return;
  var key = 'wing:' + head.getAttribute('data-wing-head');
  setMinimized(key, !isMinimized(key));
  renderBoard();
}});
document.getElementById('twToggle').addEventListener('click', function(e){{
  e.stopPropagation();
  document.getElementById('todayWidget').classList.toggle('collapsed');
  this.innerHTML = document.getElementById('todayWidget').classList.contains('collapsed') ? '&#9633;' : '&#8722;';
}});
document.getElementById('twHead').addEventListener('click', function(){{
  if (twSuppressClick){{ twSuppressClick = false; return; }}   // that "click" ended a drag
  document.getElementById('todayWidget').classList.toggle('collapsed');
  document.getElementById('twToggle').innerHTML =
    document.getElementById('todayWidget').classList.contains('collapsed') ? '&#9633;' : '&#8722;';
}});

// ---- Today's Board: drag it by its header (wide screens only) ----
// Pointer Events cover mouse, touch and pen in one path. Below 1180px the
// widget is a static banner in the page flow, so dragging is off there and any
// inline position is cleared. The position is saved as offsets from the
// nearest viewport corner to the header's top-left/right, so it lands in the
// same corner on a different-sized screen, then gets clamped to keep the
// header on screen.
var TW_POS_KEY = 'today_widget_pos';
var TW_DRAG_SLOP = 6;   // px of movement before a press counts as a drag
var twEl = document.getElementById('todayWidget');
var twHeadEl = document.getElementById('twHead');
// same breakpoint as the CSS banner rule; plain width check where matchMedia is missing
var twBannerMQ = window.matchMedia ? window.matchMedia('(max-width:1180px)')
  : {{get matches(){{ return window.innerWidth <= 1180; }}}};
var twPos = null;       // {{h:'left'|'right', v:'top'|'bottom', x, y}} or null = default spot
var twDrag = null;      // the press in progress
var twSuppressClick = false;

function twViewport(){{
  return {{w: document.documentElement.clientWidth, h: window.innerHeight}};
}}
function twLoadPos(){{
  try {{
    var p = JSON.parse(localStorage.getItem(TW_POS_KEY) || 'null');
    if (p && (p.h === 'left' || p.h === 'right') && (p.v === 'top' || p.v === 'bottom') && isFinite(p.x) && isFinite(p.y)) return p;
  }} catch (e) {{ /* storage unavailable or bad JSON: use the default spot */ }}
  return null;
}}
function twSavePos(p){{
  try {{
    if (p) localStorage.setItem(TW_POS_KEY, JSON.stringify(p));
    else localStorage.removeItem(TW_POS_KEY);
  }} catch (e) {{ /* the position just won't survive a reload */ }}
}}
// Keep the whole width and at least the header inside the viewport.
function twClamp(left, top){{
  var vp = twViewport();
  var w = twEl.offsetWidth, headH = twHeadEl.offsetHeight;
  return {{
    left: Math.round(Math.min(Math.max(0, left), Math.max(0, vp.w - w))),
    top: Math.round(Math.min(Math.max(0, top), Math.max(0, vp.h - headH))),
  }};
}}
function twPlace(left, top){{
  var c = twClamp(left, top);
  twEl.style.left = c.left + 'px';
  twEl.style.top = c.top + 'px';
  twEl.style.right = 'auto';
  return c;
}}
function twClearInline(){{
  twEl.style.removeProperty('left');
  twEl.style.removeProperty('top');
  twEl.style.removeProperty('right');
}}
function twCornerPos(left, top){{
  var vp = twViewport(), w = twEl.offsetWidth;
  var right = left + w > vp.w / 2 + w / 2;   // nearer the right edge?
  var bottom = top > vp.h / 2;
  return {{
    h: right ? 'right' : 'left', x: right ? vp.w - (left + w) : left,
    v: bottom ? 'bottom' : 'top', y: bottom ? vp.h - top : top,
  }};
}}
// Applies the current mode: banner (static, no drag) or floating (saved spot or default).
function twApply(){{
  var floating = !twBannerMQ.matches;
  twEl.classList.toggle('tw-draggable', floating);
  twEl.classList.toggle('tw-moved', !!twPos);
  if (!floating || !twPos){{ twClearInline(); return; }}
  var vp = twViewport(), w = twEl.offsetWidth;
  twPlace(twPos.h === 'right' ? vp.w - w - twPos.x : twPos.x,
          twPos.v === 'bottom' ? vp.h - twPos.y : twPos.y);
}}
function twResetPos(){{
  twPos = null;
  twSavePos(null);
  twApply();
}}
function twEndDrag(e){{
  if (!twDrag) return;
  var moved = twDrag.moved;
  if (twHeadEl.hasPointerCapture && twHeadEl.hasPointerCapture(twDrag.id)) twHeadEl.releasePointerCapture(twDrag.id);
  twDrag = null;
  twEl.classList.remove('tw-dragging');
  if (!moved) return;   // a tap: let the click toggle collapse as usual
  twSuppressClick = true;
  var r = twEl.getBoundingClientRect();
  twPos = twCornerPos(r.left, r.top);
  twSavePos(twPos);
  twEl.classList.add('tw-moved');
}}

twHeadEl.addEventListener('pointerdown', function(e){{
  twSuppressClick = false;   // a drag that never produced a click must not eat this one
  if (twBannerMQ.matches || twDrag) return;
  if (e.pointerType === 'mouse' && e.button !== 0) return;
  if (e.target.closest('button')) return;   // collapse / reset buttons keep their own clicks
  var r = twEl.getBoundingClientRect();
  twDrag = {{id: e.pointerId, x0: e.clientX, y0: e.clientY, left0: r.left, top0: r.top, moved: false}};
  twHeadEl.setPointerCapture(e.pointerId);
}});
twHeadEl.addEventListener('pointermove', function(e){{
  if (!twDrag || e.pointerId !== twDrag.id) return;
  var dx = e.clientX - twDrag.x0, dy = e.clientY - twDrag.y0;
  if (!twDrag.moved){{
    if (Math.abs(dx) <= TW_DRAG_SLOP && Math.abs(dy) <= TW_DRAG_SLOP) return;
    twDrag.moved = true;
    twEl.classList.add('tw-dragging');
  }}
  twPlace(twDrag.left0 + dx, twDrag.top0 + dy);
}});
twHeadEl.addEventListener('pointerup', twEndDrag);
twHeadEl.addEventListener('pointercancel', twEndDrag);
twHeadEl.addEventListener('lostpointercapture', twEndDrag);
document.getElementById('twReset').addEventListener('click', function(e){{
  e.stopPropagation();
  twResetPos();
}});
window.addEventListener('resize', twApply);
window.addEventListener('orientationchange', twApply);
if (twBannerMQ.addEventListener) twBannerMQ.addEventListener('change', twApply);
else if (twBannerMQ.addListener) twBannerMQ.addListener(twApply);
twPos = twLoadPos();
twApply();
document.querySelectorAll('[data-calnav]').forEach(function(btn){{
  btn.addEventListener('click', function(){{
    var dir = btn.getAttribute('data-calnav')==='prev' ? -1 : 1;
    calCursor = new Date(calCursor.getFullYear(), calCursor.getMonth()+dir, 1);
    renderCalendar();
  }});
}});
document.getElementById('todayBtn').addEventListener('click', function(){{
  calCursor = new Date();
  selectedDate = todayIso();
  renderCalendar();
  renderAgenda();
  renderAllTable(document.getElementById('searchBox').value);
}});
document.getElementById('backToUpcoming').addEventListener('click', function(){{
  clearDateFilter();
}});
document.getElementById('allDateFilter').addEventListener('click', function(){{
  clearDateFilter();
}});
document.getElementById('searchBox').addEventListener('input', function(e){{ renderAllTable(e.target.value); }});
document.getElementById('fetchBtn').addEventListener('click', function(){{ triggerFetch(); }});
document.getElementById('ordersBtn').addEventListener('click', function(){{ triggerOrdersFetch(); }});
document.getElementById('ordersSearch').addEventListener('input', function(){{ renderOrders(); }});
document.getElementById('tableBody').addEventListener('click', function(e){{
  var btn = e.target.closest('[data-orders-case]');
  if (btn){{ toggleCaseOrders(btn.getAttribute('data-orders-case')); return; }}
  var more = e.target.closest('[data-case-more]');
  if (more){{   // show or clamp a long case name in place
    var open = more.closest('.case-cell').classList.toggle('case-open');
    more.textContent = open ? 'less' : 'more';
    return;
  }}
  var full = e.target.closest('[data-order-text]');
  if (full){{
    var ck = full.getAttribute('data-order-text');
    if (expandedOrderText[ck]) delete expandedOrderText[ck]; else expandedOrderText[ck] = true;
    renderAllTable(document.getElementById('searchBox').value);
    return;
  }}
  var accept = e.target.closest('[data-nd-accept]');
  if (accept){{   // you said yes: the order's date becomes your entry
    setNextDate(accept.getAttribute('data-nd-accept'), accept.getAttribute('data-nd-date'));
    renderAllTable(document.getElementById('searchBox').value);
    return;
  }}
  var keep = e.target.closest('[data-nd-keep]');
  if (keep){{     // you said no: don't ask again about this order's date
    setNextDate('order-kept:' + keep.getAttribute('data-nd-keep'), keep.getAttribute('data-nd-date'));
    renderAllTable(document.getElementById('searchBox').value);
  }}
}});
document.getElementById('ordersMore').addEventListener('click', function(){{
  ordersShowAll = !ordersShowAll;
  renderOrders();
}});
// select / delete
function toggleSel(map, id, on){{ if (on) map[id] = true; else delete map[id]; }}
document.getElementById('tableBody').addEventListener('change', function(e){{
  var t = e.target;
  if (t.hasAttribute('data-sel-case')){{ toggleSel(selectedCases, t.getAttribute('data-sel-case'), t.checked); renderCaseSelBar(); }}
  if (t.hasAttribute('data-sel-order')){{
    toggleSel(selectedOrders, t.getAttribute('data-sel-order'), t.checked);
    renderOrders();
    renderAllTable(document.getElementById('searchBox').value);
  }}
}});
document.getElementById('tableBody').addEventListener('click', function(e){{
  var all = e.target.closest('[data-panel-selall]');
  if (all){{
    var info = ORDERS_BY_CASE[all.getAttribute('data-panel-selall')];
    if (!info) return;
    var every = info.orders.every(function(o){{ return selectedOrders[o.oid]; }});
    info.orders.forEach(function(o){{ toggleSel(selectedOrders, o.oid, !every); }});
    renderOrders();
    renderAllTable(document.getElementById('searchBox').value);
    return;
  }}
  var del = e.target.closest('[data-panel-del]');
  if (del){{
    var inf = ORDERS_BY_CASE[del.getAttribute('data-panel-del')];
    if (inf) deleteOrders(inf.orders.filter(function(o){{ return selectedOrders[o.oid]; }}).map(function(o){{ return o.oid; }}));
  }}
}});
document.getElementById('caseSelAll').addEventListener('click', function(){{
  var shown = CASES_SHOWN.map(function(x){{ return x.caseId; }});
  if (shown.length && shown.every(function(id){{ return selectedCases[id]; }})) selectedCases = {{}};
  else shown.forEach(function(id){{ selectedCases[id] = true; }});
  renderAllTable(document.getElementById('searchBox').value);
}});
document.getElementById('caseDelBtn').addEventListener('click', function(){{ deleteCases(Object.keys(selectedCases)); }});
document.getElementById('ordersBody').addEventListener('change', function(e){{
  var t = e.target;
  if (!t.hasAttribute('data-sel-order')) return;
  toggleSel(selectedOrders, t.getAttribute('data-sel-order'), t.checked);
  renderOrderSelBar();
  if (Object.keys(expandedCases).length) renderAllTable(document.getElementById('searchBox').value);
}});
document.getElementById('orderSelAll').addEventListener('click', function(){{
  var shown = ORDERS_SHOWN.map(function(o){{ return o.oid; }});
  if (shown.length && shown.every(function(id){{ return selectedOrders[id]; }})) selectedOrders = {{}};
  else shown.forEach(function(id){{ selectedOrders[id] = true; }});
  renderOrders();
  renderAllTable(document.getElementById('searchBox').value);
}});
document.getElementById('orderDelBtn').addEventListener('click', function(){{ deleteOrders(Object.keys(selectedOrders)); }});
document.getElementById('deletedBody').addEventListener('change', function(e){{
  var t = e.target;
  if (!t.hasAttribute('data-sel-del')) return;
  toggleSel(selectedDeleted, t.getAttribute('data-sel-del'), t.checked);
  renderDeleted();
}});
document.getElementById('deletedBody').addEventListener('click', function(e){{
  var r = e.target.closest('[data-del-restore]');
  if (r){{ restoreDeleted([r.getAttribute('data-del-restore')]); return; }}
  var p = e.target.closest('[data-del-purge]');
  if (p) purgeDeleted([p.getAttribute('data-del-purge')]);
}});
document.getElementById('delSelAll').addEventListener('click', function(){{
  var items = deletedItems().filter(function(i){{ return !i.purge; }}).map(function(i){{ return i.sel; }});
  if (items.length && items.every(function(k){{ return selectedDeleted[k]; }})) selectedDeleted = {{}};
  else items.forEach(function(k){{ selectedDeleted[k] = true; }});
  renderDeleted();
}});
document.getElementById('delRestoreBtn').addEventListener('click', function(){{ restoreDeleted(Object.keys(selectedDeleted)); }});
document.getElementById('delPurgeBtn').addEventListener('click', function(){{ purgeDeleted(Object.keys(selectedDeleted)); }});
document.getElementById('titleSearchForm').addEventListener('submit', function(e){{
  e.preventDefault();
  runTitleSearch(document.getElementById('titleSearchInput').value);
}});
document.getElementById('manualTokenLink').addEventListener('click', function(e){{
  e.preventDefault();
  promptForManualToken();
}});
document.getElementById('themeGearBtn').addEventListener('click', function(e){{
  e.stopPropagation();
  var panel = document.getElementById('themePanel');
  panel.style.display = panel.style.display === 'none' ? 'flex' : 'none';
}});
document.addEventListener('click', function(e){{
  var panel = document.getElementById('themePanel');
  var gear = document.getElementById('themeGearBtn');
  if (panel.style.display !== 'none' && !panel.contains(e.target) && e.target !== gear){{
    panel.style.display = 'none';
  }}
}});
renderThemePanel(loadSavedTheme());

completeGithubOauthIfNeeded();
renderEverything();
startBoardPolling();
startMatchesPolling();   // also loads the orders (refreshOrdersIfChanged)
if (document.hidden){{ loadNextDates(); loadDeleted(); refreshOrdersIfChanged(); }}  // polling skips hidden tabs; still load once
initReminders();
</script>
</body>
</html>
"""


def render_dashboard(matches, name, source_note="run manually or on a schedule", board=None):
    return TEMPLATE.format(
        name=_html.escape(name or "Your cases"),
        generated_at=datetime.now().strftime("%d %b %Y, %I:%M %p"),
        count=len(matches),
        matches_json=json.dumps(matches),
        board_json=json.dumps(board or {}),
        source_note=_html.escape(source_note),
    )
