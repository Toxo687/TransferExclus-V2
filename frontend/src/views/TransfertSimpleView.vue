<script setup>
import { ref, onMounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'

const route = useRoute()
const router = useRouter()

const codeTransfert = route.params.code
const transfert = ref(null)
const isLoading = ref(true)
const showQrModal = ref(false)
const copySuccess = ref(false)

const shareUrl = `${window.location.origin}/t/${codeTransfert}`

// Lecteur d'extrait (30s -> 50s)
const audioRef = ref(null)
const isPlaying = ref(false)
const currentTime = ref(30)
const DEBUT_EXTRAIT = 30
const FIN_EXTRAIT = 50

const formatTime = (secondes) => {
    const s = Math.floor(secondes)
    const min = Math.floor(s / 60)
    const sec = s % 60
    return `${min}:${sec < 10 ? '0' : ''}${sec}`
}

const initAudio = (event) => {
    const audio = event.target
    // Volume initial à 20%
    audio.volume = 0.2
    const start = audio.duration > DEBUT_EXTRAIT ? DEBUT_EXTRAIT : 0
    audio.currentTime = start
    currentTime.value = start
}

const togglePlay = () => {
    const audio = audioRef.value
    if (!audio) return

    if (audio.paused) {
        const start = audio.duration > DEBUT_EXTRAIT ? DEBUT_EXTRAIT : 0
        if (audio.currentTime < start || audio.currentTime >= FIN_EXTRAIT) {
            audio.currentTime = start
        }
        audio.play()
        isPlaying.value = true
    } else {
        audio.pause()
        isPlaying.value = false
    }
}

const verifierTemps = (event) => {
    const audio = event.target
    const start = audio.duration > DEBUT_EXTRAIT ? DEBUT_EXTRAIT : 0

    if (audio.currentTime < start) {
        audio.currentTime = start
    } else if (audio.currentTime >= FIN_EXTRAIT) {
        audio.pause()
        audio.currentTime = start
        isPlaying.value = false
    }
    currentTime.value = audio.currentTime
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
        } else {
            router.push({ path: '/', query: { erreur: 'transfert_invalide' } })
        }
    } catch (error) {
        console.error("Erreur serveur", error)
    } finally {
        isLoading.value = false
    }
}

const telechargerPiste = async () => {
    try {
        const response = await fetch(`http://localhost:8000/api/transferts/${codeTransfert}/telecharger`)
        if (!response.ok) {
            alert("🚨 Erreur lors du téléchargement.")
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
    } catch (error) {
        console.error("Erreur téléchargement", error)
    }
}

const copierLien = () => {
    navigator.clipboard.writeText(shareUrl)
    copySuccess.value = true
    setTimeout(() => { copySuccess.value = false }, 3000)
}

onMounted(() => {
    chargerTransfert()
})
</script>

<template>
    <div style="min-height: 100vh; padding: 20px;">
        <div style="margin-bottom: 20px;">
            <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-weight: bold;">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px; display: flex; flex-direction: column; align-items: center; gap: 15px;">
            <h1>Transfert Direct</h1>

            <div style="display: flex; align-items: center; justify-content: center; gap: 20px; background: rgba(0,0,0,0.2); padding: 15px 25px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.05);">
                <div>
                    <p style="margin: 0; color: #a3a8a5; font-size: 0.9rem; margin-bottom: 5px;">Code secret (8 caractères) :</p>
                    <span style="color: #50E380; font-family: monospace; font-size: 1.5em; font-weight: bold; padding: 5px 10px; background: rgba(80, 227, 128, 0.15); border-radius: 5px; letter-spacing: 2px;">{{ codeTransfert }}</span>
                </div>

                <div style="width: 1px; height: 60px; background: rgba(255,255,255,0.1);"></div>

                <div @click="showQrModal = true" style="text-align: center; cursor: pointer;" title="Cliquez pour agrandir">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=100x100&data=${shareUrl}`" alt="QR Code" style="border-radius: 8px; border: 2px solid rgba(80,227,128,0.5); padding: 4px; background: white; width: 70px; height: 70px; display: block; margin: 0 auto;">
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
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=260x260&data=${shareUrl}`" alt="QR Code Grand Format" style="width: 240px; height: 240px; display: block;">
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

                <div style="background: rgba(80, 227, 128, 0.08); border: 1px dashed rgba(80, 227, 128, 0.4); border-radius: 12px; padding: 25px; margin-bottom: 25px;">
                    <div style="font-size: 3rem; margin-bottom: 10px;">🎵</div>
                    <h3 style="color: white; word-break: break-word; margin-bottom: 10px; font-size: 1.3rem;">{{ transfert.nom_fichier }}</h3>
                    <p style="color: #a3a8a5; font-size: 0.85rem; margin-bottom: 20px;">
                        Ajouté le {{ transfert.date_creation }} • {{ transfert.telechargements }} téléchargement(s)
                    </p>

                    <!-- LECTEUR D'EXTRAIT (30s - 50s, volume 20%) -->
                    <div style="max-width: 450px; margin: 0 auto 25px auto; background: rgba(0,0,0,0.4); padding: 12px 15px; border-radius: 8px; border: 1px solid rgba(80, 227, 128, 0.3);" @contextmenu.prevent>
                        <div style="font-size: 0.75rem; color: #50E380; margin-bottom: 8px; font-weight: bold;">
                            🎧 Pré-écoute de l'extrait (0:30 - 0:50)
                        </div>
                        <div style="display: flex; align-items: center; gap: 10px;">
                            <button type="button" @click="togglePlay" class="btn btn-green" style="padding: 6px 12px !important; font-size: 0.9rem !important; min-width: 40px;">
                                {{ isPlaying ? '⏸️' : '▶️' }}
                            </button>
                            <input
                                type="range"
                                :min="DEBUT_EXTRAIT"
                                :max="FIN_EXTRAIT"
                                step="0.1"
                                :value="currentTime"
                                @input="changerTemps"
                                style="flex: 1; cursor: pointer; accent-color: #50E380;"
                            >
                            <span style="color: #a3a8a5; font-size: 0.75rem; font-family: monospace; min-width: 70px;">
                                {{ formatTime(currentTime) }} / 0:50
                            </span>
                        </div>
                        <audio
                            ref="audioRef"
                            :src="`http://localhost:8000/api/transferts/${codeTransfert}/ecouter`"
                            preload="metadata"
                            controlslist="nodownload"
                            @loadedmetadata="initAudio"
                            @timeupdate="verifierTemps"
                            style="display: none;"
                        ></audio>
                    </div>

                    <!-- BOUTONS D'ACTION -->
                    <div style="display: flex; gap: 15px; justify-content: center; flex-wrap: wrap;">
                        <button @click="telechargerPiste" class="btn btn-green" style="font-size: 1.05rem; padding: 12px 25px;">
                            ⬇️ Télécharger le fichier
                        </button>
                        <button @click="copierLien" class="btn" style="background: rgba(255,255,255,0.1); color: white; padding: 12px 20px;">
                            {{ copySuccess ? '✅ Lien copié !' : '🔗 Copier le lien' }}
                        </button>
                    </div>
                </div>
            </div>
        </main>
    </div>
</template>