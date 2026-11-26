<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter, useRoute } from 'vue-router'
import { ensureAuthOrGuestToken } from '../utils/auth'
import { showToast } from '../utils/toast'

const router = useRouter()
const route = useRoute()

const codeEchange = ref('')
const codeTransfert = ref('')
const nomEchange = ref('')

const isLoggedIn = ref(false)
const pseudo = ref('')
const isAdmin = ref(false)

const errorMessage = ref('')
const showModal = ref(false)

const creerEchange = async () => {
    errorMessage.value = ''

    try {
        const tokenActif = await ensureAuthOrGuestToken()
        const response = await fetch('http://localhost:8000/api/echanges/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${tokenActif}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ nom: nomEchange.value })
        })

        if (response.ok) {
            const data = await response.json()
            router.push(`/e/${data.code}`)
        } else {
            const err = await response.json().catch(() => ({}))
            errorMessage.value = err.detail || "Erreur lors de la création de la salle."
            showToast(errorMessage.value, 'error')
        }
    } catch (error) {
        errorMessage.value = "Impossible de contacter le serveur."
        showToast(errorMessage.value, 'error')
    }
}

const rejoindreEchange = () => {
    if (codeEchange.value) {
        router.push(`/e/${codeEchange.value.trim().toUpperCase()}`)
    }
}

const chercherTransfert = () => {
    if (codeTransfert.value) {
        router.push(`/t/${codeTransfert.value.trim().toUpperCase()}`)
    }
}

const continuerInvite = async () => {
    sessionStorage.setItem('mode_invite', 'true')
    showModal.value = false
    try {
        await ensureAuthOrGuestToken()
    } catch (e) {
        // Réessaiera automatiquement à l'entrée d'une salle
    }
}

const deconnexion = () => {
    localStorage.removeItem('token')
    localStorage.removeItem('pseudo')

    isLoggedIn.value = false
    isAdmin.value = false
    pseudo.value = ''

    showToast("Vous avez été déconnecté.", 'info')
    router.push('/')
}

onMounted(async () => {
    const token = localStorage.getItem('token')
    const pseudoSauvegarde = localStorage.getItem('pseudo')

    if (token && pseudoSauvegarde) {
        isLoggedIn.value = true
        pseudo.value = pseudoSauvegarde
        if (pseudoSauvegarde.toLowerCase() === "toxo687") {
            isAdmin.value = true
        }
        // Vérification silencieuse du statut Admin réel auprès de l'API
        try {
            const res = await fetch('http://localhost:8000/api/utilisateurs/moi', {
                headers: { 'Authorization': `Bearer ${token}` }
            })
            if (res.ok) {
                const me = await res.json()
                isAdmin.value = !!me.est_admin
            }
        } catch (e) {
            // Serveur hors ligne
        }
    }

    if (route.query.erreur) {
        const erreur = route.query.erreur
        if (erreur === 'echange_invalide') {
            errorMessage.value = "🚨 Erreur : Ce code d'échange n'existe pas."
        } else if (erreur === 'salle_pleine') {
            errorMessage.value = "🚨 Erreur : Cette salle d'échange affiche déjà complet (2 participants maximum)."
        } else if (erreur === 'transfert_invalide') {
            errorMessage.value = "🚨 Erreur : Ce code de téléchargement est invalide ou introuvable."
        } else if (erreur === 'transfert_expire') {
            errorMessage.value = "⏳ Ce lien de transfert a expiré ou a atteint sa limite de téléchargements."
        } else if (erreur === 'quarantaine') {
            errorMessage.value = "🚨 Erreur : Votre compte est actuellement placé en quarantaine."
        }
        if (errorMessage.value) {
            showToast(errorMessage.value, 'error', 5000)
        }
        router.replace({ path: '/' })
    }

    const aChoisiInvite = sessionStorage.getItem('mode_invite')
    if (!isLoggedIn.value && !aChoisiInvite) {
        showModal.value = true
    }
})
</script>

<template>
    <div class="base44-theme home-wrapper">

        <!-- BARRE DE NAVIGATION RESPONSIVE -->
        <nav class="header-profile">
            <template v-if="isLoggedIn">
                <RouterLink v-if="isAdmin" to="/admin" class="profile-btn profile-btn-admin">🛡️ Admin</RouterLink>
                <RouterLink to="/bibliotheque" class="profile-btn">🎧 Profil ({{ pseudo }})</RouterLink>
                <RouterLink to="/mes-echanges" class="profile-btn">⏱️ Historique</RouterLink>
                <RouterLink to="/parametres" class="profile-btn">⚙️ Paramètres</RouterLink>
                <button @click="deconnexion" class="logout-btn">Déconnexion</button>
            </template>

            <template v-else>
                <RouterLink to="/connexion" class="profile-btn">👤 Se connecter</RouterLink>
                <RouterLink to="/creation-compte" class="profile-btn profile-btn-signup">S'inscrire</RouterLink>
            </template>
        </nav>

        <header class="main-header">
            <h1>Échangez vos musiques,<br><span class="highlight">en toute sécurité et équitablement.</span></h1>
            <p>Les deux parties importent un morceau. Aucun fichier ne se déverrouille tant que chaque personne n'a pas confirmé que c'est la bonne musique. Un extrait sécurisé de 20 secondes vous est proposé en attendant.</p>

            <div v-if="errorMessage" style="background-color: rgba(227, 80, 80, 0.08); border: 1px solid #E35050; color: #E35050; text-align: center; padding: 15px; font-weight: bold; border-radius: 8px; max-width: 950px; margin: 20px auto 0 auto;">
                {{ errorMessage }}
            </div>
        </header>

        <!-- SECTION 1 : L'ÉCHANGE SÉCURISÉ -->
        <main class="dashboard">
            <div class="card card-yellow">
                <div class="card-title">
                    <div class="icon icon-yellow">➔</div>
                    <h2>Démarrer un échange</h2>
                </div>
                <p>Importez votre fichier, puis partagez le code.</p>

                <form @submit.prevent="creerEchange" class="exchange-form">
                    <input type="text" v-model="nomEchange" placeholder="Donnez-lui un nom (optionnel)" class="input-field yellow-focus">
                    <button type="submit" class="btn btn-yellow">➔ Créer l'échange</button>
                </form>
            </div>

            <div class="card card-green">
                <div class="card-title">
                    <div class="icon icon-green">⎘</div>
                    <h2>Rejoindre un échange</h2>
                </div>
                <p>Entrez le code que quelqu'un a partagé avec vous.</p>

                <form @submit.prevent="rejoindreEchange" class="exchange-form">
                    <input type="text" v-model="codeEchange" placeholder="Ex. : C5TAHD" class="input-field green-focus" maxlength="6" style="text-transform: uppercase;" required>
                    <button type="submit" class="btn btn-green">Rejoindre l'échange</button>
                </form>
            </div>
        </main>

        <!-- SECTION 2 : LE TRANSFERT DIRECT -->
        <h2 style="text-align: center; margin-top: 55px; margin-bottom: 20px; color: white;">Transfert Simple (Direct)</h2>

        <main class="dashboard">
            <div class="card card-yellow" style="display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div class="card-title">
                        <div class="icon icon-yellow">📤</div>
                        <h3>Offrir une piste</h3>
                    </div>
                    <p>Génère un lien de téléchargement direct temporaire pour partager un morceau sans rien demander en retour.</p>
                </div>
                <RouterLink to="/transfert-simple" class="btn btn-yellow" style="display: block; text-align: center; text-decoration: none; margin-top: 20px;">Créer un lien de transfert</RouterLink>
            </div>

            <div class="card card-green">
                <div class="card-title">
                    <div class="icon icon-green">📥</div>
                    <h3>Télécharger une piste</h3>
                </div>
                <p>Tu as reçu un code secret à 8 caractères ? Rentre-le ici pour récupérer l'exclusivité.</p>

                <form @submit.prevent="chercherTransfert" class="exchange-form">
                    <input type="text" v-model="codeTransfert" placeholder="Ex. : A1B2C3D4" class="input-field green-focus" maxlength="8" style="text-transform: uppercase;" required>
                    <button type="submit" class="btn btn-green">Rechercher la piste</button>
                </form>
            </div>
        </main>

        <!-- SECTION 3 : EXPLICATIONS -->
        <section class="steps-container">
            <div class="step">
                <div class="step-icon">📁</div>
                <h3>Étape 1 : Import</h3>
                <p>Chaque partie importe le fichier audio qu'elle souhaite échanger.</p>
            </div>
            <div class="step">
                <div class="step-icon">🎧</div>
                <h3>Étape 2 : Aperçu</h3>
                <p>Écoutez un extrait serveur tronqué de 20 secondes de la piste adverse.</p>
            </div>
            <div class="step">
                <div class="step-icon">✅</div>
                <h3>Étape 3 : Confirmation</h3>
                <p>Confirmez que la piste est la bonne. Les téléchargements restent bloqués jusque-là.</p>
            </div>
            <div class="step">
                <div class="step-icon">🔓</div>
                <h3>Étape 4 : Échange</h3>
                <p>Une fois les deux confirmations validées, les fichiers complets se déverrouillent.</p>
            </div>
        </section>

        <!-- POP-UP D'ACCUEIL -->
        <div v-if="showModal" class="modal-overlay" style="display: flex;">
            <div class="modal-content">
                <h2 style="color: white; margin-bottom: 10px;">Passez au niveau supérieur</h2>
                <p style="margin-bottom: 30px; font-size: 0.9rem; color: #a3a8a5;">Connectez-vous pour débloquer votre Bibliothèque Personnelle et envoyer vos exclusivités en 1 clic.</p>

                <RouterLink to="/creation-compte" class="btn btn-yellow" style="display: block; text-decoration: none; margin-bottom: 15px; text-align: center;">
                    Créer un compte
                </RouterLink>

                <RouterLink to="/connexion" style="display: block; color: white; margin-bottom: 25px; text-decoration: none; font-size: 0.9rem; text-align: center;">
                    Déjà un compte ? Se connecter
                </RouterLink>

                <button @click="continuerInvite" class="btn btn-guest">Continuer en tant qu'invité</button>
            </div>
        </div>

        <!-- PIED DE PAGE -->
        <footer class="footer-note" style="width: 100%; margin-top: auto; padding: 40px 20px 20px 20px; display: flex; flex-direction: column; align-items: center; gap: 8px;">
            <div style="display: flex; align-items: center; gap: 10px;">
                <div class="icon-yellow" style="width: 24px; height: 24px; font-size: 0.8rem; border-radius: 6px; display: flex; align-items: center; justify-content: center;">🔒</div>
                <span style="color: #a3a8a5; font-weight: 600;">TransferExclus</span>
            </div>
            <p style="margin: 0;">&copy; 2026 TransferExclus. Tous droits réservés.</p>
            <p style="margin: 0; font-size: 0.75rem; color: #555;">Toute reproduction du design ou du code source est strictement interdite.</p>
        </footer>
    </div>
</template>
