<script setup>
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()

const mode = ref('code')
const etapeCode = ref(1)

const email = ref('')
const codeSixChiffres = ref('')
const cleSecours = ref('')
const nouveauMdp = ref('')
const confirmMdp = ref('')
const infoEnvoi = ref('')
const isSubmitting = ref(false)

const demanderCode = async () => {
    if (!email.value) return
    isSubmitting.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/mot-de-passe-oublie/demander', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email: email.value })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Erreur lors de la demande.", 'error')
        } else {
            infoEnvoi.value = data.message
            etapeCode.value = 2
            showToast("Code de sécurité généré.", 'info')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSubmitting.value = false
    }
}

const validerParCode = async () => {
    if (nouveauMdp.value !== confirmMdp.value) {
        showToast("Les mots de passe ne correspondent pas.", 'warning')
        return
    }
    isSubmitting.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/mot-de-passe-oublie/confirmer-code', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                email: email.value,
                code: codeSixChiffres.value,
                nouveau_mot_de_passe: nouveauMdp.value
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Code invalide ou expiré.", 'error')
        } else {
            showToast("Mot de passe réinitialisé.", 'success')
            router.push('/connexion')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSubmitting.value = false
    }
}

const validerParCleSecours = async () => {
    if (nouveauMdp.value !== confirmMdp.value) {
        showToast("Les mots de passe ne correspondent pas.", 'warning')
        return
    }
    isSubmitting.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/mot-de-passe-oublie/confirmer-cle', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                email: email.value,
                cle_secours: cleSecours.value,
                nouveau_mot_de_passe: nouveauMdp.value
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Clé de Secours ou email incorrect.", 'error')
        } else {
            showToast("Mot de passe réinitialisé.", 'success')
            router.push('/connexion')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSubmitting.value = false
    }
}
</script>

<template>
    <div class="page-shell" style="display: flex; flex-direction: column; align-items: center; justify-content: center;">
        <div class="card card-yellow" style="max-width: 480px; width: 100%;">
            <div class="card-title" style="justify-content: center; margin-bottom: 18px;">
                <div class="icon icon-yellow">
                    <UiIcon name="key" :size="20" />
                </div>
                <h2>Récupération de compte</h2>
            </div>

            <div style="display: flex; gap: 8px; margin-bottom: 24px;">
                <button
                    type="button"
                    @click="mode = 'code'"
                    class="btn"
                    :class="mode === 'code' ? 'btn-yellow' : 'btn-ghost'"
                    style="flex: 1; padding: 10px !important; font-size: 0.84rem !important;"
                >
                    <UiIcon name="mail" :size="15" />
                    <span>Code 6 chiffres</span>
                </button>
                <button
                    type="button"
                    @click="mode = 'cle'"
                    class="btn"
                    :class="mode === 'cle' ? 'btn-green' : 'btn-ghost'"
                    style="flex: 1; padding: 10px !important; font-size: 0.84rem !important;"
                >
                    <UiIcon name="key" :size="15" />
                    <span>Clé de Secours</span>
                </button>
            </div>

            <template v-if="mode === 'code'">
                <form v-if="etapeCode === 1" @submit.prevent="demanderCode" style="display: flex; flex-direction: column; gap: 15px;">
                    <p style="font-size: 0.9rem; color: #98a09c;">
                        Saisissez l'adresse email de votre compte pour générer un code temporaire valable 15 minutes.
                    </p>
                    <input v-model="email" type="email" placeholder="Votre adresse email" class="input-field yellow-focus" required>
                    <button type="submit" class="btn btn-yellow" :disabled="isSubmitting">
                        <span>{{ isSubmitting ? 'Envoi en cours...' : 'Recevoir mon code' }}</span>
                    </button>
                </form>

                <form v-else @submit.prevent="validerParCode" style="display: flex; flex-direction: column; gap: 14px;">
                    <div v-if="infoEnvoi" style="background: rgba(244, 196, 87, 0.08); border: 1px solid rgba(244, 196, 87, 0.25); color: #F4C457; padding: 12px 14px; border-radius: 10px; font-size: 0.84rem; line-height: 1.5;">
                        {{ infoEnvoi }}
                    </div>
                    <input v-model="email" type="email" placeholder="Votre adresse email" class="input-field yellow-focus" required>
                    <input v-model="codeSixChiffres" type="text" maxlength="6" placeholder="Code à 6 chiffres" class="input-field yellow-focus mono" style="letter-spacing: 0.2em; text-align: center; font-weight: 700;" required>
                    <input v-model="nouveauMdp" type="password" placeholder="Nouveau mot de passe (min. 6 car.)" class="input-field yellow-focus" required>
                    <input v-model="confirmMdp" type="password" placeholder="Confirmez le nouveau mot de passe" class="input-field yellow-focus" required>
                    <button type="submit" class="btn btn-yellow" :disabled="isSubmitting">
                        <span>{{ isSubmitting ? 'Validation...' : 'Réinitialiser mon mot de passe' }}</span>
                    </button>
                    <button type="button" @click="etapeCode = 1" style="background: none; border: none; color: #98a09c; cursor: pointer; font-size: 0.84rem; font-family: inherit;">
                        Demander un nouveau code
                    </button>
                </form>
            </template>

            <template v-else>
                <form @submit.prevent="validerParCleSecours" style="display: flex; flex-direction: column; gap: 14px;">
                    <p style="font-size: 0.9rem; color: #98a09c;">
                        Saisissez la Clé de Secours générée depuis les paramètres de votre compte (<code style="color: #50E380;">DJ-XXXX-XXXX</code>).
                    </p>
                    <input v-model="email" type="email" placeholder="Votre adresse email" class="input-field green-focus" required>
                    <input v-model="cleSecours" type="text" placeholder="DJ-XXXX-XXXX" class="input-field green-focus mono" style="text-transform: uppercase;" required>
                    <input v-model="nouveauMdp" type="password" placeholder="Nouveau mot de passe (min. 6 car.)" class="input-field green-focus" required>
                    <input v-model="confirmMdp" type="password" placeholder="Confirmez le nouveau mot de passe" class="input-field green-focus" required>
                    <button type="submit" class="btn btn-green" :disabled="isSubmitting">
                        <span>{{ isSubmitting ? 'Vérification...' : 'Débloquer mon compte' }}</span>
                    </button>
                </form>
            </template>

            <div style="text-align: center; margin-top: 26px;">
                <RouterLink to="/connexion" class="back-link">
                    <UiIcon name="arrow-left" :size="15" />
                    <span>Retour à la connexion</span>
                </RouterLink>
            </div>
        </div>
    </div>
</template>
