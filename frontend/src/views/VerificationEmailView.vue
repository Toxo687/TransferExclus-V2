<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'
import { ouvrirSession } from '../utils/session'
import UiIcon from '../components/UiIcon.vue'

const DELAI_RENVOI_SECONDES = 60

const router = useRouter()
const route = useRoute()

const email = ref(route.query.email ? String(route.query.email) : '')
const code = ref('')
const errorMessage = ref('')
const isSubmitting = ref(false)
const isResending = ref(false)
const attenteRenvoi = ref(DELAI_RENVOI_SECONDES)
let minuteur = null

const codeLivraison = computed(() => (route.query.livraison ? String(route.query.livraison) : ''))
const codeTransfert = computed(() => (route.query.transfert ? String(route.query.transfert) : ''))
const codeComplet = computed(() => /^\d{6}$/.test(code.value))

const demarrerAttente = () => {
    attenteRenvoi.value = DELAI_RENVOI_SECONDES
    clearInterval(minuteur)
    minuteur = setInterval(() => {
        attenteRenvoi.value -= 1
        if (attenteRenvoi.value <= 0) clearInterval(minuteur)
    }, 1000)
}

onMounted(demarrerAttente)
onUnmounted(() => clearInterval(minuteur))

const nettoyerSaisie = () => {
    code.value = code.value.replace(/\D/g, '').slice(0, 6)
}

const confirmer = async () => {
    errorMessage.value = ''
    if (!codeComplet.value) {
        errorMessage.value = 'Le code de confirmation contient 6 chiffres.'
        return
    }
    isSubmitting.value = true
    try {
        const response = await fetch('/api/utilisateurs/verifier-email', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email: email.value, code: code.value }),
        })
        const data = await response.json().catch(() => ({}))
        if (!response.ok) {
            errorMessage.value = data.detail || 'Code de confirmation invalide.'
            showToast(errorMessage.value, 'error')
            return
        }
        showToast('Adresse email confirmée : votre compte est activé.', 'success')
        await ouvrirSession(data, router, { codeLivraison: codeLivraison.value, codeTransfert: codeTransfert.value })
    } catch {
        errorMessage.value = 'Impossible de contacter le serveur.'
        showToast(errorMessage.value, 'error')
    } finally {
        isSubmitting.value = false
    }
}

const renvoyerCode = async () => {
    if (attenteRenvoi.value > 0 || !email.value) return
    errorMessage.value = ''
    isResending.value = true
    try {
        const response = await fetch('/api/utilisateurs/verifier-email/renvoyer', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email: email.value }),
        })
        const data = await response.json().catch(() => ({}))
        if (!response.ok) {
            showToast(data.detail || "Impossible d'envoyer un nouveau code.", 'error')
            return
        }
        code.value = ''
        showToast('Un nouveau code vient de vous être envoyé.', 'success')
        demarrerAttente()
    } catch {
        showToast('Impossible de contacter le serveur.', 'error')
    } finally {
        isResending.value = false
    }
}
</script>

<template>
    <div class="page-shell" style="display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: calc(100dvh - 80px);">
        <div class="card" style="max-width: 420px; width: 100%;">
            <div style="width: 44px; height: 44px; border-radius: 14px; background: var(--accent-lagoon-soft); color: var(--accent-lagoon-ink); display: inline-flex; align-items: center; justify-content: center; margin-bottom: 14px;">
                <UiIcon name="mail" :size="20" />
            </div>
            <h1 style="font-size: 1.4rem; margin-bottom: 6px;">Confirmez votre email</h1>
            <p style="margin-bottom: 18px; font-size: 0.88rem; line-height: 1.55;">
                <template v-if="email">
                    Nous avons envoyé un code à 6 chiffres à <strong style="color: var(--text-primary);">{{ email }}</strong>.
                </template>
                <template v-else>Saisissez l'adresse email de votre compte et le code reçu.</template>
                Il est valable 30 minutes. Pensez à vérifier vos courriers indésirables.
            </p>

            <div v-if="errorMessage" style="color: var(--accent-danger-ink); background: var(--accent-danger-soft); padding: 12px 14px; border: 1px solid var(--accent-danger-border); border-radius: 12px; margin-bottom: 16px; text-align: center; font-weight: 600; font-size: 0.86rem;">
                {{ errorMessage }}
            </div>

            <form @submit.prevent="confirmer" style="display: flex; flex-direction: column; gap: 14px;">
                <input
                    v-if="!route.query.email"
                    v-model="email"
                    type="email"
                    placeholder="Votre adresse email"
                    class="input-field green-focus"
                    autocomplete="email"
                    required
                >
                <input
                    v-model="code"
                    @input="nettoyerSaisie"
                    type="text"
                    inputmode="numeric"
                    autocomplete="one-time-code"
                    maxlength="6"
                    placeholder="Code à 6 chiffres"
                    aria-label="Code de confirmation à 6 chiffres"
                    class="input-field green-focus mono"
                    style="letter-spacing: 0.3em; text-align: center; font-weight: 700; font-size: 1.15rem;"
                    required
                >
                <button type="submit" class="btn btn-green" :disabled="isSubmitting || !codeComplet">
                    <span>{{ isSubmitting ? 'Vérification...' : 'Activer mon compte' }}</span>
                    <UiIcon name="arrow-right" :size="16" />
                </button>
            </form>

            <div style="text-align: center; margin-top: 18px; font-size: 0.85rem; color: var(--text-secondary);">
                Pas reçu ?
                <button
                    type="button"
                    @click="renvoyerCode"
                    :disabled="attenteRenvoi > 0 || isResending || !email"
                    style="background: none; border: none; padding: 0; font: inherit; font-weight: 700; cursor: pointer; color: var(--accent-coral);"
                    :style="attenteRenvoi > 0 || isResending ? 'color: var(--text-tertiary, var(--text-secondary)); cursor: default;' : ''"
                >
                    {{ attenteRenvoi > 0 ? `Renvoyer le code (${attenteRenvoi} s)` : (isResending ? 'Envoi...' : 'Renvoyer le code') }}
                </button>
            </div>

            <div style="text-align: center; margin-top: 22px;">
                <RouterLink to="/connexion" class="back-link">
                    <UiIcon name="arrow-left" :size="15" />
                    <span>Retour à la connexion</span>
                </RouterLink>
            </div>
        </div>
    </div>
</template>
