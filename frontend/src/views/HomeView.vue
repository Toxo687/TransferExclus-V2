<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter, useRoute } from 'vue-router'

const router = useRouter()
const route = useRoute()

// Variables de formulaires
const codeEchange = ref('')
const codeTransfert = ref('')
const nomEchange = ref('')

// Variables d'état dynamiques (Fin de la simulation !)
const isLoggedIn = ref(false)
const pseudo = ref('')
const isAdmin = ref(false)

const errorMessage = ref('')
const showModal = ref(false)

const creerEchange = async () => {
    const token = localStorage.getItem('token')
    if (!token) {
        errorMessage.value = "Vous devez être connecté pour créer une salle."
        return
    }

    try {
        const response = await fetch('http://localhost:8000/api/echanges/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            }
        })

        if (response.ok) {
            const data = await response.json()
            // On redirige vers la salle avec le VRAI code généré par MySQL
            router.push(`/e/${data.code}`)
        } else {
            errorMessage.value = "Erreur lors de la création de la salle."
        }
    } catch (error) {
        errorMessage.value = "Impossible de contacter le serveur."
    }
}

const rejoindreEchange = () => {
    if (codeEchange.value) {
        router.push(`/e/${codeEchange.value.toUpperCase()}`)
    }
}

const chercherTransfert = () => {
    if (codeTransfert.value) {
        router.push(`/t/${codeTransfert.value.toUpperCase()}`)
    }
}

const continuerInvite = () => {
    sessionStorage.setItem('mode_invite', 'true')
    showModal.value = false
}

// LA VRAIE DÉCONNEXION
const deconnexion = () => {
    // 1. On détruit le token et le pseudo de la mémoire
    localStorage.removeItem('token')
    localStorage.removeItem('pseudo')
    
    // 2. On met à jour l'interface
    isLoggedIn.value = false
    isAdmin.value = false
    pseudo.value = ''
    
    // 3. On redirige vers l'accueil (utile si on se déconnecte depuis une autre page)
    router.push('/')
}

onMounted(() => {
    // LECTURE DE LA MÉMOIRE DU NAVIGATEUR
    const token = localStorage.getItem('token')
    const pseudoSauvegarde = localStorage.getItem('pseudo')

    if (token && pseudoSauvegarde) {
        isLoggedIn.value = true
        pseudo.value = pseudoSauvegarde
        
        // Ton privilège Admin
        if (pseudoSauvegarde === "Toxo687") {
            isAdmin.value = true
        }
    }

    // Gestion des erreurs via l'URL
    if (route.query.erreur) {
        const erreur = route.query.erreur
        if (erreur === 'echange_invalide') {
            errorMessage.value = "🚨 Erreur : Ce code d'échange n'existe pas."
        } else if (erreur === 'transfert_invalide') {
            errorMessage.value = "🚨 Erreur : Ce code de téléchargement est invalide ou expiré."
        } else if (erreur === 'quarantaine') {
            errorMessage.value = "🚨 Erreur : Vous êtes actuellement restreint."
        }
        router.replace({ path: '/' })
    }

    // Gestion de la Pop-up invité
    const aChoisiInvite = sessionStorage.getItem('mode_invite')
    if (!isLoggedIn.value && !aChoisiInvite) {
        showModal.value = true
    }
})
</script>

<template>
    <!-- On remplace le <body> par un <div> car Vue n'aime pas avoir un <body> dans un template -->
    <div class="base44-theme" style="min-height: 100vh; display: flex; flex-direction: column;">
        
        <!-- BOUTON PROFIL DYNAMIQUE -->
        <div class="header-profile">
            <!-- Si connecté -->
            <template v-if="isLoggedIn">
                <RouterLink v-if="isAdmin" to="/admin" class="profile-btn" style="background: rgba(227, 80, 80, 0.1); border-color: #E35050; color: #E35050; margin-right: 10px;">🛡️ Admin</RouterLink>
                <RouterLink to="/bibliotheque" class="profile-btn">🎧 Profil ({{ pseudo }})</RouterLink>
                <RouterLink to="/mes-echanges" class="profile-btn" style="margin-left: 10px; border-color: rgba(255,255,255,0.2);">⏱️ Historique</RouterLink>
                <button @click="deconnexion" style="background: none; border: none; cursor: pointer; color: #E35050; font-size: 0.85rem; margin-left: 10px;">Déconnexion</button>
            </template>
            
            <!-- Si non connecté -->
            <template v-else>
                <RouterLink to="/connexion" class="profile-btn">👤 Se connecter</RouterLink>
                <RouterLink to="/creation-compte" class="profile-btn" style="margin-left: 10px; background: #F4C457; color: #111312; border-color: #F4C457;">S'inscrire</RouterLink>
            </template>
        </div>

        <header class="main-header">
            <h1>Échangez vos musiques,<br><span class="highlight">en toute sécurité et équitablement.</span></h1>
            <p>Les deux parties importent un morceau. Aucun fichier ne se déverrouille tant que chaque personne n'a pas confirmé que c'est la bonne musique. Un extrait de 20 secondes vous est proposé en attendant.</p>
            
            <!-- BANNIÈRE D'ERREUR VUE.JS -->
            <div v-if="errorMessage" style="background-color: rgba(227, 80, 80, 0.05); border: 1px solid #E35050; color: #E35050; text-align: center; padding: 15px; font-weight: bold; border-radius: 8px; max-width: 950px; margin: 0 auto 30px auto;">
                {{ errorMessage }}
            </div>
        </header>

        <!-- ==========================================
             SECTION 1 : L'ÉCHANGE SÉCURISÉ
             ========================================== -->
        <main class="dashboard">
            <!-- Bloc de gauche : Créer un échange -->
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

            <!-- Bloc de droite : Rejoindre un échange -->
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

        <!-- ==========================================
             SECTION 2 : LE TRANSFERT DIRECT
             ========================================== -->
        <h2 style="text-align: center; margin-top: 60px; margin-bottom: 20px; color: white;">Transfert Simple (Direct)</h2>
        
        <main class="dashboard">
            <!-- Bloc Envoi Simple -->
            <div class="card card-yellow">
                <div class="card-title">
                    <div class="icon icon-yellow">📤</div>
                    <h3>Offrir une piste</h3>
                </div>
                <p>Génère un lien de téléchargement direct pour partager un morceau sans rien demander en retour.</p>
                <RouterLink to="/transfert-simple" class="btn btn-yellow" style="display: block; text-align: center; text-decoration: none; margin-top: 15px;">Créer un lien de transfert</RouterLink>
            </div>

            <!-- Bloc Réception Simple -->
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

        <!-- ==========================================
             SECTION 3 : EXPLICATIONS
             ========================================== -->
        <section class="steps-container" style="margin-top: 60px;">
            <div class="step">
                <div class="step-icon">📁</div>
                <h3>Étape 1 : Import</h3>
                <p>Chaque partie importe le fichier audio qu'elle souhaite échanger.</p>
            </div>
            <div class="step">
                <div class="step-icon">🎧</div>
                <h3>Étape 2 : Aperçu</h3>
                <p>Écoutez un extrait de 20 secondes de la piste de l'autre partie.</p>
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

        <!-- POP-UP OBLIGATOIRE -->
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

        <!-- ==========================================
             PIED DE PAGE
             ========================================== -->
        <footer class="footer-note" style="width: 100%; margin-top: auto; padding: 40px 20px 20px 20px; display: flex; flex-direction: column; align-items: center; gap: 8px;">
            <div style="display: flex; align-items: center; gap: 10px;">
                <div class="icon-yellow" style="width: 24px; height: 24px; font-size: 0.8rem; border-radius: 6px;">🔒</div>
                <span style="color: #a3a8a5; font-weight: 600;">TransferExclus</span>
            </div>
            <p style="margin: 0;">&copy; 2026 TransferExclus. Tous droits réservés.</p>
            <p style="margin: 0; font-size: 0.75rem; color: #555;">Toute reproduction du design ou du code source est strictement interdite.</p>
        </footer>
    </div>
</template>