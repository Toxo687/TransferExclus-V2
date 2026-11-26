<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'

const route = useRoute()
const router = useRouter()

const codeTransfert = route.params.code
const transfert = ref(null)
const isLoading = ref(true)
const showQrModal = ref(false)
const copySuccess = ref(false)

const shareUrl = `${window.location.origin}/t/${codeTransfert}`

// Lecteur d'extrait serveur sécurisé (20s max : 0 -> 20s)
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
        const response = await fetch(`http://localhost:8000/api/transferts/${codeTransfert}`)
        if (response.ok) {
            transfert.value = await response.json()
        } else if (response.status === 410) {
            router.push({ path: '/', query: { erreur: 'transfert_expire' } })
        } else {
            router.push({ path: '/', query: { erreur: 'transfert_invalide' } })
        }
    } catch (error) {
        showToast("Impossible de joindre le serveur FastAPI.", 'error')
    } finally {
        isLoading.value = false
    }
}

const telechargerPiste = async () => {
    if (limiteAtteinte.value) {
        showToast("Ce lien a atteint sa limite maximale de téléchargements.", 'warning')
        return
    }

    try {
        const response = await fetch(`http://localhost:8000/api/transferts/${codeTransfert}/telecharger`)
        if (!response.ok) {
            const err = await response.json().catch(() => ({}))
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

        transfert.value.telechargements += 1
        showToast("Téléchargement lancé !", 'success')
    } catch (error) {
        showToast("Erreur réseau lors du téléchargement.", 'error')
    }
}

const copierLien = () => {
    navigator.clipboard.writeText(shareUrl)
    copySuccess.value = true
    showToast("Lien de téléchargement copié !", 'success', 2800)
    setTimeout(() => { copySuccess.value = false }, 3000)
}

onMounted(() => {
    chargerTransfert()
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row">
            <RouterLink to="/" class="back-link">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px; display: flex; flex-direction: column; align-items: center; gap: 15px;">
            <h1>Transfert Direct</h1>

            <div class="share-banner-box">
                <div class="share-code-col">
                    <p style="margin: 0; color: #a3a8a5; font-size: 0.85rem; margin-bottom: 6px;">Code secret (8 caractères) :</p>
                    <span style="color: #50E380; font-family: monospace; font-size: 1.45em; font-weight: bold; padding: 6px 12px; background: rgba(80, 227, 128, 0.15); border-radius: 6px; letter-spacing: 2px;">
                        {{ codeTransfert }}
                    </span>
                </div>

                <div class="share-divider"></div>

                <div @click="showQrModal = true" style="text-align: center; cursor: pointer;" title="Cliquez pour agrandir">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=100x100&data=${encodeURIComponent(shareUrl)}`" alt="QR Code" style="border-radius: 8px; border: 2px solid rgba(80,227,128,0.5); padding: 4px; background: white; width: 68px; height: 68px; display: block; margin: 0 auto;">
                    <span style="color: #50E380; font-size: 0.75rem; display: block; margin-top: 4px;">🔍 Agrandir</span>
                </div>
            </div>
        </header>

        <!-- MODALE QR CODE -->
        <div v-if="showQrModal" @click="showQrModal = false" style="position: fixed; inset: 0; background: rgba(0, 0, 0, 0.85); display: flex; align-items: center; justify-content: center; z-index: 1000; padding: 20px;">
            <div @click.stop class="card card-green" style="max-width: 360px; width: 100%; text-align: center; padding: 30px;">
                <h3 style="color: white; margin-bottom: 10px;">Scanner pour télécharger</h3>
                <p style="color: #a3a8a5; font-size: 0.9rem; margin-bottom: 20px;">Code : <strong style="color: #50E380; font-family: monospace; letter-spacing: 2px;">{{ codeTransfert }}</strong></p>

                <div style="background: white; padding: 15px; border-radius: 12px; display: inline-block; margin-bottom: 20px; border: 3px solid #50E380;">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=260x260&data=${encodeURIComponent(shareUrl)}`" alt="QR Code Grand Format" style="width: 240px; height: 240px; display: block;">
                </div>

                <button @click="showQrModal = false" class="btn btn-green" style="width: 100%;">
                    Fermer ✖️
                </button>
            </div>
        </div>

        <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 40px; font-size: 1.2rem;">
            Récupération du fichier... ⏳
        </div>

        <main class="dashboard" v-else-if="transfert">
            <div class="card card-green" style="width: 100%; max-width: 650px; margin: 0 auto; text-align: center;">
                <div class="card-title" style="justify-content: center; margin-bottom: 20px;">
                    <div class="icon icon-green">📦</div>
                    <h2>Fichier offert par <span style="color: #50E380;">{{ transfert.createur_pseudo }}</span></h2>
                </div>

                <div style="background: rgba(80, 227, 128, 0.08); border: 1px dashed rgba(80, 227, 128, 0.4); border-radius: 12px; padding: 25px 18px; margin-bottom: 10px;">
                    <div style="font-size: 3rem; margin-bottom: 10px;">🎵</div>
                    <h3 style="color: white; word-break: break-word; margin-bottom: 10px; font-size: 1.3rem;">{{ transfert.nom_fichier }}</h3>

                    <p style="color: #a3a8a5; font-size: 0.85rem; margin-bottom: 8px;">
                        Ajouté le {{ transfert.date_creation }} •
                        <strong style="color: white;">{{ transfert.telechargements }}</strong>
                        <template v-if="transfert.max_telechargements"> / {{ transfert.max_telechargements }}</template>
                        téléchargement(s)
                    </p>
                    <p v-if="transfert.date_expiration" style="color: #F4C457; font-size: 0.8rem; margin-bottom: 18px;">
                        ⏳ Expire le {{ transfert.date_expiration }}
                    </p>
                    <div v-else style="margin-bottom: 18px;"></div>

                    <!-- LECTEUR EXTRAIT SERVEUR SÉCURISÉ (20s, volume 20%) -->
                    <div style="max-width: 450px; margin: 0 auto 25px auto; background: rgba(0,0,0,0.4); padding: 12px 15px; border-radius: 8px; border: 1px solid rgba(80, 227, 128, 0.3);" @contextmenu.prevent>
                        <div style="font-size: 0.75rem; color: #50E380; margin-bottom: 8px; font-weight: bold;">
                            🛡️ Pré-écoute sécurisée ({{ Math.round(dureeExtrait) }}s max)
                        </div>
                        <div style="display: flex; align-items: center; gap: 10px;">
                            <button type="button" @click="togglePlay" class="btn btn-green" style="padding: 6px 12px !important; font-size: 0.9rem !important; min-width: 42px;">
                                {{ isPlaying ? '⏸️' : '▶️' }}
                            </button>
                            <input
                                type="range"
                                min="0"
                                :max="dureeExtrait"
                                step="0.1"
                                :value="currentTime"
                                @input="changerTemps"
                                style="flex: 1; cursor: pointer; accent-color: #50E380;"
                            >
                            <span style="color: #a3a8a5; font-size: 0.75rem; font-family: monospace; min-width: 72px;">
                                {{ formatTime(currentTime) }} / {{ formatTime(dureeExtrait) }}
                            </span>
                        </div>
                        <audio
                            ref="audioRef"
                            :src="`http://localhost:8000/api/transferts/${codeTransfert}/ecouter`"
                            preload="metadata"
                            controlslist="nodownload"
                            @loadedmetadata="initAudio"
                            @timeupdate="verifierTemps"
                            @ended="finLecture"
                            style="display: none;"
                        ></audio>
                    </div>

                    <!-- BOUTONS D'ACTION -->
                    <div style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap;">
                        <button
                            @click="telechargerPiste"
                            class="btn btn-green"
                            style="font-size: 1rem !important; padding: 13px 24px !important;"
                            :disabled="limiteAtteinte"
                            :style="limiteAtteinte ? 'opacity: 0.5; cursor: not-allowed;' : ''"
                        >
                            {{ limiteAtteinte ? '🚫 Limite atteinte' : '⬇️ Télécharger le fichier' }}
                        </button>
                        <button @click="copierLien" class="btn" style="background: rgba(255,255,255,0.1) !important; color: white !important; padding: 13px 20px !important;">
                            {{ copySuccess ? '✅ Lien copié !' : '🔗 Copier le lien' }}
                        </button>
                    </div>
                </div>
            </div>
        </main>
    </div>
</template>
