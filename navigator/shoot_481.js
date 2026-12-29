// Headless check of the Result page after a change (brief 481): the kept stages, and the constraint commands beside the request. Wide and phone, light and dark.
// Zero page errors, no horizontal overflow at 390 px, no request to any host but the navigator's own; each case shows what it must. Usage:
//   FDA_481_KEEP=runs/_demo481 python3 -m pytest -q navigator/tests/test_481_kept_and_asked.py        # finished runs and cases.json
//   python3 -m navigator.tests.demo_stage2 --port 8797 --workdir <tmp> --runs runs/_demo481
//   NODE_PATH=/home/brendan/Claude_sandbox/node_modules node navigator/shoot_481.js http://127.0.0.1:8797/?t=<token> <out dir> runs/_demo481/cases.json [<a real change run id>]
const puppeteer = require('puppeteer');
const fs = require('fs');
const [url, out, casesFile, real] = process.argv.slice(2);
const origin = new URL(url).origin;
const cases = JSON.parse(fs.readFileSync(casesFile));
if (real) cases.real = real;
const KEPT = ['KEPT', 'KEPT', 'KEPT'];
// case -> the verdicts its table must show, in order (null: no table rows, the sentence instead)
const WANT = {
  kept_docs_off: null, kept_docs_on: null, reordered: null,
  added: ['asked for', 'added, not asked for', 'added, not asked for'],
  removed: ['removed, not asked for', 'asked for'],
  real: ['asked for', 'added, not asked for', 'added, not asked for', 'added, not asked for'],
};
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: 'new', executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--use-gl=swiftshader', '--mute-audio'] });
  const report = { errors: [], blocked: [], overflow: [], wrong: [], shots: [] };
  for (const [w, h, tag] of [[1280, 900, 'wide'], [390, 844, 'phone']]) {
    for (const scheme of ['light', 'dark']) {
      const page = await browser.newPage();
      await page.setViewport({ width: w, height: h });
      await page.setRequestInterception(true);
      page.on('request', (r) => { if (r.url().startsWith(origin) || r.url().startsWith('data:') || r.url().startsWith('about:')) r.continue(); else { report.blocked.push(r.url()); r.abort(); } });
      page.on('pageerror', (e) => report.errors.push(tag + ' pageerror: ' + e.message));
      page.on('console', (m) => { if (m.type() === 'error') report.errors.push(tag + ' console: ' + m.text()); });
      await page.goto(url + '#/result', { waitUntil: 'networkidle0' });
      await page.evaluate((s) => { if (document.documentElement.getAttribute('data-theme') !== s) [...document.querySelectorAll('button')].find((b) => /^(Light|Dark)$/.test(b.textContent)).click(); }, scheme);
      for (const [name, id] of Object.entries(cases)) {
        await page.waitForFunction((i) => [...document.querySelectorAll('option')].some((o) => o.value === i), { timeout: 60000 }, id);
        await page.evaluate((i) => { const s = [...document.querySelectorAll('select')].find((x) => [...x.options].some((o) => o.value === i)); s.value = i; s.dispatchEvent(new Event('change', { bubbles: true })); }, id);
        await page.waitForNetworkIdle();
        await page.waitForSelector('#constraint-commands');
        const seen = await page.evaluate(() => {
          const box = document.getElementById('constraint-commands');
          const t = [...document.querySelectorAll('#result-body table')].find((x) => /what checks it/i.test(x.tHead.innerText || x.tHead.textContent));
          return { verdicts: [...box.querySelectorAll('tbody strong')].map((x) => x.textContent), text: box.innerText,
            stages: [...t.tBodies[0].rows].map((r) => r.cells[2].innerText.trim()), body: document.getElementById('result-body').innerText };
        });
        const want = WANT[name];
        const bad = (why) => report.wrong.push(`${name} ${tag} ${scheme}: ${why}`);
        if (JSON.stringify(seen.stages.slice(0, 3)) !== JSON.stringify(KEPT)) bad('stages ' + seen.stages.join(','));
        if (/the tests were not run/.test(seen.body)) bad('says the tests were not run');
        if (want && JSON.stringify(seen.verdicts) !== JSON.stringify(want)) bad('verdicts ' + seen.verdicts.join(' / '));
        if (!want && !/No constraint command was added, removed or changed/.test(seen.text)) bad('expected no difference: ' + seen.text);
        const f = `${out}/${name}_${tag}_${scheme}.png`;
        await page.screenshot({ path: f, fullPage: true });
        report.shots.push(f);
        const sw = await page.evaluate(() => document.documentElement.scrollWidth);
        if (tag === 'phone' && sw > w + 1) report.overflow.push(`${name}: scrollWidth ${sw} > ${w}`);
        if (scheme === 'light') { const el = await page.$('#constraint-commands'); await el.screenshot({ path: `${out}/${name}_${tag}_box.png` }); }
      }
      await page.close();
    }
  }
  await browser.close();
  console.log(JSON.stringify(report, null, 1));
  process.exit(report.errors.length || report.blocked.length || report.overflow.length || report.wrong.length ? 1 : 0);
})();
