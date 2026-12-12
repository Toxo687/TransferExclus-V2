// Installation / mise à jour de l'environnement de développement TrackDeck.
//   npm run setup        (appelé aussi automatiquement par `npm run dev`)
// Idempotent : ne réinstalle les dépendances que si requirements/*.txt ou package-lock.json ont changé.
import { spawnSync } from 'node:child_process'
import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

export const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
export const BACKEND_DIR = path.join(ROOT_DIR, 'backend')
export const FRONTEND_DIR = path.join(ROOT_DIR, 'frontend')
export const isWin = process.platform === 'win32'
export const VENV_PYTHON = isWin
  ? path.join(BACKEND_DIR, 'venv', 'Scripts', 'python.exe')
  : path.join(BACKEND_DIR, 'venv', 'bin', 'python')

const PYTHON_MIN = [3, 11]

const log = (msg) => console.log(`\x1b[36m[setup]\x1b[0m ${msg}`)
const warn = (msg) => console.warn(`\x1b[33m[setup] ATTENTION :\x1b[0m ${msg}`)
const fail = (msg) => {
  console.error(`\x1b[31m[setup] ERREUR :\x1b[0m ${msg}`)
  process.exit(1)
}

function run(cmd, args, opts = {}) {
  // Avec shell (npm.cmd sous Windows) : commande en une chaîne, arguments constants uniquement
  const res = opts.shell
    ? spawnSync([cmd, ...args].join(' '), { stdio: 'inherit', ...opts })
    : spawnSync(cmd, args, { stdio: 'inherit', ...opts })
  if (res.error) fail(`${cmd} introuvable (${res.error.message})`)
  if (res.status !== 0) fail(`échec de : ${cmd} ${args.join(' ')}`)
}

function disponible(cmd, args = ['--version']) {
  const res = spawnSync(cmd, args, { stdio: 'ignore', shell: false })
  return !res.error && res.status === 0
}

function empreinte(fichiers) {
  const h = crypto.createHash('sha256')
  for (const f of fichiers) h.update(fs.existsSync(f) ? fs.readFileSync(f) : '')
  return h.digest('hex')
}

function trouverPython() {
  const candidats = isWin
    ? [['py', ['-3']], ['python', []], ['python3', []]]
    : [['python3', []], ['python', []]]
  for (const [cmd, pre] of candidats) {
    const res = spawnSync(cmd, [...pre, '-c', 'import sys; print("%d.%d" % sys.version_info[:2])'], {
      encoding: 'utf8',
    })
    if (res.error || res.status !== 0) continue
    const [maj, min] = res.stdout.trim().split('.').map(Number)
    if (maj > PYTHON_MIN[0] || (maj === PYTHON_MIN[0] && min >= PYTHON_MIN[1])) return [cmd, pre]
  }
  return fail(`Python >= ${PYTHON_MIN.join('.')} est requis (https://www.python.org/downloads/).`)
}

function preparerBackend() {
  if (!fs.existsSync(VENV_PYTHON)) {
    const [cmd, pre] = trouverPython()
    log('Création de l’environnement Python backend/venv…')
    run(cmd, [...pre, '-m', 'venv', 'venv'], { cwd: BACKEND_DIR })
  }
  const reqDir = path.join(BACKEND_DIR, 'requirements')
  const hash = empreinte(fs.readdirSync(reqDir).sort().map((f) => path.join(reqDir, f)))
  const marqueur = path.join(BACKEND_DIR, 'venv', '.trackdeck-requirements')
  if (!fs.existsSync(marqueur) || fs.readFileSync(marqueur, 'utf8') !== hash) {
    log('Installation des dépendances Python (requirements/dev.txt)…')
    run(VENV_PYTHON, ['-m', 'pip', 'install', '--disable-pip-version-check', '-q', '--upgrade', 'pip'], {
      cwd: BACKEND_DIR,
    })
    run(VENV_PYTHON, ['-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', 'requirements/dev.txt'], {
      cwd: BACKEND_DIR,
    })
    fs.writeFileSync(marqueur, hash)
  }

  const envFile = path.join(BACKEND_DIR, '.env')
  if (!fs.existsSync(envFile)) {
    fs.copyFileSync(path.join(BACKEND_DIR, '.env.example'), envFile)
    log('backend/.env créé depuis backend/.env.example (MySQL Docker de développement).')
  }
}

function preparerFrontend() {
  const lock = path.join(FRONTEND_DIR, 'package-lock.json')
  const hash = empreinte([lock, path.join(FRONTEND_DIR, 'package.json')])
  const marqueur = path.join(FRONTEND_DIR, 'node_modules', '.trackdeck-lock')
  if (!fs.existsSync(marqueur) || fs.readFileSync(marqueur, 'utf8') !== hash) {
    log('Installation des dépendances frontend (npm ci)…')
    run(isWin ? 'npm.cmd' : 'npm', ['ci', '--no-audit', '--no-fund'], { cwd: FRONTEND_DIR, shell: isWin })
    fs.writeFileSync(marqueur, hash)
  }
}

function verifierOutils() {
  if (!disponible('ffmpeg', ['-version'])) {
    warn('ffmpeg introuvable : aperçus audio, analyse TikTok et veille YouTube indisponibles (https://ffmpeg.org).')
  }
}

export function ensureSetup() {
  const [maj] = process.versions.node.split('.').map(Number)
  if (maj < 22) fail(`Node.js >= 22 requis (version actuelle : ${process.versions.node}).`)
  preparerBackend()
  preparerFrontend()
  verifierOutils()
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  ensureSetup()
  log('Environnement prêt. Lancez : npm run dev')
}
