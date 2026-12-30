// Records the README's 3D scenes. From the project root, after ./setup.sh:
//   node docs/readme/render/render.mjs laptop gates
// Needs Google Chrome; set CHROME to its path if it isn't in the usual macOS place.
import { execFileSync, spawn } from 'node:child_process'
import { createServer } from 'node:http'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { extname, join, normalize } from 'node:path'

const root = join(import.meta.dirname, '../../..'), FRAMES = +(process.env.FRAMES || 84), SECONDS = 7
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.webp': 'image/webp' }
const server = createServer((q, r) => { try { const p = normalize(decodeURIComponent(new URL(q.url, 'http://x').pathname)); r.setHeader('Content-Type', types[extname(p)] || 'application/octet-stream'); r.end(readFileSync(join(root, p))) } catch { r.statusCode = 404; r.end() } }).listen(0, '127.0.0.1')
await new Promise((r) => server.once('listening', r))

async function record(scene) {
  const dir = mkdtempSync(join(tmpdir(), 'aegis-scene-'))
  const chrome = spawn(process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${dir}/profile`, '--no-first-run', '--enable-unsafe-swiftshader', 'about:blank'])
  const port = await new Promise((r) => { let s = ''; chrome.stderr.on('data', (d) => { const m = (s += d).match(/127\.0\.0\.1:(\d+)/); if (m) r(m[1]) }) })
  const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page')
  const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r))
  let id = 0; const waiting = new Map(); ws.onmessage = ({ data }) => { const m = JSON.parse(data); waiting.get(m.id)?.(m.result) }
  const send = (method, params) => new Promise((r) => { waiting.set(++id, r); ws.send(JSON.stringify({ id, method, params })) })
  const js = async (expression) => (await send('Runtime.evaluate', { expression, returnByValue: true })).result.value
  await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/docs/readme/render/scenes.html?scene=${scene}&still` })
  for (let i = 0; !(await js('window.ready')); i++) { if (i > 150) throw Error(`${scene} did not load`); await new Promise((r) => setTimeout(r, 100)) }
  for (let i = 0; i < FRAMES; i++) writeFileSync(`${dir}/${String(i).padStart(3, '0')}.png`, Buffer.from((await js(`shot(${i / FRAMES})`)).split(',')[1], 'base64'))
  chrome.kill()
  execFileSync(join(root, 'backend/venv/bin/python'), ['-c', `
import sys; from glob import glob; from PIL import Image
f = [Image.open(p).convert('RGBA') for p in sorted(glob(sys.argv[1] + '/*.png'))]
f[0].save(sys.argv[2], save_all=True, append_images=f[1:], duration=round(${SECONDS * 1000} / len(f)), loop=0, quality=62, alpha_quality=95, method=4, minimize_size=False)`, dir, join(import.meta.dirname, `../${scene}.webp`)])
  await new Promise((r) => (chrome.exitCode !== null || chrome.signalCode ? r() : chrome.once('exit', r)))
  rmSync(dir, { recursive: true, force: true, maxRetries: 5 })
  console.log(`${scene}.webp`)
}
await Promise.all(process.argv.slice(2).map(record))
server.close()
