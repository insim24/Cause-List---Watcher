// Select / delete / restore cases and orders on the dashboard (deleted.json).
// Run: node --test dbtest/test_deletions.js   (needs jsdom + python)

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

const order = (slug, no, date, extra) => Object.assign({
  no, date, judge: 'J', token: slug + '-' + no, sha256: slug + no,
  pdf: 'orders/' + slug + '/00' + no + '_' + date + '.pdf', text: 'orders/' + slug + '/00' + no + '_' + date + '.txt',
  excerpt: 'order ' + no,
}, extra || {});
const INDEX = { cases: {
  'CRM(M) 333/2022': { status: 'linked', wing: 'Srinagar', parties: 'SABZAR vs GHULAM', orders: [
    order('CRM_M_333_2022', 1, '2026-03-01'), order('CRM_M_333_2022', 2, '2026-11-01', { next_date: '2026-12-10' })] },
  'SWP 1424/2006': { status: 'linked', wing: 'Srinagar', parties: 'X vs Y', orders: [order('SWP_1424_2006', 1, '2026-05-01')] },
} };
const LATEST = { 'CRM(M) 333/2022': { wing: 'Srinagar', date: '2026-11-01', no: 2, pdf: INDEX.cases['CRM(M) 333/2022'].orders[1].pdf,
  next_date: '2026-12-10', text: 'Heard. List on 10.12.2026.', no_text: false } };
const STATUS = { last_run: '2026-11-24T05:00:00+00:00', ok: true, cases_total: 2, cases_linked: 2, new_orders: [], unlinked: [] };

async function load({ deleted, token = true, confirm = true } = {}) {
  const state = { deleted: deleted ? JSON.stringify(deleted) : null, puts: [], dispatched: [] };
  const raw = { 'orders_index.json': INDEX, 'orders_status.json': STATUS, 'latest_orders.json': LATEST, 'cases_auto.json': MATCHES };
  const json = (body, code) => Promise.resolve({ ok: (code || 200) < 300, status: code || 200,
    json: () => Promise.resolve(body), text: () => Promise.resolve(JSON.stringify(body)) });
  function fakeFetch(url, opts) {
    url = String(url);
    opts = opts || {};
    if (/\/contents\/deleted\.json/.test(url)) {
      if (opts.method === 'PUT') {
        const body = JSON.parse(opts.body);
        state.deleted = Buffer.from(body.content, 'base64').toString('utf8');
        state.puts.push(JSON.parse(state.deleted));
        return json({ content: { sha: 's' + state.puts.length } });
      }
      if (state.deleted == null) return json({}, 404);
      return json({ sha: 's', content: Buffer.from(state.deleted, 'utf8').toString('base64') });
    }
    const wf = /\/workflows\/([^/]+)\/dispatches$/.exec(url);
    if (wf) { state.dispatched.push(wf[1]); return Promise.resolve({ ok: true, status: 204, json: () => Promise.resolve({}) }); }
    if (/\/runs\?/.test(url)) return json({ workflow_runs: [{ id: 9, status: 'completed', conclusion: 'success', created_at: new Date().toISOString() }] });
    const file = /\/main\/([^?]+)/.exec(url);
    if (file && file[1] === 'deleted.json') return state.deleted == null ? json({}, 404) : json(JSON.parse(state.deleted));
    if (file && file[1] in raw) return json(raw[file[1]]);
    return Promise.reject(new Error('offline'));
  }
  const errors = [];
  const dom = new JSDOM(HTML, {
    runScripts: 'dangerously',
    url: 'https://insim24.github.io/Cause-List---Watcher/causelist_dashboard.html',
    beforeParse(w) {
      Object.defineProperty(w.document, 'hidden', { value: false });
      if (token) w.localStorage.setItem('gh_pat', 't');
      w.fetch = fakeFetch;
      w.confirm = () => { state.confirmed = (state.confirmed || 0) + 1; return confirm; };
      w.Notification = { permission: 'default', requestPermission: () => Promise.resolve('default') };
      w.Element.prototype.scrollIntoView = function () {};
      w.addEventListener('error', (e) => errors.push(e.message));
      w.console.error = (...a) => errors.push(a.join(' '));
    },
  });
  windows.push(dom.window);
  await settle(200);
  const doc = dom.window.document;
  return { w: dom.window, doc, errors, state };
}
const settle = (ms) => new Promise((r) => setTimeout(r, ms || 80));
const caseRows = (doc) => [...doc.querySelectorAll('#tableBody tr:not(.group-row):not(.case-detail)')];
const rowFor = (doc, re) => caseRows(doc).find((r) => re.test(r.textContent));
function tick(w, box) {
  box.checked = !box.checked;
  box.dispatchEvent(new w.Event('change', { bubbles: true }));
}
const opt = { skip: !JSDOM && 'jsdom not installed' };

test('every case and order has a checkbox; nothing deleted, no Recently deleted card', opt, async () => {
  const { doc, errors } = await load();
  assert.deepStrictEqual(errors, []);
  const rows = caseRows(doc);
  assert.ok(rows.length > 10);
  assert.ok(rows.every((r) => r.cells[0].querySelector('input[data-sel-case]')));
  assert.ok(doc.querySelector('#ordersBody input[data-sel-order]'));
  assert.strictEqual(doc.getElementById('caseDelBtn').disabled, true);
  assert.strictEqual(doc.getElementById('deletedCard').hidden, true);
});

test('delete a selected case: saved to deleted.json, hidden, listed in Recently deleted', opt, async () => {
  const { w, doc, state, errors } = await load();
  const before = caseRows(doc).length;
  const casesBefore = w.MATCHES.length;
  tick(w, rowFor(doc, /CRM\(M\) 333\/2022/).querySelector('input[data-sel-case]'));
  assert.strictEqual(doc.getElementById('caseDelBtn').textContent, 'Delete selected (1)');
  assert.match(doc.getElementById('caseSelCount').textContent, /1 case selected/);
  doc.getElementById('caseDelBtn').click();
  await settle();
  assert.deepStrictEqual(errors, []);
  assert.strictEqual(state.puts.length, 1);
  const saved = state.puts[0].cases['CRMM333/2022'];
  assert.ok(saved, JSON.stringify(state.puts[0]));
  assert.deepStrictEqual(saved.keys, ['CRMM333/2022']);
  assert.strictEqual(saved.purge, false);
  assert.match(saved.label, /CRM\(M\) 333\/2022/);
  assert.strictEqual(rowFor(doc, /CRM\(M\) 333\/2022/), undefined);
  assert.strictEqual(caseRows(doc).length, before - 1);
  // every hearing of it is gone from the calendar / agenda / reminders data too
  assert.ok(w.MATCHES.length < casesBefore);
  assert.ok(!w.MATCHES.some((m) => /CRM\(M\) 333\/2022/.test(m.caseNo)));
  // and its orders
  assert.ok(![...doc.querySelectorAll('#ordersBody tr')].some((r) => /CRM\(M\) 333\/2022/.test(r.textContent)));
  assert.strictEqual(doc.getElementById('deletedCard').hidden, false);
  assert.strictEqual(doc.getElementById('deletedCount').textContent, '1');
  assert.match(doc.getElementById('deletedBody').textContent, /Case.*CRM\(M\) 333\/2022/);
  assert.match(doc.getElementById('fetchStatus').textContent, /Recently deleted/);
});

test('Select all selects every listed case, then clears', opt, async () => {
  const { w, doc } = await load();
  const n = caseRows(doc).length;
  doc.getElementById('caseSelAll').click();
  assert.ok(caseRows(doc).every((r) => r.querySelector('input[data-sel-case]').checked));
  assert.strictEqual(doc.getElementById('caseDelBtn').textContent, 'Delete selected (' + n + ')');
  assert.strictEqual(doc.getElementById('caseSelAll').textContent, 'Clear selection');
  // a search narrows what Select all picks
  doc.getElementById('caseSelAll').click();
  assert.strictEqual(doc.getElementById('caseDelBtn').disabled, true);
  const box = doc.getElementById('searchBox');
  box.value = 'SWP 1424';
  box.dispatchEvent(new w.Event('input'));
  doc.getElementById('caseSelAll').click();
  assert.strictEqual(doc.getElementById('caseDelBtn').textContent, 'Delete selected (' + caseRows(doc).length + ')');
  assert.ok(caseRows(doc).length < n);
});

test('restore brings a deleted case back', opt, async () => {
  const deleted = { cases: { 'CRMM333/2022': { keys: ['CRMM333/2022'], label: 'CRM(M) 333/2022', wing: 'Srinagar',
    deleted_at: new Date().toISOString(), purge: false } }, orders: {}, purged_cases: [], purged_orders: {} };
  const { doc, state } = await load({ deleted });
  assert.strictEqual(rowFor(doc, /CRM\(M\) 333\/2022/), undefined);
  assert.match(doc.getElementById('deletedBody').textContent, /CRM\(M\) 333\/2022/);
  doc.querySelector('[data-del-restore]').click();
  await settle();
  assert.deepStrictEqual(state.puts[0].cases, {});
  assert.ok(rowFor(doc, /CRM\(M\) 333\/2022/));
  assert.strictEqual(doc.getElementById('deletedCard').hidden, true);
});

test('deleted.json from another device hides the case without signing in', opt, async () => {
  const deleted = { cases: { 'CRMM333/2022': { keys: ['CRMM333/2022'], deleted_at: new Date().toISOString() } } };
  const { doc } = await load({ deleted, token: false });
  assert.strictEqual(rowFor(doc, /CRM\(M\) 333\/2022/), undefined);
  // a case deleted for good stays hidden too
  const { doc: d2 } = await load({ deleted: { purged_cases: ['SWP1424/2006'] }, token: false });
  assert.strictEqual(rowFor(d2, /SWP 1424\/2006/), undefined);
  assert.strictEqual(d2.getElementById('deletedCard').hidden, true);
});

test('delete orders from a case panel; the latest order falls back to the one before', opt, async () => {
  const { w, doc, state } = await load();
  const row = () => rowFor(doc, /CRM\(M\) 333\/2022/);
  assert.match(row().cells[3].querySelector('.ord-meta').textContent, /1 Nov 2026/);
  row().querySelector('[data-orders-case]').click();
  await settle();
  const panel = () => row().nextElementSibling;
  assert.strictEqual(panel().querySelectorAll('table.cd-orders tbody tr').length, 2);
  // select the newest order (first row) and delete it
  tick(w, panel().querySelector('table.cd-orders tbody tr input[data-sel-order]'));
  assert.match(panel().querySelector('[data-panel-del]').textContent, /Delete selected \(1\)/);
  panel().querySelector('[data-panel-del]').click();
  await settle();
  const saved = state.puts[0].orders['CRM(M) 333/2022#CRM_M_333_2022-2'];
  assert.ok(saved);
  assert.strictEqual(saved.case, 'CRM(M) 333/2022');
  assert.strictEqual(saved.no, 2);
  assert.strictEqual(panel().querySelectorAll('table.cd-orders tbody tr').length, 1);
  assert.match(row().cells[3].querySelector('.ord-meta').textContent, /1 Mar 2026/);
  assert.match(doc.getElementById('deletedBody').textContent, /Order.*CRM\(M\) 333\/2022.*No\. 2/);
  // panel Select all
  panel().querySelector('[data-panel-selall]').click();
  assert.match(panel().querySelector('[data-panel-del]').textContent, /\(1\)/);
});

test('Court orders card: select all on the page, delete', opt, async () => {
  const { doc, state } = await load();
  const n = doc.querySelectorAll('#ordersBody input[data-sel-order]').length;
  assert.strictEqual(n, 3);
  doc.getElementById('orderSelAll').click();
  assert.strictEqual(doc.getElementById('orderDelBtn').textContent, 'Delete selected (3)');
  doc.getElementById('orderDelBtn').click();
  await settle();
  assert.strictEqual(Object.keys(state.puts[0].orders).length, 3);
  assert.strictEqual(doc.getElementById('ordersCount').textContent, '0');
  assert.strictEqual(doc.getElementById('deletedCount').textContent, '3');
});

test('Delete forever asks first, marks the items and starts the cleanup run', opt, async () => {
  const deleted = { orders: { 'SWP 1424/2006#SWP_1424_2006-1': { case: 'SWP 1424/2006', token: 'SWP_1424_2006-1', no: 1,
    label: 'SWP 1424/2006 order', deleted_at: new Date().toISOString(), purge: false } } };
  const no = await load({ deleted, confirm: false });
  no.doc.querySelector('[data-del-purge]').click();
  await settle();
  assert.strictEqual(no.state.confirmed, 1);
  assert.strictEqual(no.state.puts.length, 0);
  assert.deepStrictEqual(no.state.dispatched, []);

  const { doc, state } = await load({ deleted });
  doc.getElementById('delSelAll').click();
  assert.strictEqual(doc.getElementById('delPurgeBtn').disabled, false);
  doc.getElementById('delPurgeBtn').click();
  await settle(300);
  assert.strictEqual(state.puts[0].orders['SWP 1424/2006#SWP_1424_2006-1'].purge, true);
  assert.deepStrictEqual(state.dispatched, ['cleanup.yml']);
});

test('not signed in: nothing is saved', opt, async () => {
  const { w, doc, state } = await load({ token: false });
  tick(w, caseRows(doc)[0].querySelector('input[data-sel-case]'));
  doc.getElementById('caseDelBtn').click();
  await settle();
  assert.strictEqual(state.puts.length, 0);
  assert.match(doc.getElementById('fetchStatus').textContent, /sign in|Redirecting/i);
});
