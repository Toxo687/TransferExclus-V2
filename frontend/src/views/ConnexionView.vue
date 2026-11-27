<script setup>
import { ref, computed } from 'vue'
import { useRouter, useRoute, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const route = useRoute()

const email = ref('')
const motDePasse = ref('')
const errorMessage = ref('')
const isSubmitting = ref(false)

const codeLivraison = computed(() => (route.query.livraison ? String(route.query.livraison) : ''))

const seConnecter = async () => {
    errorMessage.value = ''
    isSubmitting.value = true

    try {
        const response = await fetch('http://localhost:8000/api/utilisateurs/connexion', {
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
                    const resClaim = await fetch(`http://localhost:8000/api/livraisons/${encodeURIComponent(codeLivraison.value)}/reclamer`, {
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
    <div class="page-shell" style="display: flex; flex-direction: column; align-items: center; justify-content: center;">
        <div class="card card-green" style="max-width: 450px; width: 100%;">
            <div class="card-title" style="justify-content: center; margin-bottom: 22px;">
                <div class="icon icon-green">
                    <UiIcon name="lock" :size="20" />
                </div>
                <h2>Connexion</h2>
            </div>

            <div
                v-if="codeLivraison"
                style="background: rgba(80, 227, 128, 0.08); border: 1px solid rgba(80, 227, 128, 0.3); color: #d8f8e3; border-radius: 10px; padding: 12px 14px; margin-bottom: 18px; font-size: 0.85rem; line-height: 1.5;"
            >
                Connectez-vous pour ranger automatiquement cette livraison certifiée en mode <strong>Privé</strong> dans votre bibliothèque.
            </div>

            <div v-if="errorMessage" style="color: #E35050; background: rgba(227, 80, 80, 0.08); padding: 12px 14px; border: 1px solid rgba(227, 80, 80, 0.32); border-radius: 10px; margin-bottom: 20px; text-align: center; font-weight: 600; font-size: 0.88rem;">
                {{ errorMessage }}
            </div>

            <form @submit.prevent="seConnecter" style="display: flex; flex-direction: column; gap: 15px;">
                <input v-model="email" type="email" placeholder="Adresse email" class="input-field green-focus" required>
                <input v-model="motDePasse" type="password" placeholder="Mot de passe" class="input-field green-focus" required>

                <div style="text-align: right; margin-top: -4px;">
                    <RouterLink to="/mot-de-passe-oublie" style="color: #F4C457; text-decoration: none; font-size: 0.84rem; font-weight: 600;">
                        Mot de passe oublié ?
                    </RouterLink>
                </div>

                <button type="submit" class="btn btn-green" :disabled="isSubmitting">
                    <span>{{ isSubmitting ? 'Vérification...' : 'Accéder à mon espace' }}</span>
                    <UiIcon name="arrow-right" :size="16" />
                </button>
            </form>

            <div style="text-align: center; margin-top: 28px; display: flex; flex-direction: column; gap: 12px;">
                <RouterLink :to="codeLivraison ? `/creation-compte?livraison=${encodeURIComponent(codeLivraison)}` : '/creation-compte'" style="color: #98a09c; text-decoration: none; font-size: 0.9rem;">
                    Pas encore de compte ? <span style="color: #50E380; font-weight: 700;">S'inscrire</span>
                </RouterLink>
                <div>
                    <RouterLink to="/" class="back-link" style="font-size: 0.86rem;">
                        <UiIcon name="arrow-left" :size="15" />
                        <span>Retour à l'accueil</span>
                    </RouterLink>
                </div>
            </div>
        </div>
    </div>
</template>
