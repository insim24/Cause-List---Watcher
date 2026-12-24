// Real-Chrome test for push notifications: the alerts button, the service
// worker, and the GitHub save (stubbed in the page, nothing is committed).
// Subscribing uses Chrome's real push service, so this needs internet.
// Run: node dbtest/browser_push.js   (needs Chrome + python; Node 22+)
const assert = require('assert');
const http = require('http');
const path = require('path');
const fs = require('fs');
const os = require('os');
const vm = require('vm');
const { execFileSync } = require('child_process');
const { launch, sleep, CHROME } = require('./cdp_driver');

if (!fs.existsSync(CHROME)) { console.log('SKIP: Chrome not found at ' + CHROME); process.exit(0); }

const ROOT = path.join(__dirname, '..');
const DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'push-'));
const html = execFileSync('python', ['-c', [
  'import sys', 'sys.path.insert(0, ' + JSON.stringify(ROOT) + ')',
  'from dashboard_template import render_dashboard', 'sys.stdout.reconfigure(encoding="utf-8")',
  'print(render_dashboard([], "Test"))'].join('\n')], { encoding: 'utf8' });

// In-page stand-in for the GitHub contents API, holding one file in localStorage.
const STUB = `<script>(function(){
  window.repoFile = function(){ return JSON.parse(localStorage.getItem('test_repo') || 'null'); };
  window.fetch = function(u, o){
    u = String(u); o = o || {};
    function r(status, body){ return Promise.resolve({ok: status < 300, status: status, json: function(){ return Promise.resolve(body); }}); }
    if (u.indexOf('/contents/push_subscriptions.json') < 0) return Promise.reject(new Error('offline'));
    if (o.method === 'PUT'){
      if (window.failSave) return r(403, {});
      var b = JSON.parse(o.body);
      localStorage.setItem('test_repo', JSON.stringify({sha: String(Math.random()), text: atob(b.content), message: b.message}));
      return r(200, {});
    }
    var f = window.repoFile();
    return f ? r(200, {sha: f.sha, content: btoa(f.text)}) : r(404, {});
  };
  if (location.search === '?nopush') delete window.PushManager;
})();</script>`;
const PAGE = html.replace(/<head[^>]*>/i, (m) => m + STUB);

// Headless Chrome doesn't list shown notifications, so the worker is served with
// this added: it reports each showNotification() call to the page.
const RECORDER = `
const show = self.registration.showNotification.bind(self.registration);
self.registration.showNotification = async (title, options) => {
  await show(title, options);
  for (const c of await self.clients.matchAll({ includeUncontrolled: true })) c.postMessage({ title, options });
};`;

const server = http.createServer((req, res) => {
  const name = req.url.split('?')[0].slice(1);
  if (name === 'causelist_dashboard.html') { res.setHeader('Content-Type', 'text/html; charset=utf-8'); return res.end(PAGE); }
  const file = path.join(ROOT, path.basename(name));
  if (!/^(sw\.js|[\w-]+\.png|site\.webmanifest)$/.test(name) || !fs.existsSync(file)) { res.statusCode = 404; return res.end(); }
  res.setHeader('Content-Type', name.endsWith('.js') ? 'text/javascript' : name.endsWith('.png') ? 'image/png' : 'application/json');
  res.end(name === 'sw.js' ? fs.readFileSync(file, 'utf8') + RECORDER : fs.readFileSync(file));
});

// sw.js run on its own: what a tap does (Chrome can't be made to tap one here)
async function checkClick(openTabs) {
  const on = {}, log = [];
  const self = {
    registration: { scope: 'https://x.test/app/' },
    addEventListener: (t, fn) => { on[t] = fn; },
    clients: {
      matchAll: async () => openTabs.map((url) => ({ url, focus: async () => log.push('focus ' + url) })),
      openWindow: async (url) => log.push('open ' + url),
    },
  };
  vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'sw.js'), 'utf8'), { self, URL });
  let work;
  on.notificationclick({ notification: { close: () => log.push('close') }, waitUntil: (p) => { work = p; } });
  await work;
  return log;
}

(async () => {
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const origin = 'http://127.0.0.1:' + server.address().port;
  const url = origin + '/causelist_dashboard.html';
  const b = await launch(DIR, 9334);
  const { send, on, evaluate } = b;
  const problems = [];
  let registrationId = null, failed = 0;
  on((m) => {
    if (m.method === 'Runtime.exceptionThrown') problems.push(JSON.stringify(m.params.exceptionDetails).slice(0, 300));
    if (m.method === 'ServiceWorker.workerRegistrationUpdated') m.params.registrations.forEach((r) => { if (r.scopeURL.startsWith(origin)) registrationId = r.registrationId; });
  });
  const permission = (setting) => send('Browser.setPermission', { origin, permission: { name: 'notifications' }, setting });
  const until = async (expr, ms) => {
    for (const end = Date.now() + (ms || 5000); Date.now() < end; await sleep(100)) if (await evaluate(expr)) return;
    throw new Error('timed out: ' + expr + ' | button: ' + await evaluate('reminderBtn.textContent + " | " + reminderNote.textContent'));
  };
  const load = async (query) => {
    await send('Page.navigate', { url: url + (query || '') });
    await until('document.readyState === "complete" && typeof syncPushSubscription === "function"');
    await sleep(300);
  };
  const click = () => send('Runtime.evaluate', { expression: 'reminderBtn.click()', userGesture: true });
  const subs = () => evaluate('repoFile() && JSON.parse(repoFile().text)');
  const check = async (name, fn) => {
    try { await fn(); console.log('ok   ' + name); } catch (e) { failed++; console.log('FAIL ' + name + '\n     ' + e.message); }
  };

  try {
    await send('Runtime.enable'); await send('Page.enable'); await send('ServiceWorker.enable');

    await check('unsupported browser: clear message, no button', async () => {
      await load('?nopush');
      assert.deepStrictEqual(await evaluate('[reminderBtn.hidden, /doesn.t support push/.test(reminderNote.textContent), reminderRow.offsetHeight > 0]'), [true, true, true]);
    });
    await check('blocked: button disabled and says so', async () => {
      await permission('denied'); await load();
      assert.deepStrictEqual(await evaluate('[reminderBtn.disabled, /blocked/.test(reminderBtn.textContent)]'), [true, true]);
    });
    await check('signed out: subscribes, asks to sign in, saves after sign-in', async () => {
      await permission('granted'); await load();
      assert.match(await evaluate('reminderBtn.textContent'), /Enable alerts/);
      await evaluate('window.startGithubSignIn = function(){ window.askedSignIn = true; }; 1');
      await click();
      await until('window.askedSignIn && /Finish/.test(reminderBtn.textContent)', 20000);
      assert.strictEqual(await subs(), null);
      await evaluate('localStorage.setItem("gh_pat", "test"); syncPushSubscription().then(function(){ return 1; })');
      await until('/Alerts on/.test(reminderBtn.textContent)');
      const list = await subs();
      assert.strictEqual(list.length, 1);
      assert.match(list[0].endpoint, /^https:/);
      assert.ok(list[0].keys.p256dh && list[0].keys.auth);
    });
    await check('still on after reload; saving twice keeps one entry', async () => {
      await load();
      await until('/Alerts on/.test(reminderBtn.textContent)');
      await evaluate('savePushSubscription().then(function(){ return 1; })');
      assert.strictEqual((await subs()).length, 1);
    });
    await check('push event shows a notification with title, body, icon, vibration', async () => {
      assert.ok(registrationId, 'no service worker registration seen');
      await evaluate('window.shown = []; navigator.serviceWorker.addEventListener("message", function(e){ window.shown.push(e.data); }); navigator.serviceWorker.startMessages(); 1');
      await send('ServiceWorker.deliverPushMessage', { origin, registrationId, data: JSON.stringify({ title: 'Coming up soon', body: 'Court 3, item 12' }) });
      await until('window.shown.length > 0');
      assert.deepStrictEqual(await evaluate('window.shown'), [{ title: 'Coming up soon', options: { body: 'Court 3, item 12', icon: 'icon-192.png', badge: 'icon-192.png', vibrate: [200, 100, 200] } }]);
    });
    await check('turning off removes the entry', async () => {
      await click();
      await until('/Enable alerts/.test(reminderBtn.textContent)', 15000);
      assert.deepStrictEqual(await subs(), []);
    });
    await check('a refused save is reported, not shown as on', async () => {
      await evaluate('window.failSave = true; 1');
      await click();
      await until('/GitHub refused the save/.test(reminderNote.textContent)', 20000);
      assert.match(await evaluate('reminderBtn.textContent'), /Finish/);
    });
    await check('tapping a notification focuses the dashboard, or opens it', async () => {
      const dash = 'https://x.test/app/causelist_dashboard.html';
      assert.deepStrictEqual(await checkClick(['https://x.test/app/other.html', dash + '?a=1']), ['close', 'focus ' + dash + '?a=1']);
      assert.deepStrictEqual(await checkClick([]), ['close', 'open ' + dash]);
    });
    await check('no uncaught page errors', async () => assert.deepStrictEqual(problems, []));
  } finally {
    b.close();
    server.close();
  }
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
