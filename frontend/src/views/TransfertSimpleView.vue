<script setup>
import { ref, computed, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ensureAuthOrGuestToken, isRealAccountLoggedIn } from '../utils/auth'
import { uploadAudioWithProgress, validerFichierAudio, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const isLoggedIn = ref(isRealAccountLoggedIn())

const mesPistes = ref([])
const pisteSelectionneeId = ref('')
const fichierSelectionne = ref(null)
const isDragging = ref(false)

const dureeHeures = ref(168)
const maxTelechargements = ref(0)

const estUsageUnique = computed({
    get: () => maxTelechargements.value === 1,
    set: (coche) => {
        maxTelechargements.value = coche ? 1 : 0
    }
})

const isLoadingPistes = ref(false)
const isSubmitting = ref(false)
const uploadPercent = ref(0)
const uploadDetail = ref('')

const chargerMesPistes = async () => {
    const token = localStorage.getItem('token')
    if (!token) return
    isLoadingPistes.value = true
    try {
        const response = await fetch('http://localhost:8000/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            mesPistes.value = await response.json()
        }
    } catch (error) {
        // Ignorer
    } finally {
        isLoadingPistes.value = false
    }
}

const construirePayloadTransfert = (pisteId) => ({
    piste_id: parseInt(pisteId),
    duree_heures: dureeHeures.value > 0 ? dureeHeures.value : null,
    max_telechargements: maxTelechargements.value > 0 ? maxTelechargements.value : null
})

const creerDepuisBibliotheque = async () => {
    const token = localStorage.getItem('token')
    if (!pisteSelectionneeId.value || !token) {
        showToast("Veuillez sélectionner une piste dans votre bibliothèque.", 'warning')
        return
    }

    isSubmitting.value = true
    try {
        const response = await fetch('http://localhost:8000/api/transferts/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(construirePayloadTransfert(pisteSelectionneeId.value))
        })

        const data = await response.json().catch(() => ({}))
        if (!response.ok) {
            showToast(data.detail || "Impossible de créer le lien de transfert.", 'error')
        } else {
            showToast("Lien de transfert généré.", 'success')
            router.push(`/t/${data.code}`)
        }
    } catch (error) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSubmitting.value = false
    }
}

const verifierEtAffecterFichier = (fichier) => {
    if (!fichier) return
    const erreur = validerFichierAudio(fichier)
    if (erreur) {
        showToast(erreur, 'error')
        fichierSelectionne.value = null
        return
    }
    fichierSelectionne.value = fichier
}

const surSelectionFichier = (event) => {
    verifierEtAffecterFichier(event.target.files[0])
}

const surDropFichier = (event) => {
    isDragging.value = false
    if (event.dataTransfer?.files?.length) {
        verifierEtAffecterFichier(event.dataTransfer.files[0])
    }
}

const uploaderEtCreerLien = async () => {
    if (!fichierSelectionne.value) {
        showToast("Veuillez d'abord sélectionner un fichier audio.", 'warning')
        return
    }

    isSubmitting.value = true
    uploadPercent.value = 0
    uploadDetail.value = 'Démarrage...'

    try {
        const tokenActif = await ensureAuthOrGuestToken()

        const uploadData = await uploadAudioWithProgress(
            fichierSelectionne.value,
            tokenActif,
            ({ percent, loadedMB, totalMB, processing }) => {
                uploadPercent.value = percent
                uploadDetail.value = processing
                    ? "Vérification SHA-256 et aperçu de 20s..."
                    : `${percent}% (${loadedMB} / ${totalMB} Mo)`
            },
            { autoriser_reutilisation: true }
        )

        uploadDetail.value = "Génération du code à 8 caractères..."
        const transfertRes = await fetch('http://localhost:8000/api/transferts/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${tokenActif}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(construirePayloadTransfert(uploadData.id_piste))
        })

        const transfertData = await transfertRes.json().catch(() => ({}))
        if (!transfertRes.ok) {
            showToast(transfertData.detail || "Erreur lors de la création du transfert.", 'error')
            return
        }

        showToast("Piste envoyée et lien créé.", 'success')
        router.push(`/t/${transfertData.code}`)
    } catch (error) {
        showToast(error.message || "Impossible de joindre le serveur.", 'error')
    } finally {
        isSubmitting.value = false
        uploadPercent.value = 0
        uploadDetail.value = ''
    }
}

onMounted(() => {
    if (isLoggedIn.value) {
        chargerMesPistes()
    }
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Retour à l'accueil</span>
            </RouterLink>
        </div>

        <header class="main-header">
            <div class="eyebrow-tag eyebrow-gold">
                <UiIcon name="upload" :size="14" />
                <span>Partage direct orienté DJ</span>
            </div>
            <h1>Offrir une <span class="highlight">piste</span></h1>
            <p>Générez un code secret à 8 caractères, un lien direct et un QR Code accompagnés d'un aperçu sécurisé de 20 secondes.</p>
        </header>

        <div v-if="isSubmitting && uploadDetail" class="upload-progress-card" style="max-width: 1060px; margin: 0 auto 26px auto;">
            <div style="display: flex; justify-content: space-between; font-size: 0.88rem; margin-bottom: 8px; color: #f4f6f5; font-weight: 600; flex-wrap: wrap; gap: 6px;">
                <span>{{ fichierSelectionne?.name }}</span>
                <span style="color: #50E380;">{{ uploadDetail }}</span>
            </div>
            <div class="progress-track">
                <div class="progress-fill fill-green" :style="{ width: `${uploadPercent}%` }"></div>
            </div>
        </div>

        <!-- PARAMÈTRES D'EXPIRATION -->
        <section class="card" style="max-width: 1060px; width: 100%; margin: 0 auto 28px auto; padding: 28px 32px;">
            <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 18px;">
                <div class="icon icon-yellow" style="width: 36px; height: 36px;">
                    <UiIcon name="clock" :size="17" />
                </div>
                <h3 style="color: #f4f6f5; font-size: 1.05rem; margin: 0;">Conditions d'expiration du lien</h3>
            </div>

            <div class="expiration-grid">
                <div>
                    <label style="display: block; font-size: 0.84rem; color: #98a09c; margin-bottom: 8px; font-weight: 600;">Durée de validité</label>
                    <select v-model.number="dureeHeures" class="custom-select" :disabled="isSubmitting">
                        <option :value="24">24 heures</option>
                        <option :value="168">7 jours (Recommandé)</option>
                        <option :value="720">30 jours</option>
                        <option :value="0">Sans limite de durée</option>
                    </select>
                </div>

                <div>
                    <label style="display: block; font-size: 0.84rem; color: #98a09c; margin-bottom: 8px; font-weight: 600;">Limite de téléchargements</label>
                    <select v-model.number="maxTelechargements" class="custom-select" :disabled="isSubmitting">
                        <option :value="0">Illimité</option>
                        <option :value="1">1 seul téléchargement (Usage unique)</option>
                        <option :value="5">5 téléchargements</option>
                        <option :value="10">10 téléchargements</option>
                        <option :value="25">25 téléchargements</option>
                    </select>
                </div>
            </div>

            <!-- CASE DIRECTE : LIEN À USAGE UNIQUE (1 SEUL TÉLÉCHARGEMENT) -->
            <label
                style="margin-top: 18px; padding: 14px 18px; border-radius: 12px; display: flex; align-items: center; gap: 12px; cursor: pointer; user-select: none; transition: all 0.18s ease;"
                :style="estUsageUnique
                    ? 'background: rgba(244, 196, 87, 0.09); border: 1px solid rgba(244, 196, 87, 0.42);'
                    : 'background: rgba(255, 255, 255, 0.025); border: 1px solid rgba(255, 255, 255, 0.08);'"
            >
                <input
                    v-model="estUsageUnique"
                    type="checkbox"
                    style="width: 18px; height: 18px; accent-color: #F4C457; cursor: pointer; flex-shrink: 0;"
                    :disabled="isSubmitting"
                >
                <div>
                    <div style="color: #f4f6f5; font-weight: 700; font-size: 0.92rem;">
                        Lien à usage unique (1 seul téléchargement)
                    </div>
                    <div style="color: #98a09c; font-size: 0.8rem; margin-top: 2px;">
                        Le lien se détruit automatiquement à la seconde où votre destinataire récupère le morceau.
                    </div>
                </div>
            </label>
        </section>

        <main class="dashboard">
            <!-- Option 1 -->
            <div class="card card-yellow" style="display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div class="card-title">
                        <div class="icon icon-yellow">
                            <UiIcon name="disc" :size="20" />
                        </div>
                        <h2>Depuis ma bibliothèque</h2>
                    </div>
                    <p style="margin-bottom: 26px;">Sélectionnez une piste déjà stockée dans votre coffre-fort personnel.</p>

                    <div v-if="!isLoggedIn" style="padding: 26px; background: rgba(11,13,12,0.5); border-radius: 12px; border: 1px solid rgba(255,255,255,0.06); text-align: center;">
                        <p style="color: #98a09c; font-size: 0.9rem; margin-bottom: 18px;">
                            Connectez-vous pour retrouver vos exclusivités sauvegardées et les partager en un clic.
                        </p>
                        <RouterLink to="/connexion" class="btn btn-yellow">
                            <UiIcon name="user" :size="16" />
                            <span>Se connecter</span>
                        </RouterLink>
                    </div>

                    <div v-else-if="isLoadingPistes" style="color: #98a09c; padding: 24px 0; text-align: center;">
                        Chargement de vos pistes...
                    </div>

                    <div v-else-if="mesPistes.length > 0">
                        <select v-model="pisteSelectionneeId" class="custom-select" :disabled="isSubmitting">
                            <option value="">Sélectionnez un morceau ({{ mesPistes.length }})</option>
                            <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">
                                {{ piste.nom_fichier }}{{ piste.artiste_certifie_pseudo ? ` — Officiel (${piste.artiste_certifie_pseudo})` : '' }}
                            </option>
                        </select>
                    </div>

                    <div v-else style="padding: 24px; background: rgba(11,13,12,0.45); border-radius: 12px; border: 1px dashed rgba(255,255,255,0.1); text-align: center; color: #626965;">
                        Votre bibliothèque est encore vide. Utilisez l'import ci-contre.
                    </div>
                </div>

                <button
                    v-if="isLoggedIn"
                    @click="creerDepuisBibliotheque"
                    class="btn btn-yellow"
                    style="width: 100%; margin-top: 28px;"
                    :disabled="isSubmitting || !pisteSelectionneeId"
                >
                    <UiIcon name="link" :size="16" />
                    <span>Générer le lien de transfert</span>
                </button>
            </div>

            <!-- Option 2 -->
            <div class="card card-green" style="display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div class="card-title">
                        <div class="icon icon-green">
                            <UiIcon name="upload" :size="20" />
                        </div>
                        <h2>Importer un fichier</h2>
                    </div>
                    <p>
                        {{ isLoggedIn
                            ? 'Envoyez une nouvelle exclusivité depuis votre ordinateur avec suivi de progression.'
                            : 'Mode Invité actif : envoyez directement un fichier audio pour obtenir votre lien.'
                        }}
                    </p>

                    <input
                        type="file"
                        id="upload-transfert-direct"
                        accept=".mp3,.wav,.flac"
                        style="display: none;"
                        @change="surSelectionFichier"
                        :disabled="isSubmitting"
                    >

                    <label
                        for="upload-transfert-direct"
                        class="upload-area"
                        style="display: block;"
                        :style="isDragging || fichierSelectionne ? 'border-color: rgba(80, 227, 128, 0.55); background: rgba(80, 227, 128, 0.04);' : ''"
                        @dragover.prevent="isDragging = true"
                        @dragleave.prevent="isDragging = false"
                        @drop.prevent="surDropFichier"
                    >
                        <div class="upload-icon-circle">
                            <UiIcon :name="fichierSelectionne ? 'music' : 'upload'" :size="22" />
                        </div>
                        <p v-if="fichierSelectionne" style="color: #50E380; word-break: break-word;">
                            {{ fichierSelectionne.name }}
                            <span style="display: block; color: #98a09c; margin-top: 4px;">
                                {{ (fichierSelectionne.size / (1024 * 1024)).toFixed(1) }} Mo
                            </span>
                        </p>
                        <p v-else>Cliquez ou glissez votre fichier audio ici</p>
                        <span>Formats : MP3, WAV, FLAC • Max {{ MAX_UPLOAD_MB }} Mo</span>
                    </label>
                </div>

                <button
                    @click="uploaderEtCreerLien"
                    class="btn btn-green"
                    style="width: 100%; margin-top: 28px;"
                    :disabled="isSubmitting || !fichierSelectionne"
                >
                    <UiIcon name="arrow-right" :size="17" />
                    <span>{{ isSubmitting ? `Import en cours (${uploadPercent}%)...` : 'Envoyer et créer le lien' }}</span>
                </button>
            </div>
        </main>
    </div>
</template>
