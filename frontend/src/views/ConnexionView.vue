<script setup>
import { ref } from 'vue'
import { useRouter, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'

const router = useRouter()

const email = ref('')
const motDePasse = ref('')
const errorMessage = ref('')
const isSubmitting = ref(false)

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

            showToast(`Bon retour, ${data.pseudo} !`, 'success')
            router.push('/bibliotheque')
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
            <div class="card-title" style="justify-content: center; margin-bottom: 20px;">
                <div class="icon icon-green">🔐</div>
                <h2>Connexion</h2>
            </div>

            <div v-if="errorMessage" style="color: #E35050; background: rgba(227, 80, 80, 0.1); padding: 12px; border: 1px solid #E35050; border-radius: 8px; margin-bottom: 20px; text-align: center; font-weight: bold;">
                {{ errorMessage }}
            </div>

            <form @submit.prevent="seConnecter" style="display: flex; flex-direction: column; gap: 15px;">
                <input v-model="email" type="email" placeholder="Adresse email" class="input-field green-focus" required>
                <input v-model="motDePasse" type="password" placeholder="Mot de passe" class="input-field green-focus" required>

                <div style="text-align: right; margin-top: -6px;">
                    <RouterLink to="/mot-de-passe-oublie" style="color: #F4C457; text-decoration: none; font-size: 0.85rem;">
                        Mot de passe oublié ?
                    </RouterLink>
                </div>

                <button type="submit" class="btn btn-green" :disabled="isSubmitting" :style="isSubmitting ? 'opacity: 0.7; cursor: wait;' : ''">
                    {{ isSubmitting ? 'Vérification...' : 'Accéder à mon espace' }}
                </button>
            </form>

            <div style="text-align: center; margin-top: 25px; display: flex; flex-direction: column; gap: 10px;">
                <RouterLink to="/creation-compte" style="color: white; text-decoration: none; font-size: 0.9rem;">Pas encore de compte ? <span style="color: #50E380; font-weight: bold;">S'inscrire</span></RouterLink>
                <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-size: 0.9rem;">⬅️ Retour à l'accueil</RouterLink>
            </div>
        </div>
    </div>
</template>
