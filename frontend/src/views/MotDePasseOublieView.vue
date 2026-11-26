<script setup>
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast } from '../utils/toast'

const router = useRouter()

const mode = ref('code') // 'code' | 'cle'
const etapeCode = ref(1) // 1: demander code, 2: saisir code + nouveau mdp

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
            showToast("Code de sécurité généré !", 'info')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur FastAPI.", 'error')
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
            showToast(data.message || "Mot de passe réinitialisé !", 'success')
            router.push('/connexion')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur FastAPI.", 'error')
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
            showToast(data.message || "Mot de passe réinitialisé !", 'success')
            router.push('/connexion')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur FastAPI.", 'error')
    } finally {
        isSubmitting.value = false
    }
}
</script>

<template>
    <div class="page-shell" style="display: flex; flex-direction: column; align-items: center; justify-content: center;">
        <div class="card card-yellow" style="max-width: 500px; width: 100%;">
            <div class="card-title" style="justify-content: center; margin-bottom: 15px;">
                <div class="icon icon-yellow">🔑</div>
                <h2>Mot de passe oublié</h2>
            </div>

            <!-- CHOIX DU MODE DE RÉCUPÉRATION -->
            <div style="display: flex; gap: 8px; margin-bottom: 22px;">
                <button
                    type="button"
                    @click="mode = 'code'"
                    class="btn"
                    :class="mode === 'code' ? 'btn-yellow' : ''"
                    style="flex: 1; padding: 10px !important; font-size: 0.85rem !important;"
                    :style="mode !== 'code' ? 'background: rgba(255,255,255,0.08) !important; color: white !important;' : ''"
                >
                    📩 Code 6 chiffres
                </button>
                <button
                    type="button"
                    @click="mode = 'cle'"
                    class="btn"
                    :class="mode === 'cle' ? 'btn-green' : ''"
                    style="flex: 1; padding: 10px !important; font-size: 0.85rem !important;"
                    :style="mode !== 'cle' ? 'background: rgba(255,255,255,0.08) !important; color: white !important;' : ''"
                >
                    🛡️ Clé de Secours DJ
                </button>
            </div>

            <!-- MODE 1 : CODE À 6 CHIFFRES (EMAIL / CONSOLE) -->
            <template v-if="mode === 'code'">
                <form v-if="etapeCode === 1" @submit.prevent="demanderCode" style="display: flex; flex-direction: column; gap: 15px;">
                    <p style="font-size: 0.9rem; color: #a3a8a5; line-height: 1.5;">
                        Entrez l'adresse email de votre compte pour recevoir un code temporaire à 6 chiffres (valable 15 minutes).
                    </p>
                    <input v-model="email" type="email" placeholder="Votre adresse email" class="input-field yellow-focus" required>
                    <button type="submit" class="btn btn-yellow" :disabled="isSubmitting">
                        {{ isSubmitting ? 'Envoi en cours...' : 'Recevoir mon code de réinitialisation' }}
                    </button>
                </form>

                <form v-else @submit.prevent="validerParCode" style="display: flex; flex-direction: column; gap: 14px;">
                    <div v-if="infoEnvoi" style="background: rgba(244, 196, 87, 0.1); border: 1px solid rgba(244, 196, 87, 0.35); color: #F4C457; padding: 12px; border-radius: 8px; font-size: 0.85rem; line-height: 1.45;">
                        {{ infoEnvoi }}
                    </div>
                    <input v-model="email" type="email" placeholder="Votre adresse email" class="input-field yellow-focus" required>
                    <input v-model="codeSixChiffres" type="text" maxlength="6" placeholder="Code à 6 chiffres (ex : 482910)" class="input-field yellow-focus" style="letter-spacing: 3px; text-align: center; font-weight: bold;" required>
                    <input v-model="nouveauMdp" type="password" placeholder="Nouveau mot de passe (min. 6 car.)" class="input-field yellow-focus" required>
                    <input v-model="confirmMdp" type="password" placeholder="Confirmez le nouveau mot de passe" class="input-field yellow-focus" required>
                    <button type="submit" class="btn btn-yellow" :disabled="isSubmitting">
                        {{ isSubmitting ? 'Validation...' : 'Réinitialiser mon mot de passe' }}
                    </button>
                    <button type="button" @click="etapeCode = 1" style="background: none; border: none; color: #a3a8a5; cursor: pointer; font-size: 0.85rem;">
                        Renvoyer un autre code
                    </button>
                </form>
            </template>

            <!-- MODE 2 : CLÉ DE SECOURS DJ -->
            <template v-else>
                <form @submit.prevent="validerParCleSecours" style="display: flex; flex-direction: column; gap: 14px;">
                    <p style="font-size: 0.9rem; color: #a3a8a5; line-height: 1.5;">
                        Utilisez la Clé de Secours générée dans vos paramètres de compte (<code style="color: #50E380;">DJ-XXXX-XXXX</code>).
                    </p>
                    <input v-model="email" type="email" placeholder="Votre adresse email" class="input-field green-focus" required>
                    <input v-model="cleSecours" type="text" placeholder="Ex. : DJ-8K4M-9P2X" class="input-field green-focus" style="text-transform: uppercase; font-family: monospace;" required>
                    <input v-model="nouveauMdp" type="password" placeholder="Nouveau mot de passe (min. 6 car.)" class="input-field green-focus" required>
                    <input v-model="confirmMdp" type="password" placeholder="Confirmez le nouveau mot de passe" class="input-field green-focus" required>
                    <button type="submit" class="btn btn-green" :disabled="isSubmitting">
                        {{ isSubmitting ? 'Vérification...' : 'Débloquer avec ma Clé de Secours' }}
                    </button>
                </form>
            </template>

            <div style="text-align: center; margin-top: 24px; display: flex; flex-direction: column; gap: 10px;">
                <RouterLink to="/connexion" style="color: white; text-decoration: none; font-size: 0.9rem;">⬅️ Retour à la connexion</RouterLink>
            </div>
        </div>
    </div>
</template>
