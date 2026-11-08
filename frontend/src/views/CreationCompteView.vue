<script setup>
import { ref } from 'vue'
import { useRouter, RouterLink } from 'vue-router'

const router = useRouter()

// Variables liées aux champs du formulaire
const pseudo = ref('')
const email = ref('')
const motDePasse = ref('')
const confirmation = ref('')

// Gestion des messages et du chargement
const errorMessage = ref('')
const successMessage = ref('')
const isSubmitting = ref(false)

const inscrireUtilisateur = async () => {
    // 1. Réinitialiser les messages
    errorMessage.value = ''
    successMessage.value = ''

    // 2. Vérification côté frontend
    if (motDePasse.value !== confirmation.value) {
        errorMessage.value = "Les mots de passe ne correspondent pas."
        return
    }

    isSubmitting.value = true

    try {
        // 3. L'appel HTTP vers ton API FastAPI
        const response = await fetch('http://localhost:8000/api/utilisateurs/inscription', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            // On convertit nos variables Vue.js au format JSON attendu par Pydantic
            body: JSON.stringify({
                pseudo: pseudo.value,
                email: email.value,
                mot_de_passe: motDePasse.value
            })
        })

        const data = await response.json()

        // 4. Gestion de la réponse du serveur
        if (!response.ok) {
            // Si FastAPI renvoie une erreur 400 (ex: pseudo déjà pris)
            errorMessage.value = data.detail || "Une erreur est survenue lors de l'inscription."
        } else {
            // Succès 200 !
            successMessage.value = "Compte créé avec succès ! Redirection..."
            
            // On attend 2 secondes pour que l'utilisateur lise le message, puis on redirige
            setTimeout(() => {
                router.push('/connexion')
            }, 2000)
        }
    } catch (error) {
        errorMessage.value = "Impossible de contacter le serveur. Le backend est-il allumé ?"
    } finally {
        isSubmitting.value = false
    }
}
</script>

<template>
    <div style="min-height: 100vh; padding: 20px; display: flex; flex-direction: column; align-items: center; justify-content: center;">
        <div class="card card-yellow" style="max-width: 450px; width: 100%;">
            <div class="card-title" style="justify-content: center; margin-bottom: 20px;">
                <div class="icon icon-yellow">👤</div>
                <h2>Créer un compte</h2>
            </div>
            
            <!-- Affichage dynamique des alertes -->
            <div v-if="errorMessage" style="color: #E35050; background: rgba(227, 80, 80, 0.1); padding: 12px; border: 1px solid #E35050; border-radius: 8px; margin-bottom: 20px; text-align: center; font-weight: bold;">
                {{ errorMessage }}
            </div>
            <div v-if="successMessage" style="color: #50E380; background: rgba(80, 227, 128, 0.1); padding: 12px; border: 1px solid #50E380; border-radius: 8px; margin-bottom: 20px; text-align: center; font-weight: bold;">
                ✅ {{ successMessage }}
            </div>

            <!-- Formulaire réactif (le @submit.prevent bloque le rechargement de la page) -->
            <form @submit.prevent="inscrireUtilisateur" style="display: flex; flex-direction: column; gap: 15px;">
                <input v-model="pseudo" type="text" placeholder="Pseudo (Ex: Toxo687)" class="input-field yellow-focus" required>
                <input v-model="email" type="email" placeholder="Adresse email" class="input-field yellow-focus" required>
                <input v-model="motDePasse" type="password" placeholder="Mot de passe secret" class="input-field yellow-focus" required>
                <input v-model="confirmation" type="password" placeholder="Confirmez le mot de passe" class="input-field yellow-focus" required>

                <button type="submit" class="btn btn-yellow" :disabled="isSubmitting" :style="isSubmitting ? 'opacity: 0.7; cursor: wait;' : ''">
                    {{ isSubmitting ? 'Création en cours...' : 'Rejoindre TransferExclus' }}
                </button>
            </form>
            
            <div style="text-align: center; margin-top: 25px;">
                <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-size: 0.9rem;">⬅️ Retour à l'accueil</RouterLink>
            </div>
        </div>
    </div>
</template>