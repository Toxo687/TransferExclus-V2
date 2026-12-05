<script setup>
import { computed, watch, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePlayerStore, nettoyerTitrePiste, formaterDureeAudio } from '../stores/player'
import UiIcon from './UiIcon.vue'

const player = usePlayerStore()
const route = useRoute()
const router = useRouter()

const estVisible = computed(() => {
  if (!player.hasActiveTrack) return false
  const routesMasquees = ['/lecteur', '/connexion', '/creation-compte', '/mot-de-passe-oublie']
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
  router.push('/lecteur')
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
  <aside v-if="estVisible" class="mini-player-bar" aria-label="Lecteur audio en cours">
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
  background: rgba(14, 23, 31, 0.96);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  border-top: 1px solid rgba(255, 192, 77, 0.18);
  box-shadow: 0 -10px 30px rgba(0, 0, 0, 0.48);
}

.mini-progress-hit {
  width: 100%;
  padding: 3px 0 0 0;
  cursor: pointer;
}

.mini-progress-track {
  width: 100%;
  height: 3px;
  background: rgba(255, 255, 255, 0.08);
  overflow: hidden;
}

.mini-progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #FF6B47 0%, #FFA53B 55%, #15CBB8 100%);
  transition: width 0.15s linear;
}

.mini-player-inner {
  max-width: 1020px;
  height: 56px;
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
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: rgba(255, 140, 66, 0.14);
  border: 1px solid rgba(255, 165, 59, 0.3);
  color: #FFC04D;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: background-color 0.2s ease, color 0.2s ease;
}

.mini-disc-badge.is-spinning {
  background: linear-gradient(135deg, rgba(255, 107, 71, 0.24), rgba(21, 203, 184, 0.2));
  border-color: rgba(21, 203, 184, 0.42);
  color: #15CBB8;
}

.mini-track-meta {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.mini-track-title {
  color: #FAF6F0;
  font-size: 0.85rem;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mini-track-sub {
  color: #9FB2BF;
  font-size: 0.72rem;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mini-dot {
  color: #657B8A;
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
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.04);
  color: #FAF6F0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.mini-ctrl-btn:hover {
  background: rgba(255, 255, 255, 0.1);
}

.mini-close-btn {
  color: #9FB2BF;
  border-color: transparent;
  background: transparent;
}

.mini-close-btn:hover {
  color: #FF7A7E;
  background: rgba(255, 90, 95, 0.1);
}

.mini-play-btn {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: none;
  background: linear-gradient(135deg, #FF6B47 0%, #FFA53B 100%);
  color: #FFFFFF;
  box-shadow: 0 4px 12px rgba(255, 107, 71, 0.32);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: transform 0.12s ease;
}

.mini-play-btn:active {
  transform: scale(0.94);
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
