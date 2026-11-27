<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { ensureAuthOrGuestToken, isRealAccountLoggedIn } from '../utils/auth'
import { uploadAudioWithProgress } from '../utils/upload'
import { showToast, askConfirm } from '../utils/toast'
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

// Lecteurs 20s
const audioCreateur = ref(null)
const audioInvite = ref(null)
const isPlayingCreateur = ref(false)
const isPlayingInvite = ref(false)
const currentTimeCreateur = ref(0)
const currentTimeInvite = ref(0)
const dureeCreateur = ref(20)
const dureeInvite = ref(20)

// Tchat éphémère (actif uniquement pendant `statut === 'en_attente'`)
const messages = ref([])
const nouveauMessage = ref('')
const isSendingMsg = ref(false)
const mobileChatOpen = ref(false)
const dernierIdVuMobile = ref(0)
const chatScrollDesktopRef = ref(null)
const chatScrollMobileRef = ref(null)

const tchatActif = computed(() => {
    return !!(echange.value && echange.value.statut === 'en_attente')
})

const nbNonLusMobile = computed(() => {
    if (mobileChatOpen.value || !tchatActif.value) return 0
    return messages.value.filter(
        m => m.id > dernierIdVuMobile.value && !m.est_moi && m.type_message === 'texte'
    ).length
})

const deuxPistesDeposees = computed(() => {
    return !!(echange.value?.piste_createur_id && echange.value?.piste_invite_id)
})

const scrollerTchatEnBas = async () => {
    await nextTick()
    if (chatScrollDesktopRef.value) {
        chatScrollDesktopRef.value.scrollTop = chatScrollDesktopRef.value.scrollHeight
    }
    if (chatScrollMobileRef.value) {
        chatScrollMobileRef.value.scrollTop = chatScrollMobileRef.value.scrollHeight
    }
}

watch(() => echange.value?.statut, (nouveauStatut) => {
    if (nouveauStatut && nouveauStatut !== 'en_attente') {
        // Disparition immédiate et totale du tchat dès validation ou annulation
        messages.value = []
        nouveauMessage.value = ''
        mobileChatOpen.value = false
    }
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

const chargerMessages = async () => {
    if (!tokenStr.value || !echange.value || echange.value.statut !== 'en_attente') {
        messages.value = []
        return
    }

    try {
        const res = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/messages`, {
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })
        if (!res.ok) return
        const data = await res.json()
        if (!data.actif) {
            messages.value = []
            return
        }
        const ancienDernier = messages.value.length ? messages.value[messages.value.length - 1].id : 0
        const liste = data.messages || []
        const nouveauDernier = liste.length ? liste[liste.length - 1].id : 0
        messages.value = liste

        if (mobileChatOpen.value && nouveauDernier > dernierIdVuMobile.value) {
            dernierIdVuMobile.value = nouveauDernier
        }
        if (nouveauDernier !== ancienDernier) {
            scrollerTchatEnBas()
        }
    } catch (e) {
        // Silencieux pendant le polling
    }
}

const ouvrirTchatMobile = () => {
    mobileChatOpen.value = true
    if (messages.value.length > 0) {
        dernierIdVuMobile.value = messages.value[messages.value.length - 1].id
    }
    scrollerTchatEnBas()
}

const envoyerMessageTchat = async () => {
    const texte = nouveauMessage.value.trim()
    if (!texte || !tchatActif.value || isSendingMsg.value) return

    isSendingMsg.value = true
    try {
        const res = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/messages`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${tokenStr.value}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ contenu: texte })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Message refusé.", 'warning', 4200)
            return
        }
        nouveauMessage.value = ''
        messages.value.push(data)
        dernierIdVuMobile.value = data.id
        scrollerTchatEnBas()
    } catch (e) {
        showToast("Impossible d'envoyer le message.", 'error')
    } finally {
        isSendingMsg.value = false
    }
}

const chargerSalle = async (silencieux = false) => {
    if (!tokenStr.value) return

    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}`, {
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })

        if (response.ok) {
            echange.value = await response.json()
            if (echange.value.statut === 'en_attente') {
                await chargerMessages()
            } else {
                messages.value = []
            }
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

const annulerSalleEchange = async () => {
    const ok = await askConfirm({
        title: 'Annuler cet échange ?',
        message: "La salle sera définitivement clôturée sans aucun transfert de fichier et la discussion éphémère disparaîtra immédiatement.",
        confirmText: 'Annuler l’échange',
        danger: true
    })
    if (!ok) return

    try {
        const res = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/annuler`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })
        if (res.ok) {
            await chargerSalle()
            showToast("Échange annulé et salle clôturée.", 'info')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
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
    if (messages.value.length > 0) {
        dernierIdVuMobile.value = messages.value[messages.value.length - 1].id
    }

    intervalId = setInterval(() => {
        if (echange.value && echange.value.statut === 'en_attente') {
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
        <div class="top-nav-row" :style="tchatActif ? 'max-width: 1220px;' : 'max-width: 920px;'">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Quitter la salle</span>
            </RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 34px; display: flex; flex-direction: column; align-items: center; gap: 18px;">
            <div class="eyebrow-tag eyebrow-gold" style="margin-bottom: 0;">
                <UiIcon name="shield" :size="14" />
                <span>Salle d'échange privée</span>
            </div>

            <h1 style="margin-bottom: 0;">{{ echange?.nom ? echange.nom : "Salle d'Échange" }}</h1>

            <!-- BANDEAU CODE + COPIER + QR CODE -->
            <div v-if="echange?.statut !== 'annule'" class="share-banner-box">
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

        <!-- MISE EN PAGE SALLE + PANNEAU TCHAT LATÉRAL SUR PC (SI EN COURS) -->
        <div v-else class="room-workspace" :class="{ 'has-side-chat': tchatActif }">
            <div class="card card-yellow room-main-col">
                <div v-if="!aUnCompte && tchatActif" style="text-align: center; margin-bottom: 22px; font-size: 0.84rem; color: #98a09c; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.06); padding: 11px 16px; border-radius: 10px; display: flex; align-items: center; justify-content: center; gap: 8px;">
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

                <!-- ÉCHANGE TERMINÉ (TCHAT DISPARU) -->
                <div v-if="echange?.statut === 'termine'" style="text-align: center; padding: 38px 24px; background: rgba(80, 227, 128, 0.07); border: 1px solid rgba(80, 227, 128, 0.28); border-radius: 16px;">
                    <div class="icon icon-green" style="margin: 0 auto 16px auto; width: 52px; height: 52px;">
                        <UiIcon name="unlock" :size="24" />
                    </div>
                    <h3 style="color: #50E380; font-size: 1.3rem; margin-bottom: 10px;">Échange déverrouillé</h3>
                    <p style="color: #f4f6f5; margin-bottom: 8px;">
                        Les deux confirmations sont enregistrées. Vous pouvez récupérer le master complet de
                        <strong>{{ echange.mon_role === 'createur' ? echange.invite_pseudo : echange.createur_pseudo }}</strong>.
                    </p>
                    <p style="color: #626965; font-size: 0.82rem; margin-bottom: 24px;">
                        La discussion temporaire de la salle a été automatiquement fermée et effacée de votre affichage.
                    </p>
                    <div style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap;">
                        <button @click="telechargerExclu" class="btn btn-green" style="padding: 14px 28px !important;">
                            <UiIcon name="download" :size="18" />
                            <span>Télécharger la piste complète</span>
                        </button>
                        <RouterLink v-if="aUnCompte" to="/mes-echanges" class="btn btn-ghost" style="padding: 14px 20px !important;">
                            <UiIcon name="clock" :size="16" />
                            <span>Mon historique</span>
                        </RouterLink>
                    </div>
                </div>

                <!-- ÉCHANGE ANNULÉ (TCHAT DISPARU) -->
                <div v-else-if="echange?.statut === 'annule'" style="text-align: center; padding: 38px 24px; background: rgba(227, 80, 80, 0.06); border: 1px solid rgba(227, 80, 80, 0.25); border-radius: 16px;">
                    <div class="icon icon-yellow" style="margin: 0 auto 16px auto; width: 52px; height: 52px;">
                        <UiIcon name="x" :size="24" />
                    </div>
                    <h3 style="color: #f4f6f5; font-size: 1.25rem; margin-bottom: 8px;">Échange annulé</h3>
                    <p style="color: #98a09c; margin-bottom: 24px;">
                        Cette salle a été clôturée sans échange de fichier et la discussion éphémère a été fermée.
                    </p>
                    <RouterLink to="/" class="btn btn-ghost">Retour à l'accueil</RouterLink>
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
                <div v-if="echange?.piste_adverse_deja_possedee && tchatActif" style="margin-top: 24px; background: rgba(244, 196, 87, 0.09); border: 1px solid rgba(244, 196, 87, 0.35); color: #F4C457; padding: 14px 18px; border-radius: 12px; display: flex; align-items: center; justify-content: center; gap: 10px; font-size: 0.88rem; font-weight: 600;">
                    <UiIcon name="alert" :size="18" />
                    <span>Attention : vous possédez déjà exactement ce fichier audio (même empreinte SHA-256) dans votre bibliothèque.</span>
                </div>

                <!-- ZONE DE VERROUILLAGE & ANNULATION -->
                <div v-if="tchatActif" style="text-align: center; margin-top: 32px;">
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

                    <div style="margin-top: 18px;">
                        <button type="button" @click="annulerSalleEchange" class="cancel-exchange-btn">
                            <UiIcon name="x" :size="14" />
                            <span>Annuler l'échange</span>
                        </button>
                    </div>
                </div>
            </div>

            <!-- PANNEAU LATÉRAL DE TCHAT ÉPHÉMÈRE (SUR PC UNIQUEMENT, PENDANT L'ÉCHANGE) -->
            <aside v-if="tchatActif" class="room-chat-sidebar">
                <div class="room-chat-header">
                    <div style="display: flex; align-items: center; gap: 9px;">
                        <span class="chat-live-dot"></span>
                        <strong style="color: #f4f6f5; font-size: 0.94rem;">Tchat de salle</strong>
                    </div>
                    <span class="status-pill pill-muted" style="font-size: 0.68rem;">Éphémère</span>
                </div>

                <div class="room-chat-security-note">
                    <UiIcon name="shield" :size="13" style="color: #F4C457; flex-shrink: 0; margin-top: 1px;" />
                    <span>Texte uniquement, sans liens externes. Disparaît dès la validation ou l'annulation.</span>
                </div>

                <div class="room-chat-messages" ref="chatScrollDesktopRef">
                    <div
                        v-for="m in messages"
                        :key="m.id"
                        :class="m.type_message === 'systeme' ? 'chat-msg-system' : (m.est_moi ? 'chat-msg-row is-mine' : 'chat-msg-row is-other')"
                    >
                        <template v-if="m.type_message === 'systeme'">
                            <span>{{ m.contenu }}</span>
                        </template>
                        <template v-else>
                            <div class="chat-bubble-meta">
                                <span>{{ m.est_moi ? 'Vous' : m.auteur_pseudo }}</span>
                                <span class="mono">{{ m.heure }}</span>
                            </div>
                            <div class="chat-bubble-text">{{ m.contenu }}</div>
                        </template>
                    </div>
                </div>

                <form @submit.prevent="envoyerMessageTchat" class="room-chat-form">
                    <input
                        v-model="nouveauMessage"
                        type="text"
                        maxlength="450"
                        placeholder="Écrire un message (sans lien)..."
                        class="chat-text-input"
                        :disabled="isSendingMsg"
                    >
                    <button type="submit" class="chat-send-btn" :disabled="isSendingMsg || !nouveauMessage.trim()" aria-label="Envoyer">
                        <UiIcon name="send" :size="15" />
                    </button>
                </form>
            </aside>
        </div>

        <!-- BULLE FLOTTANTE + TIROIR DE TCHAT SUR MOBILE (UNIQUEMENT PENDANT L'ÉCHANGE) -->
        <button
            v-if="tchatActif && !mobileChatOpen"
            type="button"
            class="mobile-chat-fab"
            @click="ouvrirTchatMobile"
        >
            <UiIcon name="message-square" :size="20" />
            <span>Tchat</span>
            <span v-if="nbNonLusMobile > 0" class="mobile-fab-badge">{{ nbNonLusMobile }}</span>
        </button>

        <div v-if="tchatActif && mobileChatOpen" class="mobile-chat-overlay" @click="mobileChatOpen = false">
            <div class="mobile-chat-drawer" @click.stop>
                <div class="room-chat-header">
                    <div style="display: flex; align-items: center; gap: 9px;">
                        <span class="chat-live-dot"></span>
                        <strong style="color: #f4f6f5; font-size: 0.96rem;">Tchat éphémère</strong>
                    </div>
                    <button type="button" class="chat-close-btn" @click="mobileChatOpen = false" aria-label="Fermer le tchat">
                        <UiIcon name="x" :size="18" />
                    </button>
                </div>

                <div class="room-chat-security-note">
                    <UiIcon name="shield" :size="13" style="color: #F4C457; flex-shrink: 0; margin-top: 1px;" />
                    <span>Texte uniquement, sans liens externes. Disparaît dès la clôture de l'échange.</span>
                </div>

                <div class="room-chat-messages" ref="chatScrollMobileRef">
                    <div
                        v-for="m in messages"
                        :key="m.id"
                        :class="m.type_message === 'systeme' ? 'chat-msg-system' : (m.est_moi ? 'chat-msg-row is-mine' : 'chat-msg-row is-other')"
                    >
                        <template v-if="m.type_message === 'systeme'">
                            <span>{{ m.contenu }}</span>
                        </template>
                        <template v-else>
                            <div class="chat-bubble-meta">
                                <span>{{ m.est_moi ? 'Vous' : m.auteur_pseudo }}</span>
                                <span class="mono">{{ m.heure }}</span>
                            </div>
                            <div class="chat-bubble-text">{{ m.contenu }}</div>
                        </template>
                    </div>
                </div>

                <form @submit.prevent="envoyerMessageTchat" class="room-chat-form">
                    <input
                        v-model="nouveauMessage"
                        type="text"
                        maxlength="450"
                        placeholder="Votre message (sans lien)..."
                        class="chat-text-input"
                        :disabled="isSendingMsg"
                    >
                    <button type="submit" class="chat-send-btn" :disabled="isSendingMsg || !nouveauMessage.trim()" aria-label="Envoyer">
                        <UiIcon name="send" :size="15" />
                    </button>
                </form>
            </div>
        </div>
    </div>
</template>

<style scoped>
.room-workspace {
    max-width: 920px;
    width: 100%;
    margin: 0 auto;
    display: flex;
    gap: 24px;
    align-items: flex-start;
}

.room-workspace.has-side-chat {
    max-width: 1220px;
}

.room-main-col {
    flex: 1;
    min-width: 0;
}

.cancel-exchange-btn {
    background: none;
    border: none;
    color: #98a09c;
    font-size: 0.82rem;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 12px;
    border-radius: 8px;
    font-family: inherit;
    transition: all 0.16s ease;
}

.cancel-exchange-btn:hover {
    color: #E35050;
    background: rgba(227, 80, 80, 0.08);
}

/* PANNEAU TCHAT LATÉRAL SUR PC */
.room-chat-sidebar {
    width: 345px;
    flex-shrink: 0;
    height: 600px;
    position: sticky;
    top: 24px;
    background: #151817;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 20px;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45);
}

.room-chat-header {
    padding: 15px 18px;
    background: rgba(0, 0, 0, 0.28);
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.chat-live-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #50E380;
    box-shadow: 0 0 10px rgba(80, 227, 128, 0.7);
}

.room-chat-security-note {
    padding: 9px 14px;
    background: rgba(244, 196, 87, 0.06);
    border-bottom: 1px solid rgba(244, 196, 87, 0.14);
    color: #98a09c;
    font-size: 0.73rem;
    line-height: 1.4;
    display: flex;
    align-items: flex-start;
    gap: 8px;
}

.room-chat-messages {
    flex: 1;
    overflow-y: auto;
    padding: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.chat-msg-system {
    align-self: center;
    text-align: center;
    font-size: 0.73rem;
    color: #98a09c;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.06);
    padding: 5px 11px;
    border-radius: 999px;
    max-width: 94%;
    line-height: 1.35;
}

.chat-msg-row {
    display: flex;
    flex-direction: column;
    max-width: 86%;
}

.chat-msg-row.is-mine {
    align-self: flex-end;
    align-items: flex-end;
}

.chat-msg-row.is-other {
    align-self: flex-start;
    align-items: flex-start;
}

.chat-bubble-meta {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.7rem;
    color: #626965;
    margin-bottom: 3px;
    padding: 0 4px;
}

.chat-bubble-text {
    padding: 9px 13px;
    border-radius: 13px;
    font-size: 0.86rem;
    line-height: 1.45;
    word-break: break-word;
}

.chat-msg-row.is-mine .chat-bubble-text {
    background: rgba(244, 196, 87, 0.16);
    border: 1px solid rgba(244, 196, 87, 0.34);
    color: #f4f6f5;
    border-bottom-right-radius: 4px;
}

.chat-msg-row.is-other .chat-bubble-text {
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.09);
    color: #e8ecea;
    border-bottom-left-radius: 4px;
}

.room-chat-form {
    padding: 12px;
    background: rgba(0, 0, 0, 0.3);
    border-top: 1px solid rgba(255, 255, 255, 0.07);
    display: flex;
    gap: 8px;
}

.chat-text-input {
    flex: 1;
    min-width: 0;
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 10px;
    padding: 10px 12px;
    color: #f4f6f5;
    font-family: inherit;
    font-size: 16px;
    outline: none;
}

.chat-text-input:focus {
    border-color: rgba(244, 196, 87, 0.5);
}

.chat-send-btn {
    width: 42px;
    height: 42px;
    border-radius: 10px;
    border: none;
    background: #F4C457;
    color: #0e100f;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
    transition: opacity 0.15s ease;
}

.chat-send-btn:disabled {
    opacity: 0.4;
    cursor: not-allowed;
}

/* BULLE FLOTTANTE MOBILE (CACHÉE SUR PC) */
.mobile-chat-fab {
    display: none;
}

.mobile-chat-overlay {
    display: none;
}

.chat-close-btn {
    background: none;
    border: none;
    color: #98a09c;
    cursor: pointer;
    display: flex;
    align-items: center;
}

@media (max-width: 980px) {
    .room-chat-sidebar {
        display: none;
    }

    .mobile-chat-fab {
        position: fixed;
        bottom: 22px;
        right: 20px;
        z-index: 940;
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 13px 20px;
        border-radius: 999px;
        border: 1px solid rgba(244, 196, 87, 0.5);
        background: #151817;
        color: #F4C457;
        font-family: inherit;
        font-weight: 800;
        font-size: 0.9rem;
        box-shadow: 0 14px 36px rgba(0, 0, 0, 0.7);
        cursor: pointer;
    }

    .mobile-fab-badge {
        min-width: 20px;
        height: 20px;
        padding: 0 6px;
        border-radius: 999px;
        background: #50E380;
        color: #0e100f;
        font-size: 0.72rem;
        font-weight: 800;
        display: inline-flex;
        align-items: center;
        justify-content: center;
    }

    .mobile-chat-overlay {
        position: fixed;
        inset: 0;
        z-index: 980;
        background: rgba(0, 0, 0, 0.72);
        backdrop-filter: blur(5px);
        display: flex;
        align-items: flex-end;
        justify-content: center;
    }

    .mobile-chat-drawer {
        width: 100%;
        max-width: 560px;
        height: 76vh;
        background: #151817;
        border-top: 1px solid rgba(244, 196, 87, 0.3);
        border-radius: 22px 22px 0 0;
        display: flex;
        flex-direction: column;
        overflow: hidden;
    }
}
</style>
