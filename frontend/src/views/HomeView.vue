<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter, useRoute } from 'vue-router'
import { ensureAuthOrGuestToken } from '../utils/auth'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const route = useRoute()

const codeEchange = ref('')
const codeTransfert = ref('')
const nomEchange = ref('')

const isLoggedIn = ref(false)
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

onMounted(() => {
    const token = localStorage.getItem('token')
    const pseudoSauvegarde = localStorage.getItem('pseudo')

    if (token && pseudoSauvegarde) {
        isLoggedIn.value = true
    }

    if (route.query.erreur) {
        const erreur = route.query.erreur
        if (erreur === 'echange_invalide') {
            errorMessage.value = "Ce code d'échange n'existe pas."
        } else if (erreur === 'salle_pleine') {
            errorMessage.value = "Cette salle d'échange affiche déjà complet (2 participants maximum)."
        } else if (erreur === 'transfert_invalide') {
            errorMessage.value = "Ce code de téléchargement est invalide ou introuvable."
        } else if (erreur === 'transfert_expire') {
            errorMessage.value = "Ce lien de transfert a expiré ou a atteint sa limite de téléchargements."
        } else if (erreur === 'quarantaine') {
            errorMessage.value = "Votre compte est actuellement placé en quarantaine."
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

        <header class="main-header" style="margin-top: 24px;">
            <div class="eyebrow-tag eyebrow-gold">
                <UiIcon name="shield" :size="14" />
                <span>Tiers de confiance audio pour DJs</span>
            </div>

            <h1>Échangez vos musiques,<br><span class="highlight">en toute sécurité et équitablement.</span></h1>
            <p>Les deux parties importent un morceau. Aucun fichier ne se déverrouille tant que chaque personne n'a pas confirmé que c'est la bonne musique. Un extrait sécurisé de 20 secondes vous est proposé en attendant.</p>

            <div v-if="errorMessage" style="background: rgba(227, 80, 80, 0.08); border: 1px solid rgba(227, 80, 80, 0.35); color: #E35050; text-align: center; padding: 14px 20px; font-weight: 600; border-radius: 12px; max-width: 680px; margin: 28px auto 0 auto; display: flex; align-items: center; justify-content: center; gap: 10px;">
                <UiIcon name="alert" :size="18" />
                <span>{{ errorMessage }}</span>
            </div>
        </header>

        <!-- SECTION 1 : L'ÉCHANGE SÉCURISÉ EN DIRECT -->
        <main class="dashboard">
            <div class="card card-yellow">
                <div class="card-title">
                    <div class="icon icon-yellow">
                        <UiIcon name="exchange" :size="20" />
                    </div>
                    <h2>Démarrer un échange</h2>
                </div>
                <p>Créez une salle privée, déposez votre exclusivité et partagez le code à 6 caractères.</p>

                <form @submit.prevent="creerEchange" class="exchange-form">
                    <input type="text" v-model="nomEchange" placeholder="Donnez-lui un nom (optionnel)" class="input-field yellow-focus">
                    <button type="submit" class="btn btn-yellow">
                        <span>Créer l'échange</span>
                        <UiIcon name="arrow-right" :size="17" />
                    </button>
                </form>
            </div>

            <div class="card card-green">
                <div class="card-title">
                    <div class="icon icon-green">
                        <UiIcon name="lock" :size="20" />
                    </div>
                    <h2>Rejoindre un échange</h2>
                </div>
                <p>Saisissez le code d'invitation reçu pour accéder à la salle et pré-écouter l'extrait.</p>

                <form @submit.prevent="rejoindreEchange" class="exchange-form">
                    <input type="text" v-model="codeEchange" placeholder="Code à 6 caractères (ex. C5TAHD)" class="input-field green-focus mono" maxlength="6" style="text-transform: uppercase;" required>
                    <button type="submit" class="btn btn-green">
                        <span>Rejoindre la salle</span>
                        <UiIcon name="arrow-right" :size="17" />
                    </button>
                </form>
            </div>
        </main>

        <!-- SECTION 2 : LE TRANSFERT DIRECT -->
        <div class="section-heading">
            <h2>Transfert Simple (Direct)</h2>
        </div>

        <main class="dashboard">
            <div class="card card-yellow" style="display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div class="card-title">
                        <div class="icon icon-yellow">
                            <UiIcon name="upload" :size="20" />
                        </div>
                        <h3>Offrir une piste</h3>
                    </div>
                    <p>Générez un lien de téléchargement direct temporaire avec pré-écoute de 20 secondes, sans contrepartie.</p>
                </div>
                <RouterLink to="/transfert-simple" class="btn btn-yellow" style="width: 100%; margin-top: 28px;">
                    <span>Créer un lien de transfert</span>
                    <UiIcon name="arrow-right" :size="17" />
                </RouterLink>
            </div>

            <div class="card card-green">
                <div class="card-title">
                    <div class="icon icon-green">
                        <UiIcon name="download" :size="20" />
                    </div>
                    <h3>Télécharger une piste</h3>
                </div>
                <p>Entrez un code secret à 8 caractères pour écouter l'aperçu et récupérer le fichier complet.</p>

                <form @submit.prevent="chercherTransfert" class="exchange-form">
                    <input type="text" v-model="codeTransfert" placeholder="Code à 8 caractères (ex. A1B2C3D4)" class="input-field green-focus mono" maxlength="8" style="text-transform: uppercase;" required>
                    <button type="submit" class="btn btn-green">
                        <span>Accéder au fichier</span>
                        <UiIcon name="arrow-right" :size="17" />
                    </button>
                </form>
            </div>
        </main>

        <!-- SECTION 3 : FONCTIONNEMENT EN 4 ÉTAPES -->
        <section class="steps-container">
            <div class="step">
                <div class="step-top">
                    <span class="step-number">01</span>
                    <div class="step-icon">
                        <UiIcon name="folder" :size="18" />
                    </div>
                </div>
                <h3>Dépôt des pistes</h3>
                <p>Chaque participant sélectionne ou importe le fichier audio qu'il souhaite échanger.</p>
            </div>

            <div class="step">
                <div class="step-top">
                    <span class="step-number">02</span>
                    <div class="step-icon">
                        <UiIcon name="waveform" :size="18" />
                    </div>
                </div>
                <h3>Aperçu de 20s</h3>
                <p>Écoutez un extrait tronqué côté serveur pour vérifier la qualité et la version du morceau.</p>
            </div>

            <div class="step">
                <div class="step-top">
                    <span class="step-number">03</span>
                    <div class="step-icon">
                        <UiIcon name="check" :size="18" />
                    </div>
                </div>
                <h3>Double validation</h3>
                <p>Chaque DJ verrouille son accord. Les masters complets restent protégés jusque-là.</p>
            </div>

            <div class="step">
                <div class="step-top">
                    <span class="step-number">04</span>
                    <div class="step-icon">
                        <UiIcon name="unlock" :size="18" />
                    </div>
                </div>
                <h3>Déblocage simultané</h3>
                <p>Dès les deux confirmations enregistrées, le téléchargement croisé est déverrouillé.</p>
            </div>
        </section>

        <!-- MODALE D'ACCUEIL -->
        <div v-if="showModal" class="modal-overlay" style="display: flex;">
            <div class="modal-content">
                <div class="icon icon-yellow" style="margin: 0 auto 18px auto; width: 48px; height: 48px;">
                    <UiIcon name="disc" :size="22" />
                </div>
                <h2 style="color: #f4f6f5; margin-bottom: 10px; font-size: 1.4rem;">Bienvenue sur TransferExclus</h2>
                <p style="margin-bottom: 28px; font-size: 0.92rem; color: #98a09c; line-height: 1.6;">
                    Connectez-vous pour débloquer votre Bibliothèque Personnelle, publier vos recherches musicales et échanger vos exclusivités en 1 clic.
                </p>

                <RouterLink to="/creation-compte" class="btn btn-yellow" style="width: 100%; margin-bottom: 12px;">
                    Créer un compte
                </RouterLink>

                <RouterLink to="/connexion" class="btn btn-ghost" style="width: 100%; margin-bottom: 16px;">
                    Se connecter
                </RouterLink>

                <button @click="continuerInvite" class="btn btn-guest">Continuer en tant qu'invité</button>
            </div>
        </div>

        <!-- PIED DE PAGE -->
        <footer class="footer-note" style="width: 100%; margin-top: auto; padding: 64px 20px 16px 20px; display: flex; flex-direction: column; align-items: center; gap: 10px;">
            <div style="display: flex; align-items: center; gap: 10px;">
                <span style="width: 26px; height: 26px; border-radius: 7px; background: rgba(244, 196, 87, 0.12); border: 1px solid rgba(244, 196, 87, 0.25); color: #F4C457; display: flex; align-items: center; justify-content: center;">
                    <UiIcon name="logo" :size="14" />
                </span>
                <span style="color: #f4f6f5; font-weight: 700; font-size: 0.92rem;">TransferExclus</span>
            </div>
            <p style="margin: 0;">&copy; 2026 TransferExclus. Tous droits réservés.</p>
        </footer>
    </div>
</template>
