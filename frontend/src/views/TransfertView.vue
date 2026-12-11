<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { isRealAccountLoggedIn } from '../utils/auth'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'
import QrCodeBox from '../components/QrCodeBox.vue'

const route = useRoute()
const router = useRouter()

const codeTransfert = route.params.code
const transfert = ref(null)
const isLoading = ref(true)
const lienExpireOuUtilise = ref(false)
const motifExpiration = ref('')
const showQrModal = ref(false)
const copySuccess = ref(false)
const estConnecte = ref(isRealAccountLoggedIn())
const isClaiming = ref(false)
const ajouteBiblio = ref(false)

const shareUrl = `${window.location.origin}/t/${codeTransfert}`

const audioRef = ref(null)
const isPlaying = ref(false)
const currentTime = ref(0)
const dureeExtrait = ref(20)

const limiteAtteinte = computed(() => {
    if (!transfert.value || !transfert.value.max_telechargements) return false
    return transfert.value.telechargements >= transfert.value.max_telechargements
})

const formatTime = (secondes) => {
    const s = Math.max(0, Math.floor(secondes || 0))
    const min = Math.floor(s / 60)
    const sec = s % 60
    return `${min}:${sec < 10 ? '0' : ''}${sec}`
}

const initAudio = (event) => {
    const audio = event.target
    audio.volume = 0.2
    dureeExtrait.value = (audio.duration && isFinite(audio.duration)) ? Math.min(20, audio.duration) : 20
    audio.currentTime = 0
    currentTime.value = 0
}

const togglePlay = () => {
    const audio = audioRef.value
    if (!audio) return

    if (audio.paused) {
        if (audio.currentTime >= dureeExtrait.value) {
            audio.currentTime = 0
        }
        audio.play().then(() => {
            isPlaying.value = true
        }).catch(() => {
            showToast("Impossible de lire l'extrait audio.", 'error')
        })
    } else {
        audio.pause()
        isPlaying.value = false
    }
}

const verifierTemps = (event) => {
    const audio = event.target
    if (audio.currentTime >= dureeExtrait.value) {
        audio.pause()
        audio.currentTime = 0
        isPlaying.value = false
        currentTime.value = 0
        return
    }
    currentTime.value = audio.currentTime
}

const finLecture = () => {
    isPlaying.value = false
    currentTime.value = 0
}

const changerTemps = (event) => {
    const val = parseFloat(event.target.value)
    if (audioRef.value) {
        audioRef.value.currentTime = val
        currentTime.value = val
    }
}

const chargerTransfert = async () => {
    try {
        const response = await fetch(`/api/transferts/${codeTransfert}`)
        if (response.ok) {
            transfert.value = await response.json()
            lienExpireOuUtilise.value = false
        } else if (response.status === 410) {
            const errData = await response.json().catch(() => ({}))
            lienExpireOuUtilise.value = true
            motifExpiration.value = errData.detail || "Ce lien a déjà été utilisé ou a expiré."
            transfert.value = null
        } else {
            // Si le code correspond en fait à une livraison / dédicace artiste, on redirige directement dessus
            try {
                const resLiv = await fetch(`/api/livraisons/${encodeURIComponent(codeTransfert)}`)
                if (resLiv.ok || resLiv.status === 410) {
                    router.replace(`/livraison/${encodeURIComponent(codeTransfert)}`)
                    return
                }
            } catch (e) {
                // Ignoré
            }
            router.push({ path: '/', query: { erreur: 'transfert_invalide' } })
        }
    } catch (error) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isLoading.value = false
    }
}

const telechargerPiste = async () => {
    if (limiteAtteinte.value) {
        showToast("Ce lien a déjà été utilisé.", 'warning')
        return
    }

    try {
        const headers = {}
        const token = localStorage.getItem('token')
        if (token) {
            headers['Authorization'] = `Bearer ${token}`
        }

        const response = await fetch(`/api/transferts/${codeTransfert}/telecharger`, { headers })
        if (!response.ok) {
            const err = await response.json().catch(() => ({}))
            if (response.status === 410) {
                lienExpireOuUtilise.value = true
                motifExpiration.value = err.detail || "Ce lien a déjà été utilisé."
                transfert.value = null
            }
            showToast(err.detail || "Erreur lors du téléchargement.", 'error')
            return
        }
        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = transfert.value.nom_fichier
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
        a.remove()

        showToast("Téléchargement lancé.", 'success')
        await chargerTransfert()
    } catch (error) {
        showToast("Erreur réseau lors du téléchargement.", 'error')
    }
}

const copierLien = () => {
    navigator.clipboard.writeText(shareUrl)
    copySuccess.value = true
    showToast("Lien copié dans le presse-papiers.", 'success', 2600)
    setTimeout(() => { copySuccess.value = false }, 3000)
}

const ajouterAMaBibliotheque = async () => {
    const token = localStorage.getItem('token')
    if (!token) return
    if (limiteAtteinte.value) {
        showToast("Ce lien a déjà atteint sa limite d'utilisations.", 'warning')
        return
    }
    isClaiming.value = true
    try {
        const res = await fetch(`/api/transferts/${encodeURIComponent(codeTransfert)}/reclamer`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            if (res.status === 410) {
                lienExpireOuUtilise.value = true
                motifExpiration.value = data.detail || "Ce lien a déjà été utilisé."
                transfert.value = null
            }
            showToast(data.detail || "Impossible d'ajouter cette piste à votre bibliothèque.", 'error')
            return
        }
        ajouteBiblio.value = true
        showToast(data.message || "Morceau ajouté à votre bibliothèque.", 'success', 4000)
        await chargerTransfert()
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isClaiming.value = false
    }
}

onMounted(() => {
    chargerTransfert()
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row" style="max-width: 720px;">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Retour à l'accueil</span>
            </RouterLink>
        </div>

        <header class="main-header" style="max-width: 680px; margin: 0 auto 22px auto;">
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap;">
                <div>
                    <h1 style="margin-bottom: 4px;">Transfert direct</h1>
                    <p style="font-size: 0.88rem;">Écoutez l'aperçu avant de récupérer le fichier original.</p>
                </div>

                <div style="display: inline-flex; align-items: center; gap: 8px; background: var(--bg-surface); border: 1px solid var(--border-subtle); padding: 6px; border-radius: 12px;">
                    <span class="code-pill">{{ codeTransfert }}</span>
                    <button type="button" @click="copierLien" class="btn btn-ghost" style="min-height: 38px; padding: 8px 12px !important; font-size: 0.82rem !important;">
                        <UiIcon :name="copySuccess ? 'check' : 'copy'" :size="14" />
                        <span>{{ copySuccess ? 'Copié' : 'Lien' }}</span>
                    </button>
                    <button type="button" @click="showQrModal = true" class="btn btn-ghost" style="min-height: 38px; padding: 8px 11px !important;" title="QR Code">
                        <UiIcon name="qr" :size="16" />
                    </button>
                </div>
            </div>
        </header>

        <!-- MODALE QR CODE -->
        <div v-if="showQrModal" @click="showQrModal = false" class="modal-overlay" style="display: flex;">
            <div @click.stop class="card card-green" style="max-width: 370px; width: 100%; text-align: center; padding: 34px;">
                <h3 style="color: var(--text-primary); margin-bottom: 8px;">Scanner pour télécharger</h3>
                <p style="color: var(--text-secondary); font-size: 0.88rem; margin-bottom: 22px;">
                    Code : <strong class="mono" style="color: var(--accent-lagoon); letter-spacing: 0.1em;">{{ codeTransfert }}</strong>
                </p>

                <div style="background: #FFFFFF; border: 1px solid var(--border-subtle); padding: 16px; border-radius: 16px; display: inline-block; margin-bottom: 24px;">
                    <QrCodeBox :value="shareUrl" :size="220" />
                </div>

                <button @click="showQrModal = false" class="btn btn-green" style="width: 100%;">
                    Fermer
                </button>
            </div>
        </div>

        <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 60px 20px;">
            Récupération du fichier...
        </div>

        <div v-else-if="lienExpireOuUtilise" class="card card-yellow" style="max-width: 560px; margin: 0 auto; text-align: center; padding: 40px 28px;">
            <div class="icon icon-yellow" style="margin: 0 auto 16px auto; width: 52px; height: 52px;">
                <UiIcon name="lock" :size="24" />
            </div>
            <h2 style="color: var(--text-primary); margin-bottom: 10px;">Ce lien a déjà été utilisé</h2>
            <p style="color: var(--text-secondary); margin-bottom: 24px;">{{ motifExpiration }}</p>
            <RouterLink to="/" class="btn btn-yellow">Retour à l'accueil</RouterLink>
        </div>

        <main class="dashboard" v-else-if="transfert">
            <div class="card card-green" style="width: 100%; max-width: 720px; margin: 0 auto; text-align: center;">
                <p style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 6px;">Piste partagée par</p>
                <h2 style="color: var(--accent-lagoon); font-size: 1.35rem; margin-bottom: 10px;">{{ transfert.createur_pseudo }}</h2>

                <div v-if="transfert.createur_est_artiste" style="margin-bottom: 22px; display: flex; flex-direction: column; align-items: center; gap: 5px;">
                    <span
                        style="display: inline-flex; align-items: center; gap: 6px; padding: 3px 11px; border-radius: 999px; font-size: 0.76rem; font-weight: 700;"
                        :style="transfert.createur_dedicaces_ouvertes
                            ? 'background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); color: var(--accent-lagoon-ink);'
                            : 'background: var(--accent-danger-soft); border: 1px solid var(--accent-danger-border); color: var(--accent-danger-ink);'"
                    >
                        <span style="width: 6px; height: 6px; border-radius: 50%; background: currentColor;"></span>
                        <span>{{ transfert.createur_dedicaces_ouvertes ? 'Dédicaces : Ouvertes' : 'Dédicaces : Fermées' }}</span>
                    </span>
                    <span v-if="transfert.createur_message_dedicaces" style="font-size: 0.79rem; color: var(--text-secondary);">
                        {{ transfert.createur_message_dedicaces }}
                    </span>
                </div>
                <div v-else style="margin-bottom: 16px;"></div>

                <div style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 18px; padding: 28px 22px;">
                    <div class="icon icon-green" style="margin: 0 auto 14px auto; width: 52px; height: 52px;">
                        <UiIcon name="disc" :size="24" />
                    </div>

                    <div v-if="transfert.artiste_certifie_pseudo" style="margin-bottom: 12px;">
                        <CertifiedStamp :artiste="transfert.artiste_certifie_pseudo" />
                    </div>

                    <h3 style="color: var(--text-primary); word-break: break-word; margin-bottom: 10px; font-size: 1.25rem;">
                        {{ transfert.nom_fichier }}
                    </h3>

                    <p style="color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 6px;">
                        Ajouté le {{ transfert.date_creation }} •
                        <strong style="color: var(--text-primary);">{{ transfert.telechargements }}</strong>
                        <template v-if="transfert.max_telechargements"> / {{ transfert.max_telechargements }}</template>
                        téléchargement{{ transfert.telechargements > 1 ? 's' : '' }}
                    </p>
                    <p v-if="transfert.date_expiration" style="color: var(--accent-mango-ink); font-size: 0.81rem; font-weight: 600; margin-bottom: 18px;">
                        Expire le {{ transfert.date_expiration }}
                    </p>
                    <div v-else style="margin-bottom: 18px;"></div>

                    <!-- LECTEUR STUDIO 20S -->
                    <div class="studio-player" style="max-width: 460px; margin: 0 auto 26px auto;" @contextmenu.prevent>
                        <div class="studio-player-label" style="color: var(--accent-lagoon);">
                            <span style="display: inline-flex; align-items: center; gap: 6px;">
                                <UiIcon name="waveform" :size="14" />
                                <span>Pré-écoute ({{ Math.round(dureeExtrait) }}s max)</span>
                            </span>
                            <span class="mono" style="color: var(--text-muted); font-size: 0.72rem;">
                                {{ formatTime(currentTime) }} / {{ formatTime(dureeExtrait) }}
                            </span>
                        </div>
                        <div class="studio-player-controls">
                            <button type="button" @click="togglePlay" class="play-circle-btn play-green" :aria-label="isPlaying ? 'Pause' : 'Lecture'">
                                <UiIcon :name="isPlaying ? 'pause' : 'play'" :size="15" />
                            </button>
                            <input
                                type="range"
                                min="0"
                                :max="dureeExtrait"
                                step="0.1"
                                :value="currentTime"
                                @input="changerTemps"
                                style="flex: 1; cursor: pointer; accent-color: var(--accent-lagoon);"
                            >
                        </div>
                        <audio
                            ref="audioRef"
                            :src="`/api/transferts/${codeTransfert}/ecouter`"
                            preload="metadata"
                            controlslist="nodownload"
                            @loadedmetadata="initAudio"
                            @timeupdate="verifierTemps"
                            @ended="finLecture"
                            style="display: none;"
                        ></audio>
                    </div>

                    <div
                        v-if="transfert.verrouille_par_artiste"
                        style="max-width: 440px; margin: 0 auto 18px auto; background: var(--accent-mango-soft); border: 1px solid var(--accent-mango-border); color: var(--accent-mango-ink); border-radius: 13px; padding: 12px 14px; font-size: 0.83rem; line-height: 1.45; text-align: left; display: flex; align-items: flex-start; gap: 9px;"
                    >
                        <UiIcon name="lock" :size="15" style="flex-shrink: 0; margin-top: 2px;" />
                        <span>
                            <strong>Mode Écoute seule activé par l'artiste :</strong> ajoutez ce titre à votre bibliothèque pour l'écouter intégralement dans le lecteur.
                        </span>
                    </div>

                    <div style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap;">
                        <button
                            v-if="estConnecte && !ajouteBiblio"
                            type="button"
                            @click="ajouterAMaBibliotheque"
                            class="btn btn-yellow"
                            style="padding: 14px 24px !important;"
                            :disabled="isClaiming || limiteAtteinte"
                        >
                            <UiIcon name="plus" :size="17" />
                            <span>{{ isClaiming ? 'Ajout en cours...' : 'Ajouter à ma bibliothèque' }}</span>
                        </button>
                        <RouterLink
                            v-else-if="estConnecte && ajouteBiblio"
                            to="/bibliotheque"
                            class="btn btn-yellow"
                            style="padding: 14px 24px !important;"
                        >
                            <UiIcon name="disc" :size="17" />
                            <span>Ouvrir dans ma bibliothèque</span>
                        </RouterLink>
                        <button
                            v-if="!transfert.verrouille_par_artiste"
                            @click="telechargerPiste"
                            class="btn btn-green"
                            style="padding: 14px 26px !important;"
                            :disabled="limiteAtteinte"
                        >
                            <UiIcon name="download" :size="17" />
                            <span>{{ limiteAtteinte ? 'Limite atteinte' : 'Télécharger le fichier' }}</span>
                        </button>
                        <button @click="copierLien" class="btn btn-ghost" style="padding: 14px 20px !important;">
                            <UiIcon :name="copySuccess ? 'check' : 'copy'" :size="16" />
                            <span>{{ copySuccess ? 'Lien copié' : 'Copier le lien' }}</span>
                        </button>
                    </div>

                    <div v-if="!estConnecte" style="margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--border-subtle); max-width: 440px; margin-left: auto; margin-right: auto;">
                        <p style="font-size: 0.82rem; color: var(--text-secondary); margin-bottom: 11px;">
                            Envie d'enregistrer ce morceau directement dans votre bibliothèque TrackDeck ?
                        </p>
                        <div style="display: flex; gap: 10px; justify-content: center; flex-wrap: wrap;">
                            <RouterLink :to="`/connexion?transfert=${encodeURIComponent(codeTransfert)}`" class="btn btn-yellow" style="padding: 10px 16px !important; font-size: 0.84rem !important;">
                                <span>Se connecter</span>
                            </RouterLink>
                            <RouterLink :to="`/creation-compte?transfert=${encodeURIComponent(codeTransfert)}`" class="btn btn-ghost" style="padding: 10px 16px !important; font-size: 0.84rem !important;">
                                <span>Créer un compte</span>
                            </RouterLink>
                        </div>
                    </div>
                </div>
            </div>
        </main>
    </div>
</template>
