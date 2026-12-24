// The Court orders card (orders_index.json / orders_status.json from
// orders_watcher.py) and the "Fetch new orders" button.
// Run: node --test dbtest/test_orders.js   (needs jsdom + python)

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.join(__dirname, '..');
const MATCHES = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixture_cases_2026-10-13.json'), 'utf8'));
let JSDOM = null;
try { ({ JSDOM } = require('jsdom')); } catch (e) { /* optional */ }

const HTML = JSDOM && execFileSync('python', ['-c', [
  'import json,sys', 'sys.path.insert(0, ' + JSON.stringify(ROOT) + ')',
  'from dashboard_template import render_dashboard', 'sys.stdout.reconfigure(encoding="utf-8")',
  'print(render_dashboard(json.loads(sys.stdin.read()), "Test", board={}))',
].join('\n')], { input: JSON.stringify(MATCHES), encoding: 'utf8' });

const windows = [];
test.after(() => windows.forEach((w) => w.close()));

const order = (no, date, extra) => Object.assign({
  no, date, judge: "HON'BLE MR. JUSTICE A", token: 't' + no, sha256: 'h' + no,
  pdf: 'orders/WP_C_1_2024/00' + no + '_' + date + '.pdf', text: 'orders/WP_C_1_2024/00' + no + '_' + date + '.txt',
  excerpt: 'order number ' + no,
}, extra || {});

const INDEX = { cases: {
  'WP(C) 1/2024': { status: 'linked', parties: 'ALPHA vs STATE', orders: [
    order(1, '2024-07-03', { excerpt: 'Issue notice to the respondents' }),
    order(2, '2024-10-23'),
    order(3, '2024-11-06', { duplicate_of: 2 }),
  ] },
  'CRM(M) 9/2025': { status: 'linked', parties: 'BETA vs UT', orders: [order(1, '2025-02-12')] },
} };
const STATUS = { last_run: '2026-11-24T05:00:00+00:00', ok: true, cases_total: 3, cases_linked: 2,
  new_orders: [{ case: 'WP(C) 1/2024', no: 2, date: '2024-10-23' }],
  unlinked: [{ case: 'FAO 26/2026', status: 'not_found', why: 'no matching record on the portal' }] };

async function load({ index, status, indexAfterRun, runConclusion, token, nextDates, texts, latest, matches, storage }) {
  const repo = { 'orders_index.json': index == null ? null : JSON.stringify(index),
    'orders_status.json': status == null ? null : JSON.stringify(status),
    'latest_orders.json': latest == null ? null : JSON.stringify(latest),
    'cases_auto.json': JSON.stringify(matches || MATCHES) };
  const dispatched = [];
  const json = (body, code) => Promise.resolve({ ok: (code || 200) < 300, status: code || 200, json: () => Promise.resolve(body) });
  function fakeFetch(url, opts) {
    url = String(url);
    if (/^orders\//.test(url)) {   // an order's .txt, fetched relative to the page
      const t = (texts || {})[url];
      return Promise.resolve({ ok: t != null, status: t != null ? 200 : 404, text: () => Promise.resolve(t || '') });
    }
    const wf = /\/workflows\/([^/]+)\/dispatches$/.exec(url);
    if (wf) {
      dispatched.push(wf[1]);
      if (indexAfterRun) repo['orders_index.json'] = JSON.stringify(indexAfterRun);
      return Promise.resolve({ ok: true, status: 204, json: () => Promise.resolve({}) });
    }
    if (/\/runs\?/.test(url)) return json({ workflow_runs: [{ id: 9, status: 'completed', conclusion: runConclusion || 'success', html_url: 'https://github.com/run/9', created_at: new Date().toISOString() }] });
    const file = /\/main\/([^?]+)/.exec(url);
    if (file && file[1] in repo) {
      const body = repo[file[1]];
      return body == null ? json({}, 404) : json(JSON.parse(body));
    }
    return Promise.reject(new Error('offline'));
  }
  const errors = [];
  const dom = new JSDOM(HTML, {
    runScripts: 'dangerously',
    url: 'https://insim24.github.io/Cause-List---Watcher/causelist_dashboard.html',
    beforeParse(w) {
      Object.defineProperty(w.document, 'hidden', { value: false });
      if (token) w.localStorage.setItem('gh_pat', 't');
      if (nextDates) w.localStorage.setItem('next_hearing_dates', JSON.stringify(nextDates));
      Object.entries(storage || {}).forEach(([k, v]) => w.localStorage.setItem(k, v));
      w.fetch = fakeFetch;
      w.Notification = { permission: 'default', requestPermission: () => Promise.resolve('default') };
      w.Element.prototype.scrollIntoView = function () {};
      w.addEventListener('error', (e) => errors.push(e.message));
      w.console.error = (...a) => errors.push(a.join(' '));
    },
  });
  windows.push(dom.window);
  await new Promise((r) => setTimeout(r, 150));
  const doc = dom.window.document;
  const rows = () => [...doc.querySelectorAll('#ordersBody tr')].map((tr) => tr.textContent);
  return { w: dom.window, doc, errors, dispatched, rows, repo };
}

const opt = { skip: !JSDOM && 'jsdom not installed' };

test('lists orders newest first, skips duplicates, marks new ones', opt, async () => {
  const { doc, rows, errors } = await load({ index: INDEX, status: STATUS });
  assert.deepStrictEqual(errors, []);
  assert.strictEqual(doc.getElementById('ordersCount').textContent, '3');
  const r = rows();
  assert.strictEqual(r.length, 3);
  assert.match(r[0], /CRM\(M\) 9\/2025/);              // 2025-02-12
  assert.match(r[1], /WP\(C\) 1\/2024.*NEW|NEW.*WP\(C\) 1\/2024/);  // order 2, in the last check
  assert.doesNotMatch(r[2], /NEW/);
  const link = doc.querySelector('#ordersBody a[href$=".pdf"]');
  assert.ok(link.getAttribute('href').startsWith('orders/'));
  const note = doc.getElementById('ordersNote').textContent;
  assert.match(note, /2 of 3 cases/);
  assert.match(note, /1 new order/);
  assert.match(note, /FAO 26\/2026/);
});

test('search matches order text and highlights it', opt, async () => {
  const { w, doc, rows } = await load({ index: INDEX, status: STATUS });
  const box = doc.getElementById('ordersSearch');
  box.value = 'notice respondents';
  box.dispatchEvent(new w.Event('input'));
  assert.strictEqual(rows().length, 1);
  assert.strictEqual(doc.querySelectorAll('#ordersBody mark').length, 2);
});

test('no files yet: explains what to do, no errors', opt, async () => {
  const { doc, rows, errors } = await load({});
  assert.deepStrictEqual(errors, []);
  assert.match(rows()[0], /No orders downloaded yet/);
  assert.match(doc.getElementById('ordersNote').textContent, /Fetch new orders/);
});

test('Fetch new orders dispatches orders.yml and shows the new orders', opt, async () => {
  const after = JSON.parse(JSON.stringify(INDEX));
  after.cases['CRM(M) 9/2025'].orders.push(order(2, '2026-11-20'));
  const { doc, dispatched, rows } = await load({ index: INDEX, status: STATUS, indexAfterRun: after, token: true });
  doc.getElementById('ordersBtn').click();
  await new Promise((r) => setTimeout(r, 300));
  assert.deepStrictEqual(dispatched, ['orders.yml']);
  assert.match(rows()[0], /20 Nov 2026/);
  assert.match(doc.getElementById('fetchStatus').textContent, /new order/);
  assert.strictEqual(doc.getElementById('ordersBtn').disabled, false);
});

// CRM(M) 333/2022's latest hearing in the fixture is 2026-10-05, court 14, Sr 47.
const ROW_ID = '2026-10-05|14|CRM(M) 333/2022 CrlM(226/2025) CrlM(988/2022) COURT NO. : 14|47';
const LAST_TEXT = 'ORDER 01.11.2026\nHeard. Reply be filed within two weeks.\nList on 10.12.2026.';
function caseIndex(lastOrder) {
  const index = JSON.parse(JSON.stringify(INDEX));
  index.cases['CRM(M) 333/2022'] = { status: 'linked', parties: 'SABZAR vs GHULAM', orders: [
    order(1, '2026-03-01', { next_date: '2026-04-02', next_date_text: 'List on 02.04.2026' }),
    order(2, '2026-11-01', Object.assign({ next_date: '2026-12-10', next_date_text: 'List on 10.12.2026' }, lastOrder || {})),
  ] };
  return index;
}
const caseRow = (doc) => [...doc.querySelectorAll('#tableBody tr')].find((r) => /CRM\(M\) 333\/2022/.test(r.textContent) && !r.classList.contains('case-detail'));
const settle = () => new Promise((r) => setTimeout(r, 60));

const LATEST = { 'CRM(M) 333/2022': { date: '2026-11-01', no: 2, judge: 'J', pdf: 'orders/WP_C_1_2024/002_2026-11-01.pdf',
  next_date: '2026-12-10', text: LAST_TEXT, no_text: false } };
const row = (doc, re) => [...doc.querySelectorAll('#tableBody tr:not(.group-row):not(.case-detail)')].find((r) => re.test(r.textContent));
const todayIsoStr = () => { const d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };
const TODAY_CASE = { person: 'Syed Mohtasim', people: ['Syed Mohtasim'], court: '2', sr: '5', caseNo: 'WP(C) 7777/2026',
  caseName: 'TODAY PARTY Vs STATE', bench: 'HON\'BLE MR. JUSTICE Z', date: todayIsoStr(), source: 't', id: 'today-1' };

test('wings: the same case number in Jammu and Srinagar is two cases, each with its own orders and tag', opt, async () => {
  const hearing = (wing, name, id) => Object.assign({}, TODAY_CASE, { caseNo: 'WP(C) 4242/2026', caseName: name,
    date: '2026-11-20', id }, wing ? { wing } : {});
  const matches = MATCHES.concat([hearing(null, 'SRINAGAR PARTY Vs UT', 's'), hearing('Jammu', 'JAMMU PARTY Vs UT', 'j'),
    Object.assign({}, TODAY_CASE, { caseNo: 'OWP 5/2020', caseName: 'LADAKH PARTY Vs UT', date: '2026-11-21', id: 'l', wing: 'Ladakh' })]);
  const index = caseIndex();
  index.cases['WP(C) 4242/2026'] = { status: 'linked', wing: 'Srinagar', parties: 'SRINAGAR PARTY vs UT', orders: [order(1, '2026-10-01')] };
  index.cases['WP(C) 4242/2026 [Jammu]'] = { status: 'linked', wing: 'Jammu', parties: 'JAMMU PARTY vs UT',
    orders: [order(1, '2026-09-01'), order(2, '2026-11-15')] };
  const latest = Object.assign({}, LATEST, {
    'WP(C) 4242/2026 [Jammu]': { wing: 'Jammu', date: '2026-11-15', no: 2, judge: 'J', pdf: 'orders/x.pdf', text: 'ORDER\nJammu order text.', no_text: false } });
  const { doc, errors } = await load({ index, status: STATUS, latest, matches });
  const sgr = row(doc, /SRINAGAR PARTY/), jmu = row(doc, /JAMMU PARTY/), ldk = row(doc, /LADAKH PARTY/);
  assert.ok(sgr && jmu && sgr !== jmu, 'not merged into one row');
  assert.strictEqual(sgr.querySelector('.wing-tag').textContent, 'Srinagar');
  assert.strictEqual(jmu.querySelector('.wing-tag').textContent, 'Jammu');
  assert.strictEqual(ldk.querySelector('.wing-tag').textContent, 'Ladakh');
  assert.strictEqual(jmu.querySelector('.wing-tag').title, 'Jammu Wing');
  assert.strictEqual(ldk.querySelector('.wing-tag').title, 'Ladakh Bench');
  // each row has its own wing's orders
  assert.match(jmu.cells[3].textContent, /15 Nov 2026 · No\. 2.*Jammu order text\..*All 2 orders/);
  assert.match(sgr.cells[3].textContent, /1 Oct 2026 · No\. 1.*All 1 order\b/);
  jmu.querySelector('[data-orders-case]').click();
  await settle();
  const panel = row(doc, /JAMMU PARTY/).nextElementSibling;
  assert.ok(panel.classList.contains('case-detail'));
  assert.match(panel.querySelector('.cd-meta').textContent, /^JammuWP\(C\) 4242\/2026Next date/);
  // Court orders card: the wing tag, and the key without its "[Jammu]" suffix
  const orderRows = [...doc.querySelectorAll('#ordersBody tr')].filter((r) => /4242/.test(r.textContent));
  assert.ok(orderRows.some((r) => /^15 Nov 2026JammuWP\(C\) 4242\/2026JAMMU PARTY/.test(r.textContent)));
  assert.ok(orderRows.every((r) => !/\[Jammu\]/.test(r.textContent)));
  // searching by wing finds the case
  doc.getElementById('searchBox').value = 'jammu wing';
  doc.getElementById('searchBox').dispatchEvent(new doc.defaultView.Event('input'));
  await settle();
  assert.ok(row(doc, /JAMMU PARTY/));
  assert.ok(!row(doc, /SRINAGAR PARTY/));
  assert.deepStrictEqual(errors, []);
});

test('All Cases columns: Date, Case (name over number), Next Date, Order', opt, async () => {
  const { doc, errors } = await load({ index: caseIndex(), status: STATUS, latest: LATEST });
  assert.deepStrictEqual([...doc.querySelectorAll('#tableHead th')].map((th) => th.textContent.trim().replace(/\s*[▲▼◆]$/, '')),
    ['Date', 'Case', 'Next Date of Hearing', 'Order']);
  const tr = row(doc, /CRM\(M\) 333\/2022/);
  assert.strictEqual(tr.cells.length, 4);
  assert.strictEqual(tr.querySelector('.case-title').textContent, 'SABZAR AHMAD BADDER Vs GHULAM QADIR BADDER');
  assert.match(tr.querySelector('.case-no').textContent, /^CRM\(M\) 333\/2022/);
  assert.doesNotMatch(tr.textContent, /Syed Mohtasim|JUSTICE/);   // advocate and bench aren't shown
  assert.deepStrictEqual(errors, []);
});

test('Order column: date and gist, full text opens inside the cell, all orders in the panel', opt, async () => {
  const texts = { 'orders/WP_C_1_2024/002_2026-11-01.txt': LAST_TEXT };
  const { doc } = await load({ index: caseIndex(), status: STATUS, latest: LATEST, texts });
  const cell = () => row(doc, /CRM\(M\) 333\/2022/).cells[3];
  assert.strictEqual(cell().querySelector('.ord-meta').textContent, '1 Nov 2026 · No. 2');
  assert.strictEqual(cell().querySelector('.ord-gist').textContent, 'Heard. Reply be filed within two weeks. List on 10.12.2026.');
  assert.strictEqual(cell().querySelector('.ord-full'), null);
  // real order layouts: "(ORDER)" heading + date, and the judge's signature, are left out
  const { w } = await load({ index: caseIndex(), status: STATUS });
  assert.strictEqual(w.orderGist("HON'BLE MR JUSTICE X, JUDGE\n(ORDER)\n21.09.2026\n01. Rejoinder in two weeks. 02. List on 13.10.2026.\n(RAJESH SEKHRI)\nJUDGE\nSRINAGAR\n21.09.2026"),
    '01. Rejoinder in two weeks. 02. List on 13.10.2026.');
  assert.strictEqual(w.orderGist('O R D E R 28.01.2021\nList on 15.03.2021.\nJAMMU (SANJAY DHAR) (TASHI RABSTAN) 28.01.2021 JUDGE JUDGE'),
    'List on 15.03.2021.');
  cell().querySelector('[data-order-text]').click();
  assert.strictEqual(cell().querySelector('.ord-full').textContent, LAST_TEXT);
  assert.match(cell().querySelector('[data-order-text]').textContent, /Hide full text/);
  cell().querySelector('[data-order-text]').click();
  assert.strictEqual(cell().querySelector('.ord-full'), null);
  assert.ok(cell().querySelector('a.ord-link').getAttribute('href').endsWith('.pdf'));
  cell().querySelector('[data-orders-case]').click();
  await settle();
  const panel = row(doc, /CRM\(M\) 333\/2022/).nextElementSibling;
  assert.ok(panel.classList.contains('case-detail'));
  assert.strictEqual(panel.querySelector('td').getAttribute('colspan'), '4');
  assert.strictEqual(panel.querySelectorAll('table.cd-orders tbody tr').length, 2);
  assert.strictEqual(panel.querySelector('.cd-last-text').textContent, LAST_TEXT);
});

test('a scanned latest order is flagged in the Order column and the panel', opt, async () => {
  const latest = { 'CRM(M) 333/2022': Object.assign({}, LATEST['CRM(M) 333/2022'], { text: '', no_text: true }) };
  const { doc } = await load({ index: caseIndex({ no_text: true, text: undefined, next_date: null }), status: STATUS, latest });
  const tr = row(doc, /CRM\(M\) 333\/2022/);
  assert.match(tr.cells[3].textContent, /Scanned image — no text extracted yet/);
  assert.strictEqual(tr.querySelector('[data-order-text]'), null);
  tr.querySelector('[data-orders-case]').click();
  const panel = row(doc, /CRM\(M\) 333\/2022/).nextElementSibling;
  assert.match(panel.textContent, /1 of these orders is a scanned image with no text extracted yet/);
  assert.match(panel.textContent, /This order is a scanned image — no text has been extracted from it yet/);
});

test('without latest_orders.json the Order column still shows the order, PDF and list', opt, async () => {
  const { doc } = await load({ index: caseIndex(), status: STATUS });
  const cell = row(doc, /CRM\(M\) 333\/2022/).cells[3];
  assert.strictEqual(cell.querySelector('.ord-meta').textContent, '1 Nov 2026 · No. 2');
  assert.match(cell.textContent, /Text appears after the next order check/);
  assert.ok(cell.querySelector('a.ord-link'));
  assert.match(cell.querySelector('[data-orders-case]').textContent, /All 2 orders/);
});

test('search covers hidden fields and order text; the advocate filter picks one or several', opt, async () => {
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, latest: LATEST, matches: MATCHES.concat([TODAY_CASE]) });
  const box = doc.getElementById('searchBox');
  const search = (q) => { box.value = q; box.dispatchEvent(new w.Event('input')); return [...doc.querySelectorAll('#tableBody tr:not(.group-row):not(.case-detail)')]; };
  assert.deepStrictEqual(search('reply be filed').map((r) => r.querySelector('.case-no').textContent.slice(0, 15)), ['CRM(M) 333/2022']);
  assert.ok(search('justice z').some((r) => /7777\/2026/.test(r.textContent)));        // bench
  assert.ok(search('mohtasim').length > 1);                                            // advocate
  search('');
  const all = doc.querySelectorAll('#tableBody tr:not(.group-row):not(.case-detail)').length;
  const rowsNow = () => doc.querySelectorAll('#tableBody tr:not(.group-row):not(.case-detail)').length;
  const tickAdv = (name) => {
    const box = [...doc.querySelectorAll('#advPop input[data-adv]')].find((x) => x.getAttribute('data-adv') === name);
    box.checked = !box.checked;
    box.dispatchEvent(new w.Event('change', { bubbles: true }));
  };
  assert.strictEqual(doc.getElementById('advLabel').textContent, 'All');
  assert.strictEqual(doc.getElementById('advPop').hidden, true);
  doc.getElementById('advBtn').click();
  assert.strictEqual(doc.getElementById('advPop').hidden, false);
  tickAdv('Owais Ashraf');
  const one = rowsNow();
  assert.ok(one > 0 && one < all);
  assert.strictEqual(doc.getElementById('advLabel').textContent, 'Owais Ashraf');
  assert.ok(w.groupByCase(w.filtered()).every((g) => /Owais Ashraf/.test(g.person)));
  assert.strictEqual(doc.getElementById('advPop').hidden, false);   // stays open while ticking
  // a second advocate adds their cases: the union, not the overlap
  tickAdv('Saqib Fayaz');
  assert.strictEqual(doc.getElementById('advLabel').textContent, '2 selected');
  assert.ok(rowsNow() > one);
  assert.ok(w.groupByCase(w.filtered()).every((g) => /Owais Ashraf|Saqib Fayaz/.test(g.person)));
  assert.ok(w.filtered().some((m) => (m.people || []).includes('Saqib Fayaz') && !(m.people || []).includes('Owais Ashraf')));
  // "All" clears the filter; clicking outside closes the list
  const allBox = doc.querySelector('#advPop input[data-adv-all]');
  allBox.checked = true;
  allBox.dispatchEvent(new w.Event('change', { bubbles: true }));
  assert.strictEqual(rowsNow(), all);
  assert.strictEqual(doc.getElementById('advLabel').textContent, 'All');
  doc.body.click();
  assert.strictEqual(doc.getElementById('advPop').hidden, true);
});

test('sorting: Case sorts by case name; today\'s cases stay pinned on top', opt, async () => {
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, latest: LATEST, matches: MATCHES.concat([TODAY_CASE]) });
  const th = [...doc.querySelectorAll('#tableHead th')].find((t) => /^Case/.test(t.textContent));
  th.click();   // ascending by name
  const body = [...doc.querySelectorAll('#tableBody tr')];
  assert.match(body[0].textContent, /^Today · /);
  assert.match(body[1].textContent, /TODAY PARTY/);
  assert.ok(body[1].classList.contains('today-row'));
  assert.strictEqual(body[2].textContent, 'All other cases');
  const names = body.slice(3).filter((r) => !r.classList.contains('case-detail')).map((r) => r.querySelector('.case-title').textContent);
  assert.deepStrictEqual(names, names.slice().sort((a, b) => a.localeCompare(b)));
  // midnight passes with the page open: no poll needed, today's group moves on
  const realToday = w.todayIso;
  w.todayIso = () => '2099-01-01';
  w.rerenderIfDayChanged();
  assert.strictEqual(doc.querySelector('#tableBody .group-today'), null);
  w.todayIso = realToday;
});

test('no case today: the next hearing date with cases is pinned on top, as on the calendar', opt, async () => {
  const d = new Date(); d.setDate(d.getDate() + 1);
  const tomorrow = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const next = (no, extra) => Object.assign({}, TODAY_CASE, { caseNo: 'WP(C) ' + no + '/2026', caseName: 'NEXT ' + no + ' Vs STATE', date: tomorrow, id: 'n' + no }, extra || {});
  // the third is listed tomorrow AND again later: its row shows the later
  // date, but it's still one of tomorrow's cases
  const later = Object.assign({}, next(3), { date: '2099-01-05', id: 'n3b' });
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, matches: MATCHES.concat([next(1), next(2), next(3), later]) });
  const body = () => [...doc.querySelectorAll('#tableBody tr')];
  assert.match(body()[0].textContent, /^Next hearing · .* · 3 cases$/);
  assert.deepStrictEqual(body().slice(1, 4).map((r) => r.querySelector('.case-title').textContent).sort(), ['NEXT 1 Vs STATE', 'NEXT 2 Vs STATE', 'NEXT 3 Vs STATE']);
  assert.ok(body().slice(1, 4).every((r) => r.classList.contains('today-row')));
  assert.strictEqual(body()[4].textContent, 'All other cases');
  // only the pinned rows are marked (map's index must not count as "pinned")
  assert.ok(body().slice(5).every((r) => !r.classList.contains('today-row')));
  // the rest really are in date order (newest first by default); dates used
  // to all compare equal because parseFloat("2026-11-27") is 2026
  const dates = body().slice(5).map((r) => r.cells[0].textContent.slice(0, 10));
  assert.deepStrictEqual(dates, dates.slice().sort().reverse());
  assert.strictEqual(dates[0], MATCHES.map((m) => m.date).sort().pop());
  // picking a calendar day narrows All Cases to that day, with a chip to undo it
  w.selectedDate = tomorrow; w.renderAllTable('');
  assert.strictEqual(doc.querySelectorAll('#tableBody tr:not(.group-row)').length, 3);
  assert.strictEqual(doc.querySelector('#tableBody .group-row'), null);
  const chip = doc.getElementById('allDateFilter');
  assert.strictEqual(chip.style.display, 'inline-flex');
  assert.match(chip.textContent, / · 3 cases$/);
  chip.click();
  assert.strictEqual(w.selectedDate, null);
  assert.strictEqual(chip.style.display, 'none');
  assert.match(body()[0].textContent, /^Next hearing/);
});

test('Date sorts in calendar order by default: upcoming soonest first, then past', opt, async () => {
  const day = (n) => { const d = new Date(); d.setDate(d.getDate() + n);
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };
  const at = (n, no) => Object.assign({}, TODAY_CASE, { caseNo: 'WP(C) ' + no + '/2026', caseName: 'D' + n + ' Vs STATE', date: day(n), id: 'd' + no });
  // no hearing today; 1, 2 and 3 days ahead (added out of order) plus the fixture's past cases
  const { doc } = await load({ index: caseIndex(), status: STATUS, matches: MATCHES.concat([at(3, 903), at(1, 901), at(2, 902)]) });
  const dates = () => [...doc.querySelectorAll('#tableBody tr:not(.group-row):not(.case-detail)')].map((r) => r.cells[0].textContent.slice(0, 10));
  const header = () => [...doc.querySelectorAll('#tableHead th')].find((t) => /^Date/.test(t.textContent));
  let d = dates();
  assert.deepStrictEqual(d.slice(0, 3), [day(1), day(2), day(3)]);          // pinned next hearing, then 2 and 3 days ahead
  const past = d.slice(3);
  assert.ok(past.every((x) => x < day(0)));
  assert.deepStrictEqual(past, past.slice().sort().reverse());              // past: most recent first
  assert.match(header().getAttribute('title'), /Calendar order/);
  header().click();                                                          // oldest first
  d = dates().slice(1);   // after the pinned row
  assert.deepStrictEqual(d, d.slice().sort());
  header().click();                                                          // newest first
  d = dates().slice(1);
  assert.deepStrictEqual(d, d.slice().sort().reverse());
  header().click();                                                          // back to calendar order
  assert.deepStrictEqual(dates().slice(0, 3), [day(1), day(2), day(3)]);
});

test('the 5-minute poll refreshes All Cases and the order data', opt, async () => {
  const fresh = JSON.parse(JSON.stringify(LATEST));
  fresh['CRM(M) 333/2022'] = Object.assign({}, fresh['CRM(M) 333/2022'], { date: '2026-11-20', no: 3, text: 'ORDER 20.11.2026\nDisposed of.' });
  const { w, doc, repo } = await load({ index: caseIndex(), status: STATUS, latest: LATEST });
  repo['latest_orders.json'] = JSON.stringify(fresh);
  repo['orders_status.json'] = JSON.stringify(Object.assign({}, STATUS, { last_run: '2026-11-24T13:30:00+00:00' }));
  repo['cases_auto.json'] = JSON.stringify(MATCHES.concat([TODAY_CASE]));
  w.pollMatches();
  await new Promise((r) => setTimeout(r, 200));
  assert.ok(row(doc, /TODAY PARTY/), 'new case shown');
  assert.strictEqual(row(doc, /CRM\(M\) 333\/2022/).cells[3].querySelector('.ord-gist').textContent, 'Disposed of.');
});

test('Upcoming Cases starts hidden behind a labelled button and remembers your choice', opt, async () => {
  let r = await load({ index: caseIndex(), status: STATUS });
  const card = () => r.doc.getElementById('agendaCard');
  const btn = () => r.doc.getElementById('agendaToggle');
  assert.ok(card().classList.contains('collapsed'));
  assert.strictEqual(btn().textContent, 'Show Upcoming Cases');
  assert.strictEqual(btn().getAttribute('aria-expanded'), 'false');
  btn().click();
  assert.ok(!card().classList.contains('collapsed'));
  assert.strictEqual(btn().textContent, 'Hide Upcoming Cases');
  assert.strictEqual(r.w.localStorage.getItem('minimized:agenda'), '0');
  r = await load({ index: caseIndex(), status: STATUS, storage: { 'minimized:agenda': '0' } });
  assert.ok(!card().classList.contains('collapsed'));   // still shown on the next visit
  r.doc.getElementById('agendaTitle').click();           // the header works too
  assert.ok(card().classList.contains('collapsed'));
  assert.strictEqual(r.w.localStorage.getItem('minimized:agenda'), '1');
  r = await load({ index: caseIndex(), status: STATUS, storage: { 'minimized:agenda': '1' } });
  assert.ok(card().classList.contains('collapsed'));
});

test('the Display Board opens from one button; each wing still minimizes on its own, remembered across visits', opt, async () => {
  const BOARD = { 'Srinagar Wing': { idle: true }, 'Jammu Wing': { idle: true } };
  let r = await load({ index: caseIndex(), status: STATUS });
  r.w.BOARD = BOARD; r.w.renderBoard();
  // the whole board starts hidden behind one button
  const row = () => r.doc.getElementById('boardRow');
  assert.strictEqual(r.doc.getElementById('boardToggleRow').hidden, false);
  assert.strictEqual(row().style.display, 'none');
  assert.strictEqual(r.doc.getElementById('boardToggleBtn').textContent, 'Show Display Board');
  r.doc.getElementById('boardToggleBtn').click();
  assert.strictEqual(row().style.display, 'grid');
  assert.strictEqual(r.doc.getElementById('boardToggleBtn').textContent, 'Hide Display Board');
  r.w.renderBoard();   // stays open across the 15-second refresh
  assert.strictEqual(row().style.display, 'grid');
  assert.strictEqual(r.w.localStorage.getItem('minimized:board'), '0');
  const wing = (name) => [...r.doc.querySelectorAll('.wing-card')].find((c) => c.querySelector('h3').textContent.startsWith(name));
  wing('Jammu Wing').querySelector('.panel-toggle').click();
  assert.ok(wing('Jammu Wing').classList.contains('collapsed'));
  assert.ok(!wing('Srinagar Wing').classList.contains('collapsed'));
  r.w.renderBoard();   // the live board re-renders every 15s
  assert.ok(wing('Jammu Wing').classList.contains('collapsed'));
  assert.strictEqual(r.w.localStorage.getItem('minimized:wing:Jammu Wing'), '1');
  assert.strictEqual(r.w.localStorage.getItem('minimized:wing:Srinagar Wing'), null);
  r = await load({ index: caseIndex(), status: STATUS, storage: { 'minimized:wing:Srinagar Wing': '1', 'minimized:board': '0' } });
  r.w.BOARD = BOARD; r.w.renderBoard();
  assert.strictEqual(row().style.display, 'grid');   // remembered as open
  assert.ok(wing('Srinagar Wing').classList.contains('collapsed'));
  assert.ok(!wing('Jammu Wing').classList.contains('collapsed'));
  wing('Srinagar Wing').querySelector('h3').click();
  assert.ok(!wing('Srinagar Wing').classList.contains('collapsed'));
});

test('next date: an empty field is pre-filled from the last order, and nothing is saved', opt, async () => {
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, nextDates: {} });
  const input = caseRow(doc).querySelector('[data-nextid]');
  assert.strictEqual(input.value, '2026-12-10');
  assert.match(caseRow(doc).textContent, /from order of 1 Nov 2026/);
  assert.strictEqual(caseRow(doc).querySelector('.nd-prompt'), null);
  assert.deepStrictEqual(Object.keys(w.nextDatesPending), []);   // not written anywhere
});

test('next date: a different date you set is never changed without asking', opt, async () => {
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, nextDates: { [ROW_ID]: '2026-12-03' } });
  const input = () => caseRow(doc).querySelector('[data-nextid]');
  assert.strictEqual(input().value, '2026-12-03');
  const prompt = caseRow(doc).querySelector('.nd-prompt');
  assert.match(prompt.textContent, /Order of 1 Nov 2026 says next date is 10 Dec 2026, currently stored as 3 Dec 2026\. Update\?/);
  assert.strictEqual(w.nextDates[ROW_ID], '2026-12-03');
  // Keep: your date stays, the question isn't asked again for this order
  caseRow(doc).querySelector('[data-nd-keep]').click();
  assert.strictEqual(w.nextDates[ROW_ID], '2026-12-03');
  assert.strictEqual(w.nextDatesPending['order-kept:' + ROW_ID], '2026-12-10');
  assert.strictEqual(caseRow(doc).querySelector('.nd-prompt'), null);
  assert.strictEqual(input().value, '2026-12-03');
});

test('next date: Update takes the order date as your entry', opt, async () => {
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, nextDates: { [ROW_ID]: '2026-12-03' } });
  caseRow(doc).querySelector('[data-nd-accept]').click();
  assert.strictEqual(w.nextDates[ROW_ID], '2026-12-10');
  assert.strictEqual(w.nextDatesPending[ROW_ID], '2026-12-10');
  assert.strictEqual(caseRow(doc).querySelector('[data-nextid]').value, '2026-12-10');
  assert.strictEqual(caseRow(doc).querySelector('.nd-prompt'), null);
});

test('next date: no prompt when your date matches, or the order date has passed', opt, async () => {
  let r = await load({ index: caseIndex(), status: STATUS, nextDates: { [ROW_ID]: '2026-12-10' } });
  assert.strictEqual(caseRow(r.doc).querySelector('.nd-prompt'), null);
  // last order's next date is before the latest hearing (2026-10-05): stale, ignored
  r = await load({ index: caseIndex({ next_date: '2026-10-01' }), status: STATUS, nextDates: { [ROW_ID]: '2026-12-03' } });
  assert.strictEqual(caseRow(r.doc).querySelector('.nd-prompt'), null);
  assert.strictEqual(caseRow(r.doc).querySelector('[data-nextid]').value, '2026-12-03');
});

test('a failed order run says so and re-enables the button', opt, async () => {
  const { doc } = await load({ index: INDEX, status: STATUS, runConclusion: 'failure', token: true });
  doc.getElementById('ordersBtn').click();
  await new Promise((r) => setTimeout(r, 300));
  assert.match(doc.getElementById('fetchStatus').textContent, /failure/);
  assert.strictEqual(doc.getElementById('ordersBtn').disabled, false);
});

test('calendar: a next date known only from the last order shows, marked apart, and opens its cases', opt, async () => {
  const d = new Date(); d.setDate(d.getDate() + 20);
  const nd = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const latest = { 'CRM(M) 333/2022': Object.assign({}, LATEST['CRM(M) 333/2022'], { next_date: nd }) };
  const { w, doc, errors } = await load({ index: caseIndex(), status: STATUS, latest });
  assert.deepStrictEqual(errors, []);
  const cell = () => doc.querySelector('[data-day="' + nd + '"]');
  // shows as soon as the orders load, without the calendar being redrawn by hand
  if (nd.slice(0, 7) === w.todayIso().slice(0, 7)) assert.ok(cell().classList.contains('has-order-date'));
  w.calCursor = new Date(nd + 'T00:00:00');
  w.renderCalendar();
  assert.ok(cell().classList.contains('has-order-date'), cell().className);
  assert.ok(!cell().classList.contains('has-case'));
  assert.strictEqual(cell().querySelector('.stamp.order').textContent, '1');
  assert.match(cell().getAttribute('title'), /next date in the last order/);
  // clicking it lists the case in the agenda (shown even though Upcoming starts hidden) and filters All Cases
  cell().click();
  assert.ok(!doc.getElementById('agendaCard').classList.contains('collapsed'));
  assert.match(doc.getElementById('agendaBody').textContent, /not on a cause list yet/);
  assert.match(doc.getElementById('agendaBody').textContent, /CRM\(M\) 333\/2022/);
  const rows = [...doc.querySelectorAll('#tableBody tr:not(.group-row):not(.case-detail)')];
  assert.strictEqual(rows.length, 1);
  assert.match(rows[0].textContent, /CRM\(M\) 333\/2022/);
  assert.strictEqual(w.localStorage.getItem('minimized:agenda'), null);   // your saved choice is untouched
});

test('calendar: an order date the case is already listed on is not counted twice', opt, async () => {
  // CRM(M) 333/2022 is listed on 2026-10-05 in the fixture
  const latest = { 'CRM(M) 333/2022': Object.assign({}, LATEST['CRM(M) 333/2022'], { next_date: '2026-10-05' }) };
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, latest });
  w.calCursor = new Date('2026-10-05T00:00:00');
  w.renderCalendar();
  const cell = doc.querySelector('[data-day="2026-10-05"]');
  assert.ok(cell.classList.contains('has-case'));
  assert.strictEqual(cell.querySelector('.stamp.order'), null);
  const listed = w.filtered().filter((m) => m.date === '2026-10-05').length;
  assert.strictEqual(cell.querySelector('.stamp').textContent, String(listed));
});

test('advocates and saved searches are two dropdowns, each with only its own kind', opt, async () => {
  const S1 = Object.assign({}, TODAY_CASE, { caseNo: 'WP(C) 8881/2026', people: [], person: '', titles: ['Abdul Rashid'] });
  const S2 = Object.assign({}, TODAY_CASE, { caseNo: 'WP(C) 8882/2026', people: [], person: '', titles: ['Ghulam Nabi'] });
  const { w, doc, errors } = await load({ index: caseIndex(), status: STATUS, latest: LATEST, matches: MATCHES.concat([TODAY_CASE, S1, S2]) });
  assert.deepStrictEqual(errors, []);
  const opts = (id) => [...doc.querySelectorAll('#' + id + ' input[data-adv]')].map((x) => x.getAttribute('data-adv'));
  assert.ok(opts('advPop').length >= 2 && opts('advPop').every((l) => !/^Search:/.test(l)), opts('advPop').join());
  assert.deepStrictEqual(opts('srchPop').sort(), ['Search: Abdul Rashid', 'Search: Ghulam Nabi']);
  // opening one closes the other
  doc.getElementById('advBtn').click();
  doc.getElementById('srchBtn').click();
  assert.strictEqual(doc.getElementById('advPop').hidden, true);
  assert.strictEqual(doc.getElementById('srchPop').hidden, false);
  const tick = (pop, name) => {
    const box = [...doc.querySelectorAll('#' + pop + ' input[data-adv]')].find((x) => x.getAttribute('data-adv') === name);
    box.checked = !box.checked; box.dispatchEvent(new w.Event('change', { bubbles: true }));
  };
  tick('srchPop', 'Search: Ghulam Nabi');
  assert.strictEqual(doc.getElementById('srchLabel').textContent, 'Search: Ghulam Nabi');
  // the other dropdown is untouched: still "All", its cases still shown
  const allBox = (pop) => doc.querySelector('#' + pop + ' input[data-adv-all]');
  const shown = () => w.filtered().map((m) => m.caseNo);
  const advCases = w.MATCHES.filter((m) => (m.people || []).length);
  assert.strictEqual(doc.getElementById('advLabel').textContent, 'All');
  assert.strictEqual(allBox('advPop').checked, true);
  assert.strictEqual(allBox('srchPop').checked, false);
  assert.ok(shown().includes('WP(C) 8882/2026') && !shown().includes('WP(C) 8881/2026'));
  assert.strictEqual(w.filtered().length, advCases.length + 1);
  assert.strictEqual(doc.getElementById('srchPop').hidden, false);          // stays open while ticking
  // ticking an advocate too narrows only the advocates' cases
  tick('advPop', 'Owais Ashraf');
  const owais = advCases.filter((m) => m.people.includes('Owais Ashraf')).length;
  assert.ok(owais > 0 && owais < advCases.length);
  assert.strictEqual(w.filtered().length, owais + 1);
  assert.strictEqual(doc.getElementById('srchLabel').textContent, 'Search: Ghulam Nabi');
  // "All cases" clears its own dropdown, not the other
  const setAll = (pop, on) => { const b = allBox(pop); b.checked = on; b.dispatchEvent(new w.Event('change', { bubbles: true })); };
  setAll('srchPop', true);
  assert.strictEqual(doc.getElementById('srchLabel').textContent, 'All');
  assert.strictEqual(doc.getElementById('advLabel').textContent, 'Owais Ashraf');
  assert.strictEqual(w.filtered().length, owais + 2);
  // ...and stays ticked until a name in that same dropdown is picked
  setAll('srchPop', false);
  assert.strictEqual(allBox('srchPop').checked, true);
  setAll('advPop', true);
  assert.strictEqual(doc.getElementById('advLabel').textContent, 'All');
  assert.strictEqual(w.filtered().length, w.MATCHES.length);
});

test('a ticked saved search keeps its dropdown even when it is the only search', opt, async () => {
  const S1 = Object.assign({}, TODAY_CASE, { caseNo: 'WP(C) 8881/2026', people: [], person: '', titles: ['Abdul Rashid'] });
  const { w, doc } = await load({ index: caseIndex(), status: STATUS, matches: MATCHES.concat([S1]) });
  assert.strictEqual(doc.getElementById('srchBtn'), null);   // one choice: nothing to pick between
  w.selectedPeople = { 'Search: Abdul Rashid': true }; w.renderEverything();
  assert.strictEqual(doc.getElementById('srchLabel').textContent, 'Search: Abdul Rashid');   // so it can be cleared
});

test('Court orders starts hidden, opens from its button, and remembers', opt, async () => {
  let r = await load({ index: caseIndex(), status: STATUS, latest: LATEST });
  const card = () => r.doc.getElementById('ordersCard');
  const btn = () => r.doc.getElementById('ordersToggleBtn');
  assert.strictEqual(card().hidden, true);
  assert.strictEqual(btn().textContent, 'Show Court Orders');
  assert.strictEqual(btn().getAttribute('aria-controls'), 'ordersCard');
  assert.ok(r.doc.querySelectorAll('#ordersBody tr').length > 0);   // filled, just not shown
  btn().click();
  assert.strictEqual(card().hidden, false);
  assert.strictEqual(btn().textContent, 'Hide Court Orders');
  assert.strictEqual(btn().getAttribute('aria-expanded'), 'true');
  assert.strictEqual(r.w.localStorage.getItem('minimized:orders'), '0');
  r = await load({ index: caseIndex(), status: STATUS, latest: LATEST, storage: { 'minimized:orders': '0' } });
  assert.strictEqual(card().hidden, false);
  r.doc.getElementById('ordersHide').click();
  assert.strictEqual(card().hidden, true);
  assert.strictEqual(r.w.localStorage.getItem('minimized:orders'), '1');
  // a case's own orders still open from its row in All cases
  const link = [...r.doc.querySelectorAll('#tableBody [data-orders-case]')][0];
  assert.ok(link, 'no "All N orders" link');
  link.click();
  assert.ok(r.doc.querySelector('#tableBody tr.case-detail'), 'case orders did not open');
  assert.strictEqual(card().hidden, true);
});

test('Upcoming opened by a calendar day hides again from its button in one click', opt, async () => {
  const { w, doc } = await load({ index: caseIndex(), status: STATUS });
  w.calCursor = new Date('2026-10-05T00:00:00'); w.renderCalendar();
  doc.querySelector('[data-day="2026-10-05"]').click();
  assert.ok(!doc.getElementById('agendaCard').classList.contains('collapsed'));
  doc.getElementById('agendaToggle').click();
  assert.ok(doc.getElementById('agendaCard').classList.contains('collapsed'));
});
