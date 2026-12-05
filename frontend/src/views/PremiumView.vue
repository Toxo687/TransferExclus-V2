<script setup>
import { ref, computed, onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import { isRealAccountLoggedIn } from '../utils/auth'
import { showToast } from '../utils/toast'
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
            title: 'TransferExclus — Échange sécurisé de dubplates & exclus',
            text: "Rejoins-moi sur TransferExclus pour échanger nos sons en toute sécurité (aperçu 20s avant validation) :",
            url: lienPersonnel.value
        })
    } catch (e) {
        // Annulé par l'utilisateur
    }
}

onMounted(() => {
    chargerEspace()
})
</script>

<template>
    <div class="page-shell">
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
                    <strong style="color: #FAF6F0; font-size: 0.96rem; display: block;">{{ libelleStatutActuel }}</strong>
                    <span style="font-size: 0.82rem; color: #9FB2BF;">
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
                    <h2>TransferExclus Premium</h2>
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
                <p style="margin: 0; color: #FAF6F0; font-size: 0.9rem;">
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
                            <strong style="color: #FAF6F0; font-size: 0.95rem;">
                                Progression vers vos 7 prochains jours offerts
                            </strong>
                            <p style="margin: 2px 0 0 0; font-size: 0.8rem; color: #9FB2BF;">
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
                        <strong style="color: #FAF6F0; font-size: 0.9rem;">
                            Amis inscrits avec votre lien ({{ espaceParrainage.nb_invites_total }})
                        </strong>
                        <span style="font-size: 0.78rem; color: #15CBB8; font-weight: 700;">
                            {{ espaceParrainage.nb_invites_valides }} validé{{ espaceParrainage.nb_invites_valides > 1 ? 's' : '' }}
                        </span>
                    </div>

                    <ul v-if="espaceParrainage.filleuls.length > 0" class="ref-friends-list">
                        <li v-for="ami in espaceParrainage.filleuls" :key="ami.id" class="ref-friend-row">
                            <div style="display: flex; align-items: center; gap: 10px;">
                                <span class="friend-initial">{{ ami.pseudo.slice(0, 1).toUpperCase() }}</span>
                                <div>
                                    <strong style="color: #FAF6F0; font-size: 0.88rem; display: block;">{{ ami.pseudo }}</strong>
                                    <span class="mono" style="font-size: 0.72rem; color: #657B8A;">Inscrit le {{ ami.date }}</span>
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
                    <p v-else style="margin: 0; padding: 18px 12px; text-align: center; color: #657B8A; font-size: 0.84rem;">
                        Aucun ami inscrit pour le moment. Partagez votre lien ci-dessus pour lancer le compteur !
                    </p>
                </div>
            </div>
        </section>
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
    border-radius: 16px;
    background: rgba(18, 29, 38, 0.9);
    border: 1px solid var(--border-subtle);
    margin-bottom: 22px;
}

.current-plan-strip.is-prem {
    border-color: rgba(255, 192, 77, 0.3);
    background:
        radial-gradient(circle at 0% 50%, rgba(255, 152, 63, 0.12), transparent 55%),
        rgba(18, 29, 38, 0.92);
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
    border: 1px solid var(--border-subtle);
    box-shadow: 0 18px 44px rgba(3, 8, 12, 0.38);
}

.plan-free {
    background:
        radial-gradient(circle at 100% 0%, rgba(21, 203, 184, 0.11), transparent 55%),
        linear-gradient(180deg, rgba(19, 34, 43, 0.92) 0%, rgba(14, 24, 32, 0.96) 100%);
    border-color: rgba(21, 203, 184, 0.22);
}

.plan-premium {
    background:
        radial-gradient(circle at 100% 0%, rgba(255, 118, 71, 0.16), transparent 55%),
        linear-gradient(180deg, rgba(25, 36, 46, 0.94) 0%, rgba(15, 25, 33, 0.98) 100%);
    border-color: rgba(255, 176, 66, 0.32);
}

.plan-head h2 {
    font-size: 1.35rem;
    margin: 12px 0 6px 0;
}

.plan-head p {
    font-size: 0.88rem;
    color: var(--text-secondary);
    line-height: 1.55;
    margin: 0 0 20px 0;
}

.soon-tag {
    font-size: 0.71rem;
    font-weight: 600;
    color: #9FB2BF;
    background: rgba(255, 255, 255, 0.05);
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
    color: #FAF6F0;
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
    background: rgba(21, 203, 184, 0.16);
    color: #15CBB8;
}

.feat-sunset {
    background: rgba(255, 152, 63, 0.18);
    color: #FFC04D;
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
    background: rgba(21, 203, 184, 0.08);
    border: 1px solid rgba(21, 203, 184, 0.22);
    color: #15CBB8;
    font-size: 0.85rem;
    font-weight: 700;
}

.artist-free-note {
    font-size: 0.77rem;
    color: #9FB2BF;
    text-align: center;
    line-height: 1.45;
    margin: 0;
}

.artist-free-note strong {
    color: #FFC04D;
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
    padding: 8px 12px;
    border-radius: 10px;
    background: rgba(11, 18, 24, 0.72);
    border: 1px solid var(--border-subtle);
    font-size: 0.8rem;
    color: #FAF6F0;
    font-weight: 600;
}

.ref-step-pill .mono {
    color: #FFC04D;
    font-weight: 700;
    font-size: 0.75rem;
}

.ref-step-pill.is-reward {
    border-color: rgba(21, 203, 184, 0.3);
    background: rgba(21, 203, 184, 0.09);
}

.ref-step-pill.is-reward .mono {
    color: #15CBB8;
}

.ref-guest-cta {
    padding: 18px;
    border-radius: 14px;
    background: rgba(11, 18, 24, 0.75);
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
    border-radius: 15px;
    background: rgba(11, 18, 24, 0.75);
    border: 1px solid var(--border-subtle);
}

.micro-label {
    display: block;
    font-size: 0.77rem;
    font-weight: 700;
    color: #FFC04D;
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
    color: #FAF6F0;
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
    border-radius: 10px;
    border: 1px dashed var(--border-strong);
    background: rgba(255, 255, 255, 0.02);
    color: #657B8A;
    font-size: 0.8rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
}

.ref-slot-item.is-filled {
    border-style: solid;
    border-color: rgba(21, 203, 184, 0.4);
    background: rgba(21, 203, 184, 0.13);
    color: #15CBB8;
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
    border-radius: 11px;
    background: rgba(255, 255, 255, 0.025);
    border: 1px solid rgba(255, 244, 230, 0.05);
}

.friend-initial {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: var(--accent-sunset-grad);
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
