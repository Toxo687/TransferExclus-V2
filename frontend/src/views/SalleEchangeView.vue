<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { ensureAuthOrGuestToken, isRealAccountLoggedIn } from '../utils/auth'
import { uploadAudioWithProgress } from '../utils/upload'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const route = useRoute()
const router = useRouter()

const codeEchange = route.params.code
const echange = ref(null)
const isLoading = ref(true)
const mesPistes = ref([])

const isUploadingDirect = ref(false)
const uploadPercent = ref(0)
const uploadDetail = ref('')
const showReplaceBox = ref(false)

let intervalId = null

const showQrModal = ref(false)
const copySuccess = ref(false)
const roomUrl = `${window.location.origin}/e/${codeEchange}`
const tokenStr = ref('')
const aUnCompte = ref(isRealAccountLoggedIn())

const audioCreateur = ref(null)
const audioInvite = ref(null)
const isPlayingCreateur = ref(false)
const isPlayingInvite = ref(false)
const currentTimeCreateur = ref(0)
const currentTimeInvite = ref(0)
const dureeCreateur = ref(20)
const dureeInvite = ref(20)

const deuxPistesDeposees = computed(() => {
    return !!(echange.value?.piste_createur_id && echange.value?.piste_invite_id)
})

const formatTime = (secondes) => {
    const s = Math.max(0, Math.floor(secondes || 0))
    const min = Math.floor(s / 60)
    const sec = s % 60
    return `${min}:${sec < 10 ? '0' : ''}${sec}`
}

const initAudio = (event, role) => {
    const audio = event.target
    audio.volume = 0.2
    const maxDuree = (audio.duration && isFinite(audio.duration)) ? Math.min(20, audio.duration) : 20

    audio.currentTime = 0
    if (role === 'createur') {
        dureeCreateur.value = maxDuree
        currentTimeCreateur.value = 0
        isPlayingCreateur.value = false
    } else {
        dureeInvite.value = maxDuree
        currentTimeInvite.value = 0
        isPlayingInvite.value = false
    }
}

const togglePlay = (role) => {
    const isCreateur = role === 'createur'
    const audio = isCreateur ? audioCreateur.value : audioInvite.value
    const autreAudio = isCreateur ? audioInvite.value : audioCreateur.value

    if (!audio) return

    if (audio.paused) {
        if (autreAudio && !autreAudio.paused) {
            autreAudio.pause()
            if (isCreateur) isPlayingInvite.value = false
            else isPlayingCreateur.value = false
        }

        const limite = isCreateur ? dureeCreateur.value : dureeInvite.value
        if (audio.currentTime >= limite) {
            audio.currentTime = 0
        }

        audio.play().then(() => {
            if (isCreateur) isPlayingCreateur.value = true
            else isPlayingInvite.value = true
        }).catch(() => {
            showToast("Impossible de lire l'extrait audio.", 'error')
        })
    } else {
        audio.pause()
        if (isCreateur) isPlayingCreateur.value = false
        else isPlayingInvite.value = false
    }
}

const verifierTemps = (event, role) => {
    const audio = event.target
    const isCreateur = role === 'createur'
    const limite = isCreateur ? dureeCreateur.value : dureeInvite.value

    if (audio.currentTime >= limite) {
        audio.pause()
        audio.currentTime = 0
        if (isCreateur) {
            isPlayingCreateur.value = false
            currentTimeCreateur.value = 0
        } else {
            isPlayingInvite.value = false
            currentTimeInvite.value = 0
        }
        return
    }

    if (isCreateur) currentTimeCreateur.value = audio.currentTime
    else currentTimeInvite.value = audio.currentTime
}

const finLecture = (role) => {
    if (role === 'createur') {
        isPlayingCreateur.value = false
        currentTimeCreateur.value = 0
    } else {
        isPlayingInvite.value = false
        currentTimeInvite.value = 0
    }
}

const changerTemps = (event, role) => {
    const nouvelleValeur = parseFloat(event.target.value)
    const isCreateur = role === 'createur'
    const audio = isCreateur ? audioCreateur.value : audioInvite.value

    if (audio) {
        audio.currentTime = nouvelleValeur
        if (isCreateur) currentTimeCreateur.value = nouvelleValeur
        else currentTimeInvite.value = nouvelleValeur
    }
}

const copierLienSalle = () => {
    navigator.clipboard.writeText(roomUrl)
    copySuccess.value = true
    showToast("Lien d'invitation copié.", 'success', 2600)
    setTimeout(() => { copySuccess.value = false }, 3000)
}

const chargerSalle = async (silencieux = false) => {
    if (!tokenStr.value) return

    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}`, {
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })

        if (response.ok) {
            echange.value = await response.json()
        } else if (!silencieux) {
            if (response.status === 403) {
                const err = await response.json().catch(() => ({}))
                const estQuarantaine = err.detail && err.detail.toLowerCase().includes('quarantaine')
                router.push({ path: '/', query: { erreur: estQuarantaine ? 'quarantaine' : 'salle_pleine' } })
            } else {
                router.push({ path: '/', query: { erreur: 'echange_invalide' } })
            }
        }
    } catch (error) {
        if (!silencieux) {
            showToast("Impossible de joindre le serveur.", 'error')
        }
    } finally {
        if (!silencieux) isLoading.value = false
    }
}

const chargerMesPistes = async () => {
    if (!tokenStr.value || !aUnCompte.value) return
    try {
        const response = await fetch('http://localhost:8000/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })
        if (response.ok) {
            mesPistes.value = await response.json()
        }
    } catch (error) {
        // Ignorer
    }
}

const affecterPisteSalle = async (pisteId, etaitRemplacement = false) => {
    const res = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/choisir-piste`, {
        method: 'PUT',
        headers: {
            'Authorization': `Bearer ${tokenStr.value}`,
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ piste_id: parseInt(pisteId) })
    })

    if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || "Impossible de sélectionner cette piste.")
    }

    showReplaceBox.value = false
    await chargerSalle()

    if (etaitRemplacement) {
        showToast("Piste remplacée. Les validations ont été réinitialisées par sécurité.", 'warning')
    } else {
        showToast("Piste déposée dans la salle.", 'success')
    }
}

const envoyerChoixPiste = async (event, etaitRemplacement = false) => {
    const pisteId = event.target.value
    if (!pisteId) return

    try {
        await affecterPisteSalle(pisteId, etaitRemplacement)
    } catch (error) {
        showToast(error.message || "Erreur lors de la sélection de la piste.", 'error')
    } finally {
        event.target.value = ''
    }
}

const uploaderPisteDirecteSalle = async (event, etaitRemplacement = false) => {
    const fichier = event.target.files[0]
    if (!fichier) return

    isUploadingDirect.value = true
    uploadPercent.value = 0
    uploadDetail.value = 'Préparation...'

    try {
        const uploadData = await uploadAudioWithProgress(
            fichier,
            tokenStr.value,
            ({ percent, loadedMB, totalMB, processing }) => {
                uploadPercent.value = percent
                uploadDetail.value = processing
                    ? 'Vérification SHA-256 et aperçu 20s...'
                    : `${percent}% (${loadedMB} / ${totalMB} Mo)`
            },
            { autoriser_reutilisation: true }
        )

        await affecterPisteSalle(uploadData.id_piste, etaitRemplacement)
        if (aUnCompte.value) {
            await chargerMesPistes()
        }
    } catch (error) {
        showToast(error.message || "Erreur lors de l'import du fichier.", 'error')
    } finally {
        isUploadingDirect.value = false
        uploadPercent.value = 0
        uploadDetail.value = ''
        event.target.value = ''
    }
}

const validerEchange = async () => {
    if (!deuxPistesDeposees.value) {
        showToast("Les deux participants doivent d'abord déposer une piste.", 'warning')
        return
    }

    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/valider`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })

        if (!response.ok) {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Validation impossible.", 'error')
            return
        }

        await chargerSalle()
        if (echange.value?.statut === 'termine') {
            showToast("Échange déverrouillé. Vous pouvez télécharger la piste complète.", 'success')
        } else {
            showToast("Choix verrouillé. En attente de la confirmation de l'autre DJ.", 'info')
        }
    } catch (error) {
        showToast("Impossible de contacter le serveur.", 'error')
    }
}

const telechargerExclu = async () => {
    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/telecharger`, {
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}))
            showToast(errorData.detail || "Erreur lors du téléchargement.", 'error')
            return
        }

        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        const nomFichier = echange.value.mon_role === 'createur' ? echange.value.piste_invite_nom : echange.value.piste_createur_nom

        const a = document.createElement('a')
        a.href = url
        a.download = nomFichier
        document.body.appendChild(a)
        a.click()

        window.URL.revokeObjectURL(url)
        a.remove()
        showToast("Téléchargement lancé.", 'success')
    } catch (error) {
        showToast("Impossible de contacter le serveur.", 'error')
    }
}

onMounted(async () => {
    try {
        tokenStr.value = await ensureAuthOrGuestToken()
    } catch (e) {
        isLoading.value = false
        showToast("Impossible de joindre le serveur.", 'error')
        return
    }

    await chargerSalle()
    await chargerMesPistes()

    intervalId = setInterval(() => {
        if (echange.value && echange.value.statut !== 'termine') {
            chargerSalle(true)
        }
    }, 3000)
})

onUnmounted(() => {
    if (intervalId) clearInterval(intervalId)
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row" style="max-width: 920px;">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Quitter la salle</span>
            </RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 38px; display: flex; flex-direction: column; align-items: center; gap: 18px;">
            <div class="eyebrow-tag eyebrow-gold" style="margin-bottom: 0;">
                <UiIcon name="shield" :size="14" />
                <span>Salle d'échange privée</span>
            </div>

            <h1 style="margin-bottom: 0;">{{ echange?.nom ? echange.nom : "Salle d'Échange" }}</h1>

            <!-- BANDEAU CODE + COPIER + QR CODE -->
            <div class="share-banner-box">
                <div class="share-code-col">
                    <p style="margin: 0 0 8px 0; color: #98a09c; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.06em; font-weight: 600;">
                        Code d'invitation
                    </p>
                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: center;">
                        <span class="code-pill code-pill-gold">{{ codeEchange }}</span>
                        <button type="button" @click="copierLienSalle" class="btn btn-ghost" style="padding: 10px 14px !important; font-size: 0.84rem !important;">
                            <UiIcon :name="copySuccess ? 'check' : 'copy'" :size="15" />
                            <span>{{ copySuccess ? 'Lien copié' : 'Copier le lien' }}</span>
                        </button>
                    </div>
                </div>

                <div class="share-divider"></div>

                <div @click="showQrModal = true" style="text-align: center; cursor: pointer;" title="Agrandir le QR Code">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=100x100&data=${encodeURIComponent(roomUrl)}`" alt="QR Code" style="border-radius: 10px; padding: 5px; background: #ffffff; width: 66px; height: 66px; display: block; margin: 0 auto;">
                    <span style="color: #98a09c; font-size: 0.72rem; display: inline-flex; align-items: center; gap: 4px; margin-top: 6px;">
                        <UiIcon name="qr" :size="12" />
                        <span>QR Code</span>
                    </span>
                </div>
            </div>
        </header>

        <!-- MODALE QR CODE -->
        <div v-if="showQrModal" @click="showQrModal = false" class="modal-overlay" style="display: flex;">
            <div @click.stop class="card card-yellow" style="max-width: 370px; width: 100%; text-align: center; padding: 34px;">
                <h3 style="color: #f4f6f5; margin-bottom: 6px;">Scanner pour rejoindre</h3>
                <p v-if="echange?.nom" style="color: #f4f6f5; font-weight: 600; font-size: 0.94rem; margin-bottom: 6px;">{{ echange.nom }}</p>
                <p style="color: #98a09c; font-size: 0.88rem; margin-bottom: 22px;">
                    Code : <strong class="mono" style="color: #F4C457; letter-spacing: 0.1em;">{{ codeEchange }}</strong>
                </p>

                <div style="background: #ffffff; padding: 16px; border-radius: 16px; display: inline-block; margin-bottom: 24px;">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=260x260&data=${encodeURIComponent(roomUrl)}`" alt="QR Code" style="width: 220px; height: 220px; display: block;">
                </div>

                <button @click="showQrModal = false" class="btn btn-yellow" style="width: 100%;">
                    Fermer
                </button>
            </div>
        </div>

        <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 60px 20px;">
            Connexion à la salle sécurisée...
        </div>

        <main class="dashboard" v-else>
            <div class="card card-yellow" style="width: 100%; max-width: 920px; margin: 0 auto;">
                <div v-if="!aUnCompte" style="text-align: center; margin-bottom: 22px; font-size: 0.84rem; color: #98a09c; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.06); padding: 11px 16px; border-radius: 10px; display: flex; align-items: center; justify-content: center; gap: 8px;">
                    <UiIcon name="user" :size="15" />
                    <span>Session <strong style="color: #f4f6f5;">Invité</strong> — importez directement votre piste ci-dessous.</span>
                </div>

                <!-- ARÈNE CRÉATEUR VS INVITÉ -->
                <div class="vs-arena">
                    <div class="vs-fighter">
                        <div class="vs-avatar-ring ring-gold">
                            <UiIcon name="disc" :size="22" />
                        </div>
                        <h3 class="vs-pseudo">{{ echange ? echange.createur_pseudo : '...' }}</h3>
                        <span class="vs-role-tag role-yellow">Hôte</span>
                    </div>

                    <div class="vs-badge">VS</div>

                    <div class="vs-fighter">
                        <div class="vs-avatar-ring" :class="echange?.invite_pseudo ? 'ring-green' : 'ring-muted'">
                            <UiIcon name="user" :size="22" />
                        </div>
                        <h3 class="vs-pseudo">{{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'En attente...' }}</h3>
                        <span v-if="echange && echange.invite_pseudo" class="vs-role-tag role-green">Connecté</span>
                        <span v-else class="vs-role-tag role-waiting">En attente</span>
                    </div>
                </div>

                <!-- PROGRESSION UPLOAD -->
                <div v-if="isUploadingDirect" class="upload-progress-card">
                    <div style="display: flex; justify-content: space-between; font-size: 0.84rem; margin-bottom: 8px; color: #f4f6f5; font-weight: 600;">
                        <span>Import sécurisé de votre piste</span>
                        <span style="color: #F4C457;">{{ uploadDetail }}</span>
                    </div>
                    <div class="progress-track">
                        <div class="progress-fill fill-yellow" :style="{ width: `${uploadPercent}%` }"></div>
                    </div>
                </div>

                <!-- ÉCHANGE TERMINÉ -->
                <div v-if="echange?.statut === 'termine'" style="text-align: center; padding: 38px 24px; background: rgba(80, 227, 128, 0.07); border: 1px solid rgba(80, 227, 128, 0.28); border-radius: 16px;">
                    <div class="icon icon-green" style="margin: 0 auto 16px auto; width: 52px; height: 52px;">
                        <UiIcon name="unlock" :size="24" />
                    </div>
                    <h3 style="color: #50E380; font-size: 1.3rem; margin-bottom: 10px;">Échange déverrouillé</h3>
                    <p style="color: #f4f6f5; margin-bottom: 26px;">
                        Les deux confirmations sont enregistrées. Vous pouvez récupérer le master complet de
                        <strong>{{ echange.mon_role === 'createur' ? echange.invite_pseudo : echange.createur_pseudo }}</strong>.
                    </p>
                    <button @click="telechargerExclu" class="btn btn-green" style="padding: 14px 28px !important;">
                        <UiIcon name="download" :size="18" />
                        <span>Télécharger la piste complète</span>
                    </button>
                </div>

                <!-- BOÎTES DE DÉPÔT ET LECTEURS 20S -->
                <div v-else class="deposit-grid">

                    <!-- SIÈGE HÔTE -->
                    <div class="deposit-box deposit-yellow">
                        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px;">
                            <h4 style="color: #F4C457; font-size: 0.92rem; font-weight: 700;">
                                Piste de {{ echange ? echange.createur_pseudo : 'l’hôte' }}
                            </h4>
                            <span v-if="echange?.validation_createur" class="status-pill pill-gold">
                                <UiIcon name="lock" :size="12" />
                                <span>Verrouillé</span>
                            </span>
                            <span v-else-if="echange?.piste_createur_nom" class="status-pill pill-green">
                                <UiIcon name="check" :size="12" />
                                <span>Prêt</span>
                            </span>
                        </div>

                        <div v-if="echange?.piste_createur_nom" style="background: rgba(255, 255, 255, 0.025); border: 1px solid rgba(255,255,255,0.06); padding: 18px; border-radius: 12px;">
                            <div style="display: flex; align-items: center; gap: 8px; justify-content: center; flex-wrap: wrap; margin-bottom: 6px;">
                                <UiIcon name="music" :size="17" style="color: #F4C457;" />
                                <p style="color: #f4f6f5; word-break: break-word; font-weight: 600; margin: 0;">{{ echange.piste_createur_nom }}</p>
                                <CertifiedStamp :artiste="echange.piste_createur_artiste_certifie" compact />
                            </div>

                            <div class="studio-player" @contextmenu.prevent>
                                <div class="studio-player-label" style="color: #F4C457;">
                                    <span style="display: inline-flex; align-items: center; gap: 6px;">
                                        <UiIcon name="waveform" :size="14" />
                                        <span>Aperçu sécurisé ({{ Math.round(dureeCreateur) }}s)</span>
                                    </span>
                                    <span class="mono" style="color: #98a09c; font-size: 0.72rem;">
                                        {{ formatTime(currentTimeCreateur) }} / {{ formatTime(dureeCreateur) }}
                                    </span>
                                </div>
                                <div class="studio-player-controls">
                                    <button type="button" @click="togglePlay('createur')" class="play-circle-btn play-gold" :aria-label="isPlayingCreateur ? 'Pause' : 'Lecture'">
                                        <UiIcon :name="isPlayingCreateur ? 'pause' : 'play'" :size="15" />
                                    </button>
                                    <input
                                        type="range"
                                        min="0"
                                        :max="dureeCreateur"
                                        step="0.1"
                                        :value="currentTimeCreateur"
                                        @input="(e) => changerTemps(e, 'createur')"
                                        style="flex: 1; cursor: pointer; accent-color: #F4C457;"
                                    >
                                </div>
                                <audio
                                    ref="audioCreateur"
                                    :key="`c-${echange.piste_createur_id}`"
                                    :src="`http://localhost:8000/api/echanges/${codeEchange}/ecouter/createur?token=${tokenStr}&v=${echange.piste_createur_id}`"
                                    preload="metadata"
                                    controlslist="nodownload"
                                    @loadedmetadata="(e) => initAudio(e, 'createur')"
                                    @timeupdate="(e) => verifierTemps(e, 'createur')"
                                    @ended="() => finLecture('createur')"
                                    style="display: none;"
                                ></audio>
                            </div>

                            <div v-if="echange?.mon_role === 'createur'" style="margin-top: 14px;">
                                <button type="button" @click="showReplaceBox = !showReplaceBox" style="background: none; border: none; color: #98a09c; font-size: 0.8rem; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; font-family: inherit;">
                                    <UiIcon name="refresh" :size="13" />
                                    <span>{{ showReplaceBox ? 'Annuler' : 'Remplacer ma piste' }}</span>
                                </button>

                                <div v-if="showReplaceBox" style="margin-top: 12px; display: flex; flex-direction: column; gap: 10px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,0.07);">
                                    <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, true)" class="custom-select" :disabled="isUploadingDirect">
                                        <option value="">Choisir depuis ma bibliothèque</option>
                                        <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                    </select>
                                    <input type="file" id="replace-salle-createur" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, true)" :disabled="isUploadingDirect">
                                    <label for="replace-salle-createur" class="btn btn-ghost" style="width: 100%; padding: 10px 12px !important; font-size: 0.83rem !important;">
                                        <UiIcon name="upload" :size="15" />
                                        <span>Importer depuis mon ordinateur</span>
                                    </label>
                                    <span style="font-size: 0.74rem; color: #626965;">Tout changement réinitialise les verrouillages.</span>
                                </div>
                            </div>
                        </div>

                        <div v-else>
                            <div v-if="echange?.mon_role === 'createur'" style="display: flex; flex-direction: column; gap: 12px;">
                                <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, false)" class="custom-select" :disabled="isUploadingDirect">
                                    <option value="">Choisir depuis ma bibliothèque</option>
                                    <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                </select>

                                <input type="file" id="upload-salle-createur" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, false)" :disabled="isUploadingDirect">
                                <label for="upload-salle-createur" class="btn btn-yellow" style="width: 100%;">
                                    <UiIcon name="upload" :size="16" />
                                    <span>{{ isUploadingDirect ? 'Import en cours...' : (aUnCompte && mesPistes.length > 0 ? 'Ou importer un fichier' : 'Importer ma piste audio') }}</span>
                                </label>
                            </div>
                            <div v-else style="padding: 32px 16px; color: #626965; font-size: 0.88rem;">
                                En attente du dépôt de l'hôte...
                            </div>
                        </div>
                    </div>

                    <!-- SIÈGE INVITÉ -->
                    <div class="deposit-box deposit-green">
                        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px;">
                            <h4 style="color: #50E380; font-size: 0.92rem; font-weight: 700;">
                                Piste de {{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'l’invité' }}
                            </h4>
                            <span v-if="echange?.validation_invite" class="status-pill pill-green">
                                <UiIcon name="lock" :size="12" />
                                <span>Verrouillé</span>
                            </span>
                            <span v-else-if="echange?.piste_invite_nom" class="status-pill pill-green">
                                <UiIcon name="check" :size="12" />
                                <span>Prêt</span>
                            </span>
                        </div>

                        <div v-if="echange?.piste_invite_nom" style="background: rgba(255, 255, 255, 0.025); border: 1px solid rgba(255,255,255,0.06); padding: 18px; border-radius: 12px;">
                            <div style="display: flex; align-items: center; gap: 8px; justify-content: center; flex-wrap: wrap; margin-bottom: 6px;">
                                <UiIcon name="music" :size="17" style="color: #50E380;" />
                                <p style="color: #f4f6f5; word-break: break-word; font-weight: 600; margin: 0;">{{ echange.piste_invite_nom }}</p>
                                <CertifiedStamp :artiste="echange.piste_invite_artiste_certifie" compact />
                            </div>

                            <div class="studio-player" @contextmenu.prevent>
                                <div class="studio-player-label" style="color: #50E380;">
                                    <span style="display: inline-flex; align-items: center; gap: 6px;">
                                        <UiIcon name="waveform" :size="14" />
                                        <span>Aperçu sécurisé ({{ Math.round(dureeInvite) }}s)</span>
                                    </span>
                                    <span class="mono" style="color: #98a09c; font-size: 0.72rem;">
                                        {{ formatTime(currentTimeInvite) }} / {{ formatTime(dureeInvite) }}
                                    </span>
                                </div>
                                <div class="studio-player-controls">
                                    <button type="button" @click="togglePlay('invite')" class="play-circle-btn play-green" :aria-label="isPlayingInvite ? 'Pause' : 'Lecture'">
                                        <UiIcon :name="isPlayingInvite ? 'pause' : 'play'" :size="15" />
                                    </button>
                                    <input
                                        type="range"
                                        min="0"
                                        :max="dureeInvite"
                                        step="0.1"
                                        :value="currentTimeInvite"
                                        @input="(e) => changerTemps(e, 'invite')"
                                        style="flex: 1; cursor: pointer; accent-color: #50E380;"
                                    >
                                </div>
                                <audio
                                    ref="audioInvite"
                                    :key="`i-${echange.piste_invite_id}`"
                                    :src="`http://localhost:8000/api/echanges/${codeEchange}/ecouter/invite?token=${tokenStr}&v=${echange.piste_invite_id}`"
                                    preload="metadata"
                                    controlslist="nodownload"
                                    @loadedmetadata="(e) => initAudio(e, 'invite')"
                                    @timeupdate="(e) => verifierTemps(e, 'invite')"
                                    @ended="() => finLecture('invite')"
                                    style="display: none;"
                                ></audio>
                            </div>

                            <div v-if="echange?.mon_role === 'invite'" style="margin-top: 14px;">
                                <button type="button" @click="showReplaceBox = !showReplaceBox" style="background: none; border: none; color: #98a09c; font-size: 0.8rem; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; font-family: inherit;">
                                    <UiIcon name="refresh" :size="13" />
                                    <span>{{ showReplaceBox ? 'Annuler' : 'Remplacer ma piste' }}</span>
                                </button>

                                <div v-if="showReplaceBox" style="margin-top: 12px; display: flex; flex-direction: column; gap: 10px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,0.07);">
                                    <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, true)" class="custom-select" :disabled="isUploadingDirect">
                                        <option value="">Choisir depuis ma bibliothèque</option>
                                        <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                    </select>
                                    <input type="file" id="replace-salle-invite" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, true)" :disabled="isUploadingDirect">
                                    <label for="replace-salle-invite" class="btn btn-ghost" style="width: 100%; padding: 10px 12px !important; font-size: 0.83rem !important;">
                                        <UiIcon name="upload" :size="15" />
                                        <span>Importer depuis mon ordinateur</span>
                                    </label>
                                    <span style="font-size: 0.74rem; color: #626965;">Tout changement réinitialise les verrouillages.</span>
                                </div>
                            </div>
                        </div>

                        <div v-else>
                            <div v-if="echange?.mon_role === 'invite'" style="display: flex; flex-direction: column; gap: 12px;">
                                <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, false)" class="custom-select" :disabled="isUploadingDirect">
                                    <option value="">Choisir depuis ma bibliothèque</option>
                                    <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                </select>

                                <input type="file" id="upload-salle-invite" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, false)" :disabled="isUploadingDirect">
                                <label for="upload-salle-invite" class="btn btn-green" style="width: 100%;">
                                    <UiIcon name="upload" :size="16" />
                                    <span>{{ isUploadingDirect ? 'Import en cours...' : (aUnCompte && mesPistes.length > 0 ? 'Ou importer un fichier' : 'Importer ma piste audio') }}</span>
                                </label>
                            </div>
                            <div v-else style="padding: 32px 16px; color: #626965; font-size: 0.88rem;">
                                En attente du dépôt de l'invité...
                            </div>
                        </div>
                    </div>
                </div>

                <!-- ALERTE ANTI-DOUBLON SHA-256 EN SALLE -->
                <div v-if="echange?.piste_adverse_deja_possedee && echange?.statut !== 'termine'" style="margin-top: 24px; background: rgba(244, 196, 87, 0.09); border: 1px solid rgba(244, 196, 87, 0.35); color: #F4C457; padding: 14px 18px; border-radius: 12px; display: flex; align-items: center; justify-content: center; gap: 10px; font-size: 0.88rem; font-weight: 600;">
                    <UiIcon name="alert" :size="18" />
                    <span>Attention : vous possédez déjà exactement ce fichier audio (même empreinte SHA-256) dans votre bibliothèque.</span>
                </div>

                <!-- ZONE DE VERROUILLAGE -->
                <div v-if="echange?.statut !== 'termine'" style="text-align: center; margin-top: 34px;">
                    <template v-if="(echange?.mon_role === 'createur' && echange?.validation_createur) || (echange?.mon_role === 'invite' && echange?.validation_invite)">
                        <div class="status-pill pill-green" style="padding: 8px 16px; font-size: 0.85rem; margin-bottom: 8px;">
                            <UiIcon name="lock" :size="14" />
                            <span>Votre accord est verrouillé</span>
                        </div>
                        <div style="color: #98a09c; font-size: 0.88rem;">
                            En attente de la validation de l'autre participant...
                        </div>
                    </template>

                    <template v-else-if="deuxPistesDeposees">
                        <button
                            @click="validerEchange"
                            :class="echange?.mon_role === 'invite' ? 'btn btn-green' : 'btn btn-yellow'"
                            style="width: 100%; max-width: 320px;"
                        >
                            <UiIcon name="lock" :size="16" />
                            <span>Verrouiller mon choix</span>
                        </button>
                        <p style="color: #626965; font-size: 0.8rem; margin-top: 10px;">
                            Écoutez l'aperçu de l'autre DJ avant de confirmer.
                        </p>
                    </template>

                    <template v-else>
                        <button
                            :class="echange?.mon_role === 'invite' ? 'btn btn-green' : 'btn btn-yellow'"
                            style="width: 100%; max-width: 320px;"
                            disabled
                        >
                            <UiIcon name="lock" :size="16" />
                            <span>Verrouiller mon choix</span>
                        </button>
                        <p style="color: #626965; font-size: 0.82rem; margin-top: 10px;">
                            Les deux pistes doivent être déposées avant de pouvoir verrouiller l'échange.
                        </p>
                    </template>
                </div>
            </div>
        </main>
    </div>
</template>
