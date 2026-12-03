<script setup>
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import UiIcon from '../components/UiIcon.vue'
import AnnuaireView from './AnnuaireView.vue'
import RecherchesView from './RecherchesView.vue'

const route = useRoute()
const router = useRouter()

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
        ? 'Catalogues publics des DJs et disponibilités des artistes certifiés.'
        : 'Trouvez un morceau rare entendu sur TikTok ou répondez aux annonces.'
})
</script>

<template>
    <div class="explorer-shell">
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
    background: var(--accent-lagoon-grad);
    color: #04221F;
    box-shadow: 0 4px 14px rgba(21, 203, 184, 0.26);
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
