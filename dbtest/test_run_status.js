// The dashboard's note about the last watcher run (run_status.json) and the
// Fetch button's messages when a run couldn't update the data.
// Run: node --test dbtest/test_run_status.js   (needs jsdom + python)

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

// status: run_status.json content (null = no file); run: the Actions run outcome
async function load({ status, runConclusion, statusAfterRun, token }) {
  const repo = { 'run_status.json': status == null ? null : JSON.stringify(status), 'cases_auto.json': JSON.stringify(MATCHES) };
  const b64 = (s) => Buffer.from(s, 'utf8').toString('base64');
  const json = (body, code) => Promise.resolve({ ok: (code || 200) < 300, status: code || 200, json: () => Promise.resolve(body) });
  function fakeFetch(url, opts) {
    url = String(url);
    const file = /\/contents\/([^?]+)/.exec(url) || /\/main\/([^?]+)/.exec(url);
    if (/\/dispatches$/.test(url)) {
      if (statusAfterRun) repo['run_status.json'] = JSON.stringify(statusAfterRun);
      return Promise.resolve({ ok: true, status: 204, json: () => Promise.resolve({}) });
    }
    if (/\/runs\?/.test(url)) return json({ workflow_runs: [{ id: 9, status: 'completed', conclusion: runConclusion, html_url: 'https://github.com/run/9', created_at: new Date().toISOString() }] });
    if (file && file[1] in repo) {
      const body = repo[file[1]];
      if (body == null) return json({}, 404);
      return url.includes('/contents/') ? json({ content: b64(body), sha: 's' }) : json(JSON.parse(body));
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
      w.fetch = fakeFetch;
      w.Notification = { permission: 'default', requestPermission: () => Promise.resolve('default') };
      w.addEventListener('error', (e) => errors.push(e.message));
      w.console.error = (...a) => errors.push(a.join(' '));
    },
  });
  windows.push(dom.window);
  await new Promise((r) => setTimeout(r, 150));
  const doc = dom.window.document;
  return { w: dom.window, doc, errors, note: () => doc.getElementById('runStatus'), fetchStatus: () => doc.getElementById('fetchStatus').textContent };
}

const now = new Date().toISOString();
const opt = { skip: !JSDOM && 'jsdom not installed' };

test('no note when there is no status file, or the last run was clean', opt, async () => {
  for (const status of [null, { last_run: now, ok: true, last_success: now, problem: null, warnings: [] }]) {
    const { note, errors } = await load({ status });
    assert.strictEqual(note().hidden, true);
    assert.deepStrictEqual(errors, []);
  }
});

test('site not responding: a calm note, last good data, retry hint', opt, async () => {
  const { note, errors } = await load({ status: {
    last_run: '2026-10-19T05:00:00+00:00', ok: false, last_success: '2026-10-18T09:30:00+00:00',
    problem: { kind: 'site_unreachable', message: "The cause list site didn't respond: 503" }, warnings: [] } });
  assert.strictEqual(note().hidden, false);
  assert.doesNotMatch(note().className, /err/);
  assert.match(note().textContent, /the High Court site wasn.t responding/);
  assert.match(note().textContent, /last successful check \(18 Oct/);
  assert.match(note().textContent, /try again at the next scheduled check/);
  assert.strictEqual(note().title, "The cause list site didn't respond: 503", 'technical detail on hover');
  assert.deepStrictEqual(errors, []);
});

test('a real failure: flagged, with a link to the fix on GitHub', opt, async () => {
  const { note } = await load({ status: {
    last_run: now, ok: false, last_success: '2026-10-17T13:05:00+00:00',
    problem: { kind: 'certificate', message: 'CERTIFICATE_VERIFY_FAILED' }, warnings: [] } });
  assert.match(note().className, /err/);
  assert.match(note().textContent, /failed: it couldn.t connect securely/);
  assert.strictEqual(note().querySelector('a').getAttribute('href'),
    'https://github.com/insim24/Cause-List---Watcher/issues?q=label%3Aautofix');
});

test('warnings on an otherwise good run', opt, async () => {
  const { note } = await load({ status: { last_run: now, ok: true, last_success: now, problem: null, warnings: ["Couldn't download rjcourtsgr.pdf"] } });
  assert.strictEqual(note().hidden, false);
  assert.match(note().textContent, /Couldn't download rjcourtsgr\.pdf\. Everything else was updated\./);
});

test('Fetch: a failed run says why, not just "failure"', opt, async () => {
  const { w, fetchStatus, note, errors } = await load({ status: null, token: true, runConclusion: 'failure',
    statusAfterRun: { last_run: new Date(Date.now() + 1000).toISOString(), ok: false, last_success: now,
      problem: { kind: 'no_links', message: 'no links' }, warnings: [] } });
  await w.triggerFetch();
  assert.match(fetchStatus(), /The check failed: the cause list page had no lists on it/);
  assert.strictEqual(note().hidden, false);
  assert.deepStrictEqual(errors, []);
});

test('Fetch: a run that only found the site down says so instead of "Done"', opt, async () => {
  const { w, fetchStatus } = await load({ status: null, token: true, runConclusion: 'success',
    statusAfterRun: { last_run: now, ok: false, last_success: now, problem: { kind: 'site_unreachable', message: 'x' }, warnings: [] } });
  await w.triggerFetch();
  assert.match(fetchStatus(), /Checked, but the High Court site wasn.t responding/);
  assert.doesNotMatch(fetchStatus(), /Done/);
});

test('Fetch: a clean run still says Done', opt, async () => {
  const { w, fetchStatus, note } = await load({ status: null, token: true, runConclusion: 'success',
    statusAfterRun: { last_run: now, ok: true, last_success: now, problem: null, warnings: [] } });
  await w.triggerFetch();
  assert.match(fetchStatus(), /Done/);
  assert.strictEqual(note().hidden, true);
});
