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
        <!-- INTRO SOLAIRE & DIRECTE -->
        <header class="home-hero">
            <h1>Faites tourner vos exclus,<br><span class="hero-warm-accent">en toute confiance.</span></h1>
            <p>
                Écoutez un extrait serveur de 20 secondes avant de valider. Aucun fichier complet ne sort tant que les deux DJs n'ont pas donné leur accord.
            </p>

            <div v-if="errorMessage" class="home-alert">
                <UiIcon name="alert" :size="17" />
                <span>{{ errorMessage }}</span>
            </div>
        </header>

        <!-- SWITCH TACTILE SUR MOBILE UNIQUEMENT -->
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
                    <span>Échange sécurisé</span>
                </button>
                <button
                    type="button"
                    class="seg-btn seg-lagoon"
                    style="flex: 1;"
                    :class="{ 'is-active-lagoon': ongletMobile === 'transfert' }"
                    @click="ongletMobile = 'transfert'"
                >
                    <UiIcon name="upload" :size="15" />
                    <span>Transfert simple</span>
                </button>
            </div>
        </div>

        <!-- CONSOLE PRINCIPALE : 2 PANNEAUX CHALEUREUX (CODES REGROUPÉS DEDANS) -->
        <main class="studio-console-grid">
            <!-- MODULE 1 : ÉCHANGE SÉCURISÉ (AMBIANCE SOLEIL MANGUE-CORAIL) -->
            <section class="console-panel panel-sunset" :class="{ 'is-hidden-mobile': ongletMobile !== 'echange' }">
                <div class="panel-head">
                    <div class="panel-badge badge-sunset">
                        <UiIcon name="exchange" :size="18" />
                    </div>
                    <div>
                        <h2>Échange sécurisé</h2>
                        <p>Salle 1 contre 1 avec double validation simultanée.</p>
                    </div>
                </div>

                <!-- SAISIE DE CODE REGROUPÉE DIRECTEMENT DANS LA CARTE -->
                <div class="quick-code-block">
                    <label class="micro-label" for="input-code-echange">Rejoindre une salle avec un code</label>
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
                    <span>ou lancer un nouvel échange</span>
                </div>

                <form @submit.prevent="creerEchange" class="create-room-form">
                    <input
                        type="text"
                        v-model="nomEchange"
                        placeholder="Nom de la session (ex : Shatta Dubplate)"
                        class="input-field"
                    >
                    <button type="submit" class="btn btn-primary" style="width: 100%;" :disabled="isCreatingRoom">
                        <span>{{ isCreatingRoom ? 'Ouverture...' : 'Créer une salle privée' }}</span>
                        <UiIcon name="arrow-right" :size="16" />
                    </button>
                </form>
            </section>

            <!-- MODULE 2 : TRANSFERT SIMPLE (AMBIANCE EAU LAGON TURQUOISE) -->
            <section class="console-panel panel-lagoon" :class="{ 'is-hidden-mobile': ongletMobile !== 'transfert' }">
                <div class="panel-head">
                    <div class="panel-badge badge-lagoon">
                        <UiIcon name="upload" :size="18" />
                    </div>
                    <div>
                        <h2>Transfert simple</h2>
                        <p>Envoyez ou récupérez un son par lien ou QR code.</p>
                    </div>
                </div>

                <!-- SAISIE DE CODE 8 CARACTÈRES REGROUPÉE DANS LA CARTE -->
                <div class="quick-code-block">
                    <label class="micro-label" for="input-code-transfert">Récupérer un son avec un code</label>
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
                    <span>ou envoyer une piste</span>
                </div>

                <div class="transfer-cta-box">
                    <p>
                        Partagez un morceau avec pré-écoute de 20s, expiration automatique et option de lien à usage unique.
                    </p>
                    <RouterLink to="/transfert-simple" class="btn btn-lagoon" style="width: 100%;">
                        <UiIcon name="link" :size="16" />
                        <span>Envoyer un morceau</span>
                    </RouterLink>
                </div>
            </section>
        </main>

        <!-- SECTION COMMUNAUTÉ : DONNER ENVIE DE RESTER ET FOUILLER LES BACS -->
        <section class="community-hub">
            <div class="community-hub-head">
                <h2>Explorez les bacs de la communauté</h2>
                <span v-if="!isLoggedIn" class="community-sub">Inscription gratuite en 15 secondes</span>
            </div>

            <div class="community-cards-grid">
                <RouterLink to="/annuaire" class="explore-card explore-lagoon">
                    <div class="explore-top">
                        <span class="explore-icon icon-lagoon">
                            <UiIcon name="users" :size="19" />
                        </span>
                        <span class="explore-tag tag-lagoon">Catalogues & Dédicaces</span>
                    </div>
                    <h3>Annuaire des DJs & Artistes</h3>
                    <p>Parcourez les playlists publiques, repérez les exclusivités certifiées et voyez quels artistes ont leurs dédicaces ouvertes.</p>
                    <span class="explore-cta">
                        <span>Parcourir l'annuaire</span>
                        <UiIcon name="arrow-right" :size="15" />
                    </span>
                </RouterLink>

                <RouterLink :to="isLoggedIn ? '/bibliotheque' : '/creation-compte'" class="explore-card explore-sunset">
                    <div class="explore-top">
                        <span class="explore-icon icon-sunset">
                            <UiIcon name="disc" :size="19" />
                        </span>
                        <span class="explore-tag tag-sunset">Coffre DJ personnel</span>
                    </div>
                    <h3>Votre bibliothèque d'exclus</h3>
                    <p>Rangez vos dubplates, choisissez quels morceaux sont publics ou privés, et déposez vos pistes en salle en un seul geste.</p>
                    <span class="explore-cta cta-sunset">
                        <span>{{ isLoggedIn ? 'Ouvrir ma bibliothèque' : 'Créer mon espace DJ' }}</span>
                        <UiIcon name="arrow-right" :size="15" />
                    </span>
                </RouterLink>
            </div>
        </section>

        <!-- BANDEAU INVITÉ SI DÉCONNECTÉ -->
        <section v-if="!isLoggedIn" class="guest-strip">
            <div class="guest-strip-text">
                <strong>De passage ?</strong> Vous pouvez utiliser les salles et transferts immédiatement, ou créer votre profil DJ pour sauvegarder vos exclusivités.
            </div>
            <div class="guest-strip-actions">
                <RouterLink to="/connexion" class="btn btn-ghost" style="padding: 9px 14px !important; min-height: 38px;">
                    Connexion
                </RouterLink>
                <RouterLink to="/creation-compte" class="btn btn-primary" style="padding: 9px 14px !important; min-height: 38px;">
                    Créer mon compte
                </RouterLink>
            </div>
        </section>
    </div>
</template>

<style scoped>
.home-hero {
    margin-bottom: 26px;
}

.home-hero h1 {
    font-size: clamp(1.9rem, 4.1vw, 2.75rem);
    line-height: 1.09;
    letter-spacing: -0.036em;
    margin-bottom: 10px;
}

.hero-warm-accent {
    background: linear-gradient(95deg, #FF7849 0%, #FFC04D 55%, #15CBB8 100%);
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-text-fill-color: transparent;
}

.home-hero p {
    font-size: 0.95rem;
    color: var(--text-secondary);
    max-width: 550px;
    line-height: 1.58;
}

.home-alert {
    margin-top: 16px;
    background: var(--accent-danger-soft);
    border: 1px solid rgba(255, 90, 95, 0.3);
    color: #FF7A7E;
    padding: 12px 15px;
    border-radius: 12px;
    font-size: 0.88rem;
    font-weight: 600;
    display: inline-flex;
    align-items: center;
    gap: 9px;
}

.mobile-mode-switcher {
    display: none;
    margin-bottom: 14px;
}

.seg-btn.is-active-lagoon {
    background: var(--accent-lagoon-grad);
    color: #04221F;
    box-shadow: 0 4px 14px rgba(21, 203, 184, 0.26);
}

.studio-console-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
    align-items: stretch;
}

.console-panel {
    position: relative;
    overflow: hidden;
    background: linear-gradient(180deg, rgba(22, 34, 44, 0.9) 0%, rgba(15, 25, 33, 0.94) 100%);
    border: 1px solid var(--border-subtle);
    border-radius: 20px;
    padding: 26px;
    display: flex;
    flex-direction: column;
    box-shadow: 0 18px 44px rgba(3, 8, 12, 0.38), inset 0 1px 0 rgba(255, 248, 238, 0.05);
}

.panel-sunset {
    background-image:
        radial-gradient(circle at 100% 0%, rgba(255, 118, 71, 0.12), transparent 55%),
        linear-gradient(180deg, rgba(23, 34, 44, 0.92) 0%, rgba(15, 25, 33, 0.95) 100%);
    border-color: rgba(255, 165, 59, 0.2);
}

.panel-lagoon {
    background-image:
        radial-gradient(circle at 100% 0%, rgba(21, 203, 184, 0.12), transparent 55%),
        linear-gradient(180deg, rgba(20, 35, 44, 0.92) 0%, rgba(15, 25, 33, 0.95) 100%);
    border-color: rgba(21, 203, 184, 0.2);
}

.panel-head {
    display: flex;
    align-items: flex-start;
    gap: 13px;
    margin-bottom: 20px;
}

.panel-badge {
    width: 40px;
    height: 40px;
    border-radius: 11px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.badge-sunset {
    background: rgba(255, 138, 66, 0.15);
    border: 1px solid rgba(255, 152, 63, 0.32);
    color: #FFB042;
}

.badge-lagoon {
    background: rgba(21, 203, 184, 0.15);
    border: 1px solid rgba(21, 203, 184, 0.32);
    color: #15CBB8;
}

.panel-head h2 {
    font-size: 1.15rem;
    font-weight: 700;
    margin: 0 0 3px 0;
}

.panel-head p {
    font-size: 0.84rem;
    color: var(--text-secondary);
    margin: 0;
}

.quick-code-block {
    background: rgba(10, 17, 23, 0.72);
    border: 1px solid var(--border-subtle);
    border-radius: 14px;
    padding: 13px;
}

.micro-label {
    display: block;
    font-size: 0.76rem;
    font-weight: 600;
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
}

.panel-or-sep {
    display: flex;
    align-items: center;
    gap: 12px;
    margin: 18px 0;
    color: var(--text-muted);
    font-size: 0.75rem;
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
    gap: 10px;
    margin-top: auto;
}

.transfer-cta-box {
    margin-top: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
}

.transfer-cta-box p {
    font-size: 0.85rem;
    color: var(--text-secondary);
    line-height: 1.55;
    margin: 0;
}

/* ESPACE EXPLORATION COMMUNAUTAIRE */
.community-hub {
    margin-top: 34px;
}

.community-hub-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 14px;
}

.community-hub-head h2 {
    font-size: 1.15rem;
    font-weight: 700;
}

.community-sub {
    font-size: 0.78rem;
    color: var(--accent-sun);
    font-weight: 600;
}

.community-cards-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
}

.explore-card {
    text-decoration: none;
    border-radius: 18px;
    padding: 22px;
    border: 1px solid var(--border-subtle);
    display: flex;
    flex-direction: column;
    gap: 10px;
    transition: transform 0.18s ease, border-color 0.18s ease;
}

.explore-card:hover {
    transform: translateY(-2px);
}

.explore-lagoon {
    background: radial-gradient(circle at 0% 0%, rgba(21, 203, 184, 0.14), transparent 60%), rgba(17, 29, 38, 0.88);
    border-color: rgba(21, 203, 184, 0.22);
}

.explore-lagoon:hover {
    border-color: rgba(21, 203, 184, 0.45);
}

.explore-sunset {
    background: radial-gradient(circle at 0% 0%, rgba(255, 122, 69, 0.15), transparent 60%), rgba(20, 29, 37, 0.88);
    border-color: rgba(255, 165, 59, 0.22);
}

.explore-sunset:hover {
    border-color: rgba(255, 165, 59, 0.45);
}

.explore-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 2px;
}

.explore-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.icon-lagoon {
    background: rgba(21, 203, 184, 0.16);
    color: #15CBB8;
}

.icon-sunset {
    background: rgba(255, 138, 66, 0.16);
    color: #FFB042;
}

.explore-tag {
    font-size: 0.7rem;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 999px;
}

.tag-lagoon {
    background: rgba(21, 203, 184, 0.12);
    color: #15CBB8;
}

.tag-sunset {
    background: rgba(255, 165, 59, 0.14);
    color: #FFC04D;
}

.explore-card h3 {
    font-size: 1.04rem;
    font-weight: 700;
    color: var(--text-primary);
    margin: 0;
}

.explore-card p {
    font-size: 0.84rem;
    color: var(--text-secondary);
    line-height: 1.55;
    margin: 0;
}

.explore-cta {
    margin-top: auto;
    padding-top: 6px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.83rem;
    font-weight: 700;
    color: #15CBB8;
}

.cta-sunset {
    color: #FFB042;
}

.guest-strip {
    margin-top: 20px;
    padding: 15px 18px;
    border-radius: 15px;
    background: rgba(18, 29, 38, 0.78);
    border: 1px solid var(--border-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
}

.guest-strip-text {
    font-size: 0.84rem;
    color: var(--text-secondary);
    flex: 1;
    min-width: 220px;
}

.guest-strip-text strong {
    color: var(--accent-sun);
}

.guest-strip-actions {
    display: flex;
    gap: 8px;
}

@media (max-width: 820px) {
    .home-hero {
        margin-bottom: 14px;
    }

    .home-hero p {
        font-size: 0.86rem;
        line-height: 1.45;
    }

    .mobile-mode-switcher {
        display: block;
    }

    .studio-console-grid {
        grid-template-columns: 1fr;
    }

    .console-panel {
        padding: 18px 16px;
    }

    .console-panel.is-hidden-mobile {
        display: none;
    }

    /* Sur téléphone, la barre du bas donne déjà accès direct à Explorer, Amis et Bibliothèque :
       on évite d'empiler des cartes supplémentaires sous la console d'échange. */
    .community-hub {
        display: none;
    }

    .guest-strip {
        flex-direction: column;
        align-items: stretch;
        margin-top: 14px;
        padding: 14px;
    }

    .guest-strip-actions .btn {
        flex: 1;
    }
}
</style>
