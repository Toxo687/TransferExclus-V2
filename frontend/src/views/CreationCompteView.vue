<script setup>
import { ref } from 'vue'
import { useRouter, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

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
            showToast("Compte créé avec succès. Connectez-vous maintenant.", 'success')
            router.push('/connexion')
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
        <div class="card card-yellow" style="max-width: 450px; width: 100%;">
            <div class="card-title" style="justify-content: center; margin-bottom: 22px;">
                <div class="icon icon-yellow">
                    <UiIcon name="user" :size="20" />
                </div>
                <h2>Créer un compte</h2>
            </div>

            <div v-if="errorMessage" style="color: #E35050; background: rgba(227, 80, 80, 0.08); padding: 12px 14px; border: 1px solid rgba(227, 80, 80, 0.32); border-radius: 10px; margin-bottom: 20px; text-align: center; font-weight: 600; font-size: 0.88rem;">
                {{ errorMessage }}
            </div>

            <form @submit.prevent="inscrireUtilisateur" style="display: flex; flex-direction: column; gap: 15px;">
                <input v-model="pseudo" type="text" placeholder="Pseudo DJ" class="input-field yellow-focus" required>
                <input v-model="email" type="email" placeholder="Adresse email" class="input-field yellow-focus" required>
                <input v-model="motDePasse" type="password" placeholder="Mot de passe (min. 6 caractères)" class="input-field yellow-focus" required>
                <input v-model="confirmation" type="password" placeholder="Confirmez le mot de passe" class="input-field yellow-focus" required>

                <button type="submit" class="btn btn-yellow" :disabled="isSubmitting">
                    <span>{{ isSubmitting ? 'Création en cours...' : 'Rejoindre TransferExclus' }}</span>
                    <UiIcon name="arrow-right" :size="16" />
                </button>
            </form>

            <div style="text-align: center; margin-top: 28px; display: flex; flex-direction: column; gap: 12px;">
                <RouterLink to="/connexion" style="color: #98a09c; text-decoration: none; font-size: 0.9rem;">
                    Déjà inscrit ? <span style="color: #F4C457; font-weight: 700;">Se connecter</span>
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
