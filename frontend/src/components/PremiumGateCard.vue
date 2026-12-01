<script setup>
import { ref, computed, onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import { isRealAccountLoggedIn } from '../utils/auth'
import { showToast } from '../utils/toast'
import UiIcon from './UiIcon.vue'

const props = defineProps({
    title: {
        type: String,
        default: 'Fonctionnalité TransferExclus Premium'
    },
    description: {
        type: String,
        default: "Débloquez les outils avancés d'échange multi-pistes et d'exploration communautaire."
    },
    features: {
        type: Array,
        default: () => [
            "Échanges multi-pistes jusqu'à 5 morceaux de chaque côté dans une même salle",
            "Accès à l'Annuaire des DJs & Artistes et aux catalogues publics",
            "Recherches musicales et reconnaissance sonore automatique 24h/24"
        ]
    },
    compact: {
        type: Boolean,
        default: false
    }
})

const emit = defineEmits(['close'])

const estConnecteReel = ref(isRealAccountLoggedIn())
const infoParrainage = ref(null)
const copieOk = ref(false)
const peutPartagerNatif = typeof navigator !== 'undefined' && typeof navigator.share === 'function'

const lienParrainage = computed(() => {
    const code = infoParrainage.value?.code_parrainage
    if (!code) return ''
    return `${window.location.origin}/creation-compte?ref=${encodeURIComponent(code)}`
})

const chargerResumeParrainage = async () => {
    const token = localStorage.getItem('token')
    if (!token || !estConnecteReel.value) return
    try {
        const res = await fetch('/api/parrainage/mon-espace', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            infoParrainage.value = await res.json()
        }
    } catch (e) {
        // Silencieux
    }
}

const copierMonLien = async () => {
    if (!lienParrainage.value) return
    try {
        await navigator.clipboard.writeText(lienParrainage.value)
        copieOk.value = true
        showToast("Lien de parrainage copié.", 'success')
        setTimeout(() => { copieOk.value = false }, 2600)
    } catch (e) {
        showToast("Impossible de copier automatiquement le lien.", 'error')
    }
}

const partagerMonLien = async () => {
    if (!lienParrainage.value || !peutPartagerNatif) {
        await copierMonLien()
        return
    }
    try {
        await navigator.share({
            title: 'TransferExclus — Échange sécurisé de dubplates & exclus',
            text: "Rejoins-moi sur TransferExclus pour échanger nos sons en toute sécurité (extrait 20s avant validation) :",
            url: lienParrainage.value
        })
    } catch (e) {
        // Partage annulé par l'utilisateur
    }
}

onMounted(() => {
    chargerResumeParrainage()
})
</script>

<template>
    <div class="premium-showcase-card" :class="{ 'is-compact': compact }">
        <div class="psc-top-row">
            <div class="psc-badge">
                <UiIcon name="crown" :size="15" />
                <span>Avantage Premium</span>
            </div>
            <button v-if="compact" type="button" class="psc-close-btn" @click="emit('close')" aria-label="Fermer">
                <UiIcon name="x" :size="17" />
            </button>
        </div>

        <h2 class="psc-title">{{ title }}</h2>
        <p class="psc-desc">{{ description }}</p>

        <ul class="psc-list">
            <li v-for="(item, idx) in features" :key="idx">
                <span class="psc-check">
                    <UiIcon name="check" :size="13" :stroke-width="2.4" />
                </span>
                <span>{{ item }}</span>
            </li>
        </ul>

        <!-- BLOC PARRAINAGE DIRECT SI CONNECTÉ -->
        <div v-if="estConnecteReel" class="psc-referral-box">
            <div class="psc-ref-head">
                <div style="display: flex; align-items: center; gap: 8px;">
                    <UiIcon name="gift" :size="17" style="color: #FFC04D;" />
                    <strong>Débloquez 7 jours gratuits avec vos potes</strong>
                </div>
                <span v-if="infoParrainage" class="status-pill pill-gold">
                    {{ infoParrainage.progression_palier }} / {{ infoParrainage.objectif_palier }} validés
                </span>
            </div>

            <p class="psc-ref-sub">
                Invitez <strong>3 amis</strong> qui créent un compte et réalisent chacun un premier échange : vous recevez automatiquement <strong>7 jours de Premium offerts</strong>.
            </p>

            <div v-if="lienParrainage" class="psc-ref-actions">
                <button type="button" class="btn btn-primary" style="flex: 1;" @click="copierMonLien">
                    <UiIcon :name="copieOk ? 'check' : 'copy'" :size="15" />
                    <span>{{ copieOk ? 'Lien copié' : 'Copier mon lien d’invitation' }}</span>
                </button>
                <button v-if="peutPartagerNatif" type="button" class="btn btn-ghost" @click="partagerMonLien">
                    <UiIcon name="share" :size="15" />
                    <span>Partager</span>
                </button>
            </div>
        </div>

        <div class="psc-footer-actions">
            <template v-if="estConnecteReel">
                <RouterLink to="/premium" class="btn btn-ghost" style="width: 100%;" @click="emit('close')">
                    <span>Voir le comparatif Gratuit / Premium & mes parrainages</span>
                    <UiIcon name="arrow-right" :size="15" />
                </RouterLink>
            </template>
            <template v-else>
                <RouterLink to="/creation-compte" class="btn btn-primary" style="flex: 1;" @click="emit('close')">
                    <span>Créer un compte gratuit</span>
                    <UiIcon name="arrow-right" :size="15" />
                </RouterLink>
                <RouterLink to="/connexion" class="btn btn-ghost" style="flex: 1;" @click="emit('close')">
                    <span>Se connecter</span>
                </RouterLink>
                <RouterLink to="/premium" class="psc-text-link" @click="emit('close')">
                    Découvrir les différences Gratuit vs Premium
                </RouterLink>
            </template>
        </div>
    </div>
</template>

<style scoped>
.premium-showcase-card {
    max-width: 590px;
    margin: 0 auto;
    padding: 30px 26px;
    border-radius: 22px;
    background:
        radial-gradient(circle at 100% 0%, rgba(255, 118, 71, 0.16), transparent 56%),
        radial-gradient(circle at 0% 100%, rgba(21, 203, 184, 0.12), transparent 58%),
        linear-gradient(180deg, rgba(22, 34, 44, 0.96) 0%, rgba(15, 25, 33, 0.98) 100%);
    border: 1px solid rgba(255, 176, 66, 0.28);
    box-shadow: 0 24px 60px rgba(3, 8, 12, 0.55);
    text-align: left;
}

.premium-showcase-card.is-compact {
    padding: 24px 20px;
}

.psc-top-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 14px;
}

.psc-badge {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 5px 12px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 700;
    color: #FFC04D;
    background: rgba(255, 192, 77, 0.13);
    border: 1px solid rgba(255, 192, 77, 0.32);
}

.psc-close-btn {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    border: 1px solid var(--border-subtle);
    background: rgba(255, 255, 255, 0.04);
    color: #9FB2BF;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.psc-title {
    color: #FAF6F0;
    font-size: clamp(1.25rem, 2.8vw, 1.52rem);
    line-height: 1.2;
    margin: 0 0 10px 0;
}

.psc-desc {
    color: #9FB2BF;
    font-size: 0.9rem;
    line-height: 1.6;
    margin: 0 0 18px 0;
}

.psc-list {
    list-style: none;
    padding: 0;
    margin: 0 0 20px 0;
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.psc-list li {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    font-size: 0.86rem;
    color: #FAF6F0;
    line-height: 1.45;
}

.psc-check {
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: rgba(21, 203, 184, 0.16);
    color: #15CBB8;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    margin-top: 1px;
}

.psc-referral-box {
    background: rgba(11, 18, 24, 0.78);
    border: 1px solid rgba(255, 192, 77, 0.22);
    border-radius: 15px;
    padding: 16px;
    margin-bottom: 16px;
}

.psc-ref-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    color: #FAF6F0;
    font-size: 0.88rem;
    margin-bottom: 8px;
}

.psc-ref-sub {
    color: #9FB2BF;
    font-size: 0.82rem;
    line-height: 1.5;
    margin: 0 0 13px 0;
}

.psc-ref-sub strong {
    color: #FAF6F0;
}

.psc-ref-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.psc-footer-actions {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
}

.psc-text-link {
    width: 100%;
    text-align: center;
    margin-top: 4px;
    color: #FFC04D;
    font-size: 0.82rem;
    font-weight: 600;
    text-decoration: none;
}

.psc-text-link:hover {
    text-decoration: underline;
}

@media (max-width: 640px) {
    .premium-showcase-card {
        padding: 22px 18px;
    }

    .psc-ref-actions {
        flex-direction: column;
    }
}
</style>
