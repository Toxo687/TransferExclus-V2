import { spawn, spawnSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'

import { BACKEND_DIR, FRONTEND_DIR, ROOT_DIR, VENV_PYTHON, ensureSetup, isWin } from './setup.mjs'

// Dépendances Python/Node + backend/.env : installés ou mis à jour si nécessaire
ensureSetup()

const pythonBin = VENV_PYTHON
const viteBin = path.join(FRONTEND_DIR, 'node_modules', 'vite', 'bin', 'vite.js')
const API_PORT = process.env.API_PORT || '8000'

// --- MySQL de développement : démarré automatiquement si backend/.env pointe vers le conteneur (port 3307)
const envContent = fs.readFileSync(path.join(BACKEND_DIR, '.env'), 'utf8')
const dbUrl = (envContent.match(/^\s*DATABASE_URL\s*=\s*(.+)$/m) || [])[1] || ''
if (/@(127\.0\.0\.1|localhost):3307\//.test(dbUrl)) {
  console.log('[INFO] Démarrage du MySQL de développement (docker-compose.dev.yml)…')
  const res = spawnSync('docker', ['compose', '-f', path.join(ROOT_DIR, 'docker-compose.dev.yml'), 'up', '-d', '--wait'], {
    stdio: 'inherit',
  })
  if (res.status !== 0) {
    console.error(
      '[ERREUR] Impossible de démarrer MySQL via Docker. Lancez Docker Desktop, ou pointez DATABASE_URL (backend/.env) vers votre propre MySQL.'
    )
    process.exit(1)
  }
}

const C_RESET = '\x1b[0m'
const C_API = '\x1b[38;5;214m' // Orange solaire
const C_WEB = '\x1b[38;5;43m'  // Turquoise lagon
const C_DIM = '\x1b[90m'

console.log(`\n${C_API}============================================================${C_RESET}`)
console.log(`  TrackDeck — Démarrage unifié (Backend + Frontend)`)
console.log(`  API FastAPI : http://localhost:${API_PORT}  (docs : /docs)`)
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
  ['-m', 'uvicorn', 'src.main:app', '--reload', '--reload-dir', 'src', '--host', process.env.API_HOST || '127.0.0.1', '--port', API_PORT],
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
    env: { ...process.env, FORCE_COLOR: '1', VITE_API_TARGET: `http://127.0.0.1:${API_PORT}` },
    stdio: ['ignore', 'pipe', 'pipe'],
  }
)
children.push(webProc)
pipeLines(webProc.stdout, 'FRONTEND', C_WEB)
pipeLines(webProc.stderr, 'FRONTEND', C_WEB)

function stopAll(exitCode = 0) {
  if (shuttingDown) return
  shuttingDown = true
  console.log(`\n${C_DIM}Arrêt de TrackDeck (Backend + Frontend)...${C_RESET}`)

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
