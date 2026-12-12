<script setup>
import { ref, computed, onMounted } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { uploadAudioCustomEndpoint, validerFichierAudio, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast, askConfirm } from '../utils/toast'
import { obtenirJetonMedia } from '../utils/auth'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'
import PremiumGateCard from '../components/PremiumGateCard.vue'
import SearchableTrackPicker from '../components/SearchableTrackPicker.vue'

const props = defineProps({
    embedded: {
        type: Boolean,
        default: false
    }
})

const route = useRoute()
const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const accesRefusePremium = ref(false)

const recherchesList = ref([])
const propositionsRecues = ref([])
const rechercheTexte = ref('')
const filtreVue = ref('toutes') // 'toutes' | 'mes_recherches'
const filtreDjId = ref(route.query.dj ? parseInt(route.query.dj) : null)
const filtreDjPseudo = ref(route.query.pseudo || '')

const tiktokOuverts = ref({})

// Modale Publier une recherche
const showPublishModal = ref(false)
const nouveauTitre = ref('')
const nouveauLienTiktok = ref('')
const nouvelleDescription = ref('')
const isPublishing = ref(false)

// Modale Répondre à une recherche
const annonceSelectionnee = ref(null)
const etapeReponse = ref(1)
const modeSourceReponse = ref('bibliotheque') // 'bibliotheque' | 'upload'
const mesPistesBiblio = ref([])
const pisteBiblioChoisieId = ref('')
const fichierCandidat = ref(null)
const isScanningAudio = ref(false)
const scanPercent = ref(0)
const scanStatus = ref('')
const erreurScanSonore = ref('')

const propositionVerifieeId = ref(null)
const jetonValidationAuto = ref('')
const recompensesDispo = ref([])
const filtreRecompense = ref('')
const recompenseChoisieId = ref('')
const isFinalizing = ref(false)
const pisteGagnee = ref(null)

const propEnEcouteId = ref(null)
const propMediaTokens = ref({})

const basculerEcouteProposition = async (propId) => {
    if (propEnEcouteId.value === propId) {
        propEnEcouteId.value = null
        return
    }
    const mt = await obtenirJetonMedia('proposition', propId, token)
    if (!mt) {
        showToast("Impossible d'ouvrir l'aperçu audio.", 'error')
        return
    }
    propMediaTokens.value = { ...propMediaTokens.value, [propId]: mt }
    propEnEcouteId.value = propId
}

const recherchesFiltrees = computed(() => {
    let liste = recherchesList.value
    if (filtreVue.value === 'mes_recherches') {
        liste = liste.filter(r => r.est_ma_quete)
    }
    if (filtreDjId.value) {
        liste = liste.filter(r => r.createur_id === filtreDjId.value)
    }
    const terme = rechercheTexte.value.trim().toLowerCase()
    if (terme) {
        liste = liste.filter(r =>
            r.titre_recherche.toLowerCase().includes(terme) ||
            (r.description || '').toLowerCase().includes(terme) ||
            r.createur_pseudo.toLowerCase().includes(terme)
        )
    }
    return liste
})

const recompensesFiltrees = computed(() => {
    const t = filtreRecompense.value.trim().toLowerCase()
    if (!t) return recompensesDispo.value
    return recompensesDispo.value.filter(r => r.nom_fichier.toLowerCase().includes(t))
})

const recompenseSelectionneeDejaPossedee = computed(() => {
    if (!recompenseChoisieId.value) return false
    const item = recompensesDispo.value.find(r => r.id === parseInt(recompenseChoisieId.value))
    return !!item?.deja_possede
})

const chargerRecherches = async () => {
    if (!token) {
        accesRefusePremium.value = true
        isLoading.value = false
        return
    }

    isLoading.value = true
    try {
        const [resAnnonces, resProps] = await Promise.all([
            fetch('/api/quetes', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('/api/quetes/mes-propositions-a-valider', {
                headers: { 'Authorization': `Bearer ${token}` }
            })
        ])

        if (resAnnonces.status === 403 || resAnnonces.status === 401) {
            accesRefusePremium.value = true
            return
        }

        if (resAnnonces.ok) {
            recherchesList.value = await resAnnonces.json()
        }
        if (resProps.ok) {
            propositionsRecues.value = await resProps.json()
        }
    } catch (e) {
        showToast("Impossible de charger les recherches en cours.", 'error')
    } finally {
        isLoading.value = false
    }
}

const effacerFiltreDj = () => {
    filtreDjId.value = null
    filtreDjPseudo.value = ''
    router.replace({ path: '/recherches' })
}

const basculerLecteurTiktok = (id) => {
    tiktokOuverts.value[id] = !tiktokOuverts.value[id]
}

const publierRecherche = async () => {
    if (!nouveauTitre.value.trim()) return
    isPublishing.value = true

    try {
        const res = await fetch('/api/quetes/publier', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                titre_recherche: nouveauTitre.value,
                lien_tiktok: nouveauLienTiktok.value || null,
                description: nouvelleDescription.value || null
            })
        })

        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast((data.detail || "Impossible de publier cette recherche.").replace(/quête/gi, 'recherche'), 'error')
            return
        }

        showToast(
            data.verification_auto
                ? "Recherche publiée avec vérification sonore automatique."
                : "Recherche publiée (validation par extrait de 20s).",
            'success',
            4500
        )
        if (data.avertissement) {
            showToast(data.avertissement, 'warning', 5500)
        }

        nouveauTitre.value = ''
        nouveauLienTiktok.value = ''
        nouvelleDescription.value = ''
        showPublishModal.value = false
        await chargerRecherches()
    } catch (e) {
        showToast("Erreur de connexion au serveur.", 'error')
    } finally {
        isPublishing.value = false
    }
}

const retirerRecherche = async (item) => {
    const ok = await askConfirm({
        title: 'Retirer cette recherche ?',
        message: `Voulez-vous supprimer votre annonce « ${item.titre_recherche} » ?`,
        confirmText: 'Retirer',
        danger: true
    })
    if (!ok) return

    try {
        const res = await fetch(`/api/quetes/${item.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            recherchesList.value = recherchesList.value.filter(r => r.id !== item.id)
            showToast("Annonce retirée.", 'info')
        }
    } catch (e) {
        showToast("Erreur lors de la suppression.", 'error')
    }
}

const chargerMesPistesBiblio = async () => {
    if (!token) return
    try {
        const res = await fetch('/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            const toutes = await res.json()
            mesPistesBiblio.value = (toutes || []).filter(p => !(p.verrouille_par_artiste && !p.est_proprietaire_artiste))
        }
    } catch (e) {
        // Silencieux
    }
}

const ouvrirModaleRepondre = async (item) => {
    annonceSelectionnee.value = item
    etapeReponse.value = 1
    fichierCandidat.value = null
    pisteBiblioChoisieId.value = ''
    erreurScanSonore.value = ''
    scanPercent.value = 0
    scanStatus.value = ''
    propositionVerifieeId.value = null
    jetonValidationAuto.value = ''
    recompensesDispo.value = []
    recompenseChoisieId.value = ''
    filtreRecompense.value = ''
    pisteGagnee.value = null

    if (mesPistesBiblio.value.length === 0) {
        await chargerMesPistesBiblio()
    }
    modeSourceReponse.value = mesPistesBiblio.value.length > 0 ? 'bibliotheque' : 'upload'

    if (!item.verification_auto) {
        try {
            const res = await fetch(`/api/quetes/${item.id}/recompenses`, {
                headers: { 'Authorization': `Bearer ${token}` }
            })
            if (res.ok) {
                recompensesDispo.value = await res.json()
            }
        } catch (e) {
            // Ignorer
        }
    }
}

const fermerModaleRepondre = () => {
    annonceSelectionnee.value = null
}

const surChoixFichierCandidat = (event) => {
    const f = event.target.files[0]
    if (!f) return
    const err = validerFichierAudio(f)
    if (err) {
        showToast(err, 'error')
        fichierCandidat.value = null
        event.target.value = ''
        return
    }
    erreurScanSonore.value = ''
    fichierCandidat.value = f
}

const sourceReponsePrete = computed(() => {
    if (modeSourceReponse.value === 'bibliotheque') {
        return !!pisteBiblioChoisieId.value
    }
    return !!fichierCandidat.value
})

const lancerVerificationSonoreAuto = async () => {
    if (!sourceReponsePrete.value || !annonceSelectionnee.value) return

    isScanningAudio.value = true
    erreurScanSonore.value = ''
    scanPercent.value = 0
    scanStatus.value = modeSourceReponse.value === 'bibliotheque'
        ? "Analyse sonore face à l'extrait TikTok..."
        : "Envoi du fichier..."

    try {
        let res = null
        if (modeSourceReponse.value === 'bibliotheque') {
            scanPercent.value = 60
            const formData = new FormData()
            formData.append('piste_id', String(pisteBiblioChoisieId.value))
            const httpRes = await fetch(`/api/quetes/${annonceSelectionnee.value.id}/verifier-audio`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
                body: formData
            })
            const data = await httpRes.json().catch(() => ({}))
            if (!httpRes.ok) {
                throw new Error(data.detail || "Le morceau ne correspond pas à la recherche.")
            }
            scanPercent.value = 100
            res = data
        } else {
            res = await uploadAudioCustomEndpoint({
                url: `/api/quetes/${annonceSelectionnee.value.id}/verifier-audio`,
                fichier: fichierCandidat.value,
                token,
                onProgress: ({ percent, loadedMB, totalMB, processing }) => {
                    scanPercent.value = percent
                    scanStatus.value = processing
                        ? "Analyse sonore face à l'extrait TikTok..."
                        : `${percent}% (${loadedMB} / ${totalMB} Mo)`
                }
            })
        }

        propositionVerifieeId.value = res.proposition_id
        jetonValidationAuto.value = res.jeton_validation
        recompensesDispo.value = res.recompenses || []
        etapeReponse.value = 2
        showToast("Correspondance sonore confirmée. Sélectionnez votre morceau en retour.", 'success')
    } catch (err) {
        erreurScanSonore.value = (err.message || "Le fichier ne correspond pas à la recherche.").replace(/quête/gi, 'recherche')
        showToast("Aucune correspondance sonore détectée.", 'error')
    } finally {
        isScanningAudio.value = false
    }
}

const confirmerEchangeAutomatique = async () => {
    if (!recompenseChoisieId.value || !annonceSelectionnee.value) {
        showToast("Veuillez sélectionner un morceau en échange.", 'warning')
        return
    }

    isFinalizing.value = true
    try {
        const res = await fetch(`/api/quetes/${annonceSelectionnee.value.id}/finaliser-echange`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                proposition_id: propositionVerifieeId.value,
                jeton_validation: jetonValidationAuto.value,
                piste_recompense_id: parseInt(recompenseChoisieId.value)
            })
        })

        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Erreur lors de la validation de l'échange.", 'error')
            return
        }

        pisteGagnee.value = {
            id: data.piste_recue_id,
            nom: data.piste_recue_nom
        }
        etapeReponse.value = 3
        showToast("Échange terminé. Le morceau a été ajouté à votre bibliothèque.", 'success', 5000)
        await chargerRecherches()
    } catch (e) {
        showToast("Impossible de contacter le serveur.", 'error')
    } finally {
        isFinalizing.value = false
    }
}

const envoyerPropositionManuelle = async () => {
    if (!sourceReponsePrete.value || !recompenseChoisieId.value || !annonceSelectionnee.value) {
        showToast("Sélectionnez votre morceau ainsi que le titre souhaité en retour.", 'warning')
        return
    }

    isScanningAudio.value = true
    erreurScanSonore.value = ''
    scanPercent.value = 0

    try {
        if (modeSourceReponse.value === 'bibliotheque') {
            scanPercent.value = 60
            scanStatus.value = "Transmission de votre proposition..."
            const formData = new FormData()
            formData.append('piste_recompense_id', String(parseInt(recompenseChoisieId.value)))
            formData.append('piste_id', String(pisteBiblioChoisieId.value))
            const httpRes = await fetch(`/api/quetes/${annonceSelectionnee.value.id}/proposer-manuel`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
                body: formData
            })
            const data = await httpRes.json().catch(() => ({}))
            if (!httpRes.ok) {
                throw new Error(data.detail || "Erreur lors de l'envoi.")
            }
            scanPercent.value = 100
        } else {
            await uploadAudioCustomEndpoint({
                url: `/api/quetes/${annonceSelectionnee.value.id}/proposer-manuel`,
                fichier: fichierCandidat.value,
                token,
                extraFields: { piste_recompense_id: parseInt(recompenseChoisieId.value) },
                onProgress: ({ percent, loadedMB, totalMB, processing }) => {
                    scanPercent.value = percent
                    scanStatus.value = processing
                        ? "Génération de l'aperçu de 20s..."
                        : `${percent}% (${loadedMB} / ${totalMB} Mo)`
                }
            })
        }

        showToast("Proposition transmise au demandeur.", 'success', 4500)
        fermerModaleRepondre()
    } catch (err) {
        erreurScanSonore.value = err.message || "Erreur lors de l'envoi."
        showToast(erreurScanSonore.value, 'error')
    } finally {
        isScanningAudio.value = false
    }
}

const telechargerMorceauGagne = async () => {
    if (!pisteGagnee.value) return
    try {
        const res = await fetch(`/api/bibliotheque/telecharger/${pisteGagnee.value.id}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) return
        const blob = await res.blob()
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = pisteGagnee.value.nom
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
        a.remove()
    } catch (e) {
        showToast("Retrouvez votre fichier directement dans votre Bibliothèque.", 'info')
    }
}

const accepterProposition = async (prop) => {
    try {
        const res = await fetch(`/api/quetes/propositions/${prop.id}/accepter`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (res.ok) {
            showToast("Échange validé. Morceau ajouté à votre bibliothèque.", 'success')
            await chargerRecherches()
        } else {
            showToast(data.detail || "Action impossible.", 'error')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const refuserProposition = async (prop) => {
    const ok = await askConfirm({
        title: 'Refuser cette proposition ?',
        message: `Le fichier « ${prop.nom_fichier_propose} » proposé par ${prop.repondant_pseudo} sera décliné et votre recherche restera ouverte.`,
        confirmText: 'Décliner',
        danger: true
    })
    if (!ok) return

    try {
        const res = await fetch(`/api/quetes/propositions/${prop.id}/refuser`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            showToast("Proposition déclinée.", 'info')
            await chargerRecherches()
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const reglerVolumeDoux = (event) => {
    event.target.volume = 0.2
}

onMounted(() => {
    chargerRecherches()
})
</script>

<template>
    <div :class="embedded ? '' : 'page-shell'">
        <header v-if="!embedded" class="main-header" style="display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap;">
            <div>
                <h1>Recherches musicales</h1>
                <p>Publiez un titre rare avec son lien TikTok pour activer la reconnaissance sonore et l'échange automatique.</p>
            </div>
            <button v-if="!accesRefusePremium" type="button" @click="showPublishModal = true" class="btn btn-primary">
                <UiIcon name="plus" :size="16" />
                <span>Publier une recherche</span>
            </button>
        </header>

        <div v-else-if="!accesRefusePremium" style="display: flex; justify-content: flex-end; margin-bottom: 14px;">
            <button type="button" @click="showPublishModal = true" class="btn btn-primary" style="width: 100%; max-width: 280px;">
                <UiIcon name="plus" :size="16" />
                <span>Publier une recherche</span>
            </button>
        </div>

        <!-- PRÉSENTATION CLAIRE DE L'AVANTAGE PREMIUM -->
        <div v-if="accesRefusePremium" style="padding: 8px 0 24px 0;">
            <PremiumGateCard
                title="Recherches musicales & Échanges automatiques 24h/24"
                description="Vous cherchez un edit ou une dubplate entendue sur TikTok ou en soirée ? Publiez votre recherche avec son lien TikTok : la vérification sonore contrôle le fichier proposé et conclut l'échange automatiquement, même pendant que vous dormez."
                :features="[
                    'Publication d’annonces de recherche et réponse aux recherches des autres DJs',
                    'Vérification acoustique automatique anti-arnaque sur extrait TikTok',
                    'Accès inclus à l’Annuaire des DJs et aux salles d’échange jusqu’à 5 morceaux'
                ]"
            />
        </div>

        <template v-else>
            <!-- PROPOSITIONS À VALIDER MANUELLEMENT (ANNONCES SANS LIEN TIKTOK) -->
            <section v-if="propositionsRecues.length > 0" class="card card-green" style="max-width: 1060px; width: 100%; margin: 0 auto 36px auto;">
                <div class="card-title">
                    <div class="icon icon-green">
                        <UiIcon name="waveform" :size="20" />
                    </div>
                    <h2>Propositions en attente de validation ({{ propositionsRecues.length }})</h2>
                </div>
                <p style="margin-bottom: 20px;">
                    Ces annonces ont été publiées sans extrait TikTok de référence. Écoutez l'aperçu sécurisé de 20 secondes avant de confirmer l'échange.
                </p>

                <div style="display: flex; flex-direction: column; gap: 14px;">
                    <div
                        v-for="prop in propositionsRecues"
                        :key="prop.id"
                        style="background: var(--bg-deep); border: 1px solid var(--accent-lagoon-border); border-radius: 15px; padding: 18px 20px;"
                    >
                        <div style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: center;">
                            <div style="flex: 1; min-width: 240px;">
                                <div style="font-size: 0.78rem; color: var(--accent-coral); font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em;">
                                    Recherche : {{ prop.quete_titre }}
                                </div>
                                <div style="color: var(--text-primary); font-weight: 700; margin-top: 5px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                    <span>Proposé par <span style="color: var(--accent-lagoon);">{{ prop.repondant_pseudo }}</span> — {{ prop.nom_fichier_propose }}</span>
                                    <CertifiedStamp :artiste="prop.artiste_certifie_pseudo" compact />
                                    <span v-if="prop.deja_possede" class="status-pill pill-gold">Déjà dans votre bibliothèque</span>
                                </div>
                                <div style="color: var(--text-secondary); font-size: 0.85rem; margin-top: 4px;">
                                    Morceau demandé en échange : <strong style="color: var(--text-primary);">{{ prop.recompense_demandee }}</strong>
                                </div>
                            </div>

                            <div style="display: flex; gap: 10px; flex-wrap: wrap;">
                                <button type="button" @click="basculerEcouteProposition(prop.id)" class="btn btn-ghost" style="padding: 10px 14px !important; font-size: 0.85rem !important;">
                                    <UiIcon :name="propEnEcouteId === prop.id ? 'x' : 'play'" :size="14" />
                                    <span>{{ propEnEcouteId === prop.id ? 'Fermer' : 'Aperçu 20s' }}</span>
                                </button>
                                <button type="button" @click="accepterProposition(prop)" class="btn btn-green" style="padding: 10px 16px !important; font-size: 0.85rem !important;">
                                    <UiIcon name="check" :size="15" />
                                    <span>Valider</span>
                                </button>
                                <button type="button" @click="refuserProposition(prop)" class="btn btn-danger-soft" style="padding: 10px 14px !important; font-size: 0.85rem !important;">
                                    <UiIcon name="x" :size="15" />
                                </button>
                            </div>
                        </div>

                        <div v-if="propEnEcouteId === prop.id && propMediaTokens[prop.id]" style="margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--border-subtle);" @contextmenu.prevent>
                            <audio
                                controls
                                controlslist="nodownload"
                                :src="`/api/quetes/propositions/${prop.id}/ecouter?mt=${encodeURIComponent(propMediaTokens[prop.id])}`"
                                @loadedmetadata="reglerVolumeDoux"
                                style="width: 100%; height: 38px;"
                            ></audio>
                        </div>
                    </div>
                </div>
            </section>

            <!-- BARRE D'OUTILS -->
            <div style="margin: 0 auto 22px auto; display: flex; gap: 10px; flex-wrap: wrap; align-items: center;">
                <div style="flex: 1; min-width: 220px;">
                    <input
                        v-model="rechercheTexte"
                        type="text"
                        placeholder="Filtrer par titre, remix ou pseudo DJ..."
                        class="input-field"
                    >
                </div>

                <div class="segmented-tabs">
                    <button
                        type="button"
                        class="seg-btn"
                        :class="{ 'is-active': filtreVue === 'toutes' }"
                        @click="filtreVue = 'toutes'"
                    >
                        Toutes
                    </button>
                    <button
                        type="button"
                        class="seg-btn"
                        :class="{ 'is-active': filtreVue === 'mes_recherches' }"
                        @click="filtreVue = 'mes_recherches'"
                    >
                        Mes annonces
                    </button>
                </div>
            </div>

            <!-- FILTRE PAR DJ DEPUIS L'ANNUAIRE -->
            <div v-if="filtreDjId" style="max-width: 1060px; margin: 0 auto 24px auto; display: flex; align-items: center; justify-content: space-between; background: var(--accent-coral-soft); border: 1px solid var(--accent-coral-border); padding: 12px 18px; border-radius: 13px;">
                <span style="color: var(--text-primary); font-size: 0.9rem;">
                    Recherches publiées par <strong style="color: var(--accent-coral);">{{ filtreDjPseudo || 'ce DJ' }}</strong>
                </span>
                <button type="button" @click="effacerFiltreDj" class="btn btn-ghost" style="padding: 6px 12px !important; font-size: 0.8rem !important;">
                    <span>Voir tout</span>
                    <UiIcon name="x" :size="13" />
                </button>
            </div>

            <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 60px 20px;">
                Chargement des recherches musicales...
            </div>

            <div v-else-if="recherchesFiltrees.length === 0" class="card" style="max-width: 1060px; margin: 0 auto; text-align: center; padding: 56px 24px;">
                <div class="icon icon-yellow" style="margin: 0 auto 16px auto; width: 48px; height: 48px;">
                    <UiIcon name="radar" :size="22" />
                </div>
                <h3 style="color: var(--text-primary); margin-bottom: 8px; font-size: 1.2rem;">Aucune recherche active pour le moment</h3>
                <p style="color: var(--text-secondary); margin-bottom: 24px;">Déposez la première recherche pour recevoir automatiquement le morceau qu'il vous manque.</p>
                <button type="button" @click="showPublishModal = true" class="btn btn-yellow">
                    <UiIcon name="plus" :size="16" />
                    <span>Publier une recherche</span>
                </button>
            </div>

            <!-- LISTE DES RECHERCHES -->
            <div v-else style="max-width: 1060px; margin: 0 auto; display: flex; flex-direction: column; gap: 20px;">
                <article
                    v-for="r in recherchesFiltrees"
                    :key="r.id"
                    class="card"
                    :class="r.verification_auto ? 'card-green' : 'card-yellow'"
                    style="padding: 26px 28px;"
                >
                    <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; flex-wrap: wrap;">
                        <div style="flex: 1; min-width: 250px;">
                            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px;">
                                <span style="color: var(--text-primary); font-weight: 700; font-size: 0.87rem;">
                                    {{ r.createur_pseudo }}
                                </span>
                                <span style="color: var(--border-strong);">•</span>
                                <span class="mono" style="color: var(--text-muted); font-size: 0.78rem;">{{ r.date }}</span>

                                <span v-if="r.verification_auto" class="status-pill pill-green">
                                    <UiIcon name="shield" :size="13" />
                                    <span>Vérification sonore auto</span>
                                </span>
                                <span v-else class="status-pill pill-gold">
                                    <UiIcon name="clock" :size="13" />
                                    <span>Validation manuelle 20s</span>
                                </span>
                            </div>

                            <h2 style="color: var(--text-primary); font-size: 1.35rem; font-weight: 700; letter-spacing: -0.02em; margin-bottom: 10px; word-break: break-word;">
                                {{ r.titre_recherche }}
                            </h2>

                            <p v-if="r.description" style="color: var(--text-secondary); font-size: 0.93rem; line-height: 1.6; margin-bottom: 16px;">
                                {{ r.description }}
                            </p>

                            <div style="display: inline-flex; align-items: center; gap: 8px; font-size: 0.84rem; color: var(--text-secondary); background: var(--bg-deep); padding: 6px 12px; border-radius: 9px; border: 1px solid var(--border-subtle);">
                                <UiIcon name="disc" :size="15" style="color: var(--accent-coral);" />
                                <span><strong style="color: var(--text-primary);">{{ r.nb_recompenses_dispo }}</strong> titre{{ r.nb_recompenses_dispo > 1 ? 's' : '' }} disponible{{ r.nb_recompenses_dispo > 1 ? 's' : '' }} en échange dans sa bibliothèque</span>
                            </div>
                        </div>

                        <div style="display: flex; flex-direction: column; gap: 10px; min-width: 220px;">
                            <button
                                v-if="r.tiktok_video_id"
                                type="button"
                                @click="basculerLecteurTiktok(r.id)"
                                class="btn btn-ghost"
                            >
                                <UiIcon :name="tiktokOuverts[r.id] ? 'x' : 'video'" :size="16" />
                                <span>{{ tiktokOuverts[r.id] ? 'Fermer l’aperçu TikTok' : 'Écouter l’extrait TikTok' }}</span>
                            </button>

                            <button
                                v-if="!r.est_ma_quete"
                                type="button"
                                @click="ouvrirModaleRepondre(r)"
                                class="btn btn-green"
                            >
                                <UiIcon name="exchange" :size="16" />
                                <span>Proposer ce morceau</span>
                            </button>

                            <button
                                v-else
                                type="button"
                                @click="retirerRecherche(r)"
                                class="btn btn-danger-soft"
                            >
                                <UiIcon name="trash" :size="15" />
                                <span>Retirer ma recherche</span>
                            </button>
                        </div>
                    </div>

                    <!-- LECTEUR TIKTOK INTÉGRÉ -->
                    <div v-if="r.tiktok_video_id && tiktokOuverts[r.id]" class="tiktok-embed-container">
                        <iframe
                            :src="`https://www.tiktok.com/embed/v2/${r.tiktok_video_id}`"
                            class="tiktok-iframe"
                            sandbox="allow-scripts allow-same-origin allow-presentation"
                            referrerpolicy="no-referrer"
                            allow="encrypted-media; fullscreen"
                            scrolling="no"
                            frameborder="0"
                        ></iframe>
                    </div>
                </article>
            </div>
        </template>

        <!-- MODALE 1 : PUBLIER UNE RECHERCHE -->
        <div v-if="showPublishModal" class="modal-overlay" style="display: flex;" @click="showPublishModal = false">
            <div class="card card-yellow" style="max-width: 560px; width: 100%; max-height: 92vh; overflow-y: auto;" @click.stop>
                <div class="card-title" style="justify-content: space-between;">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <div class="icon icon-yellow">
                            <UiIcon name="radar" :size="20" />
                        </div>
                        <h2>Nouvelle recherche</h2>
                    </div>
                    <button type="button" @click="showPublishModal = false" class="btn-icon-plain" aria-label="Fermer">
                        <UiIcon name="x" :size="18" />
                    </button>
                </div>

                <form @submit.prevent="publierRecherche" style="display: flex; flex-direction: column; gap: 18px; margin-top: 14px;">
                    <div>
                        <label class="field-label">Titre recherché (obligatoire)</label>
                        <input
                            v-model="nouveauTitre"
                            type="text"
                            placeholder="Ex. Sunset Groove — Edit 2026 (Version Club)"
                            class="input-field yellow-focus"
                            required
                        >
                    </div>

                    <div>
                        <label class="field-label">
                            Lien TikTok <span style="color: var(--accent-lagoon); font-weight: 600;">(recommandé pour l'échange automatique)</span>
                        </label>
                        <input
                            v-model="nouveauLienTiktok"
                            type="url"
                            placeholder="https://www.tiktok.com/@dj.../video/..."
                            class="input-field green-focus"
                        >
                        <div class="hint-box" :class="nouveauLienTiktok ? 'hint-green' : 'hint-gold'">
                            <UiIcon :name="nouveauLienTiktok ? 'shield' : 'alert'" :size="16" style="margin-top: 2px;" />
                            <span v-if="nouveauLienTiktok">
                                L'extrait audio de la vidéo sera mémorisé pour vérifier automatiquement les fichiers proposés pendant votre absence.
                            </span>
                            <span v-else>
                                Sans lien TikTok de référence, vous devrez écouter un extrait de 20 secondes avant de valider manuellement l'échange.
                            </span>
                        </div>
                    </div>

                    <div>
                        <label class="field-label">Précisions (optionnel)</label>
                        <textarea
                            v-model="nouvelleDescription"
                            rows="3"
                            placeholder="Version complète sans tag vocal, qualité WAV ou MP3 320 kbps..."
                            class="input-field yellow-focus"
                            style="resize: vertical;"
                        ></textarea>
                    </div>

                    <button type="submit" class="btn btn-yellow" :disabled="isPublishing" style="margin-top: 4px;">
                        <UiIcon name="check" :size="17" />
                        <span>{{ isPublishing ? 'Analyse du lien TikTok en cours...' : 'Publier la recherche' }}</span>
                    </button>
                </form>
            </div>
        </div>

        <!-- MODALE 2 : RÉPONDRE À UNE RECHERCHE -->
        <div v-if="annonceSelectionnee" class="modal-overlay" style="display: flex;" @click="fermerModaleRepondre">
            <div class="card card-green" style="max-width: 600px; width: 100%; max-height: 92vh; overflow-y: auto;" @click.stop>
                <div class="card-title" style="justify-content: space-between;">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <div class="icon icon-green">
                            <UiIcon name="exchange" :size="20" />
                        </div>
                        <h2>Proposer le morceau</h2>
                    </div>
                    <button type="button" @click="fermerModaleRepondre" class="btn-icon-plain" aria-label="Fermer">
                        <UiIcon name="x" :size="18" />
                    </button>
                </div>

                <p style="color: var(--text-primary); font-weight: 600; margin-bottom: 20px;">
                    Recherche de {{ annonceSelectionnee.createur_pseudo }} : <span style="color: var(--accent-coral);">{{ annonceSelectionnee.titre_recherche }}</span>
                </p>

                <!-- ÉTAPE 1 -->
                <div v-if="etapeReponse === 1">
                    <div v-if="erreurScanSonore" style="background: var(--accent-danger-soft); border: 1px solid var(--accent-danger-border); color: var(--accent-danger-ink); padding: 14px 16px; border-radius: 12px; margin-bottom: 18px; font-size: 0.88rem; display: flex; gap: 10px; align-items: flex-start;">
                        <UiIcon name="alert" :size="18" style="margin-top: 1px;" />
                        <span>{{ erreurScanSonore }}</span>
                    </div>

                    <!-- CHOIX DE LA SOURCE : BIBLIOTHÈQUE OU FICHIER LOCAL -->
                    <div style="display: flex; gap: 8px; margin-bottom: 16px;">
                        <button
                            type="button"
                            class="btn"
                            :class="modeSourceReponse === 'bibliotheque' ? 'btn-green' : 'btn-ghost'"
                            style="flex: 1; padding: 9px 12px !important; font-size: 0.83rem !important;"
                            :disabled="isScanningAudio"
                            @click="modeSourceReponse = 'bibliotheque'; erreurScanSonore = ''"
                        >
                            <UiIcon name="disc" :size="15" />
                            <span>Depuis ma bibliothèque ({{ mesPistesBiblio.length }})</span>
                        </button>
                        <button
                            type="button"
                            class="btn"
                            :class="modeSourceReponse === 'upload' ? 'btn-green' : 'btn-ghost'"
                            style="flex: 1; padding: 9px 12px !important; font-size: 0.83rem !important;"
                            :disabled="isScanningAudio"
                            @click="modeSourceReponse = 'upload'; erreurScanSonore = ''"
                        >
                            <UiIcon name="upload" :size="15" />
                            <span>Importer un fichier</span>
                        </button>
                    </div>

                    <div v-if="modeSourceReponse === 'bibliotheque'" style="margin-bottom: 20px;">
                        <SearchableTrackPicker
                            v-if="mesPistesBiblio.length > 0"
                            v-model="pisteBiblioChoisieId"
                            :tracks="mesPistesBiblio"
                            placeholder="Rechercher un titre dans votre bibliothèque..."
                            :disabled="isScanningAudio"
                        />
                        <div v-else style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 12px; padding: 14px; font-size: 0.84rem; color: var(--text-secondary); text-align: center;">
                            Aucune piste disponible dans votre bibliothèque. Passez sur « Importer un fichier ».
                        </div>
                    </div>

                    <template v-else>
                        <input type="file" id="upload-repondre-recherche" accept=".mp3,.wav,.flac" style="display: none;" @change="surChoixFichierCandidat" :disabled="isScanningAudio">
                        <label for="upload-repondre-recherche" class="upload-area" style="display: block; margin-top: 0; margin-bottom: 20px;">
                            <div class="upload-icon-circle">
                                <UiIcon :name="fichierCandidat ? 'music' : 'upload'" :size="22" />
                            </div>
                            <p v-if="fichierCandidat" style="color: var(--accent-lagoon); word-break: break-word;">{{ fichierCandidat.name }}</p>
                            <p v-else>Sélectionnez votre fichier audio</p>
                            <span>MP3, WAV, FLAC • Max {{ MAX_UPLOAD_MB }} Mo</span>
                        </label>
                    </template>

                    <div v-if="!annonceSelectionnee.verification_auto" style="margin-bottom: 20px;">
                        <label class="field-label">
                            Morceau demandé en échange dans la bibliothèque de {{ annonceSelectionnee.createur_pseudo }}
                        </label>
                        <select v-model="recompenseChoisieId" class="custom-select">
                            <option value="">Sélectionnez un titre ({{ recompensesDispo.length }} disponibles)</option>
                            <option v-for="r in recompensesDispo" :key="r.id" :value="r.id">
                                {{ r.nom_fichier }}{{ r.artiste_certifie_pseudo ? ` — Officiel (${r.artiste_certifie_pseudo})` : '' }}{{ r.deja_possede ? ' — (Déjà dans votre bibliothèque)' : '' }}
                            </option>
                        </select>
                        <div v-if="recompenseSelectionneeDejaPossedee" class="hint-box hint-gold">
                            <UiIcon name="alert" :size="16" />
                            <span>Vous possédez déjà exactement ce morceau dans votre bibliothèque.</span>
                        </div>
                    </div>

                    <div v-if="isScanningAudio" class="upload-progress-card">
                        <div style="display: flex; justify-content: space-between; font-size: 0.84rem; color: var(--text-primary); margin-bottom: 8px; gap: 8px; flex-wrap: wrap;">
                            <span>Vérification d'authenticité sonore</span>
                            <span style="color: var(--accent-lagoon); font-weight: 700;">{{ scanStatus }}</span>
                        </div>
                        <div class="progress-track">
                            <div class="progress-fill fill-green" :style="{ width: `${scanPercent}%` }"></div>
                        </div>
                    </div>

                    <button
                        v-if="annonceSelectionnee.verification_auto"
                        type="button"
                        @click="lancerVerificationSonoreAuto"
                        class="btn btn-green"
                        style="width: 100%;"
                        :disabled="isScanningAudio || !sourceReponsePrete"
                    >
                        <UiIcon name="shield" :size="17" />
                        <span>{{ isScanningAudio ? 'Analyse sonore en cours...' : 'Vérifier mon morceau et choisir un titre' }}</span>
                    </button>

                    <button
                        v-else
                        type="button"
                        @click="envoyerPropositionManuelle"
                        class="btn btn-yellow"
                        style="width: 100%;"
                        :disabled="isScanningAudio || !sourceReponsePrete || !recompenseChoisieId"
                    >
                        <UiIcon name="upload" :size="17" />
                        <span>{{ isScanningAudio ? 'Envoi en cours...' : 'Transmettre ma proposition' }}</span>
                    </button>
                </div>

                <!-- ÉTAPE 2 : CHOIX DU TITRE EN RETOUR -->
                <div v-else-if="etapeReponse === 2">
                    <div style="background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); color: var(--accent-lagoon-ink); padding: 14px 16px; border-radius: 12px; margin-bottom: 18px; display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 0.9rem;">
                        <UiIcon name="check" :size="18" />
                        <span>Correspondance sonore confirmée. Sélectionnez le titre que vous souhaitez recevoir :</span>
                    </div>

                    <input
                        v-if="recompensesDispo.length > 5"
                        v-model="filtreRecompense"
                        type="text"
                        placeholder="Filtrer les titres disponibles..."
                        class="input-field green-focus"
                        style="margin-bottom: 12px;"
                    >

                    <div style="max-height: 260px; overflow-y: auto; background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 13px; padding: 8px; margin-bottom: 20px;">
                        <label
                            v-for="rec in recompensesFiltrees"
                            :key="rec.id"
                            style="display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 10px; cursor: pointer; border-bottom: 1px solid var(--border-subtle);"
                            :style="recompenseChoisieId === rec.id ? 'background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon);' : ''"
                        >
                            <input
                                type="radio"
                                name="choix-recompense"
                                :value="rec.id"
                                v-model="recompenseChoisieId"
                                style="accent-color: var(--accent-lagoon); width: 18px; height: 18px;"
                            >
                            <UiIcon name="music" :size="15" style="color: var(--accent-lagoon);" />
                            <span style="color: var(--text-primary); font-weight: 600; font-size: 0.92rem; word-break: break-word; flex: 1;">{{ rec.nom_fichier }}</span>
                            <CertifiedStamp :artiste="rec.artiste_certifie_pseudo" compact />
                            <span v-if="rec.deja_possede" class="status-pill pill-gold">Déjà possédé</span>
                        </label>
                    </div>

                    <div v-if="recompenseSelectionneeDejaPossedee" class="hint-box hint-gold" style="margin-bottom: 16px;">
                        <UiIcon name="alert" :size="16" />
                        <span>Attention : vous possédez déjà exactement ce morceau dans votre bibliothèque.</span>
                    </div>

                    <button
                        type="button"
                        @click="confirmerEchangeAutomatique"
                        class="btn btn-green"
                        style="width: 100%;"
                        :disabled="isFinalizing || !recompenseChoisieId"
                    >
                        <UiIcon name="check" :size="17" />
                        <span>{{ isFinalizing ? 'Validation en cours...' : 'Confirmer l’échange instantané' }}</span>
                    </button>
                </div>

                <!-- ÉTAPE 3 : SUCCÈS -->
                <div v-else-if="etapeReponse === 3" style="text-align: center; padding: 18px 0 6px 0;">
                    <div class="icon icon-green" style="margin: 0 auto 16px auto; width: 52px; height: 52px;">
                        <UiIcon name="check" :size="24" />
                    </div>
                    <h3 style="color: var(--accent-lagoon); margin-bottom: 10px; font-size: 1.25rem;">Échange conclu avec succès</h3>
                    <p style="color: var(--text-secondary); line-height: 1.6; margin-bottom: 24px;">
                        Le titre <strong style="color: var(--text-primary);">« {{ pisteGagnee?.nom }} »</strong> a été ajouté automatiquement à votre Bibliothèque Personnelle.
                    </p>
                    <div style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap;">
                        <button type="button" @click="telechargerMorceauGagne" class="btn btn-green">
                            <UiIcon name="download" :size="16" />
                            <span>Télécharger maintenant</span>
                        </button>
                        <RouterLink to="/bibliotheque" class="btn btn-ghost">
                            <UiIcon name="disc" :size="16" />
                            <span>Ouvrir ma bibliothèque</span>
                        </RouterLink>
                    </div>
                </div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.field-label {
    display: block;
    color: var(--text-primary);
    font-size: 0.86rem;
    font-weight: 700;
    margin-bottom: 8px;
}

.btn-icon-plain {
    background: none;
    border: none;
    color: var(--text-secondary);
    cursor: pointer;
    padding: 4px;
    display: flex;
    align-items: center;
}

.btn-icon-plain:hover {
    color: var(--text-primary);
}

.hint-box {
    margin-top: 10px;
    padding: 12px 14px;
    border-radius: 11px;
    font-size: 0.81rem;
    line-height: 1.5;
    display: flex;
    align-items: flex-start;
    gap: 10px;
}

.hint-green {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon-ink);
    border: 1px solid var(--accent-lagoon-border);
}

.hint-gold {
    background: var(--accent-mango-soft);
    color: var(--accent-mango-ink);
    border: 1px solid var(--accent-mango-border);
}

.tiktok-embed-container {
    margin-top: 22px;
    padding-top: 20px;
    border-top: 1px solid var(--border-subtle);
    display: flex;
    justify-content: center;
}

.tiktok-iframe {
    width: 325px;
    max-width: 100%;
    height: 575px;
    border-radius: 16px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
}
</style>
