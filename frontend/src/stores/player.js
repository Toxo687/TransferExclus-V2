import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import { showToast } from '../utils/toast'
import { obtenirJetonMedia } from '../utils/auth'

let singletonAudio = null
let mediaSessionInitialized = false
let domCaptureBound = false
let lastPositionSyncMs = 0

export function nettoyerTitrePiste(nomFichier) {
  if (!nomFichier) return 'Piste sans titre'
  return nomFichier.replace(/\.(mp3|wav|flac|m4a|aac)$/i, '').trim() || nomFichier
}

export function formaterDureeAudio(secondes) {
  const s = Math.max(0, Math.floor(Number(secondes) || 0))
  const min = Math.floor(s / 60)
  const sec = s % 60
  return `${min}:${sec < 10 ? '0' : ''}${sec}`
}

export const usePlayerStore = defineStore('player', () => {
  const currentTrack = ref(null)
  const isCurrentFromUpNext = ref(false)

  // Contexte de lecture actif (« Toutes mes musiques » ou un dossier manuel)
  const contextId = ref('all')
  const contextLabel = ref('Toutes mes musiques')
  const contextTracks = ref([])
  const shuffledIds = ref([])
  const lastContextTrackId = ref(null)

  // File d'attente prioritaire (« Ajouter à la suite » — joue juste après le titre en cours)
  const upNextQueue = ref([])

  // Historique des titres déjà joués pour revenir proprement en arrière
  const historyStack = ref([])

  // État temps réel du flux audio
  const isPlaying = ref(false)
  const isLoading = ref(false)
  const currentTime = ref(0)
  const duration = ref(0)
  const shuffle = ref(false)
  // 'off' | 'all' | 'one'
  const repeatMode = ref('off')
  // Tiroir Lecteur plein écran (style Spotify sur mobile)
  const drawerOpen = ref(false)

  function openDrawer() {
    drawerOpen.value = true
  }

  function closeDrawer() {
    drawerOpen.value = false
  }

  function toggleDrawer() {
    drawerOpen.value = !drawerOpen.value
  }

  const hasActiveTrack = computed(() => !!currentTrack.value)
  const progressPercent = computed(() => {
    if (!duration.value || duration.value <= 0) return 0
    return Math.min(100, Math.max(0, (currentTime.value / duration.value) * 100))
  })

  const orderedContextTracks = computed(() => {
    if (!shuffle.value || shuffledIds.value.length === 0) {
      return contextTracks.value
    }
    const mapById = new Map(contextTracks.value.map((t) => [t.id, t]))
    const ordered = []
    for (const id of shuffledIds.value) {
      const item = mapById.get(id)
      if (item) ordered.push(item)
    }
    for (const t of contextTracks.value) {
      if (!shuffledIds.value.includes(t.id)) {
        ordered.push(t)
      }
    }
    return ordered
  })

  function regenererOrdreAleatoire(pisteAncrageId = null) {
    const ids = contextTracks.value.map((t) => t.id)
    const reste = ids.filter((id) => id !== pisteAncrageId)
    for (let i = reste.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1))
      const tmp = reste[i]
      reste[i] = reste[j]
      reste[j] = tmp
    }
    shuffledIds.value = pisteAncrageId && ids.includes(pisteAncrageId) ? [pisteAncrageId, ...reste] : reste
  }

  function obtenirAudioElement() {
    if (singletonAudio) return singletonAudio
    if (typeof window === 'undefined') return null

    const el = new Audio()
    el.preload = 'auto'

    el.addEventListener('play', () => {
      isPlaying.value = true
      synchroniserEtatMediaSession()
    })

    el.addEventListener('pause', () => {
      isPlaying.value = false
      synchroniserEtatMediaSession()
    })

    el.addEventListener('waiting', () => {
      isLoading.value = true
    })

    el.addEventListener('canplay', () => {
      isLoading.value = false
    })

    el.addEventListener('loadedmetadata', () => {
      duration.value = Number.isFinite(el.duration) ? el.duration : 0
      isLoading.value = false
      synchroniserPositionMediaSession(true)
    })

    el.addEventListener('durationchange', () => {
      if (Number.isFinite(el.duration) && el.duration > 0) {
        duration.value = el.duration
      }
    })

    el.addEventListener('timeupdate', () => {
      currentTime.value = el.currentTime || 0
      if (Number.isFinite(el.duration) && el.duration > 0) {
        duration.value = el.duration
      }
      synchroniserPositionMediaSession(false)
    })

    el.addEventListener('ended', () => {
      gererFinDePisteNaturelle()
    })

    el.addEventListener('error', () => {
      isLoading.value = false
      isPlaying.value = false
      if (currentTrack.value) {
        showToast('Impossible de lire ce fichier audio.', 'error')
      }
    })

    singletonAudio = el
    installerEcouteursGlobauxEtMediaSession()
    return singletonAudio
  }

  function installerEcouteursGlobauxEtMediaSession() {
    if (typeof document !== 'undefined' && !domCaptureBound) {
      domCaptureBound = true
      // Pause automatique immédiate dès qu'un extrait 20s (salle d'échange, transfert, recherche...) démarre
      document.addEventListener(
        'play',
        (event) => {
          const cible = event.target
          if (cible && cible !== singletonAudio && cible.tagName === 'AUDIO') {
            pauseForPreview()
          }
        },
        true
      )
    }

    if (typeof navigator !== 'undefined' && 'mediaSession' in navigator && !mediaSessionInitialized) {
      mediaSessionInitialized = true
      const actions = [
        ['play', () => resume()],
        ['pause', () => pause()],
        ['previoustrack', () => playPrevious()],
        ['nexttrack', () => playNext(true)],
        ['seekbackward', (details) => seekBy(-(details?.seekOffset || 10))],
        ['seekforward', (details) => seekBy(details?.seekOffset || 10)],
        [
          'seekto',
          (details) => {
            if (details && typeof details.seekTime === 'number') {
              seekTo(details.seekTime)
            }
          },
        ],
      ]
      for (const [nomAction, handler] of actions) {
        try {
          navigator.mediaSession.setActionHandler(nomAction, handler)
        } catch (e) {
          // Certaines actions avancées ne sont pas supportées sur tous les systèmes automobiles
        }
      }
    }
  }

  function synchroniserMetadonneesMediaSession() {
    if (typeof navigator === 'undefined' || !('mediaSession' in navigator) || !currentTrack.value) {
      return
    }
    try {
      const piste = currentTrack.value
      const artiste = piste.artiste_certifie_pseudo
        ? `${piste.artiste_certifie_pseudo} (Original Certifié)`
        : 'TrackDeck'
      navigator.mediaSession.metadata = new MediaMetadata({
        title: nettoyerTitrePiste(piste.nom_fichier),
        artist: artiste,
        album: contextLabel.value || 'Ma Bibliothèque',
      })
      synchroniserEtatMediaSession()
    } catch (e) {
      // Ignorer si MediaMetadata indisponible
    }
  }

  function synchroniserEtatMediaSession() {
    if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return
    try {
      navigator.mediaSession.playbackState = isPlaying.value ? 'playing' : 'paused'
    } catch (e) {
      // Ignorer
    }
  }

  function synchroniserPositionMediaSession(forcer = false) {
    if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return
    const maintenant = Date.now()
    if (!forcer && maintenant - lastPositionSyncMs < 1000) return
    lastPositionSyncMs = maintenant

    try {
      if (
        typeof navigator.mediaSession.setPositionState === 'function' &&
        Number.isFinite(duration.value) &&
        duration.value > 0
      ) {
        const pos = Math.min(duration.value, Math.max(0, currentTime.value || 0))
        navigator.mediaSession.setPositionState({
          duration: duration.value,
          playbackRate: 1,
          position: pos,
        })
      }
    } catch (e) {
      // Ignorer
    }
  }

  async function chargerEtLireObjetPiste(piste, depuisFilePrioritaire = false, enregistrerHistorique = true) {
    if (!piste) return
    const token = localStorage.getItem('token')
    if (!token) {
      showToast('Connectez-vous pour écouter votre bibliothèque.', 'warning')
      return
    }

    const el = obtenirAudioElement()
    if (!el) return

    if (enregistrerHistorique && currentTrack.value && currentTrack.value.id !== piste.id) {
      historyStack.value.push(currentTrack.value)
      if (historyStack.value.length > 50) {
        historyStack.value.shift()
      }
    }

    currentTrack.value = { ...piste }
    isCurrentFromUpNext.value = depuisFilePrioritaire
    if (!depuisFilePrioritaire) {
      lastContextTrackId.value = piste.id
    }

    currentTime.value = 0
    duration.value = 0
    isLoading.value = true

    const mediaToken = await obtenirJetonMedia('biblio', piste.id, token)
    if (!mediaToken) {
      isPlaying.value = false
      isLoading.value = false
      showToast("Session expirée ou accès refusé à la piste.", 'warning')
      return
    }

    el.src = `/api/bibliotheque/ecouter/${piste.id}?mt=${encodeURIComponent(mediaToken)}`
    synchroniserMetadonneesMediaSession()

    try {
      await el.play()
      isPlaying.value = true
    } catch (err) {
      isPlaying.value = false
      isLoading.value = false
    }
  }

  function playTrackFromContext(piste, listePistes = [], idContexte = 'all', libelleContexte = 'Toutes mes musiques') {
    if (!piste) return

    if (Array.isArray(listePistes) && listePistes.length > 0) {
      contextTracks.value = listePistes.map((p) => ({ ...p }))
    } else if (contextTracks.value.length === 0) {
      contextTracks.value = [{ ...piste }]
    }

    contextId.value = idContexte
    contextLabel.value = libelleContexte || 'Toutes mes musiques'

    if (shuffle.value) {
      regenererOrdreAleatoire(piste.id)
    }

    // Si on clique sur le titre déjà chargé, on bascule simplement lecture/pause
    if (currentTrack.value && currentTrack.value.id === piste.id && singletonAudio && singletonAudio.src) {
      togglePlay()
      return
    }

    chargerEtLireObjetPiste(piste, false, true)
  }

  function playEntireContext(listePistes = [], idContexte = 'all', libelleContexte = 'Toutes mes musiques', enAleatoire = false) {
    if (!Array.isArray(listePistes) || listePistes.length === 0) {
      showToast('Aucune piste à écouter dans cette sélection.', 'info')
      return
    }
    contextTracks.value = listePistes.map((p) => ({ ...p }))
    contextId.value = idContexte
    contextLabel.value = libelleContexte || 'Toutes mes musiques'
    shuffle.value = !!enAleatoire

    if (shuffle.value) {
      regenererOrdreAleatoire(null)
      const premiereId = shuffledIds.value[0]
      const premiere = contextTracks.value.find((p) => p.id === premiereId) || contextTracks.value[0]
      chargerEtLireObjetPiste(premiere, false, true)
    } else {
      chargerEtLireObjetPiste(contextTracks.value[0], false, true)
    }
  }

  function addToUpNext(piste) {
    if (!piste) return

    // Si aucune lecture n'est ouverte, on lance directement le morceau
    if (!currentTrack.value) {
      playTrackFromContext(piste, [piste], 'all', 'Toutes mes musiques')
      showToast(`Lecture lancée : ${nettoyerTitrePiste(piste.nom_fichier)}`, 'success', 2400)
      return
    }

    // Place le morceau tout en haut de la file d'attente pour qu'il passe juste après le titre en cours
    const dejaIdx = upNextQueue.value.findIndex((item) => item.id === piste.id)
    if (dejaIdx !== -1) {
      upNextQueue.value.splice(dejaIdx, 1)
    }
    upNextQueue.value.unshift({ ...piste })
    showToast(`Jouera juste après : ${nettoyerTitrePiste(piste.nom_fichier)}`, 'success', 2400)
  }

  function removeFromUpNext(index) {
    if (index >= 0 && index < upNextQueue.value.length) {
      upNextQueue.value.splice(index, 1)
    }
  }

  function clearUpNext() {
    upNextQueue.value = []
  }

  function togglePlay() {
    const el = obtenirAudioElement()
    if (!el || !currentTrack.value) return
    if (el.paused) {
      resume()
    } else {
      pause()
    }
  }

  async function resume() {
    const el = obtenirAudioElement()
    if (!el || !currentTrack.value) return
    try {
      await el.play()
      isPlaying.value = true
    } catch (e) {
      isPlaying.value = false
    }
  }

  function pause() {
    if (!singletonAudio) return
    singletonAudio.pause()
    isPlaying.value = false
  }

  function pauseForPreview() {
    if (singletonAudio && !singletonAudio.paused) {
      singletonAudio.pause()
      isPlaying.value = false
    }
  }

  function seekTo(secondes) {
    const el = obtenirAudioElement()
    if (!el || !currentTrack.value) return
    const maxDuree = Number.isFinite(el.duration) && el.duration > 0 ? el.duration : duration.value
    const cible = Math.max(0, Math.min(maxDuree || 0, Number(secondes) || 0))
    el.currentTime = cible
    currentTime.value = cible
    synchroniserPositionMediaSession(true)
  }

  function seekBy(deltaSecondes) {
    seekTo((currentTime.value || 0) + deltaSecondes)
  }

  function toggleShuffle() {
    shuffle.value = !shuffle.value
    if (shuffle.value) {
      regenererOrdreAleatoire(lastContextTrackId.value || currentTrack.value?.id || null)
    }
  }

  function cycleRepeatMode() {
    if (repeatMode.value === 'off') {
      repeatMode.value = 'all'
    } else if (repeatMode.value === 'all') {
      repeatMode.value = 'one'
    } else {
      repeatMode.value = 'off'
    }
  }

  function gererFinDePisteNaturelle() {
    if (repeatMode.value === 'one' && currentTrack.value) {
      const el = obtenirAudioElement()
      if (el) {
        el.currentTime = 0
        el.play().catch(() => {
          isPlaying.value = false
        })
      }
      return
    }
    playNext(false)
  }

  function playNext(actionManuelle = true) {
    // 1. Priorité absolue à la file « À la suite » sans casser la position dans le dossier actuel
    if (upNextQueue.value.length > 0) {
      const suivantePrioritaire = upNextQueue.value.shift()
      chargerEtLireObjetPiste(suivantePrioritaire, true, true)
      return
    }

    // 2. Reprise fluide dans le dossier actuel juste après le dernier morceau du dossier joué
    const liste = orderedContextTracks.value
    if (liste.length === 0) {
      if (currentTrack.value && repeatMode.value === 'all') {
        seekTo(0)
        resume()
      } else {
        isPlaying.value = false
      }
      return
    }

    const repereId = lastContextTrackId.value || currentTrack.value?.id
    const idx = liste.findIndex((t) => t.id === repereId)

    if (idx === -1) {
      chargerEtLireObjetPiste(liste[0], false, true)
      return
    }

    if (idx + 1 < liste.length) {
      chargerEtLireObjetPiste(liste[idx + 1], false, true)
      return
    }

    // Fin du dossier / de la bibliothèque atteinte
    if (repeatMode.value === 'all' || actionManuelle) {
      if (shuffle.value && liste.length > 1) {
        regenererOrdreAleatoire(null)
        const nvListe = orderedContextTracks.value
        chargerEtLireObjetPiste(nvListe[0], false, true)
      } else {
        chargerEtLireObjetPiste(liste[0], false, true)
      }
    } else {
      isPlaying.value = false
      seekTo(0)
      pause()
    }
  }

  function playPrevious() {
    if (currentTime.value > 3.5) {
      seekTo(0)
      return
    }

    if (historyStack.value.length > 0) {
      const precedente = historyStack.value.pop()
      if (precedente) {
        chargerEtLireObjetPiste(precedente, false, false)
        return
      }
    }

    const liste = orderedContextTracks.value
    if (liste.length === 0) {
      seekTo(0)
      return
    }

    const repereId = lastContextTrackId.value || currentTrack.value?.id
    const idx = liste.findIndex((t) => t.id === repereId)
    if (idx > 0) {
      chargerEtLireObjetPiste(liste[idx - 1], false, false)
    } else if (repeatMode.value === 'all' && liste.length > 1) {
      chargerEtLireObjetPiste(liste[liste.length - 1], false, false)
    } else {
      seekTo(0)
    }
  }

  function syncUpdatedTracksMetadata(pistesFraiches = []) {
    if (!Array.isArray(pistesFraiches) || pistesFraiches.length === 0) return
    const mapFraiches = new Map(pistesFraiches.map((p) => [p.id, p]))
    if (currentTrack.value && mapFraiches.has(currentTrack.value.id)) {
      currentTrack.value = { ...currentTrack.value, ...mapFraiches.get(currentTrack.value.id) }
    }
    contextTracks.value = contextTracks.value.map((p) =>
      mapFraiches.has(p.id) ? { ...p, ...mapFraiches.get(p.id) } : p
    )
    upNextQueue.value = upNextQueue.value.map((p) =>
      mapFraiches.has(p.id) ? { ...p, ...mapFraiches.get(p.id) } : p
    )
  }

  function purgeDeletedTrackIds(idsSupprimes = []) {
    const setSuppr = new Set((idsSupprimes || []).map((x) => Number(x)))
    if (setSuppr.size === 0) return

    contextTracks.value = contextTracks.value.filter((t) => !setSuppr.has(t.id))
    shuffledIds.value = shuffledIds.value.filter((id) => !setSuppr.has(id))
    upNextQueue.value = upNextQueue.value.filter((t) => !setSuppr.has(t.id))
    historyStack.value = historyStack.value.filter((t) => !setSuppr.has(t.id))

    if (currentTrack.value && setSuppr.has(currentTrack.value.id)) {
      if (upNextQueue.value.length > 0 || contextTracks.value.length > 0) {
        playNext(false)
      } else {
        stopAndReset()
      }
    }
  }

  function stopAndReset() {
    if (singletonAudio) {
      singletonAudio.pause()
      singletonAudio.removeAttribute('src')
      singletonAudio.load()
    }
    currentTrack.value = null
    isCurrentFromUpNext.value = false
    upNextQueue.value = []
    historyStack.value = []
    isPlaying.value = false
    isLoading.value = false
    currentTime.value = 0
    duration.value = 0
    drawerOpen.value = false
  }

  return {
    currentTrack,
    isCurrentFromUpNext,
    contextId,
    contextLabel,
    contextTracks,
    orderedContextTracks,
    upNextQueue,
    isPlaying,
    isLoading,
    currentTime,
    duration,
    shuffle,
    repeatMode,
    drawerOpen,
    hasActiveTrack,
    progressPercent,
    openDrawer,
    closeDrawer,
    toggleDrawer,
    playTrackFromContext,
    playEntireContext,
    addToUpNext,
    removeFromUpNext,
    clearUpNext,
    togglePlay,
    resume,
    pause,
    pauseForPreview,
    seekTo,
    seekBy,
    toggleShuffle,
    cycleRepeatMode,
    playNext,
    playPrevious,
    syncUpdatedTracksMetadata,
    purgeDeletedTrackIds,
    stopAndReset,
  }
})
