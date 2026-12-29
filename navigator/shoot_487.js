// Headless check of a round of short questions on the Live page (brief 487): keyboard alone, the mouse, own words, "Don't care", back, a reload in the middle, the review.
// Zero page errors, no horizontal overflow, no request to any host but the navigator's own. Usage:
//   python3 -m navigator.tests.demo_487 --port 8797 --workdir <tmp> [--round <pending.json>]
//   NODE_PATH=/home/brendan/Claude_sandbox/node_modules node navigator/shoot_487.js http://127.0.0.1:8797/?t=<token> <out dir>
const puppeteer = require('puppeteer');
const fs = require('fs');
const [url, out] = process.argv.slice(2);
const origin = new URL(url).origin;
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await puppeteer.launch({ headless: 'new', executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--use-gl=swiftshader', '--mute-audio'] });
  const report = { errors: [], blocked: [], overflow: [], wrong: [], shots: 0 };
  for (const [w, h, tag] of [[1280, 900, 'wide'], [390, 844, 'phone']]) {
    const page = await browser.newPage();
    await page.setViewport({ width: w, height: h });
    await page.setRequestInterception(true);
    page.on('request', (r) => { if (r.url().startsWith(origin) || /^(data|about):/.test(r.url())) r.continue(); else { report.blocked.push(r.url()); r.abort(); } });
    page.on('pageerror', (e) => report.errors.push(tag + ': ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error') report.errors.push(tag + ' console: ' + m.text()); });
    const bad = (why) => report.wrong.push(`${tag}: ${why}`);
    const shot = async (name) => { await page.screenshot({ path: `${out}/${tag}_${name}.png` }); report.shots++; const sw = await page.evaluate(() => document.documentElement.scrollWidth); if (sw > w) report.overflow.push(`${tag} ${name}: ${sw}`); };
    const text = (s) => page.$eval(s, (e) => e.textContent);
    const open = async () => {
      await page.goto(url + '#/live', { waitUntil: 'networkidle0' });
      await page.evaluate(() => { if (document.getElementById('round')) return; const r = [...document.querySelectorAll('tr.click')][0]; if (r) r.click(); });
      await page.waitForSelector('#round', { timeout: 30000 });
    };
    await open();
    await page.evaluate(() => localStorage.clear()); await page.reload({ waitUntil: 'networkidle0' }); await open();
    const first = await text('#round-ask'), total = parseInt((await text('#round-left')).match(/(\d+) more/)?.[1] || '0', 10) + 1;
    await shot('q1');
    // the first by keyboard: a number picks, Enter goes on; then back and on again
    await page.keyboard.press('1');
    if (await page.$eval('.choice', (e) => e.getAttribute('aria-pressed')) !== 'true') bad('1 did not pick the first choice');
    await page.$eval('#round', (e) => e.scrollIntoView()); await shot('q1_picked');
    if (await page.$('#round-words') && await page.$eval('#round-words', (e) => !e.parentElement.hidden)) await page.keyboard.type('for example like this');
    await page.keyboard.press('Enter');
    const second = await text('#round-ask');
    if (second === first) bad('Enter did not go on');
    await page.click('#round-back');
    if (await text('#round-ask') !== first || !(await page.$('.choice[aria-pressed="true"]'))) bad('back lost the question or its answer');
    await page.click('#round-next');
    // the second in own words, across a reload and several polls
    await page.evaluate(() => [...document.querySelectorAll('.choice')].slice(-2)[0].click());
    if (!(await page.$eval('#round-next', (e) => e.disabled))) bad('could go on without words');
    await page.type('#round-words', 'my own words');
    await new Promise((r) => setTimeout(r, 6000));
    if (await page.$eval('#round-words', (e) => e.value) !== 'my own words') bad('a refresh lost what was typed');
    await page.$eval('#round', (e) => e.scrollIntoView()); await shot('q2_own');
    await page.reload({ waitUntil: 'networkidle0' }); await open();
    if (await text('#round-ask') === first) bad('after a reload it starts again');
    for (let n = 3; n <= total; n++) {                                // the rest: don't care
      if (n > 2 && await page.$('.choice')) { await page.$eval('#round', (e) => e.scrollIntoView()); await shot('q' + n); }
      await page.evaluate(() => [...document.querySelectorAll('.choice')].pop().click());
      await page.keyboard.press('Enter');
    }
    await page.waitForSelector('#round-send');
    const said = await page.$$eval('.answers strong', (e) => e.map((x) => x.textContent));
    if (said.length !== total || said[1] !== 'my own words' || said.slice(2).some((x) => x !== "Don't care")) bad('review says ' + said.join(' / '));
    await shot('review');
    if (tag === 'phone') { await page.click('#round-send'); await page.waitForFunction(() => /Sent|queued|Not sent/.test(document.getElementById('round-out').textContent), { timeout: 30000 }); report.said = await text('#round-out'); await shot('sent'); }
    await page.goto(url + '#/request', { waitUntil: 'networkidle0' });
    if (await page.$('#ask-form')) { if (!(await page.$eval('#ask-form input', (e) => e.checked))) bad('the form is not on for a new design'); await page.$eval('#ask-form', (e) => e.scrollIntoView({ block: 'center' })); await shot('start'); } else bad('no choice of the form on Your request');
    await page.close();
  }
  await browser.close();
  console.log(JSON.stringify(report, null, 1));
  process.exit(report.errors.length || report.blocked.length || report.overflow.length || report.wrong.length ? 1 : 0);
})();
