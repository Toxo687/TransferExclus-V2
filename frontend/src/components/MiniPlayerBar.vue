<script setup>
import { computed, watch, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePlayerStore, nettoyerTitrePiste, formaterDureeAudio } from '../stores/player'
import UiIcon from './UiIcon.vue'

const player = usePlayerStore()
const route = useRoute()
const router = useRouter()

const estVisible = computed(() => {
  if (!player.hasActiveTrack || player.drawerOpen) return false
  const routesMasquees = ['/connexion', '/creation-compte', '/mot-de-passe-oublie']
  return !routesMasquees.includes(route.path)
})

watch(
  estVisible,
  (actif) => {
    if (typeof document !== 'undefined') {
      document.body.classList.toggle('has-mini-player', !!actif)
    }
  },
  { immediate: true }
)

onUnmounted(() => {
  if (typeof document !== 'undefined') {
    document.body.classList.remove('has-mini-player')
  }
})

const allerAuLecteur = () => {
  player.openDrawer()
}

const cliquerBarreProgression = (event) => {
  if (!player.duration || player.duration <= 0) return
  const rect = event.currentTarget.getBoundingClientRect()
  if (!rect.width) return
  const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
  player.seekTo(ratio * player.duration)
}
</script>

<template>
  <aside
    v-if="estVisible"
    class="mini-player-bar"
    :class="{ 'hide-desktop-biblio': route.path === '/bibliotheque' }"
    aria-label="Lecteur audio en cours"
  >
    <!-- Fine barre de progression interactive en haut -->
    <div
      class="mini-progress-hit"
      @click.stop="cliquerBarreProgression"
      role="slider"
      :aria-valuenow="Math.round(player.currentTime)"
      :aria-valuemax="Math.round(player.duration || 0)"
      aria-label="Progression du morceau"
    >
      <div class="mini-progress-track">
        <div class="mini-progress-fill" :style="{ width: `${player.progressPercent}%` }"></div>
      </div>
    </div>

    <div class="mini-player-inner">
      <!-- Zone titre cliquable vers l'onglet Lecteur -->
      <button type="button" class="mini-track-trigger" @click="allerAuLecteur">
        <span class="mini-disc-badge" :class="{ 'is-spinning': player.isPlaying }">
          <UiIcon name="headphones" :size="16" />
        </span>
        <span class="mini-track-meta">
          <span class="mini-track-title">
            {{ nettoyerTitrePiste(player.currentTrack?.nom_fichier) }}
          </span>
          <span class="mini-track-sub">
            <span>{{ player.isCurrentFromUpNext ? 'À la suite' : player.contextLabel }}</span>
            <span class="mini-dot">·</span>
            <span class="mono">{{ formaterDureeAudio(player.currentTime) }} / {{ formaterDureeAudio(player.duration) }}</span>
          </span>
        </span>
      </button>

      <!-- Commandes rapides -->
      <div class="mini-player-controls">
        <button
          type="button"
          class="mini-ctrl-btn hide-xs"
          @click.stop="player.playPrevious()"
          title="Piste précédente"
          aria-label="Piste précédente"
        >
          <UiIcon name="skip-back" :size="15" />
        </button>

        <button
          type="button"
          class="mini-play-btn"
          @click.stop="player.togglePlay()"
          :aria-label="player.isPlaying ? 'Mettre en pause' : 'Reprendre la lecture'"
        >
          <UiIcon :name="player.isPlaying ? 'pause' : 'play'" :size="15" />
        </button>

        <button
          type="button"
          class="mini-ctrl-btn"
          @click.stop="player.playNext(true)"
          title="Piste suivante"
          aria-label="Piste suivante"
        >
          <UiIcon name="skip-forward" :size="15" />
        </button>

        <button
          type="button"
          class="mini-close-btn"
          @click.stop="player.stopAndReset()"
          title="Fermer le lecteur"
          aria-label="Fermer le lecteur"
        >
          <UiIcon name="x" :size="14" />
        </button>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.mini-player-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 915;
  background: var(--bg-mini-player);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-top: 1px solid var(--border-subtle);
  box-shadow: 0 -6px 24px rgba(23, 21, 18, 0.07);
}

.mini-progress-hit {
  width: 100%;
  padding: 2px 0 0 0;
  cursor: pointer;
}

.mini-progress-track {
  width: 100%;
  height: 3px;
  background: var(--bg-surface-elevated);
  overflow: hidden;
}

.mini-progress-fill {
  height: 100%;
  background: var(--accent-coral);
  transition: width 0.15s linear;
}

.mini-player-inner {
  max-width: 1020px;
  height: 58px;
  margin: 0 auto;
  padding: 0 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.mini-track-trigger {
  flex: 1;
  min-width: 0;
  background: none;
  border: none;
  padding: 4px 0;
  display: flex;
  align-items: center;
  gap: 11px;
  text-align: left;
  cursor: pointer;
  color: inherit;
  font-family: inherit;
}

.mini-disc-badge {
  width: 38px;
  height: 38px;
  border-radius: 11px;
  background: var(--accent-coral-soft);
  border: 1px solid var(--accent-coral-border);
  color: var(--accent-coral);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: background-color 0.2s ease, color 0.2s ease, border-color 0.2s ease;
}

.mini-disc-badge.is-spinning {
  background: var(--accent-lagoon-soft);
  border-color: var(--accent-lagoon-border);
  color: var(--accent-lagoon);
}

.mini-track-meta {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.mini-track-title {
  color: var(--text-primary);
  font-size: 0.86rem;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mini-track-sub {
  color: var(--text-muted);
  font-size: 0.73rem;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mini-dot {
  color: var(--border-strong);
}

.mini-player-controls {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.mini-ctrl-btn,
.mini-close-btn {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-deep);
  color: var(--text-primary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.mini-ctrl-btn:hover {
  background: var(--bg-surface-elevated);
}

.mini-close-btn {
  color: var(--text-muted);
  border-color: transparent;
  background: transparent;
}

.mini-close-btn:hover {
  color: var(--accent-danger);
  background: var(--accent-danger-soft);
}

.mini-play-btn {
  width: 38px;
  height: 38px;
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

.mini-play-btn:hover {
  background: var(--accent-coral-hover);
}

.mini-play-btn:active {
  transform: scale(0.94);
}

@media (min-width: 1040px) {
  .mini-player-bar.hide-desktop-biblio {
    display: none;
  }
}

@media (max-width: 820px) {
  .mini-player-bar {
    bottom: calc(var(--mobile-nav-h) + env(safe-area-inset-bottom, 0px));
  }

  .mini-player-inner {
    height: 54px;
    padding: 0 12px;
    gap: 8px;
  }
}

@media (max-width: 390px) {
  .hide-xs {
    display: none;
  }
}
</style>
