<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ensureAuthOrGuestToken, isRealAccountLoggedIn } from '../utils/auth'
import { uploadAudioWithProgress, validerFichierAudio, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast } from '../utils/toast'

const router = useRouter()
const isLoggedIn = ref(isRealAccountLoggedIn())

const mesPistes = ref([])
const pisteSelectionneeId = ref('')
const fichierSelectionne = ref(null)
const isDragging = ref(false)

// Options d'expiration des Transferts Directs
const dureeHeures = ref(168) // 7 jours par défaut (0 = sans limite)
const maxTelechargements = ref(0) // 0 = illimité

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
        console.error("Erreur lors du chargement de la bibliothèque", error)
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
            showToast("Lien de transfert généré avec succès !", 'success')
            router.push(`/t/${data.code}`)
        }
    } catch (error) {
        showToast("Impossible de joindre le serveur FastAPI.", 'error')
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

        const uploadData = await uploadAudioWithProgress(fichierSelectionne.value, tokenActif, ({ percent, loadedMB, totalMB, processing }) => {
            uploadPercent.value = percent
            uploadDetail.value = processing
                ? "Génération de l'extrait sécurisé de 20s..."
                : `${percent}% (${loadedMB} / ${totalMB} Mo)`
        })

        uploadDetail.value = "Création du code secret à 8 caractères..."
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

        showToast("Piste envoyée et lien de transfert créé !", 'success')
        router.push(`/t/${transfertData.code}`)
    } catch (error) {
        showToast(error.message || "Impossible de joindre le serveur FastAPI.", 'error')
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
            <RouterLink to="/" class="back-link">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Offrir une <span class="highlight">piste</span></h1>
            <p>Générez un code secret à 8 caractères, un lien direct et un QR Code avec extrait sécurisé de 20 secondes.</p>
        </header>

        <!-- BARRE DE PROGRESSION RÉELLE (GROS FICHIERS WAV / FLAC) -->
        <div v-if="isSubmitting && uploadDetail" class="upload-progress-card" style="max-width: 950px; margin: 0 auto 24px auto;">
            <div style="display: flex; justify-content: space-between; font-size: 0.9rem; margin-bottom: 8px; color: white; font-weight: 600; flex-wrap: wrap; gap: 6px;">
                <span>📤 {{ fichierSelectionne?.name }}</span>
                <span style="color: #50E380;">{{ uploadDetail }}</span>
            </div>
            <div class="progress-track">
                <div class="progress-fill fill-green" :style="{ width: `${uploadPercent}%` }"></div>
            </div>
        </div>

        <!-- OPTIONS D'EXPIRATION DU LIEN -->
        <section class="card" style="max-width: 950px; width: 100%; margin: 0 auto 24px auto; padding: 24px;">
            <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 16px;">
                <span style="font-size: 1.25rem;">⏳</span>
                <h3 style="color: white; font-size: 1.05rem; margin: 0;">Conditions d'expiration du lien</h3>
            </div>

            <div class="expiration-grid">
                <div>
                    <label style="display: block; font-size: 0.85rem; color: #a3a8a5; margin-bottom: 8px;">Durée de validité</label>
                    <select v-model.number="dureeHeures" class="custom-select" :disabled="isSubmitting">
                        <option :value="24">24 heures</option>
                        <option :value="168">7 jours (Recommandé)</option>
                        <option :value="720">30 jours</option>
                        <option :value="0">Sans limite de durée</option>
                    </select>
                </div>

                <div>
                    <label style="display: block; font-size: 0.85rem; color: #a3a8a5; margin-bottom: 8px;">Nombre max de téléchargements</label>
                    <select v-model.number="maxTelechargements" class="custom-select" :disabled="isSubmitting">
                        <option :value="0">Illimité</option>
                        <option :value="1">1 seul téléchargement (Usage unique)</option>
                        <option :value="5">5 téléchargements</option>
                        <option :value="10">10 téléchargements</option>
                        <option :value="25">25 téléchargements</option>
                    </select>
                </div>
            </div>
        </section>

        <main class="dashboard">
            <!-- Option 1 : Choisir depuis sa bibliothèque -->
            <div class="card card-yellow" style="display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div class="card-title">
                        <div class="icon icon-yellow">📚</div>
                        <h2>Depuis ma bibliothèque</h2>
                    </div>
                    <p style="margin-bottom: 25px;">Sélectionnez une piste déjà stockée dans votre coffre-fort personnel.</p>

                    <div v-if="!isLoggedIn" style="padding: 22px; background: rgba(0,0,0,0.25); border-radius: 10px; border: 1px dashed rgba(244, 196, 87, 0.3); text-align: center;">
                        <p style="color: #a3a8a5; font-size: 0.9rem; margin-bottom: 15px;">
                            Connectez-vous pour retrouver vos exclusivités sauvegardées et les envoyer en 1 clic.
                        </p>
                        <RouterLink to="/connexion" class="btn btn-yellow" style="display: inline-block; text-decoration: none; padding: 10px 20px !important;">
                            👤 Se connecter
                        </RouterLink>
                    </div>

                    <div v-else-if="isLoadingPistes" style="color: #a3a8a5; padding: 20px 0; text-align: center;">
                        Chargement de vos pistes... ⏳
                    </div>

                    <div v-else-if="mesPistes.length > 0">
                        <select v-model="pisteSelectionneeId" class="custom-select" :disabled="isSubmitting">
                            <option value="">-- Choisir un morceau ({{ mesPistes.length }}) --</option>
                            <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">
                                {{ piste.nom_fichier }}
                            </option>
                        </select>
                    </div>

                    <div v-else style="padding: 20px; background: rgba(0,0,0,0.2); border-radius: 8px; border: 1px dashed rgba(255,255,255,0.1); text-align: center; color: #a3a8a5; font-style: italic;">
                        Votre bibliothèque est encore vide. Utilisez l'import rapide ci-contre !
                    </div>
                </div>

                <button
                    v-if="isLoggedIn"
                    @click="creerDepuisBibliotheque"
                    class="btn btn-yellow"
                    style="width: 100%; margin-top: 25px;"
                    :disabled="isSubmitting || !pisteSelectionneeId"
                    :style="(isSubmitting || !pisteSelectionneeId) ? 'opacity: 0.5; cursor: not-allowed;' : ''"
                >
                    🔗 Générer le lien de transfert
                </button>
            </div>

            <!-- Option 2 : Uploader un nouveau fichier -->
            <div class="card card-green" style="display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div class="card-title">
                        <div class="icon icon-green">📤</div>
                        <h2>Importer un fichier</h2>
                    </div>
                    <p>
                        {{ isLoggedIn
                            ? 'Envoyez une nouvelle exclusivité depuis votre ordinateur (suivi de progression en direct).'
                            : 'Mode Invité actif : envoyez directement un fichier audio pour obtenir votre lien de partage.'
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
                        :style="isDragging || fichierSelectionne ? 'border-color: #50E380; background: rgba(80, 227, 128, 0.06);' : ''"
                        @dragover.prevent="isDragging = true"
                        @dragleave.prevent="isDragging = false"
                        @drop.prevent="surDropFichier"
                    >
                        <div class="upload-icon-large">{{ fichierSelectionne ? '🎵' : '📁' }}</div>
                        <p v-if="fichierSelectionne" style="color: #50E380; word-break: break-word;">
                            {{ fichierSelectionne.name }}
                            <span style="display: block; color: #a3a8a5; margin-top: 4px;">
                                ({{ (fichierSelectionne.size / (1024 * 1024)).toFixed(1) }} Mo)
                            </span>
                        </p>
                        <p v-else>Cliquez ou glissez votre fichier audio ici</p>
                        <span>Formats : MP3, WAV, FLAC • Max {{ MAX_UPLOAD_MB }} Mo</span>
                    </label>
                </div>

                <button
                    @click="uploaderEtCreerLien"
                    class="btn btn-green"
                    style="width: 100%; margin-top: 25px;"
                    :disabled="isSubmitting || !fichierSelectionne"
                    :style="(isSubmitting || !fichierSelectionne) ? 'opacity: 0.5; cursor: not-allowed;' : ''"
                >
                    {{ isSubmitting ? `Envoi en cours (${uploadPercent}%)...` : '🚀 Envoyer et créer le lien' }}
                </button>
            </div>
        </main>
    </div>
</template>
