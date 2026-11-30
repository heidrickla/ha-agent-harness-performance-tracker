// Exercise the actual custom element across HA's lazy module upgrade and request lifecycle.
import { readFileSync, mkdirSync, writeFileSync, mkdtempSync, lstatSync } from 'node:fs';
import { dirname, resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import http from 'node:http';

const args = process.argv.slice(2);
const option = (key, fallback) => args.includes(key) ? args[args.indexOf(key) + 1] : fallback;
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const output = resolve(option('--output', '.lifecycle-verification'));
const browserState = resolve(option('--browser-state', output));
mkdirSync(browserState, { recursive: true, mode: 0o700 });
const stateInfo = lstatSync(browserState);
if (stateInfo.isSymbolicLink() || stateInfo.uid !== process.getuid()) throw new Error('Browser state must be an owned directory');
const profile = mkdtempSync(join(browserState, 'profile-'));
const data = JSON.parse(execFileSync(option('--python', '/usr/bin/python3'), [join(root, 'tools/dashboard_fixture.py'), '--range', 'all'], { encoding: 'utf8' }));
const frontend = join(root, 'custom_components/agent_harness_performance_tracker/frontend');
mkdirSync(output, { recursive: true });
const server = http.createServer((req, res) => {
  if (req.url === '/panel.js') { res.setHeader('Content-Type', 'text/javascript'); res.end(readFileSync(join(frontend, 'harness-performance-panel.js'))); }
  else if (req.url === '/airgap-theme/theme.css') { res.setHeader('Content-Type', 'text/css'); setTimeout(() => res.end(readFileSync(join(frontend, 'airgap-theme/theme.css'))), 200); }
  else { res.setHeader('Content-Type', 'text/html'); res.end('<!doctype html><meta charset="utf-8"><style>body{margin:0}</style>'); }
});
await new Promise((done) => server.listen(0, '127.0.0.1', done));
const origin = 'http://127.0.0.1:' + server.address().port;
const checks = [];
const errors = [];
const chrome = spawn(option('--browser', '/usr/bin/google-chrome'), [
  '--headless', '--disable-gpu', '--no-first-run', '--disable-background-networking',
  '--disable-component-update', '--disable-sync', '--disable-default-apps', '--no-proxy-server',
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1',
  '--remote-debugging-pipe', '--user-data-dir=' + profile,
], { env: { ...process.env, TMPDIR: browserState }, stdio: ['ignore', 'ignore', 'pipe', 'pipe', 'pipe'], detached: true });
const chromeExit = once(chrome, 'exit');
let chromeLog = '';
chrome.stderr.on('data', (part) => { chromeLog += part.toString(); });
let next = 0, incoming = '';
const pending = new Map();
chrome.stdio[3].on('error', () => {});
chrome.stdio[4].on('error', () => {});
chrome.stdio[4].setEncoding('utf8').on('data', (part) => {
  incoming += part;
  let end;
  while ((end = incoming.indexOf('\0')) !== -1) {
    const message = JSON.parse(incoming.slice(0, end));
    incoming = incoming.slice(end + 1);
    if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.text);
    pending.get(message.id)?.(message);
    pending.delete(message.id);
  }
});
const send = (method, params = {}, sessionId) => new Promise((done, reject) => {
  const id = ++next;
  const timer = setTimeout(() => { pending.delete(id); reject(new Error(method + ' timed out')); }, 8000);
  pending.set(id, (message) => { clearTimeout(timer); message.error ? reject(new Error(message.error.message)) : done(message.result); });
  chrome.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + '\0');
});
let sessionId;
const tab = (method, params) => send(method, params, sessionId);
const evaluate = async (fn, arg) => {
  const answer = await tab('Runtime.evaluate', { expression: '(' + fn.toString() + ')(' + JSON.stringify(arg) + ')', awaitPromise: true, returnByValue: true });
  if (answer.exceptionDetails) throw new Error(JSON.stringify(answer.exceptionDetails));
  return answer.result.value;
};
const page = {
  evaluate,
  goto: async (url) => {
    await tab('Page.navigate', { url });
    for (let i = 0; i < 80; ++i) {
      if (await evaluate((origin) => location.origin === origin && document.readyState === 'complete', url)) return;
      await new Promise((done) => setTimeout(done, 50));
    }
    throw new Error('Owned page did not load');
  },
  screenshot: async ({ path }) => {
    const metrics = await tab('Page.getLayoutMetrics');
    const rect = metrics.cssContentSize;
    const shot = await tab('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, width: rect.width, height: rect.height, scale: 1 } });
    writeFileSync(path, Buffer.from(shot.data, 'base64'));
  },
};

const check = (ok, name, detail) => { checks.push({ name, pass: !!ok, detail }); console.log((ok ? 'PASS ' : 'FAIL ') + name); };
try {
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  ({ sessionId } = await send('Target.attachToTarget', { targetId, flatten: true }));
  await tab('Page.enable');
  await tab('Runtime.enable');
  await tab('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await page.goto(origin);
  const cold = await page.evaluate(async (data) => {
    window.calls = 0;
    window.loaderEvents = [];
    await new Promise((done, reject) => {
      const script = document.createElement('script');
      script.type = 'module'; script.async = true;
      script.onload = () => {
        loaderEvents.push({ definedAtLoad: !!customElements.get('agent-harness-performance-panel') });
        window.panel = document.createElement('agent-harness-performance-panel');
        panel.hass = { callApi: async () => { ++window.calls; return structuredClone(data); } };
        panel.narrow = true;
        panel.panel = { title: 'Harness Performance' };
        document.body.append(panel); done();
      };
      script.onerror = reject; script.src = '/panel.js'; document.body.append(script);
    });
    await customElements.whenDefined('agent-harness-performance-panel');
    await new Promise((done) => setTimeout(done, 50));
    const first = { loaderEvents, calls, loading: panel._loading, ownHass: Object.hasOwn(panel, 'hass'), hasHass: !!panel._hass,
      cards: panel.shadowRoot.querySelectorAll('.card').length, height: panel.getBoundingClientRect().height };
    panel.shadowRoot.querySelector('button[aria-label="Refresh data"]').click();
    await new Promise((done) => setTimeout(done, 0));
    return { ...first, callsAfterRefresh: calls, narrow: panel._narrow, menuVisible: panel._menu.style.display !== 'none' };
  }, data);
  await page.screenshot({ path: join(output, 'cold-upgrade.png'), fullPage: true });
  check(cold.loaderEvents[0].definedAtLoad === false, 'HA module load event precedes delayed theme evaluation', cold.loaderEvents);
  check(cold.cards >= 8 && cold.calls === 1 && !cold.ownHass && cold.hasHass, 'cold upgrade loads preassigned hass once', cold);
  check(cold.callsAfterRefresh === 2, 'Refresh works after cold upgrade', cold);
  check(cold.narrow === true && cold.menuVisible, 'cold upgrade preserves narrow layout input', cold);
  const ordinary = await page.evaluate(async (data) => {
    panel.remove();
    window.panel = document.createElement('agent-harness-performance-panel');
    window.calls = 0;
    document.body.append(panel);
    panel.hass = { callApi: async () => { ++window.calls; return structuredClone(data); } };
    await new Promise((done) => setTimeout(done, 0));
    const first = calls;
    panel.hass = { callApi: async () => { ++window.calls; return structuredClone(data); } };
    return { calls, first, cards: panel.shadowRoot.querySelectorAll('.card').length };
  }, data);
  check(ordinary.first === 1 && ordinary.calls === 1 && ordinary.cards >= 8, 'connected panel accepts later hass without request flood', ordinary);
  await page.screenshot({ path: join(output, 'after-navigation.png'), fullPage: true });
  const recovery = await page.evaluate(async (data) => {
    panel.hass = { callApi: async () => { throw new Error('Controlled offline reply'); } };
    await panel.load();
    const failed = !panel._loading && !panel._refreshBtn.disabled && panel._error === 'Controlled offline reply';
    panel.hass = { callApi: async () => structuredClone(data) };
    panel._refreshBtn.click();
    await new Promise((done) => setTimeout(done, 0));
    return { failed, recovered: !panel._loading && !panel._error && panel.shadowRoot.querySelectorAll('.card').length >= 8 };
  }, data);
  check(recovery.failed && recovery.recovered, 'failed request remains refreshable and recovers', recovery);
  const reconnect = await page.evaluate(async (data) => {
    let resolveOld;
    panel.hass = { callApi: () => new Promise((done) => { resolveOld = done; }) };
    const old = panel.load();
    panel.remove();
    let calls = 0;
    panel.hass = { callApi: async () => { ++calls; return structuredClone(data); } };
    document.body.append(panel);
    await new Promise((done) => setTimeout(done, 0));
    resolveOld({ agents: [], range: 'stale' });
    await old;
    return { calls, staleIgnored: panel._data.range !== 'stale', ready: !panel._loading && panel.shadowRoot.querySelectorAll('.card').length >= 8 };
  }, data);
  check(reconnect.calls === 1 && reconnect.staleIgnored && reconnect.ready, 'reconnect reloads once and ignores detached pending result', reconnect);
  check(errors.length === 0, 'lifecycle has no browser errors', errors);
} finally {
  try { await send('Browser.close'); } catch (_error) { /* process may have already exited */ }
  const killTimer = setTimeout(() => { try { process.kill(-chrome.pid, 'SIGKILL'); } catch (_error) { /* already exited */ } }, 2000);
  await chromeExit;
  clearTimeout(killTimer);
  writeFileSync(join(output, 'chrome.log'), chromeLog);
  await new Promise((done) => server.close(done));
  writeFileSync(join(output, 'lifecycle.json'), JSON.stringify({ checks, passed: checks.filter((x) => x.pass).length, failed: checks.filter((x) => !x.pass).length }, null, 2) + '\n');
}
if (checks.some((x) => !x.pass)) process.exitCode = 1;
