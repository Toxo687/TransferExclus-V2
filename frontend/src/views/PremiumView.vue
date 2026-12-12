<script setup>
import { ref, computed, onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import { isRealAccountLoggedIn } from '../utils/auth'
import { showToast } from '../utils/toast'
import {
    premiumVisiblePourMoi,
    configSiteChargee,
    chargerConfigSite
} from '../utils/siteConfig'
import UiIcon from '../components/UiIcon.vue'

const estConnecte = ref(isRealAccountLoggedIn())
const isLoading = ref(true)
const espaceParrainage = ref(null)
const copieOk = ref(false)
const peutPartagerNatif = typeof navigator !== 'undefined' && typeof navigator.share === 'function'

const avantagesGratuit = [
    "Échanges sécurisés 1 contre 1 illimités",
    "Dossiers manuels multi-dossiers dans la Bibliothèque (sans dupliquer les fichiers)",
    "Onglet Lecteur dédié, file 'À la suite', écran verrouillé et Bluetooth voiture",
    "Système d'Amis, tchat éphémère (48h) et bouton '+' avec cartes cliquables",
    "Extrait anti-vol de 20 secondes découpé côté serveur et profil de fiabilité",
    "Transferts simples par lien, QR Code ou usage unique et import multiple en lot"
]

const avantagesPremium = [
    "Bot Scanner YouTube anti-fausses exclus (alerte cloche, pastille en salle et nettoyage en 1 clic)",
    "Échanges multi-pistes jusqu'à 5 morceaux de chaque côté (débloqué pour toute la salle)",
    "Accès complet à l'Annuaire des DJs & Artistes et à leurs disponibilités dédicaces",
    "Recherches musicales et reconnaissance sonore automatique TikTok 24h/24",
    "Exposition de votre catalogue public dans l'Annuaire communautaire",
    "Cumul automatique des jours offerts par parrainage (et inclus d'office pour les Artistes Vérifiés)"
]

const lienPersonnel = computed(() => {
    const code = espaceParrainage.value?.code_parrainage
    if (!code) return ''
    return `${window.location.origin}/creation-compte?ref=${encodeURIComponent(code)}`
})

const pourcentagePalier = computed(() => {
    if (!espaceParrainage.value) return 0
    return Math.round((espaceParrainage.value.progression_palier / espaceParrainage.value.objectif_palier) * 100)
})

const libelleStatutActuel = computed(() => {
    const d = espaceParrainage.value
    if (!d) return 'Compte Gratuit'
    if (d.est_admin) return 'Premium actif · Administrateur'
    if (d.est_artiste) return 'Premium inclus · Artiste Vérifié'
    if (d.premium_permanent) return 'Premium actif · Illimité'
    if (d.est_premium && d.jours_premium_restants) {
        return `Premium actif · ${d.jours_premium_restants} jour${d.jours_premium_restants > 1 ? 's' : ''} restant${d.jours_premium_restants > 1 ? 's' : ''}`
    }
    return 'Compte Gratuit actif'
})

const chargerEspace = async () => {
    const token = localStorage.getItem('token')
    if (!token || !estConnecte.value) {
        isLoading.value = false
        return
    }
    try {
        const res = await fetch('/api/parrainage/mon-espace', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            espaceParrainage.value = await res.json()
            localStorage.setItem('est_premium', espaceParrainage.value.est_premium ? 'true' : 'false')
        }
    } catch (e) {
        showToast("Impossible de charger votre espace Parrainage.", 'error')
    } finally {
        isLoading.value = false
    }
}

const copierLien = async () => {
    if (!lienPersonnel.value) return
    try {
        await navigator.clipboard.writeText(lienPersonnel.value)
        copieOk.value = true
        showToast("Lien d'invitation copié ! Envoyez-le à vos potes sur Messenger ou TikTok.", 'success', 3400)
        setTimeout(() => { copieOk.value = false }, 2800)
    } catch (e) {
        showToast("Impossible de copier automatiquement le lien.", 'error')
    }
}

const partagerLienMobile = async () => {
    if (!lienPersonnel.value) return
    if (!peutPartagerNatif) {
        await copierLien()
        return
    }
    try {
        await navigator.share({
            title: 'TrackDeck — Échange sécurisé de dubplates & exclus',
            text: "Rejoins-moi sur TrackDeck pour échanger nos sons en toute sécurité (aperçu 20s avant validation) :",
            url: lienPersonnel.value
        })
    } catch (e) {
        // Annulé par l'utilisateur
    }
}

onMounted(async () => {
    await chargerConfigSite()
    if (premiumVisiblePourMoi.value) {
        chargerEspace()
    } else {
        isLoading.value = false
    }
})
</script>

<template>
    <div class="page-shell">
        <div v-if="!configSiteChargee" style="text-align: center; color: var(--text-muted); padding: 64px 20px;">
            Chargement...
        </div>

        <section v-else-if="!premiumVisiblePourMoi" class="card card-yellow" style="max-width: 560px; margin: 36px auto; text-align: center; padding: 42px 28px;">
            <div class="icon icon-yellow" style="width: 54px; height: 54px; margin: 0 auto 16px auto;">
                <UiIcon name="sparkles" :size="24" />
            </div>
            <h1 style="font-size: 1.55rem; margin: 0 0 10px 0;">TrackDeck est 100 % gratuit</h1>
            <p style="color: var(--text-secondary); font-size: 0.93rem; line-height: 1.6; margin: 0 0 24px 0;">
                Profitez dès maintenant de toutes les fonctionnalités disponibles gratuitement sur la plateforme.
            </p>
            <RouterLink to="/" class="btn btn-primary">
                <span>Retour à l'accueil</span>
            </RouterLink>
        </section>

        <template v-else>
        <header class="main-header">
            <div class="eyebrow-tag">
                <UiIcon name="crown" :size="14" />
                <span>Offre & Parrainage communautaire</span>
            </div>
            <h1>Gratuit ou <span class="highlight">Premium</span>, sans mauvaise surprise.</h1>
            <p>
                Les échanges 1 contre 1 et les transferts restent gratuits pour tout le monde. Débloquez gratuitement le Premium en invitant vos amis DJs sur la plateforme.
            </p>
        </header>

        <!-- BANDEAU STATUT ACTUEL SI CONNECTÉ -->
        <section v-if="estConnecte && !isLoading && espaceParrainage" class="current-plan-strip" :class="{ 'is-prem': espaceParrainage.est_premium }">
            <div style="display: flex; align-items: center; gap: 12px;">
                <div :class="espaceParrainage.est_premium ? 'icon icon-yellow' : 'icon icon-green'">
                    <UiIcon :name="espaceParrainage.est_premium ? 'crown' : 'user'" :size="19" />
                </div>
                <div>
                    <strong style="color: var(--text-primary); font-size: 0.96rem; display: block;">{{ libelleStatutActuel }}</strong>
                    <span style="font-size: 0.82rem; color: var(--text-secondary);">
                        <template v-if="espaceParrainage.jours_totaux_gagnes > 0">
                            {{ espaceParrainage.jours_totaux_gagnes }} jours de Premium déjà gagnés grâce à vos invitations.
                        </template>
                        <template v-else-if="espaceParrainage.est_artiste">
                            En tant qu'Artiste Vérifié, le Premium est inclus automatiquement sur votre compte.
                        </template>
                        <template v-else>
                            Invitez 3 amis actifs ci-dessous pour activer 7 jours de Premium offerts.
                        </template>
                    </span>
                </div>
            </div>

            <span :class="espaceParrainage.est_premium ? 'status-pill pill-gold' : 'status-pill pill-muted'">
                {{ espaceParrainage.est_premium ? 'Premium actif' : 'Formule Gratuite' }}
            </span>
        </section>

        <!-- COMPARATIF CLAIR GRATUIT VS PREMIUM -->
        <section class="plans-grid">
            <!-- CARTE GRATUIT -->
            <article class="plan-card plan-free">
                <div class="plan-head">
                    <span class="status-pill pill-green">Accessible à tous</span>
                    <h2>Compte Gratuit</h2>
                    <p>Tout le nécessaire pour échanger vos dubplates en face à face et remplir votre coffre.</p>
                </div>

                <ul class="plan-features">
                    <li v-for="(txt, idx) in avantagesGratuit" :key="idx">
                        <span class="feat-icon feat-lagoon">
                            <UiIcon name="check" :size="13" :stroke-width="2.5" />
                        </span>
                        <span>{{ txt }}</span>
                    </li>
                </ul>

                <div class="plan-bottom">
                    <RouterLink v-if="!estConnecte" to="/creation-compte" class="btn btn-lagoon" style="width: 100%;">
                        <span>Créer mon compte gratuit</span>
                        <UiIcon name="arrow-right" :size="15" />
                    </RouterLink>
                    <div v-else class="plan-included-note">
                        Inclus à vie sur votre compte
                    </div>
                </div>
            </article>

            <!-- CARTE PREMIUM -->
            <article class="plan-card plan-premium">
                <div class="plan-head">
                    <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;">
                        <span class="status-pill pill-gold">
                            <UiIcon name="crown" :size="12" />
                            <span>Avantages avancés</span>
                        </span>
                        <span class="soon-tag">Abonnement payant bientôt disponible</span>
                    </div>
                    <h2>TrackDeck Premium</h2>
                    <p>Gros échanges groupés jusqu'à 5 sons, exploration des bacs publics et échanges automatiques 24h/24.</p>
                </div>

                <ul class="plan-features">
                    <li v-for="(txt, idx) in avantagesPremium" :key="idx">
                        <span class="feat-icon feat-sunset">
                            <UiIcon name="check" :size="13" :stroke-width="2.5" />
                        </span>
                        <span>{{ txt }}</span>
                    </li>
                </ul>

                <div class="plan-bottom">
                    <a v-if="estConnecte" href="#espace-parrainage" class="btn btn-primary" style="width: 100%;">
                        <UiIcon name="gift" :size="16" />
                        <span>Débloquer 7 jours gratuits par parrainage</span>
                    </a>
                    <RouterLink v-else to="/creation-compte" class="btn btn-primary" style="width: 100%;">
                        <UiIcon name="gift" :size="16" />
                        <span>S'inscrire et obtenir mon lien de parrainage</span>
                    </RouterLink>
                    <p class="artist-free-note">
                        Vous êtes producteur ou chanteur ? Les comptes <strong>Artistes Vérifiés</strong> bénéficient gratuitement du statut Premium.
                    </p>
                </div>
            </article>
        </section>

        <!-- SYSTÈME DE PARRAINAGE COMPLET -->
        <section id="espace-parrainage" class="referral-section card card-yellow">
            <div class="ref-header-grid">
                <div>
                    <div class="eyebrow-tag" style="margin-bottom: 6px;">
                        <UiIcon name="gift" :size="14" />
                        <span>Parrainage entre DJs</span>
                    </div>
                    <h2 style="font-size: 1.38rem; margin-bottom: 8px;">3 potes actifs = 7 jours de Premium offerts</h2>
                    <p style="max-width: 580px;">
                        Envoyez votre lien personnel sur Messenger, WhatsApp ou TikTok. Dès que <strong>3 amis invités</strong> créent leur compte et réalisent chacun un premier échange complet, vous recevez automatiquement <strong>7 jours de Premium</strong> (et une notification dans votre cloche).
                    </p>
                </div>

                <!-- ÉTAPES SIMPLES -->
                <div class="ref-mini-steps">
                    <div class="ref-step-pill">
                        <span class="mono">01</span>
                        <span>Partagez votre lien perso</span>
                    </div>
                    <div class="ref-step-pill">
                        <span class="mono">02</span>
                        <span>3 amis font 1 échange chacun</span>
                    </div>
                    <div class="ref-step-pill is-reward">
                        <span class="mono">+7j</span>
                        <span>Premium activé automatiquement</span>
                    </div>
                </div>
            </div>

            <!-- INVITÉ DÉCONNECTÉ -->
            <div v-if="!estConnecte" class="ref-guest-cta">
                <p style="margin: 0; color: var(--text-primary); font-size: 0.9rem;">
                    Connectez-vous ou créez votre compte gratuit en 15 secondes pour récupérer votre lien personnel d'invitation.
                </p>
                <div style="display: flex; gap: 10px; flex-wrap: wrap;">
                    <RouterLink to="/connexion" class="btn btn-ghost">Se connecter</RouterLink>
                    <RouterLink to="/creation-compte" class="btn btn-primary">Créer mon compte</RouterLink>
                </div>
            </div>

            <!-- TABLEAU DE BORD PARRAINAGE CONNECTÉ -->
            <div v-else-if="espaceParrainage" class="ref-dashboard">
                <!-- LIEN PERSONNEL COPIABLE & PARTAGEABLE -->
                <div class="ref-link-box">
                    <label class="micro-label">Votre lien d'invitation personnel</label>
                    <div class="ref-link-row">
                        <input
                            type="text"
                            readonly
                            :value="lienPersonnel"
                            class="input-field mono ref-readonly-input"
                            @focus="$event.target.select()"
                        >
                        <button type="button" class="btn btn-primary" @click="copierLien">
                            <UiIcon :name="copieOk ? 'check' : 'copy'" :size="15" />
                            <span>{{ copieOk ? 'Lien copié' : 'Copier le lien' }}</span>
                        </button>
                        <button v-if="peutPartagerNatif" type="button" class="btn btn-lagoon" @click="partagerLienMobile">
                            <UiIcon name="share" :size="15" />
                            <span>Partager</span>
                        </button>
                    </div>
                </div>

                <!-- JAUGE DE PROGRESSION VERS LES PROCHAINS 7 JOURS -->
                <div class="ref-progress-card">
                    <div class="ref-progress-top">
                        <div>
                            <strong style="color: var(--text-primary); font-size: 0.95rem;">
                                Progression vers vos 7 prochains jours offerts
                            </strong>
                            <p style="margin: 2px 0 0 0; font-size: 0.81rem; color: var(--text-secondary);">
                                Encore <strong>{{ espaceParrainage.restant_pour_prochain_palier }}</strong> ami{{ espaceParrainage.restant_pour_prochain_palier > 1 ? 's' : '' }} validé{{ espaceParrainage.restant_pour_prochain_palier > 1 ? 's' : '' }} pour débloquer +7 jours (cumulable tous les 3 amis).
                            </p>
                        </div>
                        <span class="code-pill">{{ espaceParrainage.progression_palier }} / {{ espaceParrainage.objectif_palier }}</span>
                    </div>

                    <div class="ref-slots-grid">
                        <div
                            v-for="slot in 3"
                            :key="slot"
                            class="ref-slot-item"
                            :class="{ 'is-filled': slot <= espaceParrainage.progression_palier }"
                        >
                            <UiIcon :name="slot <= espaceParrainage.progression_palier ? 'check' : 'user'" :size="15" />
                            <span>Ami {{ slot }}</span>
                        </div>
                    </div>

                    <div class="progress-track" style="height: 8px; margin-top: 12px;">
                        <div class="progress-fill fill-yellow" :style="{ width: `${pourcentagePalier}%` }"></div>
                    </div>
                </div>

                <!-- LISTE DES AMIS INVITÉS -->
                <div class="ref-friends-box">
                    <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px;">
                        <strong style="color: var(--text-primary); font-size: 0.9rem;">
                            Amis inscrits avec votre lien ({{ espaceParrainage.nb_invites_total }})
                        </strong>
                        <span style="font-size: 0.79rem; color: var(--accent-lagoon); font-weight: 700;">
                            {{ espaceParrainage.nb_invites_valides }} validé{{ espaceParrainage.nb_invites_valides > 1 ? 's' : '' }}
                        </span>
                    </div>

                    <ul v-if="espaceParrainage.filleuls.length > 0" class="ref-friends-list">
                        <li v-for="ami in espaceParrainage.filleuls" :key="ami.id" class="ref-friend-row">
                            <div style="display: flex; align-items: center; gap: 10px;">
                                <span class="friend-initial">{{ ami.pseudo.slice(0, 1).toUpperCase() }}</span>
                                <div>
                                    <strong style="color: var(--text-primary); font-size: 0.88rem; display: block;">{{ ami.pseudo }}</strong>
                                    <span class="mono" style="font-size: 0.72rem; color: var(--text-muted);">Inscrit le {{ ami.date }}</span>
                                </div>
                            </div>
                            <span v-if="ami.valide" class="status-pill pill-green">
                                <UiIcon name="check" :size="12" />
                                <span>1er échange validé</span>
                            </span>
                            <span v-else class="status-pill pill-muted">
                                <UiIcon name="clock" :size="12" />
                                <span>En attente du 1er échange</span>
                            </span>
                        </li>
                    </ul>
                    <p v-else style="margin: 0; padding: 18px 12px; text-align: center; color: var(--text-muted); font-size: 0.84rem;">
                        Aucun ami inscrit pour le moment. Partagez votre lien ci-dessus pour lancer le compteur !
                    </p>
                </div>
            </div>
        </section>
        </template>
    </div>
</template>

<style scoped>
.current-plan-strip {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
    padding: 16px 20px;
    border-radius: 18px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    margin-bottom: 22px;
}

.current-plan-strip.is-prem {
    border-color: var(--accent-mango-border);
    background: var(--bg-pending);
}

.plans-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
    margin-bottom: 28px;
    align-items: stretch;
}

.plan-card {
    border-radius: 22px;
    padding: 28px 24px;
    display: flex;
    flex-direction: column;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    box-shadow: 0 2px 12px rgba(23, 21, 18, 0.04);
}

.plan-free {
    border-top: 4px solid var(--accent-lagoon);
}

.plan-premium {
    border-top: 4px solid var(--accent-coral);
}

.plan-head h2 {
    font-size: 1.35rem;
    margin: 12px 0 6px 0;
    color: var(--text-primary);
}

.plan-head p {
    font-size: 0.88rem;
    color: var(--text-secondary);
    line-height: 1.55;
    margin: 0 0 20px 0;
}

.soon-tag {
    font-size: 0.72rem;
    font-weight: 600;
    color: var(--text-secondary);
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    padding: 3px 9px;
    border-radius: 999px;
}

.plan-features {
    list-style: none;
    padding: 0;
    margin: 0 0 24px 0;
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.plan-features li {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    font-size: 0.87rem;
    color: var(--text-primary);
    line-height: 1.48;
}

.feat-icon {
    width: 21px;
    height: 21px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    margin-top: 1px;
}

.feat-lagoon {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.feat-sunset {
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.plan-bottom {
    margin-top: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.plan-included-note {
    text-align: center;
    padding: 12px;
    border-radius: 12px;
    background: var(--accent-lagoon-soft);
    border: 1px solid var(--accent-lagoon-border);
    color: var(--accent-lagoon-ink);
    font-size: 0.85rem;
    font-weight: 700;
}

.artist-free-note {
    font-size: 0.78rem;
    color: var(--text-secondary);
    text-align: center;
    line-height: 1.45;
    margin: 0;
}

.artist-free-note strong {
    color: var(--accent-mango-ink);
}

/* SECTION PARRAINAGE */
.referral-section {
    padding: 28px 24px;
}

.ref-header-grid {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 20px;
    flex-wrap: wrap;
    margin-bottom: 22px;
}

.ref-mini-steps {
    display: flex;
    flex-direction: column;
    gap: 7px;
    min-width: 240px;
}

.ref-step-pill {
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 9px 12px;
    border-radius: 12px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    font-size: 0.81rem;
    color: var(--text-primary);
    font-weight: 600;
}

.ref-step-pill .mono {
    color: var(--accent-coral);
    font-weight: 700;
    font-size: 0.76rem;
}

.ref-step-pill.is-reward {
    border-color: var(--accent-lagoon-border);
    background: var(--accent-lagoon-soft);
}

.ref-step-pill.is-reward .mono {
    color: var(--accent-lagoon);
}

.ref-guest-cta {
    padding: 18px;
    border-radius: 16px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
}

.ref-dashboard {
    display: flex;
    flex-direction: column;
    gap: 16px;
}

.ref-link-box,
.ref-progress-card,
.ref-friends-box {
    padding: 16px 18px;
    border-radius: 16px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
}

.micro-label {
    display: block;
    font-size: 0.77rem;
    font-weight: 700;
    color: var(--accent-mango-ink);
    margin-bottom: 8px;
}

.ref-link-row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.ref-readonly-input {
    flex: 1;
    min-width: 210px;
    font-size: 14px !important;
    color: var(--text-primary);
    background: var(--bg-surface) !important;
}

.ref-progress-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 14px;
}

.ref-slots-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
}

.ref-slot-item {
    padding: 10px;
    border-radius: 11px;
    border: 1px dashed var(--border-strong);
    background: var(--bg-surface);
    color: var(--text-muted);
    font-size: 0.81rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
}

.ref-slot-item.is-filled {
    border-style: solid;
    border-color: var(--accent-lagoon-border);
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon-ink);
}

.ref-friends-list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 8px;
}

.ref-friend-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    padding: 10px 12px;
    border-radius: 12px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
}

.friend-initial {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: var(--accent-coral);
    color: #FFFFFF;
    font-weight: 800;
    font-size: 0.82rem;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

@media (max-width: 820px) {
    .plans-grid {
        grid-template-columns: 1fr;
    }

    .plan-card,
    .referral-section {
        padding: 22px 16px;
    }

    .ref-mini-steps {
        width: 100%;
    }

    .ref-link-row {
        flex-direction: column;
    }

    .ref-link-row .btn {
        width: 100%;
    }
}
</style>
