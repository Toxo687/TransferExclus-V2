<script setup>
import { ref, computed, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ensureAuthOrGuestToken, isRealAccountLoggedIn } from '../utils/auth'
import { uploadAudioWithProgress, validerFichierAudio, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const isLoggedIn = ref(isRealAccountLoggedIn())

const modeSource = ref('upload') // 'upload' | 'biblio'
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
        showToast("Sélectionnez une piste dans votre bibliothèque.", 'warning')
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
            showToast("Lien de transfert prêt.", 'success')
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
        showToast("Sélectionnez d'abord un fichier audio.", 'warning')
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
                    ? "Vérification SHA-256 et aperçu 20s..."
                    : `${percent}% (${loadedMB} / ${totalMB} Mo)`
            },
            { autoriser_reutilisation: true }
        )

        uploadDetail.value = "Création du lien..."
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

        showToast("Lien créé.", 'success')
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
    <div class="page-shell" style="max-width: 680px;">
        <div class="top-nav-row">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Retour</span>
            </RouterLink>
        </div>

        <header class="main-header">
            <h1>Envoyer un morceau</h1>
            <p>Générez un lien direct et un QR Code avec pré-écoute de 20 secondes.</p>
        </header>

        <div class="card">
            <!-- CHOIX DE LA SOURCE -->
            <div v-if="isLoggedIn" class="segmented-tabs" style="width: 100%; margin-bottom: 20px;">
                <button
                    type="button"
                    class="seg-btn"
                    style="flex: 1;"
                    :class="{ 'is-active': modeSource === 'upload' }"
                    @click="modeSource = 'upload'"
                >
                    <UiIcon name="upload" :size="15" />
                    <span>Importer un fichier</span>
                </button>
                <button
                    type="button"
                    class="seg-btn"
                    style="flex: 1;"
                    :class="{ 'is-active': modeSource === 'biblio' }"
                    @click="modeSource = 'biblio'"
                >
                    <UiIcon name="disc" :size="15" />
                    <span>Ma bibliothèque ({{ mesPistes.length }})</span>
                </button>
            </div>

            <!-- SOURCE A : UPLOAD DEPUIS TÉLÉPHONE / PC -->
            <div v-if="modeSource === 'upload'">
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
                    style="display: block; margin-top: 0;"
                    :style="isDragging || fichierSelectionne ? 'border-color: rgba(244, 244, 246, 0.4);' : ''"
                    @dragover.prevent="isDragging = true"
                    @dragleave.prevent="isDragging = false"
                    @drop.prevent="surDropFichier"
                >
                    <div class="upload-icon-circle">
                        <UiIcon :name="fichierSelectionne ? 'music' : 'upload'" :size="20" />
                    </div>
                    <p v-if="fichierSelectionne" style="word-break: break-word;">
                        {{ fichierSelectionne.name }}
                        <span style="display: block; margin-top: 4px;">
                            {{ (fichierSelectionne.size / (1024 * 1024)).toFixed(1) }} Mo
                        </span>
                    </p>
                    <p v-else>Sélectionner un fichier audio</p>
                    <span>MP3, WAV ou FLAC · Max {{ MAX_UPLOAD_MB }} Mo</span>
                </label>

                <div v-if="isSubmitting && uploadDetail" class="upload-progress-card" style="margin-top: 16px; margin-bottom: 0;">
                    <div style="display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 8px; color: var(--text-primary); gap: 6px;">
                        <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ fichierSelectionne?.name }}</span>
                        <span class="mono">{{ uploadDetail }}</span>
                    </div>
                    <div class="progress-track">
                        <div class="progress-fill" :style="{ width: `${uploadPercent}%` }"></div>
                    </div>
                </div>
            </div>

            <!-- SOURCE B : DEPUIS LA BIBLIOTHÈQUE -->
            <div v-else>
                <div v-if="isLoadingPistes" style="padding: 24px 0; text-align: center; color: var(--text-secondary);">
                    Chargement de vos pistes...
                </div>
                <div v-else-if="mesPistes.length > 0">
                    <select v-model="pisteSelectionneeId" class="custom-select" :disabled="isSubmitting">
                        <option value="">Choisir un titre ({{ mesPistes.length }})</option>
                        <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">
                            {{ piste.nom_fichier }}{{ piste.artiste_certifie_pseudo ? ` · Officiel (${piste.artiste_certifie_pseudo})` : '' }}
                        </option>
                    </select>
                </div>
                <div v-else style="padding: 22px; background: var(--bg-input); border-radius: 12px; text-align: center; font-size: 0.88rem;">
                    Votre bibliothèque est vide. Basculez sur « Importer un fichier ».
                </div>
            </div>

            <!-- RÉGLAGES D'EXPIRATION & USAGE UNIQUE -->
            <div style="margin-top: 22px; padding-top: 20px; border-top: 1px solid var(--border-subtle);">
                <div class="expiration-grid">
                    <div>
                        <label style="display: block; font-size: 0.8rem; color: var(--text-secondary); margin-bottom: 6px; font-weight: 500;">Validité du lien</label>
                        <select v-model.number="dureeHeures" class="custom-select" :disabled="isSubmitting">
                            <option :value="24">24 heures</option>
                            <option :value="168">7 jours</option>
                            <option :value="720">30 jours</option>
                            <option :value="0">Sans limite</option>
                        </select>
                    </div>

                    <div>
                        <label style="display: block; font-size: 0.8rem; color: var(--text-secondary); margin-bottom: 6px; font-weight: 500;">Nombre de téléchargements</label>
                        <select v-model.number="maxTelechargements" class="custom-select" :disabled="isSubmitting">
                            <option :value="0">Illimité</option>
                            <option :value="1">1 seul (Usage unique)</option>
                            <option :value="5">5 téléchargements</option>
                            <option :value="10">10 téléchargements</option>
                            <option :value="25">25 téléchargements</option>
                        </select>
                    </div>
                </div>

                <label
                    style="margin-top: 14px; padding: 13px 15px; border-radius: 12px; display: flex; align-items: center; gap: 12px; cursor: pointer; user-select: none;"
                    :style="estUsageUnique
                        ? 'background: rgba(255, 192, 77, 0.08); border: 1px solid rgba(255, 192, 77, 0.32);'
                        : 'background: var(--bg-input); border: 1px solid var(--border-subtle);'"
                >
                    <input
                        v-model="estUsageUnique"
                        type="checkbox"
                        style="width: 18px; height: 18px; accent-color: #FFC04D; cursor: pointer; flex-shrink: 0;"
                        :disabled="isSubmitting"
                    >
                    <div>
                        <div style="color: var(--text-primary); font-weight: 600; font-size: 0.88rem;">
                            Lien à usage unique (1 seul téléchargement)
                        </div>
                        <div style="color: var(--text-secondary); font-size: 0.78rem; margin-top: 1px;">
                            Autodestruction immédiate dès que le destinataire télécharge le fichier.
                        </div>
                    </div>
                </label>
            </div>

            <button
                v-if="modeSource === 'upload'"
                @click="uploaderEtCreerLien"
                class="btn btn-primary"
                style="width: 100%; margin-top: 22px;"
                :disabled="isSubmitting || !fichierSelectionne"
            >
                <span>{{ isSubmitting ? `Envoi (${uploadPercent}%)...` : 'Générer le lien de partage' }}</span>
                <UiIcon name="arrow-right" :size="16" />
            </button>

            <button
                v-else
                @click="creerDepuisBibliotheque"
                class="btn btn-primary"
                style="width: 100%; margin-top: 22px;"
                :disabled="isSubmitting || !pisteSelectionneeId"
            >
                <UiIcon name="link" :size="16" />
                <span>Générer le lien de partage</span>
            </button>
        </div>
    </div>
</template>
