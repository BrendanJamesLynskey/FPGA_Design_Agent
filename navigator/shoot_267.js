// Headless check of the generated documents panel on the Live page (brief 267): the list, a document read, and the approve flow, wide and phone, light and dark.
// Zero page errors, no horizontal overflow at 390 px, no request to any host but the navigator's own. Usage:
//   NODE_PATH=/home/brendan/Claude_sandbox/node_modules node navigator/shoot_267.js http://127.0.0.1:8795/?t=<token> <out dir>
// Serve it with: python3 -m navigator.tests.demo_267 --port 8795 --workdir <tmp>   (fakes for spawner and board; nothing starts)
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
      await page.goto(url + '#/live', { waitUntil: 'networkidle0' });
      await sleep(800);
      await page.evaluate(() => { const r = [...document.querySelectorAll('tr.click')][0]; if (r) r.click(); });
      await sleep(1500);
      const shot = async (name) => {
        const f = `${out}/${name}_${tag}_${scheme}.png`;
        await page.screenshot({ path: f, fullPage: true });
        const sw = await page.evaluate(() => document.documentElement.scrollWidth);
        if (tag === 'phone' && sw > w + 1) report.overflow.push(`${name}: scrollWidth ${sw} > ${w}`);
        report.shots.push(f);
      };
      await page.evaluate(() => { const p = [...document.querySelectorAll('.panel')].find((x) => x.textContent.startsWith('Documents')); if (p) p.scrollIntoView(); });
      await shot('docs_list');
      await page.evaluate(() => { const b = [...document.querySelectorAll('button')].find((x) => x.textContent === 'Read'); if (b) b.click(); });
      await sleep(1200);
      await shot('docs_read');
      report.texts[tag + '_' + scheme] = await page.evaluate(() => { const p = [...document.querySelectorAll('.panel')].find((x) => x.textContent.startsWith('Documents')); return { tables: p ? p.querySelectorAll('.docbody table').length : -1, approve: p ? [...p.querySelectorAll('button')].map((b) => b.textContent) : [], status: p ? (p.querySelector('.docview p') || {}).textContent : '' }; });
      await page.close();
    }
  }
  await browser.close();
  console.log(JSON.stringify(report, null, 1));
  process.exit(report.errors.length || report.blocked.length || report.overflow.length ? 1 : 0);
})();
