// Writes installation/motor.txt: where the engine for the Jetson is fetched, and what must come out
// of it. Only needed when ENGINE_VERSION in gemensamt.sh is changed.
//   node scripts/lista-motor.mjs
//
//   version|VERSION
//   arkiv|NAME|URL|SHA|BYTES    an official archive from llama.cpp
//   fil|NAME|SHA|BYTES          is in one of the archives. NAME is what the program asks for, for
//                               a link cannot be made on a USB stick
import { createHash } from 'node:crypto'
import { createReadStream, createWriteStream, existsSync, mkdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { Readable } from 'node:stream'
import { pipeline } from 'node:stream/promises'
import { fileURLToPath } from 'node:url'
import { createGunzip } from 'node:zlib'

const root = dirname(dirname(fileURLToPath(import.meta.url)))
const cache = join(root, 'hamtat', 'motor')
const version = readFileSync(join(root, 'installation/gemensamt.sh'), 'utf8').match(/^ENGINE_VERSION=(b\d+)$/m)[1]
const ARCHIVE = /^(cudart-)?llama-b\d+-bin-ubuntu-cuda-[\d.]+-arm64\.tar\.gz$/
// The server and what it opens. The rest are other programs. One libggml-cpu for each kind of
// processor: the right one is chosen when it starts.
const WANTED = /^(llama-server|libllama-server-impl\.so|lib(llama|llama-common|mtmd|ggml|ggml-base)\.so\.\d+|libggml-(cuda|cpu-[\w.]+)\.so|libcu(blas|blasLt|dart)\.so\.\d+|LICENSE)$/
// Part of Ubuntu on every Jetson, or of its driver.
const SYSTEM = /^(ld-linux-aarch64|lib(c|m|dl|rt|pthread|gcc_s|stdc\+\+|gomp|ssl|crypto|cuda))\.so\.\d+$/

async function sum(file) {
  const hash = createHash('sha256')
  for await (const part of createReadStream(file)) hash.update(part)
  return hash.digest('hex')
}

async function get({ name, browser_download_url: url, digest, size }) {
  const file = join(cache, name)
  if (!existsSync(file)) {
    const answer = await fetch(url)
    if (!answer.ok) throw new Error(`${name}: ${answer.status}`)
    await pipeline(Readable.fromWeb(answer.body), createWriteStream(`${file}.del`))
    renameSync(`${file}.del`, file)
  }
  const sha = await sum(file)
  if (`sha256:${sha}` !== digest || statSync(file).size !== size) throw new Error(`${name}: fel kontrollsumma`)
  return { file, line: `arkiv|${name}|${url}|${sha}|${size}` }
}

/** The libraries that an ELF file for 64 bits asks for. */
function needs(raw) {
  if (raw.toString('latin1', 0, 4) !== '\x7fELF') return []
  const u64 = (at) => Number(raw.readBigUInt64LE(at))
  const parts = Array.from({ length: raw.readUInt16LE(56) }, (_, i) => u64(32) + i * raw.readUInt16LE(54))
    .map((at) => ({ type: raw.readUInt32LE(at), offset: u64(at + 8), address: u64(at + 16), size: u64(at + 32) }))
  const place = (address) => {
    const part = parts.find((x) => x.type === 1 && address >= x.address && address < x.address + x.size)
    return address - part.address + part.offset
  }
  const dynamic = parts.find((x) => x.type === 2), names = []
  let strings = 0
  for (let at = dynamic.offset; at < dynamic.offset + dynamic.size && u64(at); at += 16) {
    if (u64(at) === 1) names.push(u64(at + 8))
    if (u64(at) === 5) strings = place(u64(at + 8))
  }
  return names.map((x) => raw.toString('latin1', strings + x, raw.indexOf(0, strings + x)))
}

/** What we want from an archive. */
async function look(file) {
  const parts = [], found = []
  for await (const part of createReadStream(file).pipe(createGunzip())) parts.push(part)
  const tar = Buffer.concat(parts)
  for (let at = 0; tar[at]; ) {
    const size = parseInt(tar.toString('latin1', at + 124, at + 136), 8) || 0
    const kind = tar.toString('latin1', at + 156, at + 157)
    const name = basename(tar.toString('latin1', at, tar.indexOf(0, at))).replace(/(\.so\.\d+)\.\d+\.\d+$/, '$1')
    const raw = tar.subarray(at + 512, at + 512 + size)
    if ((kind === '0' || kind === '\0') && WANTED.test(name))
      found.push({ name, needs: needs(raw), line: `fil|${name}|${createHash('sha256').update(raw).digest('hex')}|${size}` })
    at += 512 + Math.ceil(size / 512) * 512
  }
  return found
}

mkdirSync(cache, { recursive: true })
const release = await (await fetch(`https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/${version}`)).json()
const archives = await Promise.all(release.assets.filter((x) => ARCHIVE.test(x.name)).map(get))
if (archives.length !== 2) throw new Error(`Hittade ${archives.length} arkiv, inte 2.`)
const files = (await Promise.all(archives.map((x) => look(x.file)))).flat().sort((a, b) => (a.name < b.name ? -1 : 1))
const names = new Set(files.map((x) => x.name))
if (names.size !== files.length || !names.has('llama-server')) throw new Error('Arkiven ser inte ut som väntat.')
const missing = new Set(files.flatMap((x) => x.needs).filter((x) => !names.has(x) && !SYSTEM.test(x)))
if (missing.size) throw new Error(`Saknas: ${[...missing].join(', ')}`)
writeFileSync(join(root, 'installation/motor.txt'), [`version|${version}`, ...archives.map((x) => x.line), ...files.map((x) => x.line)].join('\n') + '\n')
console.log(`Klart: ${files.length} filer. Från Ubuntu: ${[...new Set(files.flatMap((x) => x.needs).filter((x) => !names.has(x)))].sort().join(' ')}`)
