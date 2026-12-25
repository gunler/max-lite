// Draws the film frame by frame with the Chromium that Playwright has installed, and adds the music.
// Start `npx vite` in frontend, `npm i --no-save playwright-core`, and point CHROMIUM at the browser. Then:
// node rendera.mjs PAGE_URL MUSIC.wav OUT.mp4 [seconds,seconds,...]   (with times: only those stills, as PNG)
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const [url, music, target, stills] = process.argv.slice(2);
const FPS = 30, WORKERS = 6;
const work = mkdtempSync(join(tmpdir(), 'max-film-'));

/** The page gets a clock of its own, so that the figure breathes and blinks in film time. */
const clock = () => {
  let now = 0, queue = [];
  performance.now = () => now;
  Math.random = () => 0.4;
  window.requestAnimationFrame = (f) => queue.push(f);
  window.cancelAnimationFrame = (id) => { queue[id - 1] = () => {}; };
  window.step = (ms) => { now = ms; const due = queue; queue = []; due.forEach((f) => f(ms)); window.frame(ms / 1000); };
};

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
async function open() {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  page.on('pageerror', (e) => { console.error(e); process.exitCode = 1; });
  await page.addInitScript(clock);
  await page.goto(url);
  await page.waitForFunction(() => window.frame);
  await page.evaluate(async () => { for (const t of [9, 13, 17.5, 21]) { window.frame(t); await Promise.all([...document.images].map((i) => i.decode())); } });
  return page;
}
if (stills) {
  const page = await open();
  for (const t of stills.split(',').map(Number)) {
    await page.evaluate((t) => { for (let k = Math.max(0, t * 30 - 30); k <= t * 30; k++) window.step(k * 1000 / 30); }, t);
    await page.screenshot({ path: `${target}-${String(t).padStart(5, '0')}.png` });
  }
} else {
  const probe = await open();
  const total = (await probe.evaluate(() => window.LENGTH)) * FPS;
  await probe.close();
  const size = Math.ceil(total / WORKERS);
  const parts = await Promise.all(Array.from({ length: WORKERS }, async (_, w) => {
    const page = await open(), file = join(work, `${w}.mp4`);
    const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-r', FPS, '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', '-threads', '2', file], { stdio: ['pipe', 'inherit', 'inherit'] });
    // Every part plays from the start, so that breathing and blinking match where the parts meet.
    await page.evaluate(([end, fps]) => { for (let k = 0; k < end; k++) window.step(k * 1000 / fps); }, [w * size, FPS]);
    for (let k = w * size; k < Math.min(total, (w + 1) * size); k++) {
      await page.evaluate((ms) => window.step(ms), k * 1000 / FPS);
      if (!ff.stdin.write(await page.screenshot({ type: 'jpeg', quality: 96 }))) await once(ff.stdin, 'drain');
    }
    ff.stdin.end();
    if ((await once(ff, 'close'))[0] !== 0) throw new Error('ffmpeg');
    return file;
  }));
  writeFileSync(join(work, 'delar.txt'), parts.map((p) => `file '${p.replaceAll('\\', '/')}'`).join('\n'));
  const join_ = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', join(work, 'delar.txt'), '-i', music, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', target], { stdio: 'inherit' });
  if ((await once(join_, 'close'))[0] !== 0) throw new Error('ffmpeg');
}
await browser.close();
