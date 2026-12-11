<script setup>
import { ref, computed } from 'vue'
import { useRouter, useRoute, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import GoogleAuthButton from '../components/GoogleAuthButton.vue'

const router = useRouter()
const route = useRoute()

const email = ref('')
const motDePasse = ref('')
const errorMessage = ref('')
const isSubmitting = ref(false)

const codeLivraison = computed(() => (route.query.livraison ? String(route.query.livraison) : ''))
const codeTransfert = computed(() => (route.query.transfert ? String(route.query.transfert) : ''))

const seConnecter = async () => {
    errorMessage.value = ''
    isSubmitting.value = true

    try {
        const response = await fetch('/api/utilisateurs/connexion', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                email: email.value,
                mot_de_passe: motDePasse.value
            })
        })

        const data = await response.json().catch(() => ({}))

        if (!response.ok) {
            errorMessage.value = data.detail || "Erreur de connexion."
            showToast(errorMessage.value, 'error')
        } else {
            localStorage.setItem('token', data.access_token)
            localStorage.setItem('pseudo', data.pseudo)
            sessionStorage.removeItem('guest_token')
            sessionStorage.removeItem('guest_pseudo')

            if (codeLivraison.value) {
                try {
                    const resClaim = await fetch(`/api/livraisons/${encodeURIComponent(codeLivraison.value)}/reclamer`, {
                        method: 'POST',
                        headers: { 'Authorization': `Bearer ${data.access_token}` }
                    })
                    const claimData = await resClaim.json().catch(() => ({}))
                    if (resClaim.ok) {
                        showToast(claimData.message || "Livraison rangée en mode Privé dans votre bibliothèque.", 'success', 5000)
                    } else if (claimData.detail) {
                        showToast(claimData.detail, 'warning')
                    }
                } catch (e) {
                    // Redirection vers bibliothèque dans tous les cas
                }
                router.push('/bibliotheque')
                return
            }

            if (codeTransfert.value) {
                try {
                    const resClaim = await fetch(`/api/transferts/${encodeURIComponent(codeTransfert.value)}/reclamer`, {
                        method: 'POST',
                        headers: { 'Authorization': `Bearer ${data.access_token}` }
                    })
                    const claimData = await resClaim.json().catch(() => ({}))
                    if (resClaim.ok) {
                        showToast(claimData.message || "Morceau ajouté à votre bibliothèque.", 'success', 5000)
                    } else if (claimData.detail) {
                        showToast(claimData.detail, 'warning')
                    }
                } catch (e) {
                    // Redirection vers bibliothèque
                }
                router.push('/bibliotheque')
                return
            }

            const codeAmiEnAttente = localStorage.getItem('parrain_code')
            if (codeAmiEnAttente) {
                localStorage.removeItem('parrain_code')
                showToast(`Bienvenue, ${data.pseudo}.`, 'success')
                router.push(`/ami/${encodeURIComponent(codeAmiEnAttente)}`)
                return
            }

            showToast(`Bienvenue, ${data.pseudo}.`, 'success')
            router.push(data.est_artiste ? '/espace-artiste' : '/bibliotheque')
        }
    } catch (error) {
        errorMessage.value = "Impossible de contacter le serveur."
        showToast(errorMessage.value, 'error')
    } finally {
        isSubmitting.value = false
    }
}
</script>

<template>
    <div class="page-shell" style="display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: calc(100dvh - 80px);">
        <div style="width: 100%; max-width: 400px;">
            <RouterLink to="/" style="display: inline-flex; align-items: center; gap: 10px; text-decoration: none; margin-bottom: 26px;">
                <span style="width: 32px; height: 32px; border-radius: 10px; background: var(--accent-coral); color: #FFFFFF; display: inline-flex; align-items: center; justify-content: center;">
                    <UiIcon name="logo" :size="16" />
                </span>
                <span style="color: var(--text-primary); font-weight: 800; font-size: 1.04rem; font-family: 'Bricolage Grotesque', sans-serif;">TrackDeck</span>
            </RouterLink>

            <div class="card">
                <h1 style="font-size: 1.45rem; margin-bottom: 6px;">Se connecter</h1>
                <p style="margin-bottom: 20px; font-size: 0.88rem;">Accédez à votre bibliothèque et vos recherches.</p>

            <div
                v-if="codeLivraison || codeTransfert"
                style="background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); color: var(--accent-lagoon-ink); border-radius: 12px; padding: 12px 14px; margin-bottom: 18px; font-size: 0.85rem; line-height: 1.5;"
            >
                Connectez-vous pour ajouter automatiquement ce morceau en mode <strong>Privé</strong> dans votre bibliothèque.
            </div>

            <div v-if="errorMessage" style="color: var(--accent-danger-ink); background: var(--accent-danger-soft); padding: 12px 14px; border: 1px solid var(--accent-danger-border); border-radius: 12px; margin-bottom: 20px; text-align: center; font-weight: 600; font-size: 0.88rem;">
                {{ errorMessage }}
            </div>

            <GoogleAuthButton mode="connexion" :code-livraison="codeLivraison" :code-transfert="codeTransfert" />

            <form @submit.prevent="seConnecter" style="display: flex; flex-direction: column; gap: 15px;">
                <input v-model="email" type="email" placeholder="Adresse email" class="input-field green-focus" required>
                <input v-model="motDePasse" type="password" placeholder="Mot de passe" class="input-field green-focus" required>

                <div style="text-align: right; margin-top: -4px;">
                    <RouterLink to="/mot-de-passe-oublie" style="color: var(--accent-coral); text-decoration: none; font-size: 0.84rem; font-weight: 700;">
                        Mot de passe oublié ?
                    </RouterLink>
                </div>

                <button type="submit" class="btn btn-green" :disabled="isSubmitting">
                    <span>{{ isSubmitting ? 'Vérification...' : 'Accéder à mon espace' }}</span>
                    <UiIcon name="arrow-right" :size="16" />
                </button>
            </form>

                <div style="text-align: center; margin-top: 22px;">
                    <RouterLink :to="codeLivraison ? `/creation-compte?livraison=${encodeURIComponent(codeLivraison)}` : (codeTransfert ? `/creation-compte?transfert=${encodeURIComponent(codeTransfert)}` : '/creation-compte')" style="color: var(--text-secondary); text-decoration: none; font-size: 0.86rem;">
                        Pas encore de compte ? <span style="color: var(--text-primary); font-weight: 600;">S'inscrire</span>
                    </RouterLink>
                </div>
            </div>
        </div>
    </div>
</template>
