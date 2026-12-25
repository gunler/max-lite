// Writes installation/motor.txt: what the stick maker fetches to put the engine for the Jetson
// on a stick, and what must come out of it. Only needed when IMAGE in gemensamt.sh is changed.
//   node scripts/lista-motor.mjs FOLDER    (motor/jetson on a stick made with "max-lite sticka")
//
//   blob|SHA|BYTES|manifests or blobs    in the order: manifest, config, layers
//   fil|NAME|SHA|BYTES                   is somewhere in the layers, whatever it is called there
import { createHash } from 'node:crypto'
import { createReadStream, createWriteStream, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { Readable } from 'node:stream'
import { pipeline } from 'node:stream/promises'
import { fileURLToPath } from 'node:url'
import { createGunzip } from 'node:zlib'

const root = dirname(dirname(fileURLToPath(import.meta.url)))
const cache = join(root, 'hamtat', 'motor')
const engine = process.argv[2]
const [, repository, digest] = readFileSync(join(root, 'installation/gemensamt.sh'), 'utf8')
  .match(/^IMAGE=ghcr\.io\/(\S+)@sha256:([0-9a-f]{64})$/m)

async function sum(stream) {
  const hash = createHash('sha256')
  for await (const part of stream) hash.update(part)
  return hash.digest('hex')
}

const { token } = await (await fetch(`https://ghcr.io/token?scope=repository:${repository}:pull`)).json()
async function get(sha, kind) {
  const file = join(cache, sha)
  if (!existsSync(file)) {
    const headers = { Authorization: `Bearer ${token}`, Accept: 'application/vnd.docker.distribution.manifest.v2+json' }
    const answer = await fetch(`https://ghcr.io/v2/${repository}/${kind}/sha256:${sha}`, { headers })
    if (!answer.ok) throw new Error(`${sha}: ${answer.status}`)
    await pipeline(Readable.fromWeb(answer.body), createWriteStream(`${file}.del`))
    if (await sum(createReadStream(`${file}.del`)) !== sha) throw new Error(`${sha}: fel kontrollsumma`)
    renameSync(`${file}.del`, file)
  }
  return `blob|${sha}|${statSync(file).size}|${kind}`
}

/** The checksum of every file in a layer that is as large as one we want. */
async function look(file, sizes, found) {
  let rest = Buffer.alloc(0), left = 0, pad = 0, hash = null
  for await (let part of createReadStream(file).pipe(createGunzip())) {
    part = rest.length ? Buffer.concat([rest, part]) : part
    let at = 0
    while (at < part.length) {
      if (left) {
        const n = Math.min(left, part.length - at)
        if (hash) hash.update(part.subarray(at, at + n))
        at += n
        left -= n
        if (!left && hash) { found.add(hash.digest('hex')); hash = null }
      } else if (pad) {
        const n = Math.min(pad, part.length - at)
        at += n
        pad -= n
      } else {
        if (part.length - at < 512) break
        const size = parseInt(part.toString('latin1', at + 124, at + 136), 8) || 0
        const plain = part[at + 156] === 0x30 || part[at + 156] === 0
        at += 512
        left = size
        pad = (512 - (size % 512)) % 512
        hash = plain && sizes.has(size) ? createHash('sha256') : null
      }
    }
    rest = part.subarray(at)
  }
}

mkdirSync(cache, { recursive: true })
const lines = [await get(digest, 'manifests')]
const manifest = JSON.parse(readFileSync(join(cache, digest), 'utf8'))
const layers = manifest.layers.map((x) => x.digest.slice(7))
lines.push(await get(manifest.config.digest.slice(7), 'blobs'), ...(await Promise.all(layers.map((x) => get(x, 'blobs')))))

const files = await Promise.all(readdirSync(engine).filter((x) => x !== 'version.txt').sort().map(async (name) => {
  const file = join(engine, name)
  return { name, sha: await sum(createReadStream(file)), bytes: statSync(file).size }
}))
const found = new Set(), sizes = new Set(files.map((x) => x.bytes))
await Promise.all(layers.map((x) => look(join(cache, x), sizes, found)))
const missing = files.filter((x) => !found.has(x.sha))
if (missing.length) throw new Error(`Finns inte i bilden: ${missing.map((x) => x.name).join(', ')}`)
writeFileSync(join(root, 'installation/motor.txt'), [...lines, ...files.map((x) => `fil|${x.name}|${x.sha}|${x.bytes}`)].join('\n') + '\n')
console.log(`Klart: ${layers.length} lager, ${files.length} filer.`)
