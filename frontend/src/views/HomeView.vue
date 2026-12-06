<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter, useRoute } from 'vue-router'
import { ensureAuthOrGuestToken } from '../utils/auth'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const route = useRoute()

const ongletMobile = ref('echange') // 'echange' | 'transfert'
const codeEchange = ref('')
const codeTransfert = ref('')
const nomEchange = ref('')

const isLoggedIn = ref(false)
const isCreatingRoom = ref(false)
const errorMessage = ref('')

const creerEchange = async () => {
    errorMessage.value = ''
    isCreatingRoom.value = true

    try {
        const tokenActif = await ensureAuthOrGuestToken()
        const response = await fetch('/api/echanges/creer', {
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
    } finally {
        isCreatingRoom.value = false
    }
}

const rejoindreEchange = () => {
    if (codeEchange.value.trim()) {
        router.push(`/e/${codeEchange.value.trim().toUpperCase()}`)
    }
}

const chercherTransfert = () => {
    if (codeTransfert.value.trim()) {
        router.push(`/t/${codeTransfert.value.trim().toUpperCase()}`)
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
            errorMessage.value = "Cette salle affiche déjà complet (2 participants maximum)."
        } else if (erreur === 'transfert_invalide') {
            errorMessage.value = "Ce code de transfert est invalide ou introuvable."
        } else if (erreur === 'transfert_expire') {
            errorMessage.value = "Ce lien de transfert a expiré ou a déjà été utilisé."
        } else if (erreur === 'quarantaine') {
            errorMessage.value = "Votre compte est actuellement suspendu."
        }
        if (errorMessage.value) {
            showToast(errorMessage.value, 'error', 5000)
        }
        router.replace({ path: '/' })
    }
})
</script>

<template>
    <div class="home-wrapper">
        <!-- EN-TÊTE COURT : DIRECTEMENT DANS L'ACTION -->
        <header class="home-hero">
            <h1>Échanger un son</h1>
            <p>Extrait 20s obligatoire avant toute validation.</p>

            <div v-if="errorMessage" class="home-alert">
                <UiIcon name="alert" :size="17" />
                <span>{{ errorMessage }}</span>
            </div>
        </header>

        <!-- SWITCH TACTILE SUR MOBILE -->
        <div class="mobile-mode-switcher">
            <div class="segmented-tabs" style="width: 100%;">
                <button
                    type="button"
                    class="seg-btn"
                    style="flex: 1;"
                    :class="{ 'is-active': ongletMobile === 'echange' }"
                    @click="ongletMobile = 'echange'"
                >
                    <UiIcon name="exchange" :size="15" />
                    <span>Échange</span>
                </button>
                <button
                    type="button"
                    class="seg-btn seg-lagoon"
                    style="flex: 1;"
                    :class="{ 'is-active-lagoon': ongletMobile === 'transfert' }"
                    @click="ongletMobile = 'transfert'"
                >
                    <UiIcon name="upload" :size="15" />
                    <span>Transfert</span>
                </button>
            </div>
        </div>

        <!-- CONSOLE PRINCIPALE : 2 CARTES BLANCHES AÉRÉES -->
        <main class="studio-console-grid">
            <!-- MODULE 1 : ÉCHANGE SÉCURISÉ (CORAIL) -->
            <section class="console-panel panel-coral" :class="{ 'is-hidden-mobile': ongletMobile !== 'echange' }">
                <div class="panel-head">
                    <div class="panel-badge badge-coral">
                        <UiIcon name="exchange" :size="18" />
                    </div>
                    <div>
                        <h2>Salle d'échange</h2>
                        <p>1 contre 1 · Double validation simultanée</p>
                    </div>
                </div>

                <div class="quick-code-block">
                    <label class="micro-label" for="input-code-echange">Rejoindre avec un code</label>
                    <form @submit.prevent="rejoindreEchange" class="inline-code-form">
                        <input
                            id="input-code-echange"
                            type="text"
                            v-model="codeEchange"
                            placeholder="CODE 6 LETTRES"
                            class="input-field mono code-input"
                            maxlength="6"
                            autocomplete="off"
                            autocapitalize="characters"
                            required
                        >
                        <button type="submit" class="btn btn-ghost code-submit-btn" :disabled="!codeEchange.trim()">
                            <span>Entrer</span>
                            <UiIcon name="arrow-right" :size="15" />
                        </button>
                    </form>
                </div>

                <div class="panel-or-sep">
                    <span>ou ouvrir une nouvelle salle</span>
                </div>

                <form @submit.prevent="creerEchange" class="create-room-form">
                    <input
                        type="text"
                        v-model="nomEchange"
                        placeholder="Nom de la session (facultatif)"
                        class="input-field"
                    >
                    <button type="submit" class="btn btn-primary" style="width: 100%;" :disabled="isCreatingRoom">
                        <span>{{ isCreatingRoom ? 'Ouverture...' : 'Créer une salle privée' }}</span>
                        <UiIcon name="arrow-right" :size="16" />
                    </button>
                </form>
            </section>

            <!-- MODULE 2 : TRANSFERT SIMPLE (LAGON) -->
            <section class="console-panel panel-lagoon" :class="{ 'is-hidden-mobile': ongletMobile !== 'transfert' }">
                <div class="panel-head">
                    <div class="panel-badge badge-lagoon">
                        <UiIcon name="upload" :size="18" />
                    </div>
                    <div>
                        <h2>Transfert simple</h2>
                        <p>Envoyer ou récupérer par lien ou QR code</p>
                    </div>
                </div>

                <div class="quick-code-block">
                    <label class="micro-label" for="input-code-transfert">Récupérer avec un code</label>
                    <form @submit.prevent="chercherTransfert" class="inline-code-form">
                        <input
                            id="input-code-transfert"
                            type="text"
                            v-model="codeTransfert"
                            placeholder="CODE 8 CARACTÈRES"
                            class="input-field green-focus mono code-input"
                            maxlength="8"
                            autocomplete="off"
                            autocapitalize="characters"
                            required
                        >
                        <button type="submit" class="btn btn-ghost code-submit-btn" :disabled="!codeTransfert.trim()">
                            <span>Ouvrir</span>
                            <UiIcon name="arrow-right" :size="15" />
                        </button>
                    </form>
                </div>

                <div class="panel-or-sep">
                    <span>ou envoyer un fichier</span>
                </div>

                <div class="transfer-cta-box">
                    <p>Pré-écoute 20s, expiration auto et lien à usage unique.</p>
                    <RouterLink to="/transfert-simple" class="btn btn-lagoon" style="width: 100%;">
                        <UiIcon name="link" :size="16" />
                        <span>Envoyer un morceau</span>
                    </RouterLink>
                </div>
            </section>
        </main>

        <!-- ACCÈS RAPIDES SUR ORDINATEUR -->
        <section class="community-hub">
            <div class="community-cards-grid">
                <RouterLink to="/explorer" class="explore-card">
                    <span class="explore-icon icon-lagoon">
                        <UiIcon name="compass" :size="19" />
                    </span>
                    <div class="explore-body">
                        <h3>Explorer la communauté</h3>
                        <p>Catalogues des DJs, artistes vérifiés et recherches de sons.</p>
                    </div>
                    <UiIcon name="arrow-right" :size="16" class="explore-arrow" />
                </RouterLink>

                <RouterLink :to="isLoggedIn ? '/lecteur' : '/creation-compte'" class="explore-card">
                    <span class="explore-icon icon-coral">
                        <UiIcon :name="isLoggedIn ? 'headphones' : 'disc'" :size="19" />
                    </span>
                    <div class="explore-body">
                        <h3>{{ isLoggedIn ? 'Ouvrir mon Lecteur' : 'Créer mon coffre DJ' }}</h3>
                        <p>{{ isLoggedIn ? 'Écoutez vos dossiers et vos exclus même écran verrouillé.' : 'Sauvegardez vos sons, classez vos dossiers et échangez en un geste.' }}</p>
                    </div>
                    <UiIcon name="arrow-right" :size="16" class="explore-arrow" />
                </RouterLink>
            </div>
        </section>

        <!-- BANDEAU INVITÉ SI DÉCONNECTÉ -->
        <section v-if="!isLoggedIn" class="guest-strip">
            <div class="guest-strip-text">
                <strong>Accès invité actif.</strong> Créez un compte gratuit pour garder votre bibliothèque et vos amis.
            </div>
            <div class="guest-strip-actions">
                <RouterLink to="/connexion" class="btn btn-ghost" style="padding: 9px 14px !important; min-height: 40px;">
                    Connexion
                </RouterLink>
                <RouterLink to="/creation-compte" class="btn btn-primary" style="padding: 9px 14px !important; min-height: 40px;">
                    S'inscrire
                </RouterLink>
            </div>
        </section>
    </div>
</template>

<style scoped>
.home-hero {
    margin-bottom: 22px;
}

.home-hero h1 {
    font-size: clamp(1.75rem, 4vw, 2.3rem);
    line-height: 1.1;
    letter-spacing: -0.03em;
    margin-bottom: 6px;
    color: var(--text-primary);
}

.home-hero p {
    font-size: 0.94rem;
    color: var(--text-secondary);
    margin: 0;
}

.home-alert {
    margin-top: 14px;
    background: var(--accent-danger-soft);
    border: 1px solid var(--accent-danger-border);
    color: var(--accent-danger-ink);
    padding: 12px 15px;
    border-radius: 13px;
    font-size: 0.87rem;
    font-weight: 600;
    display: inline-flex;
    align-items: center;
    gap: 9px;
}

.mobile-mode-switcher {
    display: none;
    margin-bottom: 16px;
}

.seg-btn.is-active-lagoon {
    background: var(--accent-lagoon);
    color: #FFFFFF;
}

.studio-console-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    align-items: stretch;
}

.console-panel {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 22px;
    padding: 26px;
    display: flex;
    flex-direction: column;
    box-shadow: 0 2px 12px rgba(23, 21, 18, 0.04);
}

.panel-coral {
    border-top: 4px solid var(--accent-coral);
}

.panel-lagoon {
    border-top: 4px solid var(--accent-lagoon);
}

.panel-head {
    display: flex;
    align-items: center;
    gap: 13px;
    margin-bottom: 22px;
}

.panel-badge {
    width: 42px;
    height: 42px;
    border-radius: 13px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.badge-coral {
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.badge-lagoon {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.panel-head h2 {
    font-size: 1.18rem;
    font-weight: 700;
    margin: 0 0 2px 0;
    color: var(--text-primary);
}

.panel-head p {
    font-size: 0.84rem;
    color: var(--text-secondary);
    margin: 0;
}

.quick-code-block {
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    border-radius: 16px;
    padding: 14px;
}

.micro-label {
    display: block;
    font-size: 0.77rem;
    font-weight: 700;
    color: var(--text-secondary);
    margin-bottom: 8px;
}

.inline-code-form {
    display: flex;
    gap: 8px;
}

.code-input {
    text-transform: uppercase;
    letter-spacing: 0.1em;
    font-weight: 700;
    background: var(--bg-surface) !important;
}

.code-submit-btn {
    flex-shrink: 0;
    padding: 0 16px !important;
    background: var(--bg-surface) !important;
}

.panel-or-sep {
    display: flex;
    align-items: center;
    gap: 12px;
    margin: 20px 0;
    color: var(--text-muted);
    font-size: 0.76rem;
    font-weight: 600;
}

.panel-or-sep::before,
.panel-or-sep::after {
    content: '';
    flex: 1;
    height: 1px;
    background: var(--border-subtle);
}

.create-room-form {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-top: auto;
}

.transfer-cta-box {
    margin-top: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
}

.transfer-cta-box p {
    font-size: 0.86rem;
    color: var(--text-secondary);
    line-height: 1.5;
    margin: 0;
}

.community-hub {
    margin-top: 24px;
}

.community-cards-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
}

.explore-card {
    text-decoration: none;
    border-radius: 18px;
    padding: 18px 20px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    display: flex;
    align-items: center;
    gap: 14px;
    transition: border-color 0.16s ease, transform 0.16s ease;
}

.explore-card:hover {
    border-color: var(--border-strong);
    transform: translateY(-1px);
}

.explore-icon {
    width: 42px;
    height: 42px;
    border-radius: 12px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.icon-lagoon {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.icon-coral {
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.explore-body {
    flex: 1;
    min-width: 0;
}

.explore-card h3 {
    font-size: 0.98rem;
    font-weight: 700;
    color: var(--text-primary);
    margin: 0 0 3px 0;
}

.explore-card p {
    font-size: 0.82rem;
    color: var(--text-secondary);
    line-height: 1.45;
    margin: 0;
}

.explore-arrow {
    color: var(--text-muted);
    flex-shrink: 0;
}

.guest-strip {
    margin-top: 20px;
    padding: 16px 20px;
    border-radius: 16px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
}

.guest-strip-text {
    font-size: 0.85rem;
    color: var(--text-secondary);
    flex: 1;
    min-width: 220px;
}

.guest-strip-text strong {
    color: var(--text-primary);
}

.guest-strip-actions {
    display: flex;
    gap: 8px;
}

@media (max-width: 820px) {
    .home-hero {
        margin-bottom: 16px;
    }

    .home-hero h1 {
        font-size: 1.65rem;
    }

    .home-hero p {
        font-size: 0.86rem;
    }

    .mobile-mode-switcher {
        display: block;
    }

    .studio-console-grid {
        grid-template-columns: 1fr;
    }

    .console-panel {
        padding: 20px 18px;
    }

    .console-panel.is-hidden-mobile {
        display: none;
    }

    .community-hub {
        display: none;
    }

    .guest-strip {
        flex-direction: column;
        align-items: stretch;
        margin-top: 16px;
        padding: 16px;
    }

    .guest-strip-actions .btn {
        flex: 1;
    }
}
</style>
