// Headless check of the services choice on the Start page (brief 261): "Verify existing RTL" and "Choose services", wide and phone, light and dark.
// Zero page errors, no horizontal overflow at 390 px, no request to any host but the navigator's own. Usage:
//   NODE_PATH=/home/brendan/Claude_sandbox/node_modules node navigator/shoot_261.js http://127.0.0.1:8793/?t=<token> <out dir>
// Serve it with: python3 -m navigator.tests.demo_stage2 --port 8793 --workdir <tmp>   (fakes for spawner and board; nothing starts)
const puppeteer = require('puppeteer');
const fs = require('fs');
const [url, out] = [process.argv[2], process.argv[3]];
const origin = new URL(url).origin;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: 'new', executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--use-gl=swiftshader', '--mute-audio'] });
  const report = { errors: [], blocked: [], overflow: [], shots: [], texts: {} };
  for (const [w, h, tag] of [[1280, 900, 'wide'], [390, 844, 'phone']]) {
    for (const scheme of ['light', 'dark']) {
      const page = await browser.newPage();
      await page.setViewport({ width: w, height: h });
      await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: scheme }]);
      await page.setRequestInterception(true);
      page.on('request', (r) => { if (r.url().startsWith(origin) || r.url().startsWith('data:') || r.url().startsWith('about:')) r.continue(); else { report.blocked.push(r.url()); r.abort(); } });
      page.on('pageerror', (e) => report.errors.push(tag + ' pageerror: ' + e.message));
      page.on('console', (m) => { if (m.type() === 'error') report.errors.push(tag + ' console: ' + m.text()); });
      page.on('dialog', async (d) => { await d.dismiss(); });
      await page.goto(url + '#/start', { waitUntil: 'networkidle0' });
      await sleep(800);
      const shot = async (name) => {
        const f = `${out}/${name}_${tag}_${scheme}.png`;
        await page.screenshot({ path: f, fullPage: true });
        const sw = await page.evaluate(() => document.documentElement.scrollWidth);
        if (tag === 'phone' && sw > w + 1) report.overflow.push(`${name}: scrollWidth ${sw} > ${w}`);
        report.shots.push(f);
      };
      const choose = async (label, value) => { await page.evaluate((l, v) => { const s = [...document.querySelectorAll('select')].find((x) => x.getAttribute('aria-label') === l); s.value = v; s.dispatchEvent(new Event('change')); }, label, value); await sleep(400); };
      await choose('Workflow', 'verify');
      await shot('verify_empty');                                   // nothing chosen yet: Start is disabled with the reason
      await page.evaluate(() => { const s = [...document.querySelectorAll('select')].find((x) => x.getAttribute('aria-label') === 'RTL folder'); const o = [...s.options].find((x) => x.value.includes('uart_rx/rtl_clean')); if (o) { s.value = o.value; s.dispatchEvent(new Event('change')); } });
      await sleep(400);
      await page.evaluate(() => { const s = [...document.querySelectorAll('select')].find((x) => x.getAttribute('aria-label') === 'Specification'); const o = [...s.options].find((x) => x.value.includes('uart_rx/spec.md')); if (o) { s.value = o.value; s.dispatchEvent(new Event('change')); } });
      await sleep(400);
      await shot('verify_chosen');
      report.texts['verify_' + tag + '_' + scheme] = await page.evaluate(() => ({ start_disabled: [...document.querySelectorAll('button')].filter((b) => b.textContent === 'Start the run').map((b) => b.disabled), banner: (document.querySelector('.banner') || {}).textContent || '', body: document.body.innerText.length }));
      await choose('Workflow', 'services');
      await shot('services');
      await page.close();
    }
  }
  await browser.close();
  console.log(JSON.stringify(report, null, 1));
  process.exit(report.errors.length || report.blocked.length || report.overflow.length ? 1 : 0);
})();
