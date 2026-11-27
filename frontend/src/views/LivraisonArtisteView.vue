<script setup>
import { ref, onMounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { isRealAccountLoggedIn } from '../utils/auth'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const route = useRoute()
const router = useRouter()

const codeLivraison = route.params.code
const livraison = ref(null)
const isLoading = ref(true)
const lienDejaUtilise = ref(false)
const lienIntrouvable = ref(false)

const estConnecte = ref(isRealAccountLoggedIn())
const isClaiming = ref(false)
const isDownloading = ref(false)

// Lecteur aperçu 20s
const audioRef = ref(null)
const isPlaying = ref(false)
const currentTime = ref(0)
const dureeExtrait = ref(20)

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
        if (audio.currentTime >= dureeExtrait.value) audio.currentTime = 0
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

const chargerLivraison = async () => {
    isLoading.value = true
    lienDejaUtilise.value = false
    lienIntrouvable.value = false

    try {
        const res = await fetch(`http://localhost:8000/api/livraisons/${encodeURIComponent(codeLivraison)}`)
        if (res.ok) {
            livraison.value = await res.json()
        } else if (res.status === 410) {
            lienDejaUtilise.value = true
        } else {
            lienIntrouvable.value = true
        }
    } catch (e) {
        showToast("Impossible de contacter le serveur.", 'error')
    } finally {
        isLoading.value = false
    }
}

const telechargerMaster = async () => {
    if (!livraison.value) return
    isDownloading.value = true

    try {
        const headers = {}
        const token = localStorage.getItem('token')
        if (token) {
            headers['Authorization'] = `Bearer ${token}`
        }

        const res = await fetch(`http://localhost:8000/api/livraisons/${encodeURIComponent(codeLivraison)}/telecharger`, {
            headers
        })

        if (res.status === 410) {
            lienDejaUtilise.value = true
            livraison.value = null
            showToast("Ce lien a déjà été utilisé.", 'warning')
            return
        }
        if (!res.ok) {
            const err = await res.json().catch(() => ({}))
            showToast(err.detail || "Erreur lors du téléchargement.", 'error')
            return
        }

        const blob = await res.blob()
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = livraison.value.nom_fichier
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
        a.remove()

        showToast(`Téléchargement lancé : ${livraison.value.nom_fichier}`, 'success')
        // Rafraîchit l'état réel côté serveur (si Admin fantôme : reste ouvert ; si client usage unique : passe consommé)
        await chargerLivraison()
    } catch (e) {
        showToast("Erreur réseau lors du téléchargement.", 'error')
    } finally {
        isDownloading.value = false
    }
}

const rangerDansMaBibliotheque = async () => {
    const token = localStorage.getItem('token')
    if (!token) return
    isClaiming.value = true

    try {
        const res = await fetch(`http://localhost:8000/api/livraisons/${encodeURIComponent(codeLivraison)}/reclamer`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            if (res.status === 410) {
                lienDejaUtilise.value = true
                livraison.value = null
            }
            showToast(data.detail || "Impossible de ranger cette livraison.", 'error')
            return
        }

        showToast(data.message || "Morceau rangé en mode Privé dans votre bibliothèque.", 'success', 4500)
        router.push('/bibliotheque')
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isClaiming.value = false
    }
}

onMounted(() => {
    chargerLivraison()
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row" style="max-width: 680px;">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Accueil TransferExclus</span>
            </RouterLink>
        </div>

        <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 70px 20px;">
            Vérification de votre livraison officielle...
        </div>

        <!-- LIEN DÉJÀ UTILISÉ (HTTP 410) -->
        <div v-else-if="lienDejaUtilise" class="card card-yellow" style="max-width: 560px; margin: 24px auto; text-align: center; padding: 42px 30px;">
            <div class="icon icon-yellow" style="margin: 0 auto 18px auto; width: 52px; height: 52px;">
                <UiIcon name="lock" :size="24" />
            </div>
            <h1 style="color: #f4f6f5; font-size: 1.55rem; margin-bottom: 10px;">Ce lien a déjà été utilisé</h1>
            <p style="color: #98a09c; line-height: 1.65; margin-bottom: 26px;">
                Cette livraison officielle était protégée par un lien à usage unique et a déjà été récupérée. Si vous l'avez sauvegardée dans votre compte, retrouvez-la à tout moment dans votre bibliothèque privée.
            </p>
            <div style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap;">
                <RouterLink v-if="estConnecte" to="/bibliotheque" class="btn btn-yellow">
                    <UiIcon name="disc" :size="16" />
                    <span>Ouvrir ma bibliothèque</span>
                </RouterLink>
                <RouterLink v-else to="/connexion" class="btn btn-yellow">
                    <UiIcon name="user" :size="16" />
                    <span>Se connecter</span>
                </RouterLink>
                <RouterLink to="/" class="btn btn-ghost">Retour à l'accueil</RouterLink>
            </div>
        </div>

        <!-- LIEN INTROUVABLE -->
        <div v-else-if="lienIntrouvable" class="card" style="max-width: 560px; margin: 24px auto; text-align: center; padding: 42px 30px;">
            <div class="icon icon-yellow" style="margin: 0 auto 18px auto; width: 52px; height: 52px;">
                <UiIcon name="alert" :size="24" />
            </div>
            <h1 style="color: #f4f6f5; font-size: 1.45rem; margin-bottom: 10px;">Livraison introuvable</h1>
            <p style="color: #98a09c; margin-bottom: 24px;">Ce lien n'existe pas ou a été révoqué par l'artiste.</p>
            <RouterLink to="/" class="btn btn-ghost">Retour à l'accueil</RouterLink>
        </div>

        <!-- PAGE DE RÉCEPTION PROPRE SANS PUB -->
        <main v-else-if="livraison" style="max-width: 680px; width: 100%; margin: 0 auto;">
            <div class="card card-green" style="text-align: center; padding: 38px 32px;">
                <div class="eyebrow-tag eyebrow-gold" style="margin-bottom: 14px;">
                    <UiIcon name="badge-check" :size="14" />
                    <span>Livraison Directe Certifiée</span>
                </div>

                <p style="font-size: 0.88rem; color: #98a09c; margin: 0 0 4px 0;">Envoyé par l'artiste vérifié</p>
                <h1 style="color: #f4f6f5; font-size: 1.9rem; margin: 0 0 12px 0;">{{ livraison.artiste_pseudo }}</h1>

                <!-- INDICATEUR DISPONIBILITÉ DÉDICACES DE L'ARTISTE -->
                <div style="display: flex; flex-direction: column; align-items: center; gap: 6px; margin-bottom: 26px;">
                    <span
                        style="display: inline-flex; align-items: center; gap: 7px; padding: 4px 12px; border-radius: 999px; font-size: 0.78rem; font-weight: 700;"
                        :style="livraison.dedicaces_ouvertes
                            ? 'background: rgba(80,227,128,0.12); border: 1px solid rgba(80,227,128,0.32); color: #50E380;'
                            : 'background: rgba(227,80,80,0.1); border: 1px solid rgba(227,80,80,0.28); color: #eb7b7b;'"
                    >
                        <span style="width: 7px; height: 7px; border-radius: 50%; background: currentColor;"></span>
                        <span>{{ livraison.dedicaces_ouvertes ? 'Dédicaces : Ouvertes' : 'Dédicaces : Fermées' }}</span>
                    </span>
                    <span v-if="livraison.message_dedicaces" style="font-size: 0.82rem; color: #98a09c;">
                        {{ livraison.message_dedicaces }}
                    </span>
                </div>

                <!-- ÉCRIN DU MORCEAU -->
                <div style="background: rgba(11, 13, 12, 0.6); border: 1px solid rgba(244, 196, 87, 0.26); border-radius: 18px; padding: 30px 24px;">
                    <div v-if="livraison.nom_destinataire" style="margin-bottom: 12px;">
                        <span class="status-pill pill-gold">Préparé pour {{ livraison.nom_destinataire }}</span>
                    </div>

                    <div style="margin-bottom: 14px;">
                        <CertifiedStamp :artiste="livraison.artiste_certifie_pseudo" />
                    </div>

                    <h2 style="color: #f4f6f5; font-size: 1.32rem; word-break: break-word; margin: 0 0 8px 0;">
                        {{ livraison.nom_fichier }}
                    </h2>

                    <p class="mono" style="color: #98a09c; font-size: 0.78rem; margin-bottom: 20px;">
                        {{ livraison.taille_mo }} Mo • {{ livraison.usage_unique ? 'Lien à usage unique' : 'Lien officiel' }}
                    </p>

                    <!-- PRÉ-ÉCOUTE 20S -->
                    <div class="studio-player" style="max-width: 450px; margin: 0 auto 26px auto;" @contextmenu.prevent>
                        <div class="studio-player-label" style="color: #F4C457;">
                            <span style="display: inline-flex; align-items: center; gap: 6px;">
                                <UiIcon name="waveform" :size="14" />
                                <span>Aperçu studio ({{ Math.round(dureeExtrait) }}s)</span>
                            </span>
                            <span class="mono" style="color: #98a09c; font-size: 0.72rem;">
                                {{ formatTime(currentTime) }} / {{ formatTime(dureeExtrait) }}
                            </span>
                        </div>
                        <div class="studio-player-controls">
                            <button type="button" @click="togglePlay" class="play-circle-btn play-gold" :aria-label="isPlaying ? 'Pause' : 'Lecture'">
                                <UiIcon :name="isPlaying ? 'pause' : 'play'" :size="15" />
                            </button>
                            <input
                                type="range"
                                min="0"
                                :max="dureeExtrait"
                                step="0.1"
                                :value="currentTime"
                                @input="changerTemps"
                                style="flex: 1; cursor: pointer; accent-color: #F4C457;"
                            >
                        </div>
                        <audio
                            ref="audioRef"
                            :src="`http://localhost:8000/api/livraisons/${encodeURIComponent(codeLivraison)}/ecouter`"
                            preload="metadata"
                            controlslist="nodownload"
                            @loadedmetadata="initAudio"
                            @timeupdate="verifierTemps"
                            @ended="finLecture"
                            style="display: none;"
                        ></audio>
                    </div>

                    <!-- BOUTONS DE RÉCUPÉRATION -->
                    <div style="display: flex; flex-direction: column; gap: 12px; max-width: 420px; margin: 0 auto;">
                        <button
                            type="button"
                            @click="telechargerMaster"
                            class="btn btn-green"
                            style="width: 100%; padding: 14px 22px !important;"
                            :disabled="isDownloading"
                        >
                            <UiIcon name="download" :size="18" />
                            <span>{{ isDownloading ? 'Téléchargement...' : 'Télécharger le master original' }}</span>
                        </button>

                        <button
                            v-if="estConnecte"
                            type="button"
                            @click="rangerDansMaBibliotheque"
                            class="btn btn-yellow"
                            style="width: 100%; padding: 13px 22px !important;"
                            :disabled="isClaiming"
                        >
                            <UiIcon name="lock" :size="16" />
                            <span>{{ isClaiming ? 'Sauvegarde...' : 'Ranger en privé dans ma bibliothèque' }}</span>
                        </button>

                        <div v-else style="margin-top: 8px; padding-top: 16px; border-top: 1px solid rgba(255,255,255,0.07);">
                            <p style="font-size: 0.82rem; color: #98a09c; margin-bottom: 12px;">
                                Vous préférez conserver ce morceau en mode <strong>Privé</strong> dans votre coffre TransferExclus avec son tampon officiel ?
                            </p>
                            <div style="display: flex; gap: 10px; justify-content: center; flex-wrap: wrap;">
                                <RouterLink :to="`/creation-compte?livraison=${encodeURIComponent(codeLivraison)}`" class="btn btn-yellow" style="padding: 10px 16px !important; font-size: 0.84rem !important;">
                                    <span>Créer un compte gratuit</span>
                                </RouterLink>
                                <RouterLink :to="`/connexion?livraison=${encodeURIComponent(codeLivraison)}`" class="btn btn-ghost" style="padding: 10px 16px !important; font-size: 0.84rem !important;">
                                    <span>J'ai déjà un compte</span>
                                </RouterLink>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </main>
    </div>
</template>
