// Layout and no-script check, in a real browser.
//
//   node tools/layout_check.mjs        (needs: npm install playwright)
//
// Exists because "no horizontal scroll at 320px" passed while a street
// address was cut off: body{overflow-x:hidden} hides overflow from the
// scrollbar, so the old rule measured the wrong thing. This one switches
// that off and measures every element against the screen.
//
// It also bakes a copy of the site the way the publish step does and checks:
//   - the dates are readable with JavaScript off
//   - the baked rows are identical to what the script draws
//   - the Event data parses and has one entry per public date
//
// Runs in CI from test.yml. Fails (exit 1) and names what's wrong.

import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, existsSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join, extname, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const WIDTHS = [320, 375, 600, 760, 1024];
const fails = [];
const fail = (m) => fails.push(m);

// A copy of the site, baked exactly as the publish step does it.
const site = mkdtempSync(join(tmpdir(), 'jcr-site-'));
for (const f of ['index.html', '404.html', 'shows.json', 'favicon.svg', 'favicon.ico',
                 'apple-touch-icon.png', 'manifest.webmanifest']) {
  if (existsSync(join(ROOT, f))) cpSync(join(ROOT, f), join(site, f));
}
cpSync(join(ROOT, 'assets'), join(site, 'assets'), { recursive: true });
execFileSync('python3', [join(ROOT, 'tools', 'bake_shows.py'), join(site, 'index.html')],
             { stdio: 'inherit' });
if (existsSync(join(ROOT, 'tools', 'finish_page.py'))) {
  execFileSync('python3', [join(ROOT, 'tools', 'finish_page.py'), site], { stdio: 'inherit' });
}

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json',
  '.webp': 'image/webp', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml',
  '.mp3': 'audio/mpeg', '.mp4': 'video/mp4', '.ico': 'image/x-icon',
  '.webmanifest': 'application/manifest+json' };
const server = createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (p.endsWith('/')) p += 'index.html';
  const file = normalize(join(site, p));
  if (!file.startsWith(site) || !existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TYPES[extname(file)] || 'application/octet-stream' });
  res.end(readFileSync(file));
}).listen(0, '127.0.0.1');
await new Promise((r) => server.on('listening', r));
const URL_ = `http://127.0.0.1:${server.address().port}/`;

const browser = await chromium.launch();
// Michigan time, so "today" in the browser matches "today" in the bake.
const ctx = (opts = {}) => browser.newContext({ timezoneId: 'America/Detroit', ...opts });

// Comments and whitespace between tags aren't content; compare the rest.
const norm = (h) => h.replace(/<!--[\s\S]*?-->/g, '').replace(/>\s+</g, '><').trim();

// 1. Nothing wider than the screen, at every width.
for (const width of WIDTHS) {
  const c = await ctx({ viewport: { width, height: 900 } });
  const page = await c.newPage();
  await page.goto(URL_, { waitUntil: 'networkidle' });
  const wide = await page.evaluate(() => {
    document.documentElement.style.overflowX = 'visible';
    document.body.style.overflowX = 'visible';
    const W = document.documentElement.clientWidth;
    const out = [];
    for (const el of document.querySelectorAll('body *')) {
      const cs = getComputedStyle(el);
      if (cs.position === 'fixed' || cs.display === 'none' || cs.visibility === 'hidden') continue;
      // screen-reader-only text is 1px and clipped on purpose
      if (cs.clip === 'rect(0px, 0px, 0px, 0px)' || cs.clipPath === 'inset(50%)') continue;
      if (el.closest('dialog:not([open])')) continue;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      // Only the right edge: off-screen-left is how skip links hide until focused.
      if (r.right > W + 1) {
        // report the innermost offender, not every ancestor of it
        if (![...el.children].some((k) => k.getBoundingClientRect().right > W + 1)) {
          const id = el.id ? '#' + el.id : '';
          const cls = el.className && typeof el.className === 'string'
            ? '.' + el.className.trim().split(/\s+/).join('.') : '';
          out.push(`${el.tagName.toLowerCase()}${id}${cls} spans ${Math.round(r.left)}..${Math.round(r.right)}px` +
                   ` "${(el.textContent || '').trim().slice(0, 40)}"`);
        }
      }
    }
    return out;
  });
  for (const w of wide.slice(0, 8)) fail(`${width}px: wider than the screen: ${w}`);
  await c.close();
}

// 2. With JavaScript off, the dates are there.
const noJs = await ctx({ javaScriptEnabled: false, viewport: { width: 390, height: 900 } });
const p1 = await noJs.newPage();
await p1.goto(URL_);
const baked = await p1.$eval('#shows-list', (el) => el.innerHTML);
if (/Loading dates/.test(baked)) fail('no-JS: the dates list still says "Loading dates" - the bake did not run');
if (!/class="show"|class="shows-status"/.test(baked)) fail('no-JS: the dates list is empty');
const ld = await p1.$$eval('script[type="application/ld+json"]', (els) => els.map((e) => e.textContent));
await noJs.close();

// 3. The script draws exactly what the bake wrote.
const js = await ctx({ viewport: { width: 390, height: 900 } });
const p2 = await js.newPage();
const errors = [];
p2.on('pageerror', (e) => errors.push(e.message));
const logs = [];
p2.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); else logs.push(m.text()); });
await p2.goto(URL_, { waitUntil: 'networkidle' });
const drawn = await p2.$eval('#shows-list', (el) => el.innerHTML);
// Proof the script actually ran: it signs the console on load.
if (!logs.some((t) => t.startsWith('Jazz Circuit Riders'))) fail('the page script did not run');
if (norm(drawn) !== norm(baked)) {
  const a = norm(baked), b = norm(drawn);
  let i = 0; while (i < a.length && a[i] === b[i]) i++;
  fail(`bake and script disagree at character ${i}:\n    baked:  ...${a.slice(Math.max(0, i - 40), i + 60)}\n    script: ...${b.slice(Math.max(0, i - 40), i + 60)}`);
}
for (const e of errors) fail(`browser error on load: ${e.slice(0, 160)}`);
await js.close();

// 4. Event data: valid JSON, one MusicEvent per public upcoming date.
const shows = JSON.parse(readFileSync(join(site, 'shows.json'), 'utf8'));
let events = [];
for (const text of ld) {
  try {
    const d = JSON.parse(text);
    for (const g of d['@graph'] || [d]) if (g['@type'] === 'MusicEvent') events.push(g);
  } catch (e) { fail('structured data is not valid JSON: ' + e.message); }
}
const rows = (baked.match(/<li class="show">/g) || []).length;
const priv = (baked.match(/<span class="show-venue">Private/gi) || []).length;
if (events.length !== rows - priv) fail(`Event data: ${events.length} MusicEvent(s) for ${rows - priv} public date(s)`);
for (const ev of events) {
  for (const k of ['name', 'startDate', 'location']) if (!ev[k]) fail(`Event data: ${ev.name || '?'} has no ${k}`);
}

await browser.close();
server.close();

if (fails.length) {
  for (const f of fails) console.log('  FAIL  layout: ' + f);
  console.log(`\n${fails.length} layout failure(s) - do not deploy`);
  process.exit(1);
}
console.log(`Layout checks passed: ${WIDTHS.join(', ')}px, no-JS dates, bake = script, ${events.length} event(s)`);
