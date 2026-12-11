<script setup>
import { computed, ref } from 'vue'
import { usePlayerStore, nettoyerTitrePiste, formaterDureeAudio } from '../stores/player'
import { sanitiserUrlExterne } from '../utils/safeUrl'
import UiIcon from './UiIcon.vue'
import CertifiedStamp from './CertifiedStamp.vue'

const props = defineProps({
  mode: {
    type: String,
    default: 'panel', // 'panel' (colonne droite desktop) | 'drawer' (tiroir plein écran mobile)
  },
})

const emit = defineEmits(['close'])

const player = usePlayerStore()
const estPremium = computed(() => localStorage.getItem('est_premium') === 'true')
const ongletFile = ref('suivre') // 'suivre' | 'contexte'

const pistesSuivantesContexte = computed(() => {
  const ordered = player.orderedContextTracks || []
  if (!player.currentTrack || ordered.length === 0) return ordered.slice(0, 18)
  const idx = ordered.findIndex((t) => t.id === player.currentTrack.id)
  if (idx < 0) return ordered.slice(0, 18)
  const apres = ordered.slice(idx + 1)
  if (player.repeatMode === 'all') {
    return [...apres, ...ordered.slice(0, idx)].slice(0, 20)
  }
  return apres.slice(0, 20)
})

const titreActif = computed(() =>
  player.currentTrack ? nettoyerTitrePiste(player.currentTrack.nom_fichier) : 'Aucune lecture en cours'
)

const labelRepeter = computed(() => {
  if (player.repeatMode === 'one') return 'Répéter le titre'
  if (player.repeatMode === 'all') return 'Répéter la liste'
  return 'Répétition désactivée'
})

const surSeek = (event) => {
  const val = parseFloat(event.target.value)
  if (Number.isFinite(val)) {
    player.seekTo(val)
  }
}

const lancerDepuisContexte = (piste) => {
  player.playTrackFromContext(
    piste,
    player.contextTracks,
    player.contextId,
    player.contextLabel
  )
}
</script>

<template>
  <div class="unified-player" :class="`mode-${mode}`">
    <!-- En-tête tiroir (mobile) ou panneau (desktop) -->
    <div class="up-header">
      <div class="up-header-left">
        <span class="up-eyebrow">
          <UiIcon name="headphones" :size="13" />
          <span>Lecteur</span>
        </span>
        <span class="up-context-pill" :title="player.contextLabel">
          {{ player.isCurrentFromUpNext ? 'À la suite' : (player.contextLabel || 'Bibliothèque') }}
        </span>
      </div>

      <button
        v-if="mode === 'drawer'"
        type="button"
        class="up-close-btn"
        @click="emit('close')"
        aria-label="Réduire le lecteur"
      >
        <UiIcon name="x" :size="17" />
      </button>
    </div>

    <!-- Carte morceau en cours -->
    <div v-if="player.hasActiveTrack" class="up-stage">
      <div class="up-artwork" :class="{ 'is-playing': player.isPlaying }">
        <div class="up-artwork-inner">
          <UiIcon :name="player.isPlaying ? 'waveform' : 'disc'" :size="mode === 'drawer' ? 42 : 34" />
        </div>
      </div>

      <div class="up-meta">
        <h3 class="up-title" :title="titreActif">{{ titreActif }}</h3>

        <div class="up-badges">
          <CertifiedStamp
            v-if="player.currentTrack?.artiste_certifie_pseudo"
            :artiste="player.currentTrack.artiste_certifie_pseudo"
            compact
          />
          <span v-if="player.currentTrack?.verrouille_par_artiste" class="up-lock-pill">
            <UiIcon name="lock" :size="11" />
            <span>Écoute seule</span>
          </span>
          <a
            v-if="estPremium && player.currentTrack?.youtube_detecte && sanitiserUrlExterne(player.currentTrack?.youtube_url)"
            :href="sanitiserUrlExterne(player.currentTrack.youtube_url)"
            target="_blank"
            rel="noopener noreferrer"
            class="up-yt-pill"
          >
            <UiIcon name="youtube-play" :size="11" />
            <span>Dispo sur YouTube</span>
          </a>
        </div>
      </div>

      <!-- Barre de progression -->
      <div class="up-progress">
        <input
          type="range"
          min="0"
          :max="player.duration || 1"
          step="0.2"
          :value="player.currentTime"
          @input="surSeek"
          class="up-slider"
          aria-label="Position dans le morceau"
        />
        <div class="up-times mono">
          <span>{{ formaterDureeAudio(player.currentTime) }}</span>
          <span>{{ formaterDureeAudio(player.duration) }}</span>
        </div>
      </div>

      <!-- Contrôles principaux -->
      <div class="up-controls">
        <button
          type="button"
          class="up-icon-btn"
          :class="{ 'is-active': player.shuffle }"
          @click="player.toggleShuffle()"
          title="Lecture aléatoire"
          aria-label="Lecture aléatoire"
        >
          <UiIcon name="shuffle" :size="16" />
        </button>

        <button
          type="button"
          class="up-icon-btn"
          @click="player.playPrevious()"
          title="Précédent"
          aria-label="Précédent"
        >
          <UiIcon name="skip-back" :size="18" />
        </button>

        <button
          type="button"
          class="up-play-main"
          @click="player.togglePlay()"
          :aria-label="player.isPlaying ? 'Mettre en pause' : 'Lire'"
        >
          <UiIcon :name="player.isPlaying ? 'pause' : 'play'" :size="22" />
        </button>

        <button
          type="button"
          class="up-icon-btn"
          @click="player.playNext(true)"
          title="Suivant"
          aria-label="Suivant"
        >
          <UiIcon name="skip-forward" :size="18" />
        </button>

        <button
          type="button"
          class="up-icon-btn"
          :class="{ 'is-active': player.repeatMode !== 'off' }"
          @click="player.cycleRepeatMode()"
          :title="labelRepeter"
          :aria-label="labelRepeter"
        >
          <UiIcon name="repeat" :size="16" />
          <span v-if="player.repeatMode === 'one'" class="up-repeat-one">1</span>
        </button>
      </div>
    </div>

    <!-- État vide quand aucun morceau n'est lancé -->
    <div v-else class="up-empty">
      <div class="up-empty-icon">
        <UiIcon name="headphones" :size="26" />
      </div>
      <strong>Prêt pour l'écoute</strong>
      <p>Appuyez sur un morceau de votre bibliothèque pour lancer le lecteur.</p>
    </div>

    <!-- File d'attente intégrée -->
    <div class="up-queue-section">
      <div class="up-queue-tabs">
        <button
          type="button"
          class="up-q-tab"
          :class="{ 'is-active': ongletFile === 'suivre' }"
          @click="ongletFile = 'suivre'"
        >
          À suivre ({{ player.upNextQueue.length }})
        </button>
        <button
          type="button"
          class="up-q-tab"
          :class="{ 'is-active': ongletFile === 'contexte' }"
          @click="ongletFile = 'contexte'"
        >
          Ensuite ({{ pistesSuivantesContexte.length }})
        </button>
        <button
          v-if="ongletFile === 'suivre' && player.upNextQueue.length > 0"
          type="button"
          class="up-clear-btn"
          @click="player.clearUpNext()"
        >
          Vider
        </button>
      </div>

      <div class="up-queue-list">
        <template v-if="ongletFile === 'suivre'">
          <div v-if="player.upNextQueue.length === 0" class="up-queue-empty">
            Utilisez « ··· → Ajouter à la suite » sur n'importe quel titre.
          </div>
          <div
            v-else
            v-for="(item, idx) in player.upNextQueue"
            :key="`${item.id}-${idx}`"
            class="up-queue-row"
          >
            <span class="up-q-idx mono">{{ idx + 1 }}</span>
            <span class="up-q-name">{{ nettoyerTitrePiste(item.nom_fichier) }}</span>
            <button
              type="button"
              class="up-q-remove"
              @click="player.removeFromUpNext(idx)"
              aria-label="Retirer de la file"
            >
              <UiIcon name="x" :size="13" />
            </button>
          </div>
        </template>

        <template v-else>
          <div v-if="pistesSuivantesContexte.length === 0" class="up-queue-empty">
            Fin de la sélection courante.
          </div>
          <button
            v-else
            v-for="(item, idx) in pistesSuivantesContexte"
            :key="item.id"
            type="button"
            class="up-queue-row is-clickable"
            @click="lancerDepuisContexte(item)"
          >
            <span class="up-q-idx mono">{{ idx + 1 }}</span>
            <span class="up-q-name">{{ nettoyerTitrePiste(item.nom_fichier) }}</span>
            <UiIcon name="play" :size="12" style="color: var(--text-muted); flex-shrink: 0;" />
          </button>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.unified-player {
  display: flex;
  flex-direction: column;
  gap: 16px;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: 20px;
  padding: 18px;
  box-shadow: var(--shadow-card);
}

.unified-player.mode-drawer {
  border-radius: 24px 24px 0 0;
  border-bottom: none;
  max-height: 92dvh;
  overflow-y: auto;
  padding: 18px 20px calc(24px + env(safe-area-inset-bottom, 0px)) 20px;
  box-shadow: var(--shadow-dropdown);
}

.up-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.up-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.up-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.74rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--accent-coral);
  flex-shrink: 0;
}

.up-context-pill {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--text-secondary);
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  border-radius: 999px;
  padding: 2px 9px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.up-close-btn {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-subtle);
  color: var(--text-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.up-stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}

.up-artwork {
  width: 100%;
  max-width: 210px;
  aspect-ratio: 1;
  border-radius: 18px;
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--accent-coral);
  transition: border-color 0.2s ease, background-color 0.2s ease;
}

.mode-panel .up-artwork {
  max-width: 152px;
}

.up-artwork.is-playing {
  background: var(--accent-coral-soft);
  border-color: var(--accent-coral-border);
}

.up-artwork-inner {
  width: 72px;
  height: 72px;
  border-radius: 50%;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: center;
}

.up-meta {
  width: 100%;
  text-align: center;
}

.up-title {
  font-size: 1.02rem;
  font-weight: 800;
  color: var(--text-primary);
  margin: 0 0 6px 0;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.up-badges {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 6px;
}

.up-lock-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--accent-mango-soft);
  border: 1px solid var(--accent-mango-border);
  color: var(--accent-mango-ink);
  font-size: 0.7rem;
  font-weight: 700;
}

.up-yt-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--accent-danger-soft);
  border: 1px solid var(--accent-danger-border);
  color: var(--accent-danger-ink);
  font-size: 0.7rem;
  font-weight: 700;
  text-decoration: none;
}

.up-progress {
  width: 100%;
}

.up-slider {
  width: 100%;
  accent-color: var(--accent-coral);
  cursor: pointer;
}

.up-times {
  display: flex;
  justify-content: space-between;
  font-size: 0.73rem;
  color: var(--text-muted);
  margin-top: 2px;
}

.up-controls {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}

.up-icon-btn {
  position: relative;
  width: 38px;
  height: 38px;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.up-icon-btn:hover {
  color: var(--text-primary);
  background: var(--bg-surface-elevated);
}

.up-icon-btn.is-active {
  color: var(--accent-coral);
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-soft);
}

.up-repeat-one {
  position: absolute;
  bottom: 2px;
  right: 4px;
  font-size: 0.6rem;
  font-weight: 800;
}

.up-play-main {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  border: none;
  background: var(--accent-coral);
  color: #FFFFFF;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 0.15s ease, transform 0.12s ease;
}

.up-play-main:hover {
  background: var(--accent-coral-hover);
}

.up-play-main:active {
  transform: scale(0.95);
}

.up-empty {
  text-align: center;
  padding: 26px 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.up-empty-icon {
  width: 54px;
  height: 54px;
  border-radius: 16px;
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  color: var(--text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
}

.up-empty strong {
  color: var(--text-primary);
  font-size: 0.94rem;
}

.up-empty p {
  font-size: 0.81rem;
  color: var(--text-muted);
  margin: 0;
  max-width: 240px;
}

.up-queue-section {
  border-top: 1px solid var(--border-subtle);
  padding-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.up-queue-tabs {
  display: flex;
  align-items: center;
  gap: 6px;
}

.up-q-tab {
  border: 1px solid var(--border-subtle);
  background: var(--bg-subtle);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 0.75rem;
  font-weight: 700;
  padding: 5px 10px;
  border-radius: 9px;
  cursor: pointer;
}

.up-q-tab.is-active {
  background: var(--text-primary);
  color: var(--bg-deep);
  border-color: var(--text-primary);
}

.up-clear-btn {
  margin-left: auto;
  border: none;
  background: none;
  color: var(--accent-danger-ink);
  font-family: inherit;
  font-size: 0.74rem;
  font-weight: 700;
  cursor: pointer;
}

.up-queue-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 210px;
  overflow-y: auto;
}

.up-queue-empty {
  font-size: 0.78rem;
  color: var(--text-muted);
  padding: 10px 4px;
}

.up-queue-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 8px;
  border-radius: 9px;
  background: var(--bg-subtle);
  border: 1px solid transparent;
  width: 100%;
  text-align: left;
  font-family: inherit;
  color: var(--text-primary);
}

.up-queue-row.is-clickable {
  cursor: pointer;
}

.up-queue-row.is-clickable:hover {
  border-color: var(--border-strong);
  background: var(--bg-surface-elevated);
}

.up-q-idx {
  font-size: 0.72rem;
  color: var(--text-muted);
  width: 18px;
  flex-shrink: 0;
}

.up-q-name {
  flex: 1;
  min-width: 0;
  font-size: 0.81rem;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.up-q-remove {
  width: 24px;
  height: 24px;
  border-radius: 7px;
  border: none;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.up-q-remove:hover {
  color: var(--accent-danger);
  background: var(--accent-danger-soft);
}
</style>
