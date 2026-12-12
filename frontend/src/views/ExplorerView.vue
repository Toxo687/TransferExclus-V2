<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import {
    premiumVisiblePourMoi,
    premiumActifPlateforme,
    configSiteChargee,
    chargerConfigSite
} from '../utils/siteConfig'
import UiIcon from '../components/UiIcon.vue'
import AnnuaireView from './AnnuaireView.vue'
import RecherchesView from './RecherchesView.vue'

const route = useRoute()
const router = useRouter()

onMounted(() => {
    chargerConfigSite()
})

const determinerOngletInitial = () => {
    if (route.path.startsWith('/recherches') || route.query.tab === 'recherches' || route.query.dj) {
        return 'recherches'
    }
    return 'annuaire'
}

const sousOnglet = ref(determinerOngletInitial())

watch(
    () => route.fullPath,
    () => {
        if (route.path.startsWith('/recherches') || route.query.dj) {
            sousOnglet.value = 'recherches'
        } else if (route.path.startsWith('/annuaire')) {
            sousOnglet.value = 'annuaire'
        } else if (route.query.tab === 'recherches' || route.query.tab === 'annuaire') {
            sousOnglet.value = String(route.query.tab)
        }
    }
)

const basculerSousOnglet = (cible) => {
    sousOnglet.value = cible
    const nouveauChemin = cible === 'recherches' ? '/recherches' : '/annuaire'
    if (route.path !== nouveauChemin) {
        router.replace({ path: nouveauChemin })
    }
}

const sousTitreActif = computed(() => {
    return sousOnglet.value === 'annuaire'
        ? 'Bibliothèques publiques des DJs et recherche par pseudo.'
        : 'Trouvez un morceau rare entendu sur TikTok ou répondez aux annonces.'
})
</script>

<template>
    <div class="explorer-shell">
        <div v-if="!configSiteChargee" style="text-align: center; color: var(--text-muted); padding: 64px 20px;">
            Chargement...
        </div>

        <!-- ÉCRAN PROPRE « BIENTÔT DISPONIBLE » QUAND LE MODE PREMIUM EST MASQUÉ (SAUF ADMIN) -->
        <section v-else-if="!premiumVisiblePourMoi" class="card card-yellow coming-soon-card">
            <div class="icon icon-yellow" style="width: 56px; height: 56px; margin: 0 auto 18px auto;">
                <UiIcon name="compass" :size="26" />
            </div>
            <span class="status-pill pill-gold" style="margin-bottom: 14px;">Bientôt disponible</span>
            <h1>Explorer arrive prochainement</h1>
            <p>
                L'Annuaire des DJs et les Recherches musicales automatisées seront ouverts dans une prochaine mise à jour de TrackDeck.
                En attendant, profitez gratuitement de votre bibliothèque, du lecteur intégré, de la messagerie et des échanges sécurisés !
            </p>
            <div class="coming-soon-actions">
                <RouterLink to="/bibliotheque" class="btn btn-primary">
                    <UiIcon name="disc" :size="16" />
                    <span>Ma bibliothèque</span>
                </RouterLink>
                <RouterLink to="/" class="btn btn-ghost">
                    <UiIcon name="exchange" :size="16" />
                    <span>Faire un échange</span>
                </RouterLink>
            </div>
        </section>

        <template v-else>
            <div
                v-if="!premiumActifPlateforme"
                class="admin-preview-strip"
            >
                <UiIcon name="shield" :size="15" />
                <span><strong>Accès Admin uniquement :</strong> cette page affiche « Bientôt disponible » aux autres utilisateurs tant que le mode Premium est désactivé.</span>
            </div>

            <div class="explorer-top-bar">
                <div class="explorer-heading">
                    <h1>Explorer</h1>
                    <p>{{ sousTitreActif }}</p>
                </div>

                <div class="segmented-tabs explorer-switcher">
                    <button
                        type="button"
                        class="seg-btn seg-lagoon"
                        :class="{ 'is-active-lagoon': sousOnglet === 'annuaire' }"
                        @click="basculerSousOnglet('annuaire')"
                    >
                        <UiIcon name="users" :size="15" />
                        <span>Annuaire DJs</span>
                    </button>
                    <button
                        type="button"
                        class="seg-btn"
                        :class="{ 'is-active': sousOnglet === 'recherches' }"
                        @click="basculerSousOnglet('recherches')"
                    >
                        <UiIcon name="radar" :size="15" />
                        <span>Recherches</span>
                    </button>
                </div>
            </div>

            <AnnuaireView v-if="sousOnglet === 'annuaire'" embedded />
            <RecherchesView v-else embedded />
        </template>
    </div>
</template>

<style scoped>
.explorer-shell {
    flex: 1;
    width: 100%;
    max-width: 1020px;
    margin: 0 auto;
    padding: 28px 24px 56px 24px;
}

.explorer-top-bar {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 22px;
}

.explorer-heading h1 {
    font-size: clamp(1.6rem, 3.4vw, 2.15rem);
    margin-bottom: 4px;
}

.explorer-heading p {
    font-size: 0.88rem;
    color: var(--text-secondary);
    margin: 0;
}

.seg-btn.is-active-lagoon {
    background: var(--accent-lagoon);
    color: #FFFFFF;
}

.coming-soon-card {
    max-width: 580px;
    margin: 34px auto;
    text-align: center;
    padding: 42px 28px;
}

.coming-soon-card h1 {
    font-size: clamp(1.45rem, 3.2vw, 1.85rem);
    margin: 0 0 12px 0;
}

.coming-soon-card p {
    color: var(--text-secondary);
    font-size: 0.94rem;
    line-height: 1.6;
    margin: 0 auto 26px auto;
    max-width: 470px;
}

.coming-soon-actions {
    display: flex;
    gap: 10px;
    justify-content: center;
    flex-wrap: wrap;
}

.admin-preview-strip {
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 11px 15px;
    margin-bottom: 18px;
    border-radius: 13px;
    background: var(--accent-mango-soft);
    border: 1px solid var(--accent-mango-border);
    color: var(--accent-mango-ink);
    font-size: 0.83rem;
    line-height: 1.4;
}

@media (max-width: 820px) {
    .explorer-shell {
        padding: 16px 16px 32px 16px;
    }

    .explorer-top-bar {
        flex-direction: column;
        align-items: stretch;
        gap: 12px;
        margin-bottom: 16px;
    }

    .explorer-heading p {
        display: none;
    }

    .explorer-switcher {
        width: 100%;
    }

    .explorer-switcher .seg-btn {
        flex: 1;
    }
}
</style>
