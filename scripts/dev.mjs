import { spawn, spawnSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const ROOT_DIR = path.resolve(path.dirname(__filename), '..')
const BACKEND_DIR = path.join(ROOT_DIR, 'backend')
const FRONTEND_DIR = path.join(ROOT_DIR, 'frontend')

const isWin = process.platform === 'win32'

function resolvePythonBin() {
  const candidates = isWin
    ? [
        path.join(BACKEND_DIR, 'venv', 'Scripts', 'python.exe'),
        path.join(ROOT_DIR, '.venv', 'Scripts', 'python.exe'),
      ]
    : [
        path.join(BACKEND_DIR, 'venv', 'bin', 'python'),
        path.join(ROOT_DIR, '.venv', 'bin', 'python'),
      ]

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate
    }
  }
  return isWin ? 'python' : 'python3'
}

const pythonBin = resolvePythonBin()
const viteBin = path.join(FRONTEND_DIR, 'node_modules', 'vite', 'bin', 'vite.js')

if (!fs.existsSync(viteBin)) {
  console.error('[ERREUR] Vite introuvable dans frontend/node_modules. Lancez d’abord : npm --prefix frontend install')
  process.exit(1)
}

const C_RESET = '\x1b[0m'
const C_API = '\x1b[38;5;214m' // Orange solaire
const C_WEB = '\x1b[38;5;43m'  // Turquoise lagon
const C_DIM = '\x1b[90m'

console.log(`\n${C_API}============================================================${C_RESET}`)
console.log(`  TransferExclus V2 — Démarrage unifié (Backend + Frontend)`)
console.log(`  API FastAPI : http://localhost:8000`)
console.log(`  Site Web    : http://localhost:5173`)
console.log(`  Appuyez sur Ctrl + C pour tout arrêter proprement.`)
console.log(`${C_API}============================================================${C_RESET}\n`)

function pipeLines(stream, label, color) {
  let buffer = ''
  stream.on('data', (chunk) => {
    buffer += chunk.toString()
    const lines = buffer.split(/\r?\n/)
    buffer = lines.pop() ?? ''
    for (const line of lines) {
      if (line.trim().length > 0) {
        process.stdout.write(`${color}[${label}]${C_RESET} ${line}\n`)
      }
    }
  })
  stream.on('end', () => {
    if (buffer.trim().length > 0) {
      process.stdout.write(`${color}[${label}]${C_RESET} ${buffer}\n`)
    }
  })
}

const children = []
let shuttingDown = false

const apiProc = spawn(
  pythonBin,
  ['-m', 'uvicorn', 'main:app', '--reload', '--host', '0.0.0.0', '--port', '8000'],
  {
    cwd: BACKEND_DIR,
    env: { ...process.env, PYTHONUNBUFFERED: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
  }
)
children.push(apiProc)
pipeLines(apiProc.stdout, 'BACKEND', C_API)
pipeLines(apiProc.stderr, 'BACKEND', C_API)

const webProc = spawn(
  process.execPath,
  [viteBin],
  {
    cwd: FRONTEND_DIR,
    env: { ...process.env, FORCE_COLOR: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
  }
)
children.push(webProc)
pipeLines(webProc.stdout, 'FRONTEND', C_WEB)
pipeLines(webProc.stderr, 'FRONTEND', C_WEB)

function stopAll(exitCode = 0) {
  if (shuttingDown) return
  shuttingDown = true
  console.log(`\n${C_DIM}Arrêt de TransferExclus (Backend + Frontend)...${C_RESET}`)

  for (const proc of children) {
    if (!proc || proc.killed || !proc.pid) continue
    try {
      if (isWin) {
        spawnSync('taskkill', ['/PID', String(proc.pid), '/T', '/F'], { stdio: 'ignore' })
      } else {
        proc.kill('SIGTERM')
      }
    } catch {
      // Déjà arrêté
    }
  }
  process.exit(exitCode)
}

process.on('SIGINT', () => stopAll(0))
process.on('SIGTERM', () => stopAll(0))

apiProc.on('exit', (code) => {
  if (!shuttingDown && code !== 0 && code !== null) {
    console.error(`${C_API}[BACKEND]${C_RESET} Arrêt inattendu (code ${code}).`)
    stopAll(code)
  }
})

webProc.on('exit', (code) => {
  if (!shuttingDown && code !== 0 && code !== null) {
    console.error(`${C_WEB}[FRONTEND]${C_RESET} Arrêt inattendu (code ${code}).`)
    stopAll(code)
  }
})
