<script setup>
import { ref } from 'vue'
import { useRouter, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'

const router = useRouter()

const pseudo = ref('')
const email = ref('')
const motDePasse = ref('')
const confirmation = ref('')

const errorMessage = ref('')
const isSubmitting = ref(false)

const inscrireUtilisateur = async () => {
    errorMessage.value = ''

    if (motDePasse.value !== confirmation.value) {
        errorMessage.value = "Les mots de passe ne correspondent pas."
        showToast(errorMessage.value, 'warning')
        return
    }

    if (motDePasse.value.length < 6) {
        errorMessage.value = "Le mot de passe doit contenir au moins 6 caractères."
        showToast(errorMessage.value, 'warning')
        return
    }

    isSubmitting.value = true

    try {
        const response = await fetch('http://localhost:8000/api/utilisateurs/inscription', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                pseudo: pseudo.value,
                email: email.value,
                mot_de_passe: motDePasse.value
            })
        })

        const data = await response.json().catch(() => ({}))

        if (!response.ok) {
            errorMessage.value = data.detail || "Une erreur est survenue lors de l'inscription."
            showToast(errorMessage.value, 'error')
        } else {
            showToast("Compte créé avec succès ! Connectez-vous maintenant.", 'success')
            router.push('/connexion')
        }
    } catch (error) {
        errorMessage.value = "Impossible de contacter le serveur. Le backend est-il allumé ?"
        showToast(errorMessage.value, 'error')
    } finally {
        isSubmitting.value = false
    }
}
</script>

<template>
    <div class="page-shell" style="display: flex; flex-direction: column; align-items: center; justify-content: center;">
        <div class="card card-yellow" style="max-width: 450px; width: 100%;">
            <div class="card-title" style="justify-content: center; margin-bottom: 20px;">
                <div class="icon icon-yellow">👤</div>
                <h2>Créer un compte</h2>
            </div>

            <div v-if="errorMessage" style="color: #E35050; background: rgba(227, 80, 80, 0.1); padding: 12px; border: 1px solid #E35050; border-radius: 8px; margin-bottom: 20px; text-align: center; font-weight: bold;">
                {{ errorMessage }}
            </div>

            <form @submit.prevent="inscrireUtilisateur" style="display: flex; flex-direction: column; gap: 15px;">
                <input v-model="pseudo" type="text" placeholder="Pseudo DJ" class="input-field yellow-focus" required>
                <input v-model="email" type="email" placeholder="Adresse email" class="input-field yellow-focus" required>
                <input v-model="motDePasse" type="password" placeholder="Mot de passe secret (min. 6 car.)" class="input-field yellow-focus" required>
                <input v-model="confirmation" type="password" placeholder="Confirmez le mot de passe" class="input-field yellow-focus" required>

                <button type="submit" class="btn btn-yellow" :disabled="isSubmitting" :style="isSubmitting ? 'opacity: 0.7; cursor: wait;' : ''">
                    {{ isSubmitting ? 'Création en cours...' : 'Rejoindre TransferExclus' }}
                </button>
            </form>

            <div style="text-align: center; margin-top: 25px; display: flex; flex-direction: column; gap: 10px;">
                <RouterLink to="/connexion" style="color: white; text-decoration: none; font-size: 0.9rem;">Déjà inscrit ? <span style="color: #F4C457; font-weight: bold;">Se connecter</span></RouterLink>
                <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-size: 0.9rem;">⬅️ Retour à l'accueil</RouterLink>
            </div>
        </div>
    </div>
</template>
