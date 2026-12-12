<script setup>
import { ref, reactive, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { ensureAuthOrGuestToken, isRealAccountLoggedIn, obtenirJetonMedia } from '../utils/auth'
import { uploadAudioWithProgress } from '../utils/upload'
import { usePlayerStore } from '../stores/player'
import { sanitiserUrlExterne } from '../utils/safeUrl'
import { showToast, askConfirm } from '../utils/toast'
import { premiumVisiblePourMoi } from '../utils/siteConfig'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'
import PremiumGateCard from '../components/PremiumGateCard.vue'
import SearchableTrackPicker from '../components/SearchableTrackPicker.vue'
import QrCodeBox from '../components/QrCodeBox.vue'

const route = useRoute()
const router = useRouter()
const globalPlayer = usePlayerStore()

const codeEchange = route.params.code
const echange = ref(null)
const isLoading = ref(true)
const mesPistes = ref([])

const isUploadingDirect = ref(false)
const uploadPercent = ref(0)
const uploadDetail = ref('')
const showAddBox = ref(false)
const showPremiumMultiModal = ref(false)
const isDownloadingAll = ref(false)
const isAddingFriend = ref(false)

let intervalId = null

const showQrModal = ref(false)
const copySuccess = ref(false)
const roomUrl = `${window.location.origin}/e/${codeEchange}`
const tokenStr = ref('')
const aUnCompte = ref(isRealAccountLoggedIn())

// Lecteurs 20s multi-pistes (clé = item_id)
const audioRefs = {}
const playerState = reactive({})
const activePlayingItemId = ref(null)

const setAudioRef = (itemId, el) => {
    if (el) {
        audioRefs[itemId] = el
        if (!playerState[itemId]) {
            playerState[itemId] = { currentTime: 0, duration: 20, playing: false }
        }
    } else {
        delete audioRefs[itemId]
    }
}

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

const pistesCreateur = computed(() => echange.value?.pistes_createur || [])
const pistesInvite = computed(() => echange.value?.pistes_invite || [])

const mesPistesDeposees = computed(() => {
    if (!echange.value) return []
    return echange.value.mon_role === 'createur' ? pistesCreateur.value : pistesInvite.value
})

const pistesAdverses = computed(() => {
    if (!echange.value) return []
    return echange.value.mon_role === 'createur' ? pistesInvite.value : pistesCreateur.value
})

const nbExExclusAdversesYoutube = computed(() => {
    return pistesAdverses.value.filter(p => !!p.youtube_detecte).length
})

const mesFichiersDeposesIds = computed(() => {
    return new Set(mesPistesDeposees.value.map(p => p.fichier_id))
})

const mesPistesDisponiblesAjout = computed(() => {
    return mesPistes.value.filter(p => !mesFichiersDeposesIds.value.has(p.fichier_id))
})

const deuxCotesOntDepose = computed(() => {
    return pistesCreateur.value.length > 0 && pistesInvite.value.length > 0
})

const resumeRatioEchange = computed(() => {
    const nc = pistesCreateur.value.length
    const ni = pistesInvite.value.length
    if (!nc && !ni) return 'VS'
    return `${nc} · ${ni}`
})

const libelleFiabilite = (nbReussis, estInviteEphemere) => {
    if (estInviteEphemere) return 'Session invité'
    const n = Number(nbReussis || 0)
    if (n <= 0) return 'Nouveau membre'
    return n === 1 ? '1 échange réussi' : `${n} échanges réussis`
}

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

const getPlayerInfo = (itemId) => {
    return playerState[itemId] || { currentTime: 0, duration: 20, playing: false }
}

const initAudioItem = (event, itemId) => {
    const audio = event.target
    audio.volume = 0.25
    const maxDuree = (audio.duration && isFinite(audio.duration)) ? Math.min(20, audio.duration) : 20
    audio.currentTime = 0
    playerState[itemId] = {
        currentTime: 0,
        duration: maxDuree,
        playing: false
    }
}

const togglePlayItem = async (itemId, fichierId = null) => {
    const audio = audioRefs[itemId]
    if (!audio) return

    if (!playerState[itemId]) {
        playerState[itemId] = { currentTime: 0, duration: 20, playing: false }
    }

    if (audio.paused) {
        // Pause immédiate du lecteur d'arrière-plan dès qu'on écoute un extrait 20s dans la salle
        globalPlayer.pauseForPreview()

        // Mettre en pause toute autre piste en cours d'écoute dans la salle
        Object.entries(audioRefs).forEach(([otherId, otherEl]) => {
            const numId = Number(otherId)
            if (numId !== itemId && otherEl && !otherEl.paused) {
                otherEl.pause()
                if (playerState[numId]) playerState[numId].playing = false
            }
        })

        // Charge un jeton média éphémère scopé à cette piste (jamais le JWT de session dans l'URL)
        const mt = await obtenirJetonMedia('echange', `${codeEchange}:${itemId}`, tokenStr.value)
        if (!mt) {
            showToast("Impossible d'authentifier l'extrait audio.", 'error')
            return
        }
        const nextSrc = `/api/echanges/${codeEchange}/ecouter-piste/${itemId}?mt=${encodeURIComponent(mt)}${fichierId ? `&v=${fichierId}` : ''}`
        if (!audio.getAttribute('src') || !audio.getAttribute('src').includes(`mt=${encodeURIComponent(mt)}`)) {
            audio.setAttribute('src', nextSrc)
            audio.volume = 0.25
        }

        const limite = playerState[itemId].duration || 20
        if (audio.currentTime >= limite) {
            audio.currentTime = 0
        }

        audio.play().then(() => {
            playerState[itemId].playing = true
            activePlayingItemId.value = itemId
        }).catch(() => {
            showToast("Impossible de lire l'extrait audio.", 'error')
        })
    } else {
        audio.pause()
        playerState[itemId].playing = false
        if (activePlayingItemId.value === itemId) activePlayingItemId.value = null
    }
}

const verifierTempsItem = (event, itemId) => {
    const audio = event.target
    const info = playerState[itemId]
    if (!info) return
    const limite = info.duration || 20

    if (audio.currentTime >= limite) {
        audio.pause()
        audio.currentTime = 0
        info.playing = false
        info.currentTime = 0
        return
    }
    info.currentTime = audio.currentTime
}

const finLectureItem = (itemId) => {
    if (playerState[itemId]) {
        playerState[itemId].playing = false
        playerState[itemId].currentTime = 0
    }
}

const changerTempsItem = (event, itemId) => {
    const nouvelleValeur = parseFloat(event.target.value)
    const audio = audioRefs[itemId]
    if (audio && playerState[itemId]) {
        audio.currentTime = nouvelleValeur
        playerState[itemId].currentTime = nouvelleValeur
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
        const res = await fetch(`/api/echanges/${codeEchange}/messages`, {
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
        const res = await fetch(`/api/echanges/${codeEchange}/messages`, {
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
        const response = await fetch(`/api/echanges/${codeEchange}`, {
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
        const response = await fetch('/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })
        if (response.ok) {
            mesPistes.value = await response.json()
        }
    } catch (error) {
        // Ignorer
    }
}

const ajouterPisteDepuisId = async (pisteId, modeRemplacementUnContreUn = false) => {
    const url = modeRemplacementUnContreUn
        ? `/api/echanges/${codeEchange}/choisir-piste`
        : `/api/echanges/${codeEchange}/pistes`
    const method = modeRemplacementUnContreUn ? 'PUT' : 'POST'

    const res = await fetch(url, {
        method,
        headers: {
            'Authorization': `Bearer ${tokenStr.value}`,
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ piste_id: parseInt(pisteId) })
    })

    if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        const detail = err.detail || "Impossible d'ajouter cette piste."
        if (res.status === 403 && detail.includes('MULTI_PISTES_PREMIUM_REQUIS')) {
            showPremiumMultiModal.value = true
            return false
        }
        throw new Error(detail)
    }

    const data = await res.json().catch(() => ({}))
    showAddBox.value = false
    await chargerSalle()

    if (modeRemplacementUnContreUn || data.validations_reinitialisees) {
        showToast("Sélection mise à jour. Les validations ont été réinitialisées par sécurité.", 'warning')
    } else {
        showToast("Piste déposée dans la salle.", 'success')
    }
    return true
}

const choisirPisteDirectePicker = async (pisteId, modeRemplacement = false) => {
    if (!pisteId) return
    try {
        await ajouterPisteDepuisId(pisteId, modeRemplacement)
    } catch (error) {
        showToast(error.message || "Erreur lors de la sélection.", 'error')
    }
}

const uploaderFichiersDirectSalle = async (event, modeRemplacement = false) => {
    const listeFichiers = Array.from(event.target.files || [])
    if (listeFichiers.length === 0) return

    const nbActuel = mesPistesDeposees.value.length
    const multiAutorise = !!echange.value?.multi_pistes_debloque

    if (!modeRemplacement && nbActuel >= 1 && !multiAutorise) {
        event.target.value = ''
        showPremiumMultiModal.value = true
        return
    }

    const placesRestantes = modeRemplacement ? 1 : (multiAutorise ? Math.max(0, 5 - nbActuel) : Math.max(0, 1 - nbActuel))
    const aEnvoyer = listeFichiers.slice(0, Math.max(1, placesRestantes))
    if (listeFichiers.length > aEnvoyer.length) {
        showToast(`Limite de 5 pistes par côté : seules les ${aEnvoyer.length} premières ont été retenues.`, 'info')
    }

    isUploadingDirect.value = true
    uploadPercent.value = 0

    try {
        for (let i = 0; i < aEnvoyer.length; i++) {
            const fichier = aEnvoyer[i]
            const prefixe = aEnvoyer.length > 1 ? `(${i + 1}/${aEnvoyer.length}) ` : ''
            uploadDetail.value = `${prefixe}Préparation...`

            const uploadData = await uploadAudioWithProgress(
                fichier,
                tokenStr.value,
                ({ percent, loadedMB, totalMB, processing }) => {
                    uploadPercent.value = percent
                    uploadDetail.value = processing
                        ? `${prefixe}Finalisation et aperçu 20s...`
                        : `${prefixe}${percent}% (${loadedMB} / ${totalMB} Mo)`
                },
                { autoriser_reutilisation: true }
            )

            const ok = await ajouterPisteDepuisId(uploadData.id_piste, modeRemplacement && i === 0)
            if (!ok) break
        }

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

const retirerPisteDeposee = async (item) => {
    try {
        const res = await fetch(`/api/echanges/${codeEchange}/pistes/${item.item_id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })
        if (!res.ok) {
            const err = await res.json().catch(() => ({}))
            showToast(err.detail || "Impossible de retirer cette piste.", 'error')
            return
        }
        if (audioRefs[item.item_id] && !audioRefs[item.item_id].paused) {
            audioRefs[item.item_id].pause()
        }
        delete playerState[item.item_id]
        await chargerSalle()
        showToast("Piste retirée de votre sélection.", 'info')
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const cliquerAjouterDeuxiemePiste = () => {
    if (!echange.value?.multi_pistes_debloque) {
        showPremiumMultiModal.value = true
        return
    }
    showAddBox.value = !showAddBox.value
}

const validerEchange = async () => {
    if (!deuxCotesOntDepose.value) {
        showToast("Chaque participant doit déposer au moins une piste.", 'warning')
        return
    }

    try {
        const response = await fetch(`/api/echanges/${codeEchange}/valider`, {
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
            showToast("Échange déverrouillé ! Toutes les pistes sont disponibles.", 'success')
        } else {
            showToast("Votre sélection est verrouillée. En attente de l'accord final de l'autre DJ.", 'info')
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
        const res = await fetch(`/api/echanges/${codeEchange}/annuler`, {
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

const telechargerPisteItem = async (item) => {
    try {
        const response = await fetch(`/api/echanges/${codeEchange}/telecharger-piste/${item.item_id}`, {
            headers: { 'Authorization': `Bearer ${tokenStr.value}` }
        })

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}))
            showToast(errorData.detail || "Erreur lors du téléchargement.", 'error')
            return false
        }

        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = item.nom_fichier
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
        a.remove()
        return true
    } catch (error) {
        showToast("Impossible de contacter le serveur.", 'error')
        return false
    }
}

const toutTelecharger = async () => {
    if (!pistesAdverses.value.length || isDownloadingAll.value) return
    isDownloadingAll.value = true
    let okCount = 0
    for (const item of pistesAdverses.value) {
        const ok = await telechargerPisteItem(item)
        if (ok) okCount++
        await new Promise(r => setTimeout(r, 320))
    }
    isDownloadingAll.value = false
    if (okCount > 0) {
        showToast(`${okCount} téléchargement(s) lancé(s).`, 'success')
    }
}

const ajouterPartenaireEnAmi = async () => {
    if (!echange.value?.autre_dj_id || isAddingFriend.value) return
    isAddingFriend.value = true
    try {
        const res = await fetch('/api/amis/demander', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${tokenStr.value}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ cible_utilisateur_id: echange.value.autre_dj_id })
        })
        const data = await res.json().catch(() => ({}))
        if (res.ok) {
            echange.value.statut_amitie_autre = data.statut === 'acceptee' ? 'ami' : 'demande_envoyee'
            showToast(data.message || "Demande d'ami envoyée !", 'success')
        } else {
            showToast(data.detail || "Impossible d'envoyer la demande d'ami.", 'warning')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isAddingFriend.value = false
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
    Object.values(audioRefs).forEach(el => {
        if (el && !el.paused) el.pause()
    })
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row" :style="tchatActif ? 'max-width: 1220px;' : 'max-width: 920px;'">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Quitter la salle</span>
            </RouterLink>

            <span v-if="echange?.multi_pistes_debloque && tchatActif" class="status-pill pill-gold">
                <UiIcon name="layers" :size="13" />
                <span>Multi-pistes actif (jusqu'à 5 sons par côté)</span>
            </span>
        </div>

        <header class="main-header" style="margin-bottom: 22px;" :style="tchatActif ? 'max-width: 1220px;' : 'max-width: 920px;'">
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;">
                <div>
                    <h1 style="margin-bottom: 4px;">{{ echange?.nom ? echange.nom : "Salle d'échange" }}</h1>
                    <p style="font-size: 0.88rem;">Chaque piste reste limitée à un extrait de 20s et tout se débloque en une seule validation finale.</p>
                </div>

                <!-- BARRE D'INVITATION COMPACTE -->
                <div v-if="echange?.statut !== 'annule'" class="compact-invite-bar">
                    <span class="code-pill">{{ codeEchange }}</span>
                    <button type="button" @click="copierLienSalle" class="btn btn-ghost" style="min-height: 38px; padding: 8px 12px !important; font-size: 0.82rem !important;">
                        <UiIcon :name="copySuccess ? 'check' : 'copy'" :size="14" />
                        <span>{{ copySuccess ? 'Copié' : 'Copier le lien' }}</span>
                    </button>
                    <button type="button" @click="showQrModal = true" class="btn btn-ghost" style="min-height: 38px; padding: 8px 11px !important;" title="Afficher le QR Code">
                        <UiIcon name="qr" :size="16" />
                    </button>
                </div>
            </div>
        </header>

        <!-- MODALE QR CODE -->
        <div v-if="showQrModal" @click="showQrModal = false" class="modal-overlay" style="display: flex;">
            <div @click.stop class="card card-yellow" style="max-width: 370px; width: 100%; text-align: center; padding: 34px;">
                <h3 style="color: var(--text-primary); margin-bottom: 6px;">Scanner pour rejoindre</h3>
                <p v-if="echange?.nom" style="color: var(--text-primary); font-weight: 600; font-size: 0.94rem; margin-bottom: 6px;">{{ echange.nom }}</p>
                <p style="color: var(--text-secondary); font-size: 0.88rem; margin-bottom: 22px;">
                    Code : <strong class="mono" style="color: var(--accent-coral); letter-spacing: 0.1em;">{{ codeEchange }}</strong>
                </p>

                <div style="background: #FFFFFF; border: 1px solid var(--border-subtle); padding: 16px; border-radius: 16px; display: inline-block; margin-bottom: 24px;">
                    <QrCodeBox :value="roomUrl" :size="220" />
                </div>

                <button @click="showQrModal = false" class="btn btn-yellow" style="width: 100%;">
                    Fermer
                </button>
            </div>
        </div>

        <!-- MODALE PRÉSENTATION PREMIUM POUR LE MULTI-PISTES -->
        <div v-if="showPremiumMultiModal" @click="showPremiumMultiModal = false" class="modal-overlay" style="display: flex;">
            <div @click.stop style="width: 100%; max-width: 560px;">
                <PremiumGateCard
                    compact
                    title="Échanges multi-pistes (jusqu'à 5 sons par côté)"
                    description="Déposez 2, 3, 4 ou 5 morceaux dans la même salle pour conclure un échange groupé (ex : 1 grosse exclu contre 3 dubplates) en une seule validation finale. Dès que l'un des deux DJs est Premium, toute la salle en profite."
                    :features="[
                        'Jusqu’à 5 morceaux déposables de chaque côté avec aperçu 20s individuel',
                        'Déblocage simultané de tout le lot impossible à interrompre en cours de route',
                        'Accès inclus à l’Annuaire des DJs & aux Recherches musicales 24h/24'
                    ]"
                    @close="showPremiumMultiModal = false"
                />
            </div>
        </div>

        <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 60px 20px;">
            Connexion à la salle sécurisée...
        </div>

        <!-- MISE EN PAGE SALLE + PANNEAU TCHAT LATÉRAL SUR PC -->
        <div v-else class="room-workspace" :class="{ 'has-side-chat': tchatActif }">
            <div class="card card-yellow room-main-col">
                <div v-if="!aUnCompte && tchatActif" style="text-align: center; margin-bottom: 22px; font-size: 0.84rem; color: var(--text-secondary); background: var(--bg-deep); border: 1px solid var(--border-subtle); padding: 11px 16px; border-radius: 12px; display: flex; align-items: center; justify-content: center; gap: 8px;">
                    <UiIcon name="user" :size="15" />
                    <span>Session <strong style="color: var(--text-primary);">Invité</strong> — importez directement votre piste ci-dessous.</span>
                </div>

                <!-- ARÈNE CRÉATEUR VS INVITÉ AVEC PROFIL DE FIABILITÉ DISCRET -->
                <div class="vs-arena">
                    <div class="vs-fighter">
                        <div class="vs-avatar-ring ring-gold">
                            <UiIcon name="disc" :size="22" />
                        </div>
                        <div class="vs-identity">
                            <div class="vs-name-line">
                                <h3 class="vs-pseudo">{{ echange ? echange.createur_pseudo : '...' }}</h3>
                                <UiIcon v-if="echange?.createur_est_artiste" name="badge-check" :size="14" style="color: var(--accent-mango-ink); flex-shrink: 0;" />
                            </div>
                            <span class="vs-role-tag role-yellow">Hôte</span>
                            <span class="vs-trust-note">
                                <UiIcon name="shield" :size="11" />
                                <span>{{ libelleFiabilite(echange?.createur_echanges_reussis, echange?.createur_est_invite_ephemere) }}</span>
                            </span>
                        </div>
                    </div>

                    <div class="vs-badge">{{ resumeRatioEchange }}</div>

                    <div class="vs-fighter">
                        <div class="vs-avatar-ring" :class="echange?.invite_pseudo ? 'ring-green' : 'ring-muted'">
                            <UiIcon name="user" :size="22" />
                        </div>
                        <div class="vs-identity vs-identity-right">
                            <div class="vs-name-line vs-name-line-right">
                                <h3 class="vs-pseudo">{{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'En attente...' }}</h3>
                                <UiIcon v-if="echange?.invite_est_artiste" name="badge-check" :size="14" style="color: var(--accent-lagoon); flex-shrink: 0;" />
                            </div>
                            <span v-if="echange && echange.invite_pseudo" class="vs-role-tag role-green">Connecté</span>
                            <span v-else class="vs-role-tag role-waiting">En attente</span>
                            <span v-if="echange && echange.invite_pseudo" class="vs-trust-note">
                                <UiIcon name="shield" :size="11" />
                                <span>{{ libelleFiabilite(echange?.invite_echanges_reussis, echange?.invite_est_invite_ephemere) }}</span>
                            </span>
                        </div>
                    </div>
                </div>

                <!-- PROGRESSION UPLOAD -->
                <div v-if="isUploadingDirect" class="upload-progress-card">
                    <div style="display: flex; justify-content: space-between; font-size: 0.84rem; margin-bottom: 8px; color: var(--text-primary); font-weight: 600;">
                        <span>Import sécurisé dans la salle</span>
                        <span style="color: var(--accent-coral);">{{ uploadDetail }}</span>
                    </div>
                    <div class="progress-track">
                        <div class="progress-fill fill-yellow" :style="{ width: `${uploadPercent}%` }"></div>
                    </div>
                </div>

                <!-- ÉCHANGE TERMINÉ : TOUTES LES PISTES DÉVERROUILLÉES D'UN SEUL COUP -->
                <div v-if="echange?.statut === 'termine'" class="unlocked-vault-box">
                    <div class="icon icon-green" style="margin: 0 auto 14px auto; width: 52px; height: 52px;">
                        <UiIcon name="unlock" :size="24" />
                    </div>
                    <h3 style="color: var(--accent-lagoon-ink); font-size: 1.3rem; margin-bottom: 8px;">Échange déverrouillé</h3>
                    <p style="color: var(--text-primary); margin-bottom: 6px;">
                        Double confirmation enregistrée.
                        <template v-if="pistesAdverses.length > 1">
                            Les <strong>{{ pistesAdverses.length }} morceaux</strong> de
                            <strong>{{ echange.mon_role === 'createur' ? echange.invite_pseudo : echange.createur_pseudo }}</strong>
                            sont débloqués.
                        </template>
                        <template v-else>
                            Vous pouvez récupérer le fichier complet de
                            <strong>{{ echange.mon_role === 'createur' ? echange.invite_pseudo : echange.createur_pseudo }}</strong>.
                        </template>
                    </p>
                    <p style="color: var(--text-secondary); font-size: 0.81rem; margin-bottom: 20px;">
                        <template v-if="aUnCompte">
                            Les morceaux reçus ont été ajoutés automatiquement dans votre bibliothèque. La discussion temporaire de la salle a été fermée et effacée.
                        </template>
                        <template v-else>
                            La discussion temporaire de la salle a été automatiquement fermée et effacée.
                        </template>
                    </p>

                    <div class="unlocked-tracks-list">
                        <div v-for="item in pistesAdverses" :key="item.item_id" class="unlocked-track-row">
                            <div style="display: flex; align-items: center; gap: 10px; min-width: 0; text-align: left;">
                                <span class="track-order-pill">{{ item.ordre }}</span>
                                <div style="min-width: 0;">
                                    <div style="color: var(--text-primary); font-weight: 700; font-size: 0.9rem; word-break: break-word;">
                                        {{ item.nom_fichier }}
                                    </div>
                                    <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 2px;">
                                        <span class="mono" style="font-size: 0.72rem; color: var(--text-muted);">{{ item.taille_mo }} Mo</span>
                                        <CertifiedStamp :artiste="item.artiste_certifie_pseudo" compact />
                                        <a
                                            v-if="item.youtube_detecte && sanitiserUrlExterne(item.youtube_url)"
                                            :href="sanitiserUrlExterne(item.youtube_url)"
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            class="yt-room-pill"
                                        >
                                            <UiIcon name="youtube-play" :size="11" />
                                            <span>Dispo sur YouTube</span>
                                        </a>
                                        <span v-else-if="item.youtube_detecte" class="yt-room-pill">
                                            <UiIcon name="youtube-play" :size="11" />
                                            <span>Dispo sur YouTube</span>
                                        </span>
                                    </div>
                                </div>
                            </div>
                            <button type="button" class="btn btn-green" style="padding: 9px 15px !important; min-height: 38px; flex-shrink: 0;" @click="telechargerPisteItem(item)">
                                <UiIcon name="download" :size="15" />
                                <span>Télécharger</span>
                            </button>
                        </div>
                    </div>

                    <div style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; margin-top: 20px;">
                        <button
                            v-if="pistesAdverses.length > 1"
                            type="button"
                            @click="toutTelecharger"
                            class="btn btn-green"
                            :disabled="isDownloadingAll"
                        >
                            <UiIcon name="download" :size="17" />
                            <span>{{ isDownloadingAll ? 'Téléchargements en cours...' : `Tout télécharger (${pistesAdverses.length} pistes)` }}</span>
                        </button>
                        <button
                            v-if="aUnCompte && echange?.autre_dj_id && (echange?.statut_amitie_autre === 'aucune' || echange?.statut_amitie_autre === 'demande_recue')"
                            type="button"
                            class="btn btn-yellow"
                            :disabled="isAddingFriend"
                            @click="ajouterPartenaireEnAmi"
                        >
                            <UiIcon name="user-plus" :size="16" />
                            <span>+ Ajouter en ami</span>
                        </button>
                        <span
                            v-else-if="aUnCompte && echange?.statut_amitie_autre === 'demande_envoyee'"
                            class="status-pill pill-gold"
                            style="padding: 10px 16px;"
                        >
                            Demande d'ami envoyée
                        </span>
                        <RouterLink
                            v-else-if="aUnCompte && echange?.statut_amitie_autre === 'ami'"
                            to="/amis"
                            class="btn btn-ghost"
                        >
                            <UiIcon name="message-square" :size="16" />
                            <span>Discuter dans Amis</span>
                        </RouterLink>
                        <RouterLink v-if="aUnCompte" to="/bibliotheque" class="btn btn-ghost">
                            <UiIcon name="disc" :size="16" />
                            <span>Ouvrir ma bibliothèque</span>
                        </RouterLink>
                        <RouterLink v-if="aUnCompte" to="/mes-echanges" class="btn btn-ghost">
                            <UiIcon name="clock" :size="16" />
                            <span>Mon historique</span>
                        </RouterLink>
                    </div>
                </div>

                <!-- ÉCHANGE ANNULÉ -->
                <div v-else-if="echange?.statut === 'annule'" style="text-align: center; padding: 38px 24px; background: var(--bg-danger-tint); border: 1px solid var(--accent-danger-border); border-radius: 16px;">
                    <div class="icon icon-danger" style="margin: 0 auto 16px auto; width: 52px; height: 52px;">
                        <UiIcon name="x" :size="24" />
                    </div>
                    <h3 style="color: var(--text-primary); font-size: 1.25rem; margin-bottom: 8px;">Échange annulé</h3>
                    <p style="color: var(--text-secondary); margin-bottom: 24px;">
                        Cette salle a été clôturée sans échange de fichier et la discussion éphémère a été fermée.
                    </p>
                    <RouterLink to="/" class="btn btn-ghost">Retour à l'accueil</RouterLink>
                </div>

                <template v-else>
                <!-- ALERTE ANTI-FAUSSE EXCLU YOUTUBE (VISIBLE UNIQUEMENT POUR LES MEMBRES PREMIUM) -->
                <div
                    v-if="nbExExclusAdversesYoutube > 0"
                    class="yt-room-warning-banner"
                >
                    <UiIcon name="youtube-play" :size="17" style="color: var(--accent-danger); flex-shrink: 0;" />
                    <div>
                        <strong style="color: var(--accent-danger-ink); font-size: 0.87rem;">
                            Alerte Scanner YouTube (avantage Premium)
                        </strong>
                        <p style="margin: 2px 0 0 0; font-size: 0.81rem; color: var(--accent-danger-ink);">
                            {{ nbExExclusAdversesYoutube > 1 ? `${nbExExclusAdversesYoutube} morceaux déposés` : 'Un morceau déposé' }} en face {{ nbExExclusAdversesYoutube > 1 ? 'sont déjà disponibles' : 'est déjà disponible' }} publiquement sur YouTube. Vérifiez avant de verrouiller votre accord.
                        </p>
                    </div>
                </div>

                <!-- BOÎTES DE DÉPÔT MULTI-PISTES ET LECTEURS 20S -->
                <div class="deposit-grid">

                    <!-- SIÈGE HÔTE -->
                    <div class="deposit-box deposit-yellow">
                        <div class="seat-header">
                            <div>
                                <h4 style="color: var(--accent-coral); font-size: 0.94rem; font-weight: 700; margin: 0;">
                                    Sélection de {{ echange ? echange.createur_pseudo : 'l’hôte' }}
                                </h4>
                                <span class="seat-counter">
                                    {{ pistesCreateur.length }} / {{ echange?.max_pistes_par_cote || 1 }} piste{{ (echange?.max_pistes_par_cote || 1) > 1 ? 's' : '' }}
                                </span>
                            </div>
                            <span v-if="echange?.validation_createur" class="status-pill pill-gold">
                                <UiIcon name="lock" :size="12" />
                                <span>Verrouillé</span>
                            </span>
                            <span v-else-if="pistesCreateur.length > 0" class="status-pill pill-green">
                                <UiIcon name="check" :size="12" />
                                <span>{{ pistesCreateur.length }} prête{{ pistesCreateur.length > 1 ? 's' : '' }}</span>
                            </span>
                        </div>

                        <!-- LISTE DES PISTES DÉPOSÉES PAR L'HÔTE -->
                        <div v-if="pistesCreateur.length > 0" class="deposited-tracks-stack">
                            <div v-for="item in pistesCreateur" :key="item.item_id" class="deposited-track-card">
                                <div class="deposited-track-top">
                                    <div style="display: flex; align-items: center; gap: 8px; min-width: 0; flex: 1;">
                                        <span class="track-num-badge badge-gold">{{ item.ordre }}</span>
                                        <p class="deposited-track-name">{{ item.nom_fichier }}</p>
                                    </div>
                                    <button
                                        v-if="echange?.mon_role === 'createur' && tchatActif"
                                        type="button"
                                        class="remove-track-btn"
                                        @click="retirerPisteDeposee(item)"
                                        title="Retirer cette piste"
                                    >
                                        <UiIcon name="x" :size="14" />
                                    </button>
                                </div>

                                <div v-if="item.artiste_certifie_pseudo || item.deja_possedee || item.youtube_detecte" style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 6px;">
                                    <CertifiedStamp :artiste="item.artiste_certifie_pseudo" compact />
                                    <span v-if="item.deja_possedee" class="status-pill pill-gold" style="font-size: 0.68rem;">
                                        Déjà dans votre bibliothèque
                                    </span>
                                    <a
                                        v-if="item.youtube_detecte && sanitiserUrlExterne(item.youtube_url)"
                                        :href="sanitiserUrlExterne(item.youtube_url)"
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        class="yt-room-pill"
                                    >
                                        <UiIcon name="youtube-play" :size="11" />
                                        <span>Dispo sur YouTube</span>
                                        <UiIcon name="external-link" :size="10" />
                                    </a>
                                    <span v-else-if="item.youtube_detecte" class="yt-room-pill">
                                        <UiIcon name="youtube-play" :size="11" />
                                        <span>Dispo sur YouTube</span>
                                    </span>
                                </div>

                                <div class="studio-player" @contextmenu.prevent>
                                    <div class="studio-player-label" style="color: var(--accent-coral);">
                                        <span style="display: inline-flex; align-items: center; gap: 6px;">
                                            <UiIcon name="waveform" :size="14" />
                                            <span>Aperçu 20s</span>
                                        </span>
                                        <span class="mono" style="color: var(--text-muted); font-size: 0.72rem;">
                                            {{ formatTime(getPlayerInfo(item.item_id).currentTime) }} / {{ formatTime(getPlayerInfo(item.item_id).duration) }}
                                        </span>
                                    </div>
                                    <div class="studio-player-controls">
                                        <button type="button" @click="togglePlayItem(item.item_id, item.fichier_id)" class="play-circle-btn play-gold" :aria-label="getPlayerInfo(item.item_id).playing ? 'Pause' : 'Lecture'">
                                            <UiIcon :name="getPlayerInfo(item.item_id).playing ? 'pause' : 'play'" :size="15" />
                                        </button>
                                        <input
                                            type="range"
                                            min="0"
                                            :max="getPlayerInfo(item.item_id).duration"
                                            step="0.1"
                                            :value="getPlayerInfo(item.item_id).currentTime"
                                            @input="(e) => changerTempsItem(e, item.item_id)"
                                            style="flex: 1; cursor: pointer; accent-color: var(--accent-coral);"
                                        >
                                    </div>
                                    <audio
                                        :ref="(el) => setAudioRef(item.item_id, el)"
                                        preload="none"
                                        controlslist="nodownload"
                                        @loadedmetadata="(e) => initAudioItem(e, item.item_id)"
                                        @timeupdate="(e) => verifierTempsItem(e, item.item_id)"
                                        @ended="() => finLectureItem(item.item_id)"
                                        style="display: none;"
                                    ></audio>
                                </div>
                            </div>
                        </div>

                        <!-- CONTRÔLES D'AJOUT CÔTÉ HÔTE -->
                        <div v-if="echange?.mon_role === 'createur'" style="margin-top: 12px;">
                            <!-- Aucune piste encore déposée -->
                            <div v-if="pistesCreateur.length === 0" style="display: flex; flex-direction: column; gap: 10px;">
                                <SearchableTrackPicker
                                    v-if="aUnCompte && mesPistesDisponiblesAjout.length > 0"
                                    :tracks="mesPistesDisponiblesAjout"
                                    placeholder="Rechercher dans ma bibliothèque"
                                    instant-action-label="Déposer"
                                    :disabled="isUploadingDirect"
                                    @select="(id) => choisirPisteDirectePicker(id, false)"
                                />

                                <input
                                    type="file"
                                    id="upload-salle-createur"
                                    accept=".mp3,.wav,.flac,.m4a,.aac"
                                    :multiple="!!echange?.multi_pistes_debloque"
                                    style="display: none;"
                                    @change="(e) => uploaderFichiersDirectSalle(e, false)"
                                    :disabled="isUploadingDirect"
                                >
                                <label for="upload-salle-createur" class="btn btn-yellow" style="width: 100%;">
                                    <UiIcon name="upload" :size="16" />
                                    <span>{{ isUploadingDirect ? 'Import en cours...' : (aUnCompte && mesPistesDisponiblesAjout.length > 0 ? 'Ou importer depuis cet appareil' : 'Importer ma piste audio') }}</span>
                                </label>
                            </div>

                            <!-- Déjà au moins 1 piste : Ajouter jusqu'à 5 (ou découvrir Premium si actif) -->
                            <div v-else class="add-more-controls">
                                <template v-if="pistesCreateur.length < 5 && (echange?.multi_pistes_debloque || premiumVisiblePourMoi)">
                                    <button
                                        type="button"
                                        class="add-slot-trigger"
                                        :class="{ 'is-premium-upsell': !echange?.multi_pistes_debloque }"
                                        @click="cliquerAjouterDeuxiemePiste"
                                    >
                                        <UiIcon :name="echange?.multi_pistes_debloque ? (showAddBox ? 'x' : 'plus') : 'crown'" :size="14" />
                                        <span v-if="echange?.multi_pistes_debloque">
                                            {{ showAddBox ? 'Fermer' : `Ajouter un morceau (${pistesCreateur.length}/5)` }}
                                        </span>
                                        <span v-else>Ajouter un 2e morceau (Multi-pistes Premium)</span>
                                    </button>

                                    <div v-if="showAddBox && echange?.multi_pistes_debloque" class="inline-add-drawer">
                                        <SearchableTrackPicker
                                            v-if="aUnCompte && mesPistesDisponiblesAjout.length > 0"
                                            :tracks="mesPistesDisponiblesAjout"
                                            placeholder="Rechercher un son à ajouter"
                                            instant-action-label="Ajouter"
                                            :disabled="isUploadingDirect"
                                            @select="(id) => choisirPisteDirectePicker(id, false)"
                                        />
                                        <input
                                            type="file"
                                            id="add-more-createur"
                                            accept=".mp3,.wav,.flac,.m4a,.aac"
                                            multiple
                                            style="display: none;"
                                            @change="(e) => uploaderFichiersDirectSalle(e, false)"
                                            :disabled="isUploadingDirect"
                                        >
                                        <label for="add-more-createur" class="btn btn-ghost" style="width: 100%; padding: 10px 12px !important; font-size: 0.83rem !important;">
                                            <UiIcon name="upload" :size="15" />
                                            <span>Importer un ou plusieurs fichiers</span>
                                        </label>
                                    </div>
                                </template>
                                <span class="security-micro-hint">Tout ajout ou retrait réinitialise les verrouillages.</span>
                            </div>
                        </div>
                        <div v-else-if="pistesCreateur.length === 0" style="padding: 32px 16px; color: var(--text-muted); font-size: 0.88rem; text-align: center;">
                            En attente du dépôt de l'hôte...
                        </div>
                    </div>

                    <!-- SIÈGE INVITÉ -->
                    <div class="deposit-box deposit-green">
                        <div class="seat-header">
                            <div>
                                <h4 style="color: var(--accent-lagoon); font-size: 0.94rem; font-weight: 700; margin: 0;">
                                    Sélection de {{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'l’invité' }}
                                </h4>
                                <span class="seat-counter">
                                    {{ pistesInvite.length }} / {{ echange?.max_pistes_par_cote || 1 }} piste{{ (echange?.max_pistes_par_cote || 1) > 1 ? 's' : '' }}
                                </span>
                            </div>
                            <span v-if="echange?.validation_invite" class="status-pill pill-green">
                                <UiIcon name="lock" :size="12" />
                                <span>Verrouillé</span>
                            </span>
                            <span v-else-if="pistesInvite.length > 0" class="status-pill pill-green">
                                <UiIcon name="check" :size="12" />
                                <span>{{ pistesInvite.length }} prête{{ pistesInvite.length > 1 ? 's' : '' }}</span>
                            </span>
                        </div>

                        <!-- LISTE DES PISTES DÉPOSÉES PAR L'INVITÉ -->
                        <div v-if="pistesInvite.length > 0" class="deposited-tracks-stack">
                            <div v-for="item in pistesInvite" :key="item.item_id" class="deposited-track-card">
                                <div class="deposited-track-top">
                                    <div style="display: flex; align-items: center; gap: 8px; min-width: 0; flex: 1;">
                                        <span class="track-num-badge badge-lagoon">{{ item.ordre }}</span>
                                        <p class="deposited-track-name">{{ item.nom_fichier }}</p>
                                    </div>
                                    <button
                                        v-if="echange?.mon_role === 'invite' && tchatActif"
                                        type="button"
                                        class="remove-track-btn"
                                        @click="retirerPisteDeposee(item)"
                                        title="Retirer cette piste"
                                    >
                                        <UiIcon name="x" :size="14" />
                                    </button>
                                </div>

                                <div v-if="item.artiste_certifie_pseudo || item.deja_possedee || item.youtube_detecte" style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 6px;">
                                    <CertifiedStamp :artiste="item.artiste_certifie_pseudo" compact />
                                    <span v-if="item.deja_possedee" class="status-pill pill-gold" style="font-size: 0.68rem;">
                                        Déjà dans votre bibliothèque
                                    </span>
                                    <a
                                        v-if="item.youtube_detecte && sanitiserUrlExterne(item.youtube_url)"
                                        :href="sanitiserUrlExterne(item.youtube_url)"
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        class="yt-room-pill"
                                    >
                                        <UiIcon name="youtube-play" :size="11" />
                                        <span>Dispo sur YouTube</span>
                                        <UiIcon name="external-link" :size="10" />
                                    </a>
                                    <span v-else-if="item.youtube_detecte" class="yt-room-pill">
                                        <UiIcon name="youtube-play" :size="11" />
                                        <span>Dispo sur YouTube</span>
                                    </span>
                                </div>

                                <div class="studio-player" @contextmenu.prevent>
                                    <div class="studio-player-label" style="color: var(--accent-lagoon) !important;">
                                        <span style="display: inline-flex; align-items: center; gap: 6px;">
                                            <UiIcon name="waveform" :size="14" />
                                            <span>Aperçu 20s</span>
                                        </span>
                                        <span class="mono" style="color: var(--text-muted); font-size: 0.72rem;">
                                            {{ formatTime(getPlayerInfo(item.item_id).currentTime) }} / {{ formatTime(getPlayerInfo(item.item_id).duration) }}
                                        </span>
                                    </div>
                                    <div class="studio-player-controls">
                                        <button type="button" @click="togglePlayItem(item.item_id, item.fichier_id)" class="play-circle-btn play-green" :aria-label="getPlayerInfo(item.item_id).playing ? 'Pause' : 'Lecture'">
                                            <UiIcon :name="getPlayerInfo(item.item_id).playing ? 'pause' : 'play'" :size="15" />
                                        </button>
                                        <input
                                            type="range"
                                            min="0"
                                            :max="getPlayerInfo(item.item_id).duration"
                                            step="0.1"
                                            :value="getPlayerInfo(item.item_id).currentTime"
                                            @input="(e) => changerTempsItem(e, item.item_id)"
                                            style="flex: 1; cursor: pointer; accent-color: var(--accent-lagoon);"
                                        >
                                    </div>
                                    <audio
                                        :ref="(el) => setAudioRef(item.item_id, el)"
                                        preload="none"
                                        controlslist="nodownload"
                                        @loadedmetadata="(e) => initAudioItem(e, item.item_id)"
                                        @timeupdate="(e) => verifierTempsItem(e, item.item_id)"
                                        @ended="() => finLectureItem(item.item_id)"
                                        style="display: none;"
                                    ></audio>
                                </div>
                            </div>
                        </div>

                        <!-- CONTRÔLES D'AJOUT CÔTÉ INVITÉ -->
                        <div v-if="echange?.mon_role === 'invite'" style="margin-top: 12px;">
                            <div v-if="pistesInvite.length === 0" style="display: flex; flex-direction: column; gap: 10px;">
                                <SearchableTrackPicker
                                    v-if="aUnCompte && mesPistesDisponiblesAjout.length > 0"
                                    :tracks="mesPistesDisponiblesAjout"
                                    placeholder="Rechercher dans ma bibliothèque"
                                    instant-action-label="Déposer"
                                    :disabled="isUploadingDirect"
                                    @select="(id) => choisirPisteDirectePicker(id, false)"
                                />

                                <input
                                    type="file"
                                    id="upload-salle-invite"
                                    accept=".mp3,.wav,.flac,.m4a,.aac"
                                    :multiple="!!echange?.multi_pistes_debloque"
                                    style="display: none;"
                                    @change="(e) => uploaderFichiersDirectSalle(e, false)"
                                    :disabled="isUploadingDirect"
                                >
                                <label for="upload-salle-invite" class="btn btn-green" style="width: 100%;">
                                    <UiIcon name="upload" :size="16" />
                                    <span>{{ isUploadingDirect ? 'Import en cours...' : (aUnCompte && mesPistesDisponiblesAjout.length > 0 ? 'Ou importer depuis cet appareil' : 'Importer ma piste audio') }}</span>
                                </label>
                            </div>

                            <div v-else class="add-more-controls">
                                <template v-if="pistesInvite.length < 5 && (echange?.multi_pistes_debloque || premiumVisiblePourMoi)">
                                    <button
                                        type="button"
                                        class="add-slot-trigger"
                                        :class="{ 'is-premium-upsell': !echange?.multi_pistes_debloque }"
                                        @click="cliquerAjouterDeuxiemePiste"
                                    >
                                        <UiIcon :name="echange?.multi_pistes_debloque ? (showAddBox ? 'x' : 'plus') : 'crown'" :size="14" />
                                        <span v-if="echange?.multi_pistes_debloque">
                                            {{ showAddBox ? 'Fermer' : `Ajouter un morceau (${pistesInvite.length}/5)` }}
                                        </span>
                                        <span v-else>Ajouter un 2e morceau (Multi-pistes Premium)</span>
                                    </button>

                                    <div v-if="showAddBox && echange?.multi_pistes_debloque" class="inline-add-drawer">
                                        <SearchableTrackPicker
                                            v-if="aUnCompte && mesPistesDisponiblesAjout.length > 0"
                                            :tracks="mesPistesDisponiblesAjout"
                                            placeholder="Rechercher un son à ajouter"
                                            instant-action-label="Ajouter"
                                            :disabled="isUploadingDirect"
                                            @select="(id) => choisirPisteDirectePicker(id, false)"
                                        />
                                        <input
                                            type="file"
                                            id="add-more-invite"
                                            accept=".mp3,.wav,.flac,.m4a,.aac"
                                            multiple
                                            style="display: none;"
                                            @change="(e) => uploaderFichiersDirectSalle(e, false)"
                                            :disabled="isUploadingDirect"
                                        >
                                        <label for="add-more-invite" class="btn btn-ghost" style="width: 100%; padding: 10px 12px !important; font-size: 0.83rem !important;">
                                            <UiIcon name="upload" :size="15" />
                                            <span>Importer un ou plusieurs fichiers</span>
                                        </label>
                                    </div>
                                </template>
                                <span class="security-micro-hint">Tout ajout ou retrait réinitialise les verrouillages.</span>
                            </div>
                        </div>
                        <div v-else-if="pistesInvite.length === 0" style="padding: 32px 16px; color: var(--text-muted); font-size: 0.88rem; text-align: center;">
                            En attente du dépôt de l'invité...
                        </div>
                    </div>
                </div>
                </template>

                <!-- ALERTE ANTI-DOUBLON EN SALLE -->
                <div v-if="echange?.nb_doublons_adverses > 0 && tchatActif" style="margin-top: 22px; background: var(--accent-mango-soft); border: 1px solid var(--accent-mango-border); color: var(--accent-mango-ink); padding: 13px 16px; border-radius: 13px; display: flex; align-items: center; justify-content: center; gap: 10px; font-size: 0.85rem; font-weight: 600;">
                    <UiIcon name="alert" :size="18" />
                    <span>
                        Attention : {{ echange.nb_doublons_adverses === 1 ? 'une piste déposée en face est' : `${echange.nb_doublons_adverses} pistes déposées en face sont` }} déjà présente{{ echange.nb_doublons_adverses > 1 ? 's' : '' }} dans votre bibliothèque.
                    </span>
                </div>

                <!-- ZONE DE VERROUILLAGE UNIQUE FINAL & ANNULATION -->
                <div v-if="tchatActif" style="text-align: center; margin-top: 30px;">
                    <template v-if="(echange?.mon_role === 'createur' && echange?.validation_createur) || (echange?.mon_role === 'invite' && echange?.validation_invite)">
                        <div class="status-pill pill-green" style="padding: 8px 16px; font-size: 0.85rem; margin-bottom: 8px;">
                            <UiIcon name="lock" :size="14" />
                            <span>Votre accord final est verrouillé</span>
                        </div>
                        <div style="color: var(--text-secondary); font-size: 0.88rem;">
                            En attente de la validation de l'autre participant pour tout débloquer...
                        </div>
                    </template>

                    <template v-else-if="deuxCotesOntDepose">
                        <button
                            @click="validerEchange"
                            :class="echange?.mon_role === 'invite' ? 'btn btn-green' : 'btn btn-yellow'"
                            style="width: 100%; max-width: 350px;"
                        >
                            <UiIcon name="lock" :size="16" />
                            <span>Verrouiller l'échange ({{ pistesCreateur.length }} contre {{ pistesInvite.length }})</span>
                        </button>
                        <p style="color: var(--text-muted); font-size: 0.8rem; margin-top: 10px;">
                            Vérifiez chaque aperçu de 20s avant de confirmer : tout se débloquera simultanément.
                        </p>
                    </template>

                    <template v-else>
                        <button
                            :class="echange?.mon_role === 'invite' ? 'btn btn-green' : 'btn btn-yellow'"
                            style="width: 100%; max-width: 350px;"
                            disabled
                        >
                            <UiIcon name="lock" :size="16" />
                            <span>Verrouiller mon choix</span>
                        </button>
                        <p style="color: var(--text-muted); font-size: 0.82rem; margin-top: 10px;">
                            Au moins une piste doit être déposée de chaque côté avant la validation finale.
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

            <!-- PANNEAU LATÉRAL DE TCHAT ÉPHÉMÈRE (SUR PC UNIQUEMENT) -->
            <aside v-if="tchatActif" class="room-chat-sidebar">
                <div class="room-chat-header">
                    <div style="display: flex; align-items: center; gap: 9px;">
                        <span class="chat-live-dot"></span>
                        <strong style="color: var(--text-primary); font-size: 0.94rem;">Tchat de salle</strong>
                    </div>
                    <span class="status-pill pill-muted" style="font-size: 0.68rem;">Éphémère</span>
                </div>

                <div class="room-chat-security-note">
                    <UiIcon name="shield" :size="13" style="color: var(--accent-mango-ink); flex-shrink: 0; margin-top: 1px;" />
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

        <!-- BULLE FLOTTANTE + TIROIR DE TCHAT SUR MOBILE -->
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
                        <strong style="color: var(--text-primary); font-size: 0.96rem;">Tchat éphémère</strong>
                    </div>
                    <button type="button" class="chat-close-btn" @click="mobileChatOpen = false" aria-label="Fermer le tchat">
                        <UiIcon name="x" :size="18" />
                    </button>
                </div>

                <div class="room-chat-security-note">
                    <UiIcon name="shield" :size="13" style="color: var(--accent-mango-ink); flex-shrink: 0; margin-top: 1px;" />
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
                        placeholder="Écrire un message (sans lien)..."
                        class="chat-text-input"
                        :disabled="isSendingMsg"
                    >
                    <button type="submit" class="chat-send-btn" :disabled="isSendingMsg || !nouveauMessage.trim()" aria-label="Envoyer">
                        <UiIcon name="send" :size="16" />
                    </button>
                </form>
            </div>
        </div>
    </div>
</template>

<style scoped>
.compact-invite-bar {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    padding: 6px 8px 6px 10px;
    border-radius: 14px;
    flex-wrap: wrap;
}

.room-workspace {
    max-width: 920px;
    margin: 0 auto;
    width: 100%;
}

.room-workspace.has-side-chat {
    max-width: 1220px;
    display: grid;
    grid-template-columns: minmax(0, 1fr) 340px;
    gap: 20px;
    align-items: start;
}

.room-main-col {
    min-width: 0;
}

/* PROFIL DE FIABILITÉ SOUS LE PSEUDO */
.vs-identity {
    display: flex;
    flex-direction: column;
    min-width: 0;
    gap: 2px;
}

.vs-identity-right {
    align-items: flex-end;
}

.vs-name-line {
    display: flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
}

.vs-name-line-right {
    justify-content: flex-end;
}

.vs-trust-note {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 0.72rem;
    font-weight: 600;
    color: var(--text-muted);
    margin-top: 1px;
}

/* MULTI-PISTES EN SALLE */
.seat-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 14px;
}

.seat-counter {
    font-size: 0.75rem;
    color: var(--text-muted);
    font-weight: 600;
}

.deposited-tracks-stack {
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.deposited-track-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    padding: 13px 14px;
    border-radius: 14px;
}

.deposited-track-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}

.track-num-badge {
    width: 23px;
    height: 23px;
    border-radius: 7px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.badge-gold {
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.badge-lagoon {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.deposited-track-name {
    color: var(--text-primary);
    font-size: 0.88rem;
    font-weight: 600;
    margin: 0;
    word-break: break-word;
}

.remove-track-btn {
    width: 28px;
    height: 28px;
    border-radius: 8px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-secondary);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    transition: all 0.15s ease;
}

.remove-track-btn:hover {
    color: var(--accent-danger);
    border-color: var(--accent-danger-border);
    background: var(--accent-danger-soft);
}

.add-more-controls {
    display: flex;
    flex-direction: column;
    gap: 9px;
}

.add-slot-trigger {
    width: 100%;
    padding: 10px 13px;
    border-radius: 12px;
    border: 1.5px dashed var(--border-strong);
    background: var(--bg-surface);
    color: var(--text-primary);
    font-family: inherit;
    font-size: 0.83rem;
    font-weight: 700;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    transition: all 0.16s ease;
}

.add-slot-trigger:hover {
    border-color: var(--accent-coral);
    background: var(--accent-coral-soft);
    color: var(--accent-coral-ink);
}

.add-slot-trigger.is-premium-upsell {
    border-color: var(--accent-mango-border);
    color: var(--accent-mango-ink);
    background: var(--accent-mango-soft);
}

.inline-add-drawer {
    display: flex;
    flex-direction: column;
    gap: 9px;
    padding: 12px;
    border-radius: 13px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
}

.security-micro-hint {
    font-size: 0.74rem;
    color: var(--text-muted);
    text-align: center;
}

/* ÉCHANGE DÉVERROUILLÉ MULTI-PISTES */
.unlocked-vault-box {
    text-align: center;
    padding: 32px 22px;
    background: var(--accent-lagoon-soft);
    border: 1px solid var(--accent-lagoon-border);
    border-radius: 18px;
}

.unlocked-tracks-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
    max-width: 620px;
    margin: 0 auto;
}

.unlocked-track-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 12px 14px;
    border-radius: 13px;
    background: var(--bg-surface);
    border: 1px solid var(--accent-lagoon-border);
}

.track-order-pill {
    width: 26px;
    height: 26px;
    border-radius: 8px;
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.76rem;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

/* TCHAT ÉPHÉMÈRE LATÉRAL */
.room-chat-sidebar {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 20px;
    display: flex;
    flex-direction: column;
    height: 600px;
    position: sticky;
    top: 80px;
    overflow: hidden;
    box-shadow: 0 2px 12px rgba(23, 21, 18, 0.04);
}

.room-chat-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 15px 16px;
    border-bottom: 1px solid var(--border-subtle);
    background: var(--bg-surface);
}

.chat-live-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--accent-lagoon);
}

.room-chat-security-note {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    padding: 10px 14px;
    background: var(--accent-mango-soft);
    border-bottom: 1px solid var(--accent-mango-border);
    font-size: 0.75rem;
    color: var(--accent-mango-ink);
    line-height: 1.4;
}

.room-chat-messages {
    flex: 1;
    overflow-y: auto;
    padding: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    background: var(--bg-deep);
}

.chat-msg-system {
    align-self: center;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    font-size: 0.74rem;
    padding: 5px 11px;
    border-radius: 999px;
    text-align: center;
    max-width: 94%;
    line-height: 1.35;
}

.chat-msg-row {
    display: flex;
    flex-direction: column;
    max-width: 85%;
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
    gap: 7px;
    font-size: 0.69rem;
    color: var(--text-muted);
    margin-bottom: 3px;
    padding: 0 4px;
}

.chat-bubble-text {
    padding: 9px 13px;
    border-radius: 14px;
    font-size: 0.86rem;
    line-height: 1.45;
    word-break: break-word;
}

.chat-msg-row.is-mine .chat-bubble-text {
    background: var(--accent-coral);
    color: #FFFFFF;
    border-bottom-right-radius: 4px;
}

.chat-msg-row.is-other .chat-bubble-text {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    border-bottom-left-radius: 4px;
}

.room-chat-form {
    display: flex;
    gap: 8px;
    padding: 12px;
    border-top: 1px solid var(--border-subtle);
    background: var(--bg-surface);
}

.chat-text-input {
    flex: 1;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    border-radius: 11px;
    padding: 10px 12px;
    color: var(--text-primary);
    font-size: 16px;
    font-family: inherit;
    outline: none;
}

.chat-text-input:focus {
    border-color: var(--accent-coral);
    background: var(--bg-surface);
}

.chat-send-btn {
    width: 42px;
    height: 42px;
    border-radius: 11px;
    border: none;
    background: var(--accent-coral);
    color: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
}

.chat-send-btn:disabled {
    opacity: 0.38;
    cursor: not-allowed;
}

.cancel-exchange-btn {
    background: none;
    border: none;
    color: var(--text-muted);
    font-size: 0.81rem;
    font-weight: 600;
    font-family: inherit;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 6px 11px;
    border-radius: 9px;
    transition: color 0.15s, background-color 0.15s;
}

.cancel-exchange-btn:hover {
    color: var(--accent-danger);
    background: var(--accent-danger-soft);
}

.mobile-chat-fab {
    display: none;
}

.mobile-chat-overlay {
    display: none;
}

.yt-room-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 8px;
    border-radius: 999px;
    background: var(--accent-danger-soft);
    border: 1px solid var(--accent-danger-border);
    color: var(--accent-danger-ink);
    font-size: 0.69rem;
    font-weight: 700;
    text-decoration: none;
}

.yt-room-warning-banner {
    display: flex;
    align-items: flex-start;
    gap: 11px;
    padding: 13px 16px;
    border-radius: 14px;
    background: var(--accent-danger-soft);
    border: 1px solid var(--accent-danger-border);
    margin-bottom: 16px;
    text-align: left;
}

@media (max-width: 980px) {
    .room-workspace.has-side-chat {
        display: block;
        max-width: 920px;
    }

    .room-chat-sidebar {
        display: none;
    }

    .mobile-chat-fab {
        position: fixed;
        right: 16px;
        bottom: calc(var(--mobile-nav-h) + env(safe-area-inset-bottom, 0px) + 14px);
        z-index: 940;
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 12px 18px;
        border-radius: 999px;
        border: 1px solid var(--accent-coral-border);
        background: var(--accent-coral);
        color: #FFFFFF;
        font-family: inherit;
        font-weight: 700;
        font-size: 0.88rem;
        box-shadow: 0 10px 26px rgba(240, 78, 47, 0.34);
        cursor: pointer;
        transition: bottom 0.18s ease;
    }

    :global(body.has-mini-player) .mobile-chat-fab {
        bottom: calc(var(--mobile-nav-h) + 60px + env(safe-area-inset-bottom, 0px) + 14px);
    }

    .mobile-fab-badge {
        background: var(--bg-surface);
        color: var(--accent-coral);
        font-size: 0.72rem;
        font-weight: 800;
        min-width: 20px;
        height: 20px;
        padding: 0 6px;
        border-radius: 999px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
    }

    .mobile-chat-overlay {
        position: fixed;
        inset: 0;
        z-index: 1200;
        background: var(--bg-overlay);
        backdrop-filter: blur(4px);
        display: flex;
        align-items: flex-end;
        justify-content: center;
    }

    .mobile-chat-drawer {
        width: 100%;
        max-width: 600px;
        height: min(76vh, 560px);
        background: var(--bg-surface);
        border-top: 1px solid var(--border-subtle);
        border-radius: 22px 22px 0 0;
        display: flex;
        flex-direction: column;
        overflow: hidden;
    }

    .chat-close-btn {
        background: var(--bg-deep);
        border: 1px solid var(--border-subtle);
        color: var(--text-primary);
        width: 34px;
        height: 34px;
        border-radius: 9px;
        display: flex;
        align-items: center;
        justify-content: center;
        cursor: pointer;
    }
}

@media (max-width: 640px) {
    .vs-identity,
    .vs-identity-right {
        align-items: center;
    }

    .vs-name-line,
    .vs-name-line-right {
        justify-content: center;
    }

    .unlocked-track-row {
        flex-direction: column;
        align-items: stretch;
    }

    .unlocked-track-row .btn {
        width: 100%;
    }
}
</style>
