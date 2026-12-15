// Exercise the real panel with replies built by the Python dashboard arithmetic.
import { createRequire } from 'node:module';
import { readFileSync, mkdirSync } from 'node:fs';
import { dirname, resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import http from 'node:http';
import { createHash } from 'node:crypto';

const args = process.argv.slice(2);
if (args.includes('--help')) {
  console.log('node tools/verify_dashboard.mjs --python PATH --playwright PACKAGE_PATH [--browser PATH] [--screenshots DIR]');
  process.exit(0);
}
const option = (name, fallback) => {
  const i = args.indexOf(name);
  return i < 0 ? fallback : args[i + 1];
};
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const python = option('--python', join(root, '.venv/bin/python'));
const pw = option('--playwright', 'playwright');
const browserPath = option('--browser', '/usr/bin/google-chrome');
const output = option('--screenshots', join(root, '.ui-verification'));
mkdirSync(output, { recursive: true });
const data = Object.fromEntries(['all', '30d', '90d'].map((range) => [
  range, JSON.parse(execFileSync(python, [join(root, 'tools/dashboard_fixture.py'), '--range', range], { encoding: 'utf8' }))
]));
const moduleText = readFileSync(join(root, 'custom_components/agent_harness_performance_tracker/frontend/harness-performance-panel.js'));
// Pinned shared theme: airgap-theme 1.4.0, commit f787c329ccee63b7b6be9bee41886ac320dfce48.
const themeRoot = join(root, 'custom_components/agent_harness_performance_tracker/frontend/airgap-theme');
for (const [name, expected] of Object.entries({
  'theme.css': 'a8be8921a6f84ac6b945bd94de09ea5e134e024dafd49a65a99f46b88a0522ed',
  'theme.js': 'c9b75e8dfccef8e357154768efaa2f48bdbd79cb3414dd1b206e99583e48d5cc'
})) {
  if (createHash('sha256').update(readFileSync(join(themeRoot, name))).digest('hex') !== expected) throw new Error('Shared theme drift: ' + name);
}
const themeCss = readFileSync(join(themeRoot, 'theme.css'));
const server = http.createServer((req, res) => {
  const path = new URL(req.url, 'http://localhost').pathname;
  if (path === '/airgap-theme/theme.css') { res.setHeader('Content-Type', 'text/css'); res.end(themeCss); return; }
  res.setHeader('Content-Type', path === '/panel.js' ? 'text/javascript' : 'text/html');
  res.end(path === '/panel.js' ? moduleText : '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{margin:0}body>p{margin:0;padding:8px;background:#222;color:#eee;font:14px system-ui}</style><p>Controlled verification fixture</p><script type="module" src="/panel.js"></script>');
});
await new Promise((done) => server.listen(0, '127.0.0.1', done));
const origin = 'http://127.0.0.1:' + server.address().port;
const { chromium } = createRequire(import.meta.url)(pw);
let browser;
let count = 0;
const check = (value, label) => {
  if (!value) throw new Error(label);
  console.log('PASS ' + label);
  count += 1;
};
try {
  browser = await chromium.launch({ executablePath: browserPath, args: ['--no-sandbox'] });
  for (const width of [390, 432, 840, 1280]) {
    const context = await browser.newContext({ viewport: { width, height: 900 }, hasTouch: width < 600 });
    const page = await context.newPage();
    const errors = [];
    const unexpected = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('request', (req) => { if (!req.url().startsWith(origin)) unexpected.push(req.url()); });
    await page.addInitScript(() => {
      window._polls = new Map();
      window._cleared = [];
      const schedule = window.setInterval;
      const clear = window.clearInterval;
      window.setInterval = (fn, ms) => {
        if (ms !== 60000) return schedule(fn, ms);
        const id = 9000 + window._polls.size;
        window._polls.set(id, fn);
        return id;
      };
      window.clearInterval = (id) => { window._cleared.push(id); clear(id); };
    });
    await page.goto(origin);
    await page.evaluate(async ({ data, narrow }) => {
      const previousName = 'agent-harness-performance-panel';
      await customElements.whenDefined(previousName);
      const revision = 'f0123456789abcde';
      const currentName = previousName + '-' + revision;
      await import('/panel.js?rev=' + revision);
      if (!customElements.get(currentName) || customElements.get(currentName) === customElements.get(previousName)) {
        throw new Error('the updated panel must coexist with a previously loaded element');
      }
      const panel = document.createElement(currentName);
      window.panel = panel;
      window._calls = 0;
      panel.narrow = narrow;
      panel.hass = {
        callApi: async (_method, path) => {
          window._calls += 1;
          const range = new URL(path, location.origin).searchParams.get('range');
          const result = structuredClone(data[range]);
          if (window._legacyVerification) {
            for (const agent of result.agents) {
              for (const row of [agent.summary, ...agent.weekly]) {
                delete row.evidence_verified_runs;
                delete row.human_confirmed_runs;
                delete row.self_reported_runs;
              }
            }
          }
          return result;
        }
      };
      document.body.append(panel);
    }, { data, narrow: width < 600 });
    await page.waitForFunction(() => panel.shadowRoot.querySelectorAll('.card').length >= 8);
    check(errors.length === 0, width + ': real API-shaped payload renders');
    check(await page.evaluate(() => panel.localName.endsWith('-f0123456789abcde')), width + ': updated panel replaces the older element on navigation');
    const partialTile = page.locator('.tile').filter({ has: page.getByRole('heading', { name: 'Open partials', exact: true }) });
    const openPartials = data.all.agents.reduce((n, agent) => n + agent.summary.open_partials, 0);
    check((await partialTile.locator('.v').textContent()) === openPartials.toLocaleString(), width + ': headline reports open partials');
    check(await page.evaluate(() => getComputedStyle(document.body).backgroundColor === 'rgba(0, 0, 0, 0)'), width + ': theme stays inside the panel');
    check(await page.evaluate(() => getComputedStyle(panel.shadowRoot.querySelector('.wrap')).getPropertyValue('--cyan').trim() === '#3fd8ff' && panel.shadowRoot.querySelector('.series-line').getAttribute('d').includes(' C')), width + ': shared Airgap theme and smooth chart curves');
    check(await page.evaluate(() => [...panel.shadowRoot.querySelectorAll('.eff svg .grid text')].every((text) => text.getBBox().x >= 0)), width + ': effort axis labels fit inside their charts');
    const effortOverlaps = await page.evaluate(() => [...panel.shadowRoot.querySelectorAll('.eff .row')].flatMap((row) => {
      const fragments = (element) => {
        const range = document.createRange();
        range.selectNodeContents(element);
        return [...range.getClientRects()];
      };
      const overlap = (a, b) => a.some((x) => b.some((y) =>
        Math.min(x.right, y.right) - Math.max(x.left, y.left) > 1
        && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 1));
      const [name, value, count] = [...row.querySelectorAll('.n, .v, .c')].map(fragments);
      const { left, right } = row.getBoundingClientRect();
      const outside = [...name, ...value, ...count].some((rect) => rect.left < left - 1 || rect.right > right + 1);
      return outside || overlap(name, value) || overlap(name, count) || overlap(value, count) ? [row.textContent] : [];
    }));
    check(effortOverlaps.length === 0, width + ': effort text fits without overlap' + (effortOverlaps.length ? ' (' + effortOverlaps.join(', ') + ')' : ''));
    check(await page.evaluate(() => [...panel.shadowRoot.querySelectorAll('svg text')].every((text) => getComputedStyle(text).fill === getComputedStyle(panel.shadowRoot.querySelector('.wrap')).getPropertyValue('--muted').trim() || getComputedStyle(text).fill !== 'rgb(0, 0, 0)')), width + ': dark chart labels stay readable');
    check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && panel.scrollWidth <= panel.clientWidth + 1), width + ': no horizontal overflow');
    check(await page.evaluate(() => panel.shadowRoot.querySelectorAll('svg[aria-label]').length >= 8), width + ': graphical metrics present');
    const verification = page.locator('.verification-breakdown');
    const verificationText = (agents) => [
      ['evidence_verified_runs', 'Evidence verified'],
      ['human_confirmed_runs', 'Human confirmed'],
      ['self_reported_runs', 'Self-reported'],
    ].map(([key, label]) => agents.reduce((n, a) => n + a.summary[key], 0) + ' ' + label).join('\n');
    check(await verification.innerText() === verificationText(data.all.agents), width + ': verification tile presents the three API counts');
    check(await verification.evaluate((breakdown) => {
      const tile = breakdown.closest('.tile').getBoundingClientRect();
      return [...breakdown.children].every((child) => {
        const range = document.createRange();
        range.selectNodeContents(child);
        return [...range.getClientRects()].every((rect) => rect.left >= tile.left && rect.right <= tile.right && rect.bottom <= tile.bottom);
      });
    }), width + ': verification tile counts fit inside the tile');
    const weeklyVerification = page.getByRole('group', { name: /Verified share of runs each week/ });
    await weeklyVerification.press('End');
    const weekTip = page.locator('.tip');
    check((await weekTip.innerText()).includes('Evidence verified')
      && (await weekTip.innerText()).includes('Human confirmed')
      && (await weekTip.innerText()).includes('Self-reported')
      && await weekTip.evaluate((tip) => {
        const rect = tip.getBoundingClientRect();
        return rect.left >= 0 && rect.right <= innerWidth;
      }), width + ': weekly details show the verification split within the viewport');
    await page.keyboard.press('Escape');
    const gates = page.locator('[data-regression-checks]');
    check(await gates.locator('.gate-row').count() === 3
      && (await gates.innerText()).includes('Waiting for 20 runs')
      && (await gates.innerText()).includes('settled runs'), width + ': current regression evidence shows sample sizes and readiness');
    await page.getByRole('group', { name: /Pass rate over the last four calendar weeks/ }).press('End');
    check((await page.locator('.tip').innerText()).includes(' of '), width + ': rolling chart details show the measured run counts');
    await page.getByRole('group', { name: /Denials per 100 tool calls each week/ }).press('End');
    const denialDetails = await page.locator('.tip').innerText();
    check(denialDetails.includes('denials /') && denialDetails.includes('Antigravity: no calls with denial data'), width + ': denial chart distinguishes measured calls from unknown coverage');
    await page.keyboard.press('Escape');
    const resizeChart = async (selector, nextWidth) => {
      const chartWidth = await page.locator(selector).locator('svg').getAttribute('width');
      await page.setViewportSize({ width: nextWidth, height: 900 });
      await page.waitForFunction(({ selector, chartWidth }) =>
        panel.shadowRoot.querySelector(selector).querySelector('svg').getAttribute('width') !== chartWidth, { selector, chartWidth });
    };
    check(await page.evaluate(() => [...panel.shadowRoot.querySelectorAll('[data-harness-trend] circle[aria-label]')].reduce((n, circle) => n + Number(circle.getAttribute('aria-label').match(/of ([0-9,]+) runs/)[1].replaceAll(',', '')), 0) === panel._data.agents.reduce((n, a) => n + a.summary.runs, 0)), width + ': grouped trend counts every run');
    await page.evaluate(() => panel.shadowRoot.querySelector('[data-version-toggle]').focus());
    await page.keyboard.press('Enter');
    check(await page.evaluate(() => panel.shadowRoot.querySelector('[data-version-toggle]').textContent === 'Show trend' && panel.shadowRoot.querySelectorAll('[data-harness-trend] svg > path').length === 0), width + ': optional version scatter has no connecting lines');
    check(await page.evaluate(() => [...panel.shadowRoot.querySelectorAll('circle[aria-label]')].some((x) => x.getAttribute('aria-label').includes('<b>literal</b>')) && !panel.shadowRoot.querySelector('b > b')), width + ': version labels remain text');
    const scatter = '[data-harness-trend] .plot';
    const scatterPoint = page.locator(scatter).locator('circle[tabindex]').nth(1);
    await scatterPoint.focus();
    check(await weekTip.isVisible(), width + ': focus shows the version details');
    await page.keyboard.press('Escape');
    await resizeChart(scatter, width + 80);
    check(await scatterPoint.evaluate((point) => point.getRootNode().activeElement === point
      && point.getRootNode().querySelector('.tip').hidden), width + ': scatter resize keeps the same point focused and respects Escape');
    await resizeChart(scatter, width);
    await page.locator('[data-version-toggle]').focus();
    await page.keyboard.press('Enter');
    check(await page.evaluate(() => panel.shadowRoot.querySelector('[data-version-toggle]').textContent === 'Show versions'), width + ': keyboard returns to the quiet trend');
    await page.evaluate(() => panel.shadowRoot.querySelector('.plot').focus());
    await page.keyboard.press('ArrowRight');
    check(await page.evaluate(() => !panel.shadowRoot.querySelector('.tip').hidden), width + ': keyboard graph details');
    await page.keyboard.press('Escape');
    check(await page.evaluate(() => panel.shadowRoot.querySelector('.tip').hidden), width + ': keyboard dismiss');
    const weeklyPass = page.getByRole('group', { name: /Pass rate each week/ });
    const weeklyChart = '.plot[aria-label^="Pass rate each week"]';
    await resizeChart(weeklyChart, width + 80);
    check(await weeklyPass.evaluate((chart) => chart.getRootNode().activeElement === chart
      && chart.getRootNode().querySelector('.tip').hidden
      && chart.querySelector('.cur').getAttribute('visibility') === 'hidden'), width + ': chart resize keeps focus and respects Escape');
    await weeklyPass.press('ArrowLeft');
    check(await weekTip.isVisible(), width + ': keyboard details can reopen after resizing');
    await page.evaluate(() => panel.shadowRoot.activeElement?.blur());
    await resizeChart(weeklyChart, width);
    await page.screenshot({ path: join(output, String(width) + '-dark.png'), fullPage: true });
    // The toggle cycles dark, light and Home Assistant default, naming the next mode.
    const theme = () => page.evaluate(() => {
      const wrap = panel.shadowRoot.querySelector('.wrap'), button = panel.shadowRoot.querySelector('[data-theme-next]');
      return { mode: wrap.dataset.theme, text: button.textContent, title: button.title, pressed: button.hasAttribute('aria-pressed') };
    });
    const clickTheme = () => page.evaluate(() => panel.shadowRoot.querySelector('[data-theme-next]').click());
    let t = await theme();
    check(t.mode === 'dark' && t.text === 'Light theme' && t.title === 'Switch to the light theme' && !t.pressed, width + ': dark first, toggle names light');
    await clickTheme();
    t = await theme();
    check(t.mode === 'light' && t.text === 'HA default' && t.title === 'Switch to the Home Assistant default theme', width + ': light theme');
    await page.screenshot({ path: join(output, String(width) + '-light.png'), fullPage: true });
    await clickTheme();
    t = await theme();
    check(t.mode === 'default' && t.text === 'Dark theme' && t.title === 'Switch to the dark theme', width + ': Home Assistant default theme');
    check(await page.evaluate(() => {
      const wrap = panel.shadowRoot.querySelector('.wrap'), labels = [...panel.shadowRoot.querySelectorAll('.eyebrow, .eff .k, .card h2')].map((x) => getComputedStyle(x));
      return getComputedStyle(wrap).backgroundColor === 'rgb(250, 250, 250)' && getComputedStyle(panel.shadowRoot.querySelector('.scan')).display === 'none'
        && labels.length > 3 && labels.every((x) => x.textTransform === 'none' && !x.fontFamily.includes('monospace'));
    }), width + ': default mode uses Home Assistant fallbacks without sweep or mono labels');
    await page.screenshot({ path: join(output, String(width) + '-default.png'), fullPage: true });
    check(await page.evaluate(() => {
      document.documentElement.style.cssText = '--primary-background-color:rgb(17, 24, 32);--primary-text-color:rgb(225, 225, 225);--ha-font-family-body:Verdana';
      panel.hass = { ...panel.hass, themes: { darkMode: true } };
      const wrap = getComputedStyle(panel.shadowRoot.querySelector('.wrap'));
      const ok = wrap.backgroundColor === 'rgb(17, 24, 32)' && wrap.color === 'rgb(225, 225, 225)' && wrap.fontFamily.includes('Verdana') && wrap.colorScheme === 'dark';
      document.documentElement.style.cssText = '';
      return ok;
    }), width + ': default mode follows the inherited Home Assistant theme');
    check(await page.evaluate(() => document.createElement('agent-harness-performance-panel').shadowRoot.querySelector('.wrap').dataset.theme === 'default'), width + ': the chosen theme is remembered');
    await clickTheme();
    t = await theme();
    check(t.mode === 'dark' && t.text === 'Light theme', width + ': cycle returns to dark');
    await page.evaluate(() => [...panel.shadowRoot.querySelectorAll('button')].find((x) => x.textContent.startsWith('30 days')).click());
    await page.waitForFunction(() => panel._data.range === '30d' && !panel._loading);
    check(await page.evaluate(() => panel._data.range === '30d') && await gates.locator('.gate-row').count() === 3
      && (await gates.innerText()).includes('all retained history'), width + ': range uses API and keeps the current gate scope explicit');
    const colors = await page.locator('.eff').first().locator('.row .dot').evaluateAll((dots) =>
      dots.map((dot) => getComputedStyle(dot).backgroundColor));
    check(new Set(colors).size === 3, width + ': three agents have distinct chart colors');
    await page.evaluate(() => [...panel.shadowRoot.querySelectorAll('button')].find((x) => x.textContent.startsWith('Codex')).click());
    check(await page.evaluate(() => panel.shadowRoot.querySelector('.tiles').textContent.includes('Not reported')), width + ': unreported issues stay unknown');
    check(await gates.locator('.gate-row').count() === 1 && (await gates.innerText()).includes('Codex'), width + ': agent filter scopes regression evidence');
    check(await page.locator('.eff').first().locator('.row .dot').evaluate((dot) =>
      getComputedStyle(dot).backgroundColor) === colors[1], width + ': the agent retains its color after filtering');
    const chosen = data['30d'].agents.filter((a) => a.program === 'codex');
    check(await verification.innerText() === verificationText(chosen), width + ': range and agent filters scope verification counts');
    await page.evaluate(() => { window._legacyVerification = true; });
    await page.getByRole('button', { name: 'Refresh data' }).click();
    await verification.waitFor({ state: 'detached' });
    const total = page.locator('.tile').filter({ has: page.getByRole('heading', { name: 'Verified', exact: true }) });
    check((await total.innerText()).includes('%'), width + ': older API replies keep the verified total');
    await page.evaluate(() => { window._legacyVerification = false; });
    const before = await page.evaluate(() => window._calls);
    await page.evaluate(async () => { window._polls.values().next().value(); await new Promise((r) => setTimeout(r, 0)); });
    check(await page.evaluate(() => window._calls) > before, width + ': visible-page refresh');
    check(await verification.innerText() === verificationText(chosen), width + ': a fresh reply restores the verification split');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    check(await page.evaluate(() => getComputedStyle(panel.shadowRoot.querySelector('.scan')).display === 'none'), width + ': reduced motion stops the sweep');
    const after = await page.evaluate(() => window._calls);
    await page.evaluate(() => { panel.remove(); window._polls.values().next().value(); });
    check(await page.evaluate((after) => window._calls === after && window._cleared.length > 0, after), width + ': disconnect stops refresh');
    check(errors.length === 0 && unexpected.length === 0, width + ': no page errors or remote requests');
    await context.close();
  }
  console.log(String(count) + ' browser checks passed');
} finally {
  if (browser) await browser.close();
  server.close();
}
