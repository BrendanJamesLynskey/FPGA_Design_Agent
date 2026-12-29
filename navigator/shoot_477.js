// Headless check of "Change a finished design" (brief 477): the form, the plan from the agent's real dry run, a start (fake spawner), and the Result page's
// "What changed", wide and phone, light and dark. Zero page errors, no horizontal overflow at 390 px, no request to any host but the navigator's own. Usage:
//   NODE_PATH=/home/brendan/Claude_sandbox/node_modules node navigator/shoot_477.js http://127.0.0.1:8797/?t=<token> <out dir> <run id to change> [<run id of a change>]
// Serve it with: python3 -m navigator.tests.demo_stage2 --port 8797 --workdir <tmp> --runs runs   (fakes for spawner and board; nothing starts)
const puppeteer = require('puppeteer');
const fs = require('fs');
const [url, out, rid, changed] = process.argv.slice(2);
const origin = new URL(url).origin;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const WORDS = 'Tighten the timing constraints: add 0.3 ns of clock uncertainty for setup, so that timing keeps some margin. Do not change the RTL.';
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: 'new', executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--use-gl=swiftshader', '--mute-audio'] });
  const report = { errors: [], blocked: [], overflow: [], shots: [], seen: {} };
  for (const [w, h, tag] of [[1280, 900, 'wide'], [390, 844, 'phone']]) {
    for (const scheme of ['light', 'dark']) {
      const page = await browser.newPage();
      await page.setViewport({ width: w, height: h });
      await page.setRequestInterception(true);
      page.on('request', (r) => { if (r.url().startsWith(origin) || r.url().startsWith('data:') || r.url().startsWith('about:')) r.continue(); else { report.blocked.push(r.url()); r.abort(); } });
      page.on('pageerror', (e) => report.errors.push(tag + ' pageerror: ' + e.message));
      page.on('console', (m) => { if (m.type() === 'error') report.errors.push(tag + ' console: ' + m.text()); });
      page.on('dialog', async (d) => { await d.dismiss(); });
      const shot = async (name) => {
        const f = `${out}/${name}_${tag}_${scheme}.png`;
        await page.screenshot({ path: f, fullPage: true });
        const sw = await page.evaluate(() => document.documentElement.scrollWidth);
        if (tag === 'phone' && sw > w + 1) report.overflow.push(`${name}: scrollWidth ${sw} > ${w}`);
        report.shots.push(f);
      };
      const startState = () => page.evaluate(() => { const b = [...document.querySelectorAll('button')].find((x) => /^Start/.test(x.textContent) && x.id !== 'change-look'); return b ? { text: b.textContent, disabled: b.disabled } : null; });
      await page.goto(url + '#/start', { waitUntil: 'networkidle0' });
      const theme = async () => page.evaluate((s) => { if (document.documentElement.getAttribute('data-theme') !== s) [...document.querySelectorAll('button')].find((b) => /^(Light|Dark)$/.test(b.textContent)).click(); }, scheme);
      await theme();
      await page.waitForFunction(() => [...document.querySelectorAll('option,button,label')].some((x) => /Change a finished design/.test(x.textContent)), { timeout: 60000 });
      await page.evaluate(() => {
        const o = [...document.querySelectorAll('option')].find((x) => /Change a finished design/.test(x.textContent));
        if (o) { o.parentElement.value = o.value; o.parentElement.dispatchEvent(new Event('change', { bubbles: true })); return; }
        const l = [...document.querySelectorAll('button,label')].find((x) => /Change a finished design/.test(x.textContent)); (l.querySelector('input') || l).click();
      });
      await page.waitForSelector('#change-run');
      await page.select('#change-run', rid);
      await page.type('#change-request', WORDS);
      const before = await startState();
      await page.click('#change-look');
      await page.waitForFunction(() => /would start at/.test(document.getElementById('change-plan').textContent), { timeout: 60000 });
      const planned = await startState();
      const model = await page.evaluate(() => [...document.querySelectorAll('label')].find((l) => /^Model/.test(l.textContent)).querySelector('select').value);
      await shot('change_plan');
      report.seen[tag + '_' + scheme] = { before, planned, model, plan: await page.evaluate(() => document.getElementById('change-plan').innerText) };
      await page.type('#change-request', ' Thank you.');
      report.seen[tag + '_' + scheme].edited = await startState();
      if (changed) {
        await page.goto(url + '#/result', { waitUntil: 'networkidle0' });
        await page.evaluate((id) => { const s = [...document.querySelectorAll('select')].find((x) => [...x.options].some((o) => o.value === id)); if (s && s.value !== id) { s.value = id; s.dispatchEvent(new Event('change', { bubbles: true })); } }, changed);
        await theme();
        await sleep(1500);
        report.seen[tag + '_' + scheme].result = await page.evaluate(() => { const d = document.getElementById('what-changed'); return d ? d.innerText : null; });
        await page.evaluate(() => { const d = document.querySelector('details.drawer'); if (d) d.open = true; });
        await shot('change_result');
      }
      await page.close();
    }
  }
  await browser.close();
  console.log(JSON.stringify(report, null, 1));
  const bad = Object.values(report.seen).some((s) => !s.before.disabled || s.planned.disabled || !s.edited.disabled || s.model !== 'claude-sonnet-5-5' || (changed && !s.result));
  process.exit(report.errors.length || report.blocked.length || report.overflow.length || bad ? 1 : 0);
})();
