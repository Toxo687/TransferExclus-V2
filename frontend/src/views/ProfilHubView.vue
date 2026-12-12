<script setup>
import { ref, computed, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { clearGuestSession } from '../utils/auth'
import { usePlayerStore } from '../stores/player'
import { showToast } from '../utils/toast'
import {
    premiumVisiblePourMoi,
    definirEtatAdminSession,
    definirPremiumPlateforme
} from '../utils/siteConfig'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const player = usePlayerStore()
const profil = ref(null)
const isLoading = ref(true)
const copieOk = ref(false)
const peutPartagerNatif = typeof navigator !== 'undefined' && typeof navigator.share === 'function'

const lienInvitationPerso = computed(() => {
    const code = profil.value?.code_parrainage
    if (!code) return ''
    return `${window.location.origin}/ami/${encodeURIComponent(code)}`
})

const libelleOffre = computed(() => {
    if (!profil.value) return 'Compte Gratuit'
    if (profil.value.est_admin) return 'Administrateur · Premium'
    if (profil.value.est_artiste) return 'Artiste Vérifié · Premium'
    if (profil.value.est_premium) {
        if (profil.value.jours_premium_restants) {
            return `Premium · ${profil.value.jours_premium_restants}j restants`
        }
        return 'Premium actif'
    }
    return 'Compte Gratuit'
})

const chargerProfil = async () => {
    const token = localStorage.getItem('token')
    if (!token) {
        router.push('/connexion')
        return
    }
    try {
        const res = await fetch('/api/utilisateurs/moi', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            profil.value = await res.json()
            definirEtatAdminSession(!!profil.value.est_admin)
            if (typeof profil.value.premium_actif_plateforme === 'boolean') {
                definirPremiumPlateforme(profil.value.premium_actif_plateforme)
            }
        } else if (res.status === 401) {
            router.push('/connexion')
        }
    } catch (e) {
        showToast("Impossible de charger votre profil.", 'error')
    } finally {
        isLoading.value = false
    }
}

const copierLienAmi = async () => {
    if (!lienInvitationPerso.value) return
    try {
        await navigator.clipboard.writeText(lienInvitationPerso.value)
        copieOk.value = true
        showToast("Lien d'ami et de parrainage copié.", 'success')
        setTimeout(() => { copieOk.value = false }, 2500)
    } catch (e) {
        showToast("Impossible de copier le lien.", 'error')
    }
}

const partagerLienAmi = async () => {
    if (!lienInvitationPerso.value || !peutPartagerNatif) {
        await copierLienAmi()
        return
    }
    try {
        await navigator.share({
            title: 'Ajoute-moi sur TrackDeck',
            text: `Ajoute-moi en ami sur TrackDeck pour s'envoyer nos sons et codes en un tap :`,
            url: lienInvitationPerso.value
        })
    } catch (e) {
        // Annulé
    }
}

const seDeconnecter = () => {
    player.stopAndReset()
    localStorage.removeItem('token')
    localStorage.removeItem('pseudo')
    localStorage.removeItem('est_admin')
    localStorage.removeItem('est_premium')
    localStorage.removeItem('est_artiste')
    definirEtatAdminSession(false)
    clearGuestSession()
    showToast("Session fermée.", 'info')
    router.push('/')
}

onMounted(() => {
    chargerProfil()
})
</script>

<template>
    <div class="page-shell" style="max-width: 680px;">
        <div v-if="isLoading" style="text-align: center; padding: 48px 16px; color: var(--text-secondary);">
            Chargement de votre espace...
        </div>

        <template v-else-if="profil">
            <!-- CARTE D'IDENTITÉ COMPACTE -->
            <section class="profile-hero-card">
                <div class="profile-hero-top">
                    <div class="profile-big-avatar">
                        {{ profil.pseudo.slice(0, 1).toUpperCase() }}
                    </div>
                    <div style="min-width: 0; flex: 1;">
                        <div style="display: flex; align-items: center; gap: 7px; flex-wrap: wrap;">
                            <h1 class="profile-pseudo">{{ profil.pseudo }}</h1>
                            <UiIcon v-if="profil.est_artiste" name="badge-check" :size="17" style="color: var(--accent-mango-ink);" />
                        </div>
                        <div class="profile-meta-pills">
                            <span v-if="premiumVisiblePourMoi" :class="profil.est_premium ? 'status-pill pill-gold' : 'status-pill pill-muted'">
                                {{ libelleOffre }}
                            </span>
                            <span class="status-pill pill-green">
                                <UiIcon name="shield" :size="12" />
                                <span>{{ profil.nb_echanges_reussis || 0 }} {{ (profil.nb_echanges_reussis || 0) > 1 ? 'échanges réussis' : 'échange réussi' }}</span>
                            </span>
                        </div>
                    </div>
                </div>

                <!-- RACCOURCI LIEN D'AMI -->
                <div v-if="lienInvitationPerso" class="profile-share-box">
                    <div style="font-size: 0.79rem; color: var(--text-secondary); margin-bottom: 8px;">
                        <template v-if="premiumVisiblePourMoi">
                            Votre lien personnel (ajoute en ami et compte pour vos 7j de Premium)
                        </template>
                        <template v-else>
                            Votre lien personnel pour ajouter vos amis en un tap
                        </template>
                    </div>
                    <div style="display: flex; gap: 8px;">
                        <button type="button" class="btn btn-primary" style="flex: 1; min-height: 40px; padding: 9px 14px !important; font-size: 0.83rem !important;" @click="copierLienAmi">
                            <UiIcon :name="copieOk ? 'check' : 'copy'" :size="14" />
                            <span>{{ copieOk ? 'Lien copié' : 'Copier mon lien d’ami' }}</span>
                        </button>
                        <button v-if="peutPartagerNatif" type="button" class="btn btn-ghost" style="min-height: 40px; padding: 9px 14px !important;" @click="partagerLienAmi">
                            <UiIcon name="share" :size="15" />
                        </button>
                    </div>
                </div>
            </section>

            <!-- NAVIGATION CLAIRE VERS TOUS LES ESPACES SECONDAIRES -->
            <nav class="profile-links-stack" aria-label="Menu du compte">
                <RouterLink v-if="profil.est_artiste" to="/espace-artiste" class="hub-row hub-row-gold">
                    <span class="hub-icon icon-gold">
                        <UiIcon name="badge-check" :size="18" />
                    </span>
                    <div class="hub-text">
                        <strong>Mon Studio Artiste</strong>
                        <span>Livraisons certifiées, dédicaces et statistiques</span>
                    </div>
                    <UiIcon name="chevron-right" :size="17" class="hub-arrow" />
                </RouterLink>

                <RouterLink to="/mes-echanges" class="hub-row">
                    <span class="hub-icon icon-lagoon">
                        <UiIcon name="clock" :size="18" />
                    </span>
                    <div class="hub-text">
                        <strong>Mon activité & historique</strong>
                        <span>Salles d'échange, recherches conclues, transferts et signalements</span>
                    </div>
                    <UiIcon name="chevron-right" :size="17" class="hub-arrow" />
                </RouterLink>

                <RouterLink v-if="premiumVisiblePourMoi" to="/premium" class="hub-row">
                    <span class="hub-icon icon-gold">
                        <UiIcon name="gift" :size="18" />
                    </span>
                    <div class="hub-text">
                        <strong>Offre Premium & Parrainage</strong>
                        <span>Comparatif Gratuit / Premium et suivi de vos amis invités</span>
                    </div>
                    <UiIcon name="chevron-right" :size="17" class="hub-arrow" />
                </RouterLink>

                <RouterLink to="/parametres" class="hub-row">
                    <span class="hub-icon icon-neutral">
                        <UiIcon name="settings" :size="18" />
                    </span>
                    <div class="hub-text">
                        <strong>Paramètres & sécurité</strong>
                        <span>Email, mot de passe, clé de secours, certification artiste et RGPD</span>
                    </div>
                    <UiIcon name="chevron-right" :size="17" class="hub-arrow" />
                </RouterLink>

                <RouterLink v-if="profil.est_admin" to="/admin" class="hub-row hub-row-gold">
                    <span class="hub-icon icon-gold">
                        <UiIcon name="shield" :size="18" />
                    </span>
                    <div class="hub-text">
                        <strong>Administration</strong>
                        <span>Gestion des membres, enquêtes de signalements et coffre-fort</span>
                    </div>
                    <UiIcon name="chevron-right" :size="17" class="hub-arrow" />
                </RouterLink>

                <button type="button" class="hub-row hub-row-danger" @click="seDeconnecter">
                    <span class="hub-icon icon-danger-soft">
                        <UiIcon name="logout" :size="18" />
                    </span>
                    <div class="hub-text">
                        <strong>Se déconnecter</strong>
                        <span>Fermer votre session sur cet appareil</span>
                    </div>
                </button>
            </nav>
        </template>
    </div>
</template>

<style scoped>
.profile-hero-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-top: 4px solid var(--accent-coral);
    border-radius: 22px;
    padding: 22px 20px;
    margin-bottom: 16px;
}

.profile-hero-top {
    display: flex;
    align-items: center;
    gap: 14px;
}

.profile-big-avatar {
    width: 54px;
    height: 54px;
    border-radius: 50%;
    background: var(--accent-lagoon);
    color: #FFFFFF;
    font-size: 1.35rem;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.profile-pseudo {
    font-size: 1.35rem;
    margin: 0;
    color: var(--text-primary);
    word-break: break-word;
}

.profile-meta-pills {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    margin-top: 6px;
}

.profile-share-box {
    margin-top: 16px;
    padding-top: 14px;
    border-top: 1px solid var(--border-subtle);
}

.profile-links-stack {
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.hub-row {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 13px;
    padding: 15px 16px;
    border-radius: 17px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    text-decoration: none;
    text-align: left;
    font-family: inherit;
    cursor: pointer;
    transition: border-color 0.16s ease, transform 0.14s ease;
}

.hub-row:hover {
    border-color: var(--border-strong);
}

.hub-row-gold {
    border-color: var(--accent-mango-border);
}

.hub-row-danger {
    border-color: var(--accent-danger-border);
}

.hub-icon {
    width: 40px;
    height: 40px;
    border-radius: 12px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.icon-gold {
    background: var(--accent-mango-soft);
    color: var(--accent-mango-ink);
}

.icon-lagoon {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.icon-neutral {
    background: var(--bg-deep);
    color: var(--text-primary);
}

.icon-danger-soft {
    background: var(--accent-danger-soft);
    color: var(--accent-danger);
}

.hub-text {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
}

.hub-text strong {
    color: var(--text-primary);
    font-size: 0.94rem;
    font-weight: 700;
}

.hub-text span {
    color: var(--text-secondary);
    font-size: 0.79rem;
    line-height: 1.35;
}

.hub-arrow {
    color: var(--text-muted);
    flex-shrink: 0;
}
</style>
