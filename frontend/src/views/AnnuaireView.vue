<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const accesRefusePremium = ref(false)
const recherche = ref('')
const djsCatalogue = ref([])
const djOuvertId = ref(null)

let debounceId = null

const chargerAnnuaire = async () => {
    if (!token) {
        accesRefusePremium.value = true
        isLoading.value = false
        return
    }

    isLoading.value = true
    try {
        const params = recherche.value.trim() ? `?q=${encodeURIComponent(recherche.value.trim())}` : ''
        const res = await fetch(`http://localhost:8000/api/annuaire${params}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (res.status === 403 || res.status === 401) {
            accesRefusePremium.value = true
            return
        }

        if (res.ok) {
            djsCatalogue.value = await res.json()
            if (recherche.value.trim() && djsCatalogue.value.length > 0) {
                djOuvertId.value = djsCatalogue.value[0].dj_id
            }
        }
    } catch (e) {
        showToast("Impossible de charger l'Annuaire des DJs.", 'error')
    } finally {
        isLoading.value = false
    }
}

const surSaisieRecherche = () => {
    if (debounceId) clearTimeout(debounceId)
    debounceId = setTimeout(() => {
        chargerAnnuaire()
    }, 280)
}

const basculerCatalogueDj = (djId) => {
    djOuvertId.value = djOuvertId.value === djId ? null : djId
}

const voirRecherchesDj = (dj) => {
    router.push({ path: '/recherches', query: { dj: dj.dj_id, pseudo: dj.pseudo } })
}

onMounted(() => {
    chargerAnnuaire()
})
</script>

<template>
    <div class="page-shell">
        <header class="main-header">
            <div class="eyebrow-tag eyebrow-green">
                <UiIcon name="users" :size="14" />
                <span>Collections publiques • Consultation des titres uniquement</span>
            </div>
            <h1>Annuaire des <span class="highlight-green">Bibliothèques DJ</span></h1>
            <p>Explorez les catalogues publics de la communauté, repérez les exclusivités disponibles et consultez les recherches actives de chaque DJ pour échanger automatiquement.</p>
        </header>

        <!-- ACCÈS RÉSERVÉ PREMIUM -->
        <div v-if="accesRefusePremium" class="card card-yellow" style="max-width: 560px; margin: 0 auto; text-align: center;">
            <div class="icon icon-yellow" style="margin: 0 auto 18px auto; width: 48px; height: 48px;">
                <UiIcon name="lock" :size="22" />
            </div>
            <h2 style="color: #f4f6f5; margin-bottom: 10px;">Espace réservé aux membres Premium</h2>
            <p style="color: #98a09c; line-height: 1.65; margin-bottom: 26px;">
                L'Annuaire des Bibliothèques, les Recherches musicales et les échanges automatiques font partie de l'abonnement TransferExclus Premium.
            </p>
            <div v-if="!token" style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap;">
                <RouterLink to="/connexion" class="btn btn-yellow">Se connecter</RouterLink>
                <RouterLink to="/creation-compte" class="btn btn-ghost">Créer un compte</RouterLink>
            </div>
        </div>

        <template v-else>
            <div style="max-width: 1060px; margin: 0 auto 30px auto; display: flex; gap: 12px; flex-wrap: wrap;">
                <input
                    v-model="recherche"
                    @input="surSaisieRecherche"
                    type="text"
                    placeholder="Rechercher un pseudo DJ ou un titre précis (ex. AfroDeck, Sunset Groove...)"
                    class="input-field green-focus"
                    style="flex: 1; min-width: 240px;"
                >
                <RouterLink to="/bibliotheque" class="btn btn-ghost">
                    <UiIcon name="settings" :size="16" />
                    <span>Gérer ma visibilité</span>
                </RouterLink>
            </div>

            <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 56px 20px;">
                Chargement des collections publiques...
            </div>

            <div v-else-if="djsCatalogue.length === 0" class="card" style="max-width: 1060px; margin: 0 auto; text-align: center; padding: 52px 24px;">
                <p style="color: #98a09c; font-size: 0.98rem;">
                    Aucun DJ ou morceau public ne correspond à votre recherche pour le moment.
                </p>
            </div>

            <div v-else style="max-width: 1060px; margin: 0 auto; display: flex; flex-direction: column; gap: 20px;">
                <div
                    v-for="dj in djsCatalogue"
                    :key="dj.dj_id"
                    class="card"
                    :class="dj.quetes_actives > 0 ? 'card-yellow' : 'card-green'"
                    style="padding: 28px 32px;"
                >
                    <div style="display: flex; justify-content: space-between; align-items: center; gap: 18px; flex-wrap: wrap;">
                        <div style="display: flex; align-items: center; gap: 16px;">
                            <div :class="dj.quetes_actives > 0 ? 'icon icon-yellow' : 'icon icon-green'" style="width: 48px; height: 48px;">
                                <UiIcon name="disc" :size="22" />
                            </div>
                            <div>
                                <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                                    <h3 style="color: #f4f6f5; font-size: 1.2rem; margin: 0;">{{ dj.pseudo }}</h3>
                                    <span v-if="dj.est_artiste" class="status-pill pill-gold">
                                        <UiIcon name="badge-check" :size="13" />
                                        <span>Artiste Vérifié</span>
                                    </span>
                                    <span
                                        v-if="dj.est_artiste"
                                        style="display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-size: 0.74rem; font-weight: 700;"
                                        :style="dj.dedicaces_ouvertes
                                            ? 'background: rgba(80,227,128,0.12); border: 1px solid rgba(80,227,128,0.32); color: #50E380;'
                                            : 'background: rgba(227,80,80,0.1); border: 1px solid rgba(227,80,80,0.28); color: #eb7b7b;'"
                                    >
                                        <span style="width: 6px; height: 6px; border-radius: 50%; background: currentColor;"></span>
                                        <span>{{ dj.dedicaces_ouvertes ? 'Dédicaces : Ouvertes' : 'Dédicaces : Fermées' }}</span>
                                    </span>
                                    <span v-if="dj.est_moi" class="status-pill pill-green">Votre catalogue</span>
                                </div>
                                <p v-if="dj.est_artiste && dj.message_dedicaces" style="color: #F4C457; font-size: 0.83rem; margin: 5px 0 0 0; font-weight: 600;">
                                    {{ dj.message_dedicaces }}
                                </p>
                                <p style="color: #98a09c; font-size: 0.86rem; margin-top: 5px;">
                                    <template v-if="dj.total_visibles > 0">
                                        <strong style="color: #f4f6f5;">{{ dj.total_visibles }}</strong> titre{{ dj.total_visibles > 1 ? 's' : '' }} visible{{ dj.total_visibles > 1 ? 's' : '' }}
                                        • <strong style="color: #50E380;">{{ dj.total_echangeables }}</strong> disponible{{ dj.total_echangeables > 1 ? 's' : '' }} à l'échange automatique
                                    </template>
                                    <template v-else>
                                        Livraisons officielles en mode privé uniquement
                                    </template>
                                </p>
                            </div>
                        </div>

                        <div style="display: flex; gap: 10px; flex-wrap: wrap;">
                            <button
                                v-if="dj.quetes_actives > 0"
                                type="button"
                                @click="voirRecherchesDj(dj)"
                                class="btn btn-yellow"
                                style="padding: 10px 16px !important; font-size: 0.85rem !important;"
                            >
                                <UiIcon name="radar" :size="15" />
                                <span>{{ dj.quetes_actives }} recherche{{ dj.quetes_actives > 1 ? 's' : '' }} active{{ dj.quetes_actives > 1 ? 's' : '' }}</span>
                            </button>

                            <button
                                v-if="dj.pistes.length > 0"
                                type="button"
                                @click="basculerCatalogueDj(dj.dj_id)"
                                class="btn btn-ghost"
                                style="padding: 10px 16px !important; font-size: 0.85rem !important;"
                            >
                                <span>{{ djOuvertId === dj.dj_id ? 'Masquer les titres' : `Consulter (${dj.pistes.length})` }}</span>
                            </button>
                        </div>
                    </div>

                    <div v-if="djOuvertId === dj.dj_id && dj.pistes.length > 0" style="margin-top: 22px; background: rgba(11,13,12,0.55); border: 1px solid rgba(255,255,255,0.06); border-radius: 12px; padding: 10px 18px; max-height: 350px; overflow-y: auto;">
                        <ul style="list-style: none; padding: 0; margin: 0;">
                            <li
                                v-for="p in dj.pistes"
                                :key="p.id"
                                style="display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 12px 2px; border-bottom: 1px solid rgba(255,255,255,0.04); flex-wrap: wrap;"
                            >
                                <div style="display: flex; align-items: center; gap: 10px; min-width: 0; flex-wrap: wrap;">
                                    <UiIcon name="music" :size="15" style="color: #626965;" />
                                    <span style="color: #f4f6f5; font-size: 0.92rem; word-break: break-word;">{{ p.nom_fichier }}</span>
                                    <CertifiedStamp :artiste="p.artiste_certifie_pseudo" compact />
                                </div>

                                <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                    <span v-if="p.deja_possede" class="status-pill pill-muted">
                                        <span>Déjà dans votre bibliothèque</span>
                                    </span>
                                    <span v-if="p.echangeable" class="status-pill pill-green">
                                        <UiIcon name="check" :size="12" />
                                        <span>Échangeable</span>
                                    </span>
                                    <span v-else class="status-pill pill-gold">
                                        <UiIcon name="lock" :size="12" />
                                        <span>Échange direct uniquement</span>
                                    </span>
                                </div>
                            </li>
                        </ul>
                    </div>
                </div>
            </div>
        </template>
    </div>
</template>
