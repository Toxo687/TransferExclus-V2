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
        const res = await fetch(`/api/livraisons/${encodeURIComponent(codeLivraison)}`)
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

        const res = await fetch(`/api/livraisons/${encodeURIComponent(codeLivraison)}/telecharger`, {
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
        const res = await fetch(`/api/livraisons/${encodeURIComponent(codeLivraison)}/reclamer`, {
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
                <span>Accueil TrackDeck</span>
            </RouterLink>
        </div>

        <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 70px 20px;">
            Vérification de votre livraison officielle...
        </div>

        <!-- LIEN DÉJÀ UTILISÉ (HTTP 410) -->
        <div v-else-if="lienDejaUtilise" class="card card-yellow" style="max-width: 560px; margin: 24px auto; text-align: center; padding: 42px 30px;">
            <div class="icon icon-yellow" style="margin: 0 auto 18px auto; width: 52px; height: 52px;">
                <UiIcon name="lock" :size="24" />
            </div>
            <h1 style="color: var(--text-primary); font-size: 1.55rem; margin-bottom: 10px;">Ce lien a déjà été utilisé</h1>
            <p style="color: var(--text-secondary); line-height: 1.65; margin-bottom: 26px;">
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
            <h1 style="color: var(--text-primary); font-size: 1.45rem; margin-bottom: 10px;">Livraison introuvable</h1>
            <p style="color: var(--text-secondary); margin-bottom: 24px;">Ce lien n'existe pas ou a été révoqué par l'artiste.</p>
            <RouterLink to="/" class="btn btn-ghost">Retour à l'accueil</RouterLink>
        </div>

        <!-- PAGE DE RÉCEPTION PROPRE SANS PUB -->
        <main v-else-if="livraison" style="max-width: 620px; width: 100%; margin: 0 auto;">
            <div class="card" style="text-align: center; padding: 32px 24px;">
                <p style="font-size: 0.8rem; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.06em; font-weight: 700; margin: 0 0 6px 0;">
                    Livraison directe certifiée
                </p>
                <h1 style="color: var(--text-primary); font-size: 1.75rem; margin: 0 0 12px 0;">{{ livraison.artiste_pseudo }}</h1>

                <!-- INDICATEUR DISPONIBILITÉ DÉDICACES DE L'ARTISTE -->
                <div style="display: flex; flex-direction: column; align-items: center; gap: 6px; margin-bottom: 26px;">
                    <span
                        style="display: inline-flex; align-items: center; gap: 7px; padding: 4px 12px; border-radius: 999px; font-size: 0.78rem; font-weight: 700;"
                        :style="livraison.dedicaces_ouvertes
                            ? 'background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); color: var(--accent-lagoon-ink);'
                            : 'background: var(--accent-danger-soft); border: 1px solid var(--accent-danger-border); color: var(--accent-danger-ink);'"
                    >
                        <span style="width: 7px; height: 7px; border-radius: 50%; background: currentColor;"></span>
                        <span>{{ livraison.dedicaces_ouvertes ? 'Dédicaces : Ouvertes' : 'Dédicaces : Fermées' }}</span>
                    </span>
                    <span v-if="livraison.message_dedicaces" style="font-size: 0.82rem; color: var(--text-secondary);">
                        {{ livraison.message_dedicaces }}
                    </span>
                </div>

                <!-- ÉCRIN DU MORCEAU -->
                <div style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 18px; padding: 28px 22px;">
                    <div v-if="livraison.nom_destinataire" style="margin-bottom: 12px;">
                        <span class="status-pill pill-gold">Préparé pour {{ livraison.nom_destinataire }}</span>
                    </div>

                    <div style="margin-bottom: 14px;">
                        <CertifiedStamp :artiste="livraison.artiste_certifie_pseudo" />
                    </div>

                    <h2 style="color: var(--text-primary); font-size: 1.32rem; word-break: break-word; margin: 0 0 8px 0;">
                        {{ livraison.nom_fichier }}
                    </h2>

                    <p class="mono" style="color: var(--text-muted); font-size: 0.78rem; margin-bottom: 20px;">
                        {{ livraison.taille_mo }} Mo • {{ livraison.usage_unique ? 'Lien à usage unique' : 'Lien officiel' }}
                    </p>

                    <!-- PRÉ-ÉCOUTE 20S -->
                    <div class="studio-player" style="max-width: 450px; margin: 0 auto 26px auto;" @contextmenu.prevent>
                        <div class="studio-player-label" style="color: var(--accent-coral);">
                            <span style="display: inline-flex; align-items: center; gap: 6px;">
                                <UiIcon name="waveform" :size="14" />
                                <span>Aperçu studio ({{ Math.round(dureeExtrait) }}s)</span>
                            </span>
                            <span class="mono" style="color: var(--text-muted); font-size: 0.72rem;">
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
                                style="flex: 1; cursor: pointer; accent-color: var(--accent-coral);"
                            >
                        </div>
                        <audio
                            ref="audioRef"
                            :src="`/api/livraisons/${encodeURIComponent(codeLivraison)}/ecouter`"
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
                        <div
                            v-if="livraison.verrouille_par_artiste"
                            style="background: var(--accent-mango-soft); border: 1px solid var(--accent-mango-border); color: var(--accent-mango-ink); border-radius: 13px; padding: 13px 15px; font-size: 0.84rem; line-height: 1.45; text-align: left; display: flex; align-items: flex-start; gap: 9px;"
                        >
                            <UiIcon name="lock" :size="16" style="flex-shrink: 0; margin-top: 2px;" />
                            <span>
                                <strong>Mode Écoute seule activé par l'artiste :</strong> ajoutez ce titre à votre bibliothèque pour l'écouter intégralement dans le lecteur. Le téléchargement et les échanges seront disponibles dès que l'artiste le déverrouillera.
                            </span>
                        </div>

                        <button
                            v-else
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
                            <UiIcon :name="livraison.verrouille_par_artiste ? 'headphones' : 'lock'" :size="16" />
                            <span>
                                {{
                                    isClaiming
                                        ? 'Ajout en cours...'
                                        : (livraison.verrouille_par_artiste ? 'Ajouter et écouter dans ma bibliothèque' : 'Ajouter à ma bibliothèque')
                                }}
                            </span>
                        </button>

                        <div v-else style="margin-top: 8px; padding-top: 16px; border-top: 1px solid var(--border-subtle);">
                            <p style="font-size: 0.82rem; color: var(--text-secondary); margin-bottom: 12px;">
                                Vous préférez conserver ce morceau en mode <strong>Privé</strong> dans votre bibliothèque TrackDeck avec son tampon officiel ?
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
