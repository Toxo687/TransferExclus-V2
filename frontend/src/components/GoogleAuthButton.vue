<script setup>
import { ref, onMounted, nextTick, watch } from 'vue'
import { useRouter, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'
import { currentTheme } from '../utils/theme'
import UiIcon from './UiIcon.vue'

const props = defineProps({
  mode: {
    type: String,
    default: 'connexion', // 'connexion' | 'inscription'
  },
  codeLivraison: {
    type: String,
    default: '',
  },
  codeTransfert: {
    type: String,
    default: '',
  },
  codeParrainage: {
    type: String,
    default: '',
  },
})

const router = useRouter()

const googleActive = ref(false)
const googleClientId = ref('')
const gsiContainerRef = ref(null)
const isLoadingGoogle = ref(false)
const configNoteVisible = ref(false)

// Étape de finalisation si c'est une 1ère connexion Google (choix du pseudo DJ + CGU)
const etapeFinalisation = ref(false)
const pendingCredential = ref('')
const googleEmail = ref('')
const pseudoChoisi = ref('')
const demandeArtiste = ref(false)
const lienReseauArtiste = ref('')
const accepteCgu = ref(false)
const erreurFinalisation = ref('')

function chargerScriptGoogleGsi() {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) {
      resolve()
      return
    }
    const existant = document.querySelector('script[data-google-gsi="1"]')
    if (existant) {
      existant.addEventListener('load', () => resolve(), { once: true })
      existant.addEventListener('error', () => reject(new Error('Échec chargement Google Sign-In')), { once: true })
      return
    }
    const script = document.createElement('script')
    script.src = 'https://accounts.google.com/gsi/client'
    script.async = true
    script.defer = true
    script.dataset.googleGsi = '1'
    script.onload = () => resolve()
    script.onerror = () => reject(new Error('Impossible de charger Google Sign-In'))
    document.head.appendChild(script)
  })
}

async function finaliserSessionConnectee(data) {
  localStorage.setItem('token', data.access_token)
  localStorage.setItem('pseudo', data.pseudo)
  sessionStorage.removeItem('guest_token')
  sessionStorage.removeItem('guest_pseudo')

  if (props.codeLivraison) {
    try {
      const resClaim = await fetch(`/api/livraisons/${encodeURIComponent(props.codeLivraison)}/reclamer`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${data.access_token}` },
      })
      const claimData = await resClaim.json().catch(() => ({}))
      if (resClaim.ok) {
        showToast(
          claimData.message || 'Livraison rangée en mode Privé dans votre bibliothèque.',
          'success',
          5000
        )
      } else if (claimData.detail) {
        showToast(claimData.detail, 'warning')
      }
    } catch (e) {
      // Redirection vers bibliothèque
    }
    localStorage.removeItem('parrain_code')
    router.push('/bibliotheque')
    return
  }

  if (props.codeTransfert) {
    try {
      const resClaim = await fetch(`/api/transferts/${encodeURIComponent(props.codeTransfert)}/reclamer`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${data.access_token}` },
      })
      const claimData = await resClaim.json().catch(() => ({}))
      if (resClaim.ok) {
        showToast(
          claimData.message || 'Morceau ajouté en mode Privé dans votre bibliothèque.',
          'success',
          5000
        )
      } else if (claimData.detail) {
        showToast(claimData.detail, 'warning')
      }
    } catch (e) {
      // Redirection vers bibliothèque
    }
    localStorage.removeItem('parrain_code')
    router.push('/bibliotheque')
    return
  }

  const codeAmiEnAttente = props.codeParrainage || localStorage.getItem('parrain_code') || ''
  localStorage.removeItem('parrain_code')

  if (data.nouveau_compte) {
    showToast(`Bienvenue sur TrackDeck, ${data.pseudo} !`, 'success', 4000)
    router.push('/bibliotheque')
    return
  }

  if (codeAmiEnAttente) {
    showToast(`Bienvenue, ${data.pseudo}.`, 'success')
    router.push(`/ami/${encodeURIComponent(codeAmiEnAttente)}`)
    return
  }

  showToast(`Bienvenue, ${data.pseudo}.`, 'success')
  router.push(data.est_artiste ? '/espace-artiste' : '/bibliotheque')
}

async function surCredentialGoogle(response) {
  const credential = response?.credential
  if (!credential) {
    showToast('Authentification Google annulée.', 'info')
    return
  }

  isLoadingGoogle.value = true
  erreurFinalisation.value = ''
  try {
    const codeRef = (props.codeParrainage || localStorage.getItem('parrain_code') || '').trim() || null
    const res = await fetch('/api/utilisateurs/google', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        credential,
        code_parrainage: codeRef,
      }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) {
      showToast(data.detail || 'Impossible de vous connecter avec Google.', 'error')
      return
    }

    if (data.besoin_finalisation) {
      pendingCredential.value = credential
      googleEmail.value = data.email || ''
      pseudoChoisi.value = data.pseudo_suggere || ''
      accepteCgu.value = false
      demandeArtiste.value = false
      lienReseauArtiste.value = ''
      etapeFinalisation.value = true
      return
    }

    await finaliserSessionConnectee(data)
  } catch (e) {
    showToast('Impossible de joindre le serveur.', 'error')
  } finally {
    isLoadingGoogle.value = false
  }
}

async function validerFinalisationGoogle() {
  erreurFinalisation.value = ''
  if (!pseudoChoisi.value.trim()) {
    erreurFinalisation.value = 'Veuillez choisir un pseudo DJ.'
    return
  }
  if (!accepteCgu.value) {
    erreurFinalisation.value = 'Vous devez accepter les CGU et la Politique de confidentialité.'
    return
  }

  isLoadingGoogle.value = true
  try {
    const codeRef = (props.codeParrainage || localStorage.getItem('parrain_code') || '').trim() || null
    const res = await fetch('/api/utilisateurs/google', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        credential: pendingCredential.value,
        pseudo_choisi: pseudoChoisi.value.trim(),
        accepte_cgu: true,
        demande_artiste: demandeArtiste.value,
        lien_reseau_artiste: demandeArtiste.value ? lienReseauArtiste.value.trim() || null : null,
        code_parrainage: codeRef,
      }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) {
      erreurFinalisation.value = data.detail || 'Impossible de finaliser votre inscription Google.'
      return
    }
    etapeFinalisation.value = false
    await finaliserSessionConnectee(data)
  } catch (e) {
    erreurFinalisation.value = 'Impossible de joindre le serveur.'
  } finally {
    isLoadingGoogle.value = false
  }
}

function annulerFinalisation() {
  etapeFinalisation.value = false
  pendingCredential.value = ''
  erreurFinalisation.value = ''
}

function clicBoutonNonConfigure() {
  configNoteVisible.value = !configNoteVisible.value
}

function renderGoogleButton() {
  if (!window.google?.accounts?.id || !gsiContainerRef.value) return
  gsiContainerRef.value.innerHTML = ''
  const largeur = Math.min(360, Math.max(260, gsiContainerRef.value.clientWidth || 320))
  window.google.accounts.id.renderButton(gsiContainerRef.value, {
    type: 'standard',
    theme: currentTheme.value === 'dark' ? 'filled_black' : 'outline',
    size: 'large',
    shape: 'pill',
    text: props.mode === 'inscription' ? 'signup_with' : 'continue_with',
    locale: 'fr',
    width: largeur,
  })
}

watch(currentTheme, () => {
  if (googleActive.value && !etapeFinalisation.value) {
    renderGoogleButton()
  }
})

onMounted(async () => {
  try {
    const res = await fetch('/api/utilisateurs/config-oauth')
    if (!res.ok) return
    const cfg = await res.json()
    googleActive.value = !!cfg.google_active
    googleClientId.value = cfg.google_client_id || ''

    if (googleActive.value && googleClientId.value) {
      await chargerScriptGoogleGsi()
      await nextTick()
      if (window.google?.accounts?.id && gsiContainerRef.value) {
        window.google.accounts.id.initialize({
          client_id: googleClientId.value,
          callback: surCredentialGoogle,
          ux_mode: 'popup',
        })
        renderGoogleButton()
      }
    }
  } catch (e) {
    // Hors ligne ou bloqué par un bloqueur de traceurs
  }
})
</script>

<template>
  <div class="google-auth-wrapper">
    <!-- ÉTAPE DE FINALISATION POUR UN NOUVEAU COMPTE GOOGLE -->
    <div v-if="etapeFinalisation" class="google-finalize-box">
      <div class="google-finalize-head">
        <span class="google-verified-pill">
          <UiIcon name="check" :size="12" />
          <span>Google vérifié · {{ googleEmail }}</span>
        </span>
        <button type="button" class="finalize-cancel-btn" @click="annulerFinalisation" aria-label="Annuler">
          <UiIcon name="x" :size="14" />
        </button>
      </div>

      <h3 class="google-finalize-title">Choisissez votre pseudo DJ</h3>
      <p class="google-finalize-sub">
        Dernière étape : ce pseudo apparaîtra dans vos salles d'échange et auprès de vos amis.
      </p>

      <div v-if="erreurFinalisation" class="google-finalize-error">
        {{ erreurFinalisation }}
      </div>

      <form @submit.prevent="validerFinalisationGoogle" style="display: flex; flex-direction: column; gap: 11px;">
        <input
          v-model="pseudoChoisi"
          type="text"
          maxlength="35"
          placeholder="Votre pseudo DJ ou Nom d'artiste"
          class="input-field yellow-focus"
          required
        />

        <label class="google-check-line">
          <input v-model="demandeArtiste" type="checkbox" style="width: 17px; height: 17px; accent-color: var(--accent-coral);" />
          <span>Je suis artiste / producteur (demande de badge officiel)</span>
        </label>

        <input
          v-if="demandeArtiste"
          v-model="lienReseauArtiste"
          type="text"
          placeholder="Lien Instagram, TikTok ou YouTube (facultatif)"
          class="input-field yellow-focus"
        />

        <label class="google-check-line">
          <input v-model="accepteCgu" type="checkbox" style="width: 17px; height: 17px; accent-color: var(--accent-lagoon);" required />
          <span>
            J'accepte les
            <RouterLink to="/cgu" target="_blank" style="color: var(--accent-coral); text-decoration: underline;">CGU</RouterLink>
            et la
            <RouterLink to="/confidentialite" target="_blank" style="color: var(--accent-lagoon); text-decoration: underline;">Politique de confidentialité</RouterLink>
          </span>
        </label>

        <button type="submit" class="btn btn-primary" :disabled="isLoadingGoogle || !accepteCgu || !pseudoChoisi.trim()">
          <span>{{ isLoadingGoogle ? 'Création du compte...' : 'Finaliser avec Google' }}</span>
          <UiIcon name="arrow-right" :size="15" />
        </button>
      </form>
    </div>

    <!-- BOUTON CONTINUER AVEC GOOGLE -->
    <template v-else>
      <div v-if="googleActive" class="gsi-btn-host">
        <div ref="gsiContainerRef" class="gsi-mount-point"></div>
        <div v-if="isLoadingGoogle" class="gsi-loading-caption">Vérification de votre compte Google...</div>
      </div>

      <!-- Bouton d'attente propre tant que GOOGLE_CLIENT_ID n'est pas renseigné dans backend/.env -->
      <div v-else>
        <button type="button" class="google-fallback-btn" @click="clicBoutonNonConfigure">
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
            <path fill="#EA4335" d="M12 5.04c1.94 0 3.51.68 4.75 1.81l3.51-3.51C18.08 1.32 15.27 0 12 0 7.31 0 3.25 2.69 1.28 6.61l4.08 3.17C6.34 6.95 8.95 5.04 12 5.04z" />
            <path fill="#4285F4" d="M23.49 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.47c-.29 1.48-1.14 2.73-2.4 3.58l3.72 2.89c2.17-2 3.7-4.95 3.7-8.71z" />
            <path fill="#FBBC05" d="M5.36 14.22a7.17 7.17 0 0 1 0-4.44L1.28 6.61a11.98 11.98 0 0 0 0 10.78l4.08-3.17z" />
            <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.72-2.89c-1.08.72-2.45 1.16-4.21 1.16-3.05 0-5.66-1.91-6.64-4.74l-4.08 3.17C3.25 21.31 7.31 24 12 24z" />
          </svg>
          <span>Continuer avec Google</span>
        </button>

        <div v-if="configNoteVisible" class="google-setup-hint">
          La connexion avec Google est temporairement indisponible. Utilisez votre adresse email ci-dessous.
        </div>
      </div>

      <div class="auth-or-divider">
        <span>ou par email</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.google-auth-wrapper {
  margin-bottom: 16px;
}

.gsi-btn-host {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.gsi-mount-point {
  width: 100%;
  min-height: 44px;
  display: flex;
  justify-content: center;
}

.gsi-loading-caption {
  font-size: 0.79rem;
  color: var(--accent-coral);
  font-weight: 700;
}

.google-fallback-btn {
  width: 100%;
  min-height: 46px;
  padding: 11px 16px;
  border-radius: 999px;
  border: 1px solid var(--border-strong);
  background: var(--bg-surface);
  color: var(--text-primary);
  font-family: inherit;
  font-size: 0.9rem;
  font-weight: 700;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}

.google-fallback-btn:hover {
  background: var(--bg-deep);
  border-color: var(--accent-mango-ink);
}

.google-setup-hint {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--accent-mango-soft);
  border: 1px solid var(--accent-mango-border);
  color: var(--accent-mango-ink);
  font-size: 0.79rem;
  line-height: 1.5;
}

.auth-or-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  color: var(--text-muted);
  font-size: 0.78rem;
  font-weight: 600;
}

.auth-or-divider::before,
.auth-or-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--border-subtle);
}

.google-finalize-box {
  padding: 18px;
  border-radius: 16px;
  background: var(--accent-lagoon-soft);
  border: 1px solid var(--accent-lagoon-border);
}

.google-finalize-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.google-verified-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.75rem;
  font-weight: 700;
  color: var(--accent-lagoon-ink);
  word-break: break-all;
}

.finalize-cancel-btn {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  border: 1px solid var(--accent-lagoon-border);
  background: var(--bg-surface);
  color: var(--text-secondary);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.google-finalize-title {
  font-size: 1.05rem;
  margin: 0 0 4px 0;
  color: var(--text-primary);
}

.google-finalize-sub {
  font-size: 0.81rem;
  color: var(--text-secondary);
  margin: 0 0 12px 0;
}

.google-finalize-error {
  padding: 9px 11px;
  border-radius: 10px;
  background: var(--accent-danger-soft);
  border: 1px solid var(--accent-danger-border);
  color: var(--accent-danger-ink);
  font-size: 0.81rem;
  font-weight: 600;
  margin-bottom: 10px;
}

.google-check-line {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  font-size: 0.81rem;
  color: var(--text-secondary);
  cursor: pointer;
  line-height: 1.45;
}
</style>
