// Contrôles qualité du projet : npm run lint | npm test | npm run check (lint + tests + build)
import { spawnSync } from 'node:child_process'
import path from 'node:path'

import { BACKEND_DIR, FRONTEND_DIR, ROOT_DIR, VENV_PYTHON, ensureSetup, isWin } from './setup.mjs'

const mode = process.argv[2] || 'all'
ensureSetup()

const npm = isWin ? 'npm.cmd' : 'npm'
const etapes = {
  lint: [
    ['ruff (backend)', VENV_PYTHON, ['-m', 'ruff', 'check', 'src', 'tests'], BACKEND_DIR],
    ['ruff format (backend)', VENV_PYTHON, ['-m', 'ruff', 'format', '--check', 'src', 'tests'], BACKEND_DIR],
    ['oxlint + eslint (frontend)', npm, ['run', 'lint:check'], FRONTEND_DIR],
  ],
  test: [
    ['MySQL de test', 'docker', ['compose', '-f', path.join(ROOT_DIR, 'docker-compose.dev.yml'), 'up', '-d', '--wait'], ROOT_DIR],
    ['pytest (backend)', VENV_PYTHON, ['-m', 'pytest'], BACKEND_DIR],
  ],
  build: [['vite build (frontend)', npm, ['run', 'build'], FRONTEND_DIR]],
  // Audit de sécurité : dépendances (pip-audit, npm audit hors outils de dev) + analyse statique (bandit)
  audit: [
    ['pip-audit (dépendances Python)', VENV_PYTHON, ['-m', 'pip_audit', '-r', 'requirements/prod.txt', '--progress-spinner', 'off'], BACKEND_DIR],
    ['bandit (analyse statique backend)', VENV_PYTHON, ['-m', 'bandit', '-r', 'src', '-ll', '-q'], BACKEND_DIR],
    ['npm audit (dépendances frontend de production)', npm, ['audit', '--omit=dev'], FRONTEND_DIR],
  ],
}
etapes.all = [...etapes.lint, ...etapes.test, ...etapes.build, ...etapes.audit]

if (!etapes[mode]) {
  console.error(`Mode inconnu : ${mode} (lint | test | build | audit | all)`)
  process.exit(1)
}
if (mode === 'test' && process.env.TEST_DATABASE_URL) etapes.test.shift()

for (const [nom, cmd, args, cwd] of etapes[mode]) {
  console.log(`\n\x1b[36m▶ ${nom}\x1b[0m`)
  // npm.cmd exige un shell sous Windows : commande passée en une chaîne (arguments constants, sans saisie)
  const viaShell = isWin && cmd === npm
  const res = viaShell
    ? spawnSync([cmd, ...args].join(' '), { cwd, stdio: 'inherit', shell: true })
    : spawnSync(cmd, args, { cwd, stdio: 'inherit' })
  if (res.status !== 0) {
    console.error(`\x1b[31m✖ ${nom} a échoué\x1b[0m`)
    process.exit(res.status || 1)
  }
}
console.log('\n\x1b[32m✔ Tout est vert.\x1b[0m')
