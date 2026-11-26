<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { ensureAuthOrGuestToken, isRealAccountLoggedIn } from '../utils/auth'
import { uploadAudioWithProgress } from '../utils/upload'
import { showToast } from '../utils/toast'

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

// Lecteurs d'extraits serveur (fichiers physiques de 20s max : 0s -> 20s)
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
    showToast("Lien d'invitation copié dans le presse-papiers !", 'success', 2800)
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
            showToast("Impossible de joindre le serveur FastAPI.", 'error')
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
        console.error("Erreur chargement bibliothèque", error)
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
        showToast("Piste remplacée ! Par sécurité, les validations ont été réinitialisées.", 'warning')
    } else {
        showToast("Piste déposée dans la salle avec extrait sécurisé de 20s !", 'success')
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
        const uploadData = await uploadAudioWithProgress(fichier, tokenStr.value, ({ percent, loadedMB, totalMB, processing }) => {
            uploadPercent.value = percent
            uploadDetail.value = processing
                ? 'Découpage sécurisé de l’extrait 20s...'
                : `${percent}% (${loadedMB} / ${totalMB} Mo)`
        })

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
        showToast("Les deux DJs doivent d'abord déposer une piste.", 'warning')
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
            showToast("🎉 Échange déverrouillé ! Vous pouvez télécharger la piste complète.", 'success')
        } else {
            showToast("Choix verrouillé 🔒 En attente de la confirmation de l'autre DJ.", 'info')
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
        a.download = `EXCLU_${nomFichier}`
        document.body.appendChild(a)
        a.click()

        window.URL.revokeObjectURL(url)
        a.remove()
        showToast("Téléchargement de l'exclusivité lancé !", 'success')
    } catch (error) {
        showToast("Impossible de contacter le serveur.", 'error')
    }
}

onMounted(async () => {
    try {
        tokenStr.value = await ensureAuthOrGuestToken()
    } catch (e) {
        isLoading.value = false
        showToast("Impossible de joindre le serveur FastAPI.", 'error')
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
        <div class="top-nav-row">
            <RouterLink to="/" class="back-link">⬅️ Quitter la salle</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px; display: flex; flex-direction: column; align-items: center; gap: 15px;">
            <h1>{{ echange?.nom ? echange.nom : "Salle d'Échange" }}</h1>
            <p v-if="echange?.nom" style="color: #F4C457; font-weight: 600; margin-top: -8px;">🤝 Salle d'Échange Sécurisée</p>

            <!-- BANDEAU CODE + COPIER LE LIEN + QR CODE -->
            <div class="share-banner-box">
                <div class="share-code-col">
                    <p style="margin: 0; color: #a3a8a5; font-size: 0.85rem; margin-bottom: 6px;">Code d'invitation :</p>
                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: center;">
                        <span class="highlight" style="font-family: monospace; font-size: 1.45em; font-weight: 800; padding: 6px 12px; background: rgba(244, 196, 87, 0.18); border-radius: 6px; letter-spacing: 2px;">
                            {{ codeEchange }}
                        </span>
                        <button type="button" @click="copierLienSalle" class="btn" style="background: rgba(255,255,255,0.1) !important; color: white !important; padding: 9px 14px !important; font-size: 0.85rem !important;">
                            {{ copySuccess ? '✅ Lien copié !' : '🔗 Copier le lien' }}
                        </button>
                    </div>
                </div>

                <div class="share-divider"></div>

                <div @click="showQrModal = true" style="text-align: center; cursor: pointer;" title="Cliquez pour agrandir le QR Code">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=100x100&data=${encodeURIComponent(roomUrl)}`" alt="QR Code" style="border-radius: 8px; border: 2px solid rgba(244,196,87,0.5); padding: 4px; background: white; width: 68px; height: 68px; display: block; margin: 0 auto;">
                    <span style="color: #F4C457; font-size: 0.75rem; display: block; margin-top: 4px;">🔍 Agrandir</span>
                </div>
            </div>
        </header>

        <!-- MODALE QR CODE -->
        <div v-if="showQrModal" @click="showQrModal = false" style="position: fixed; inset: 0; background: rgba(0, 0, 0, 0.85); display: flex; align-items: center; justify-content: center; z-index: 1000; padding: 20px;">
            <div @click.stop class="card card-yellow" style="max-width: 360px; width: 100%; text-align: center; padding: 30px;">
                <h3 style="color: white; margin-bottom: 6px;">Scanner pour rejoindre</h3>
                <p v-if="echange?.nom" style="color: white; font-weight: 600; font-size: 0.95rem; margin-bottom: 6px;">{{ echange.nom }}</p>
                <p style="color: #a3a8a5; font-size: 0.9rem; margin-bottom: 20px;">Salle : <strong style="color: #F4C457; font-family: monospace; letter-spacing: 2px;">{{ codeEchange }}</strong></p>

                <div style="background: white; padding: 15px; border-radius: 12px; display: inline-block; margin-bottom: 20px; border: 3px solid #F4C457;">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=260x260&data=${encodeURIComponent(roomUrl)}`" alt="QR Code" style="width: 240px; height: 240px; display: block;">
                </div>

                <button @click="showQrModal = false" class="btn btn-yellow" style="width: 100%;">
                    Fermer ✖️
                </button>
            </div>
        </div>

        <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 40px; font-size: 1.2rem;">
            Ouverture de la porte... ⏳
        </div>

        <main class="dashboard" v-else>
            <div class="card card-yellow" style="width: 100%; max-width: 840px; margin: 0 auto;">
                <div class="card-title" style="justify-content: center; margin-bottom: 20px;">
                    <div class="icon icon-yellow">🤝</div>
                    <h2>{{ echange?.nom ? echange.nom : 'Échange Sécurisé' }}</h2>
                </div>

                <div v-if="!aUnCompte" style="text-align: center; margin-bottom: 20px; font-size: 0.85rem; color: #a3a8a5; background: rgba(255,255,255,0.04); padding: 10px 15px; border-radius: 8px;">
                    👤 Vous participez en <strong style="color: white;">Mode Invité</strong> — importez directement votre piste ci-dessous.
                </div>

                <!-- BANNIÈRE CRÉATEUR VS INVITÉ TOUJOURS FACE À FACE EN GRILLE CSS -->
                <div class="vs-arena">
                    <div class="vs-fighter">
                        <div class="vs-avatar">👑</div>
                        <h3 class="vs-pseudo">{{ echange ? echange.createur_pseudo : 'Chargement...' }}</h3>
                        <span class="vs-role-tag role-yellow">Créateur</span>
                    </div>

                    <div class="vs-badge">VS</div>

                    <div class="vs-fighter">
                        <div class="vs-avatar">👤</div>
                        <h3 class="vs-pseudo">{{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'En attente...' }}</h3>
                        <span v-if="echange && echange.invite_pseudo" class="vs-role-tag role-green">Connecté</span>
                        <span v-else class="vs-role-tag role-waiting">En attente...</span>
                    </div>
                </div>

                <!-- BARRE DE PROGRESSION UPLOAD EN TEMPS RÉEL -->
                <div v-if="isUploadingDirect" class="upload-progress-card">
                    <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 8px; color: white; font-weight: 600;">
                        <span>📤 Envoi sécurisé de votre piste...</span>
                        <span style="color: #F4C457;">{{ uploadDetail }}</span>
                    </div>
                    <div class="progress-track">
                        <div class="progress-fill fill-yellow" :style="{ width: `${uploadPercent}%` }"></div>
                    </div>
                </div>

                <!-- ÉCHANGE TERMINÉ -->
                <div v-if="echange?.statut === 'termine'" style="text-align: center; padding: 30px 20px; background: rgba(80, 227, 128, 0.1); border: 1px solid rgba(80, 227, 128, 0.3); border-radius: 12px; margin-bottom: 20px;">
                    <div style="font-size: 3rem; margin-bottom: 15px;">🎉</div>
                    <h3 style="color: #50E380; margin-bottom: 10px;">Échange réussi !</h3>
                    <p style="color: white; margin-bottom: 25px;">
                        Les deux validations sont confirmées. Vous pouvez télécharger le master complet de
                        <strong>{{ echange.mon_role === 'createur' ? echange.invite_pseudo : echange.createur_pseudo }}</strong>.
                    </p>
                    <button @click="telechargerExclu" class="btn btn-green" style="font-size: 1.05rem; padding: 14px 28px !important;">
                        ⬇️ Télécharger la piste complète
                    </button>
                </div>

                <!-- BOÎTES DE DÉPÔT ET D'ÉCOUTE 20S -->
                <div v-else class="deposit-grid">

                    <!-- SIÈGE CRÉATEUR -->
                    <div class="deposit-box deposit-yellow">
                        <div v-if="echange?.validation_createur" style="position: absolute; top: 10px; right: 10px; font-size: 1.2rem;" title="Choix verrouillé">🔒</div>
                        <h4 style="color: #F4C457; margin-bottom: 15px;">Musique de {{ echange ? echange.createur_pseudo : 'Créateur' }}</h4>

                        <div v-if="echange?.piste_createur_nom" style="background: rgba(244, 196, 87, 0.08); padding: 15px; border-radius: 8px;">
                            <div style="font-size: 1.5rem; margin-bottom: 8px;">🎵</div>
                            <p style="color: white; word-break: break-word; font-weight: 600;">{{ echange.piste_createur_nom }}</p>
                            <span v-if="echange?.validation_createur" style="color: #F4C457; font-size: 0.8rem; display: block; margin-top: 5px;">🔒 Choix verrouillé</span>
                            <span v-else style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 5px;">Prêt ✓</span>

                            <!-- LECTEUR EXTRAIT SERVEUR 20 SECONDES -->
                            <div style="margin-top: 15px; background: rgba(0,0,0,0.38); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(244, 196, 87, 0.3);" @contextmenu.prevent>
                                <div style="font-size: 0.75rem; color: #F4C457; margin-bottom: 8px; font-weight: bold;">
                                    🛡️ Extrait serveur sécurisé ({{ Math.round(dureeCreateur) }}s max)
                                </div>
                                <div style="display: flex; align-items: center; gap: 10px;">
                                    <button type="button" @click="togglePlay('createur')" class="btn btn-yellow" style="padding: 6px 12px !important; font-size: 0.9rem !important; min-width: 42px;">
                                        {{ isPlayingCreateur ? '⏸️' : '▶️' }}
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
                                    <span style="color: #a3a8a5; font-size: 0.75rem; font-family: monospace; min-width: 72px;">
                                        {{ formatTime(currentTimeCreateur) }} / {{ formatTime(dureeCreateur) }}
                                    </span>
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

                            <!-- Option de remplacement de piste (réinitialise les validations côté backend) -->
                            <div v-if="echange?.mon_role === 'createur'" style="margin-top: 14px;">
                                <button type="button" @click="showReplaceBox = !showReplaceBox" style="background: none; border: none; color: #a3a8a5; font-size: 0.82rem; cursor: pointer; text-decoration: underline;">
                                    {{ showReplaceBox ? 'Annuler le remplacement' : '🔄 Changer ma piste' }}
                                </button>

                                <div v-if="showReplaceBox" style="margin-top: 10px; display: flex; flex-direction: column; gap: 8px; padding-top: 10px; border-top: 1px dashed rgba(255,255,255,0.12);">
                                    <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, true)" class="custom-select" :disabled="isUploadingDirect">
                                        <option value="">-- Remplacer depuis ma bibliothèque --</option>
                                        <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                    </select>
                                    <input type="file" id="replace-salle-createur" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, true)" :disabled="isUploadingDirect">
                                    <label for="replace-salle-createur" class="btn btn-yellow" style="display: block; text-align: center; padding: 9px 12px !important; font-size: 0.82rem !important; cursor: pointer;">
                                        📤 Ou importer un nouveau fichier depuis mon PC
                                    </label>
                                    <span style="font-size: 0.73rem; color: #a3a8a5;">⚠️ Changer de piste réinitialise automatiquement les verrouillages.</span>
                                </div>
                            </div>
                        </div>

                        <!-- AUCUNE PISTE ENCORE SÉLECTIONNÉE -->
                        <div v-else>
                            <div v-if="echange?.mon_role === 'createur'" style="display: flex; flex-direction: column; gap: 12px;">
                                <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, false)" class="custom-select" :disabled="isUploadingDirect">
                                    <option value="">+ Choisir une piste de ma bibliothèque</option>
                                    <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                </select>

                                <input type="file" id="upload-salle-createur" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, false)" :disabled="isUploadingDirect">
                                <label for="upload-salle-createur" class="btn btn-yellow" style="display: block; text-align: center; padding: 12px !important;" :style="isUploadingDirect ? 'opacity: 0.6; cursor: wait;' : 'cursor: pointer;'">
                                    {{ isUploadingDirect ? 'Envoi en cours...' : (aUnCompte && mesPistes.length > 0 ? '📤 Ou importer un nouveau fichier depuis mon PC' : '📁 Importer ma piste depuis mon PC') }}
                                </label>
                            </div>
                            <button v-else class="btn btn-yellow" disabled style="opacity: 0.5; width: 100%;">En attente de piste...</button>
                        </div>
                    </div>

                    <!-- SIÈGE INVITÉ -->
                    <div class="deposit-box deposit-green">
                        <div v-if="echange?.validation_invite" style="position: absolute; top: 10px; right: 10px; font-size: 1.2rem;" title="Choix verrouillé">🔒</div>
                        <h4 style="color: #50E380; margin-bottom: 15px;">Musique de {{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'Invité' }}</h4>

                        <div v-if="echange?.piste_invite_nom" style="background: rgba(80, 227, 128, 0.08); padding: 15px; border-radius: 8px;">
                            <div style="font-size: 1.5rem; margin-bottom: 8px;">🎵</div>
                            <p style="color: white; word-break: break-word; font-weight: 600;">{{ echange.piste_invite_nom }}</p>
                            <span v-if="echange?.validation_invite" style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 5px;">🔒 Choix verrouillé</span>
                            <span v-else style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 5px;">Prêt ✓</span>

                            <!-- LECTEUR EXTRAIT SERVEUR 20 SECONDES -->
                            <div style="margin-top: 15px; background: rgba(0,0,0,0.38); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(80, 227, 128, 0.3);" @contextmenu.prevent>
                                <div style="font-size: 0.75rem; color: #50E380; margin-bottom: 8px; font-weight: bold;">
                                    🛡️ Extrait serveur sécurisé ({{ Math.round(dureeInvite) }}s max)
                                </div>
                                <div style="display: flex; align-items: center; gap: 10px;">
                                    <button type="button" @click="togglePlay('invite')" class="btn btn-green" style="padding: 6px 12px !important; font-size: 0.9rem !important; min-width: 42px;">
                                        {{ isPlayingInvite ? '⏸️' : '▶️' }}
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
                                    <span style="color: #a3a8a5; font-size: 0.75rem; font-family: monospace; min-width: 72px;">
                                        {{ formatTime(currentTimeInvite) }} / {{ formatTime(dureeInvite) }}
                                    </span>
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

                            <!-- Option de remplacement de piste côté Invité -->
                            <div v-if="echange?.mon_role === 'invite'" style="margin-top: 14px;">
                                <button type="button" @click="showReplaceBox = !showReplaceBox" style="background: none; border: none; color: #a3a8a5; font-size: 0.82rem; cursor: pointer; text-decoration: underline;">
                                    {{ showReplaceBox ? 'Annuler le remplacement' : '🔄 Changer ma piste' }}
                                </button>

                                <div v-if="showReplaceBox" style="margin-top: 10px; display: flex; flex-direction: column; gap: 8px; padding-top: 10px; border-top: 1px dashed rgba(255,255,255,0.12);">
                                    <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, true)" class="custom-select" :disabled="isUploadingDirect">
                                        <option value="">-- Remplacer depuis ma bibliothèque --</option>
                                        <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                    </select>
                                    <input type="file" id="replace-salle-invite" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, true)" :disabled="isUploadingDirect">
                                    <label for="replace-salle-invite" class="btn btn-green" style="display: block; text-align: center; padding: 9px 12px !important; font-size: 0.82rem !important; cursor: pointer;">
                                        📤 Ou importer un nouveau fichier depuis mon PC
                                    </label>
                                    <span style="font-size: 0.73rem; color: #a3a8a5;">⚠️ Changer de piste réinitialise automatiquement les verrouillages.</span>
                                </div>
                            </div>
                        </div>

                        <!-- AUCUNE PISTE ENCORE SÉLECTIONNÉE -->
                        <div v-else>
                            <div v-if="echange?.mon_role === 'invite'" style="display: flex; flex-direction: column; gap: 12px;">
                                <select v-if="aUnCompte && mesPistes.length > 0" @change="(e) => envoyerChoixPiste(e, false)" class="custom-select" :disabled="isUploadingDirect">
                                    <option value="">+ Choisir une piste de ma bibliothèque</option>
                                    <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                                </select>

                                <input type="file" id="upload-salle-invite" accept=".mp3,.wav,.flac" style="display: none;" @change="(e) => uploaderPisteDirecteSalle(e, false)" :disabled="isUploadingDirect">
                                <label for="upload-salle-invite" class="btn btn-green" style="display: block; text-align: center; padding: 12px !important;" :style="isUploadingDirect ? 'opacity: 0.6; cursor: wait;' : 'cursor: pointer;'">
                                    {{ isUploadingDirect ? 'Envoi en cours...' : (aUnCompte && mesPistes.length > 0 ? '📤 Ou importer un nouveau fichier depuis mon PC' : '📁 Importer ma piste depuis mon PC') }}
                                </label>
                            </div>
                            <button v-else class="btn btn-green" disabled style="opacity: 0.5; width: 100%;">En attente de piste...</button>
                        </div>
                    </div>
                </div>

                <!-- ZONE DE VERROUILLAGE DOUBLE VALIDATION -->
                <div v-if="echange?.statut !== 'termine'" style="text-align: center; margin-top: 30px;">
                    <template v-if="(echange?.mon_role === 'createur' && echange?.validation_createur) || (echange?.mon_role === 'invite' && echange?.validation_invite)">
                        <div style="color: #50E380; font-weight: 600; margin-bottom: 6px;">🔒 Votre choix est verrouillé</div>
                        <div style="color: #a3a8a5; font-style: italic; font-size: 0.9rem;">
                            En attente de la validation de l'autre DJ... ⏳
                        </div>
                    </template>

                    <template v-else-if="deuxPistesDeposees">
                        <button
                            @click="validerEchange"
                            :class="echange?.mon_role === 'invite' ? 'btn btn-green' : 'btn btn-yellow'"
                            style="width: 100%; max-width: 320px;"
                        >
                            Verrouiller mon choix 🔒
                        </button>
                        <p style="color: #a3a8a5; font-size: 0.8rem; margin-top: 10px;">
                            Écoutez bien l'extrait de l'autre DJ avant de verrouiller.
                        </p>
                    </template>

                    <template v-else>
                        <button
                            :class="echange?.mon_role === 'invite' ? 'btn btn-green' : 'btn btn-yellow'"
                            style="width: 100%; max-width: 320px; opacity: 0.45; cursor: not-allowed;"
                            disabled
                        >
                            Verrouiller mon choix 🔒
                        </button>
                        <p style="color: #a3a8a5; font-size: 0.82rem; margin-top: 10px;">
                            ⏳ Les deux participants doivent déposer une piste avant de pouvoir verrouiller l'échange.
                        </p>
                    </template>
                </div>

            </div>
        </main>
    </div>
</template>
