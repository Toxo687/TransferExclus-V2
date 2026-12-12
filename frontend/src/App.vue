<script setup>
import { onMounted, watch } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import { usePlayerStore } from './stores/player'
import { chargerConfigSite } from './utils/siteConfig'
import GlobalNavBar from './components/GlobalNavBar.vue'
import GlobalFooter from './components/GlobalFooter.vue'
import MiniPlayerBar from './components/MiniPlayerBar.vue'
import PlayerPanel from './components/PlayerPanel.vue'
import ToastContainer from './components/ToastContainer.vue'

const route = useRoute()
const player = usePlayerStore()

onMounted(() => {
  chargerConfigSite()
})

// Mémorise tout code de parrainage `?ref=CODE` quel que soit le point d'entrée du visiteur
watch(
  () => route.query.ref,
  (val) => {
    if (val && typeof val === 'string' && val.trim()) {
      localStorage.setItem('parrain_code', val.trim().toUpperCase())
    }
  },
  { immediate: true }
)

watch(
  () => route.path,
  () => {
    player.closeDrawer()
  }
)
</script>

<template>
  <GlobalNavBar />
  <RouterView />
  <GlobalFooter />
  <MiniPlayerBar />

  <!-- Tiroir Lecteur plein écran façon Spotify (mobile & accès rapide global) -->
  <div
    v-if="player.drawerOpen"
    class="global-player-drawer-overlay"
    @click="player.closeDrawer()"
  >
    <div class="global-player-drawer-sheet" @click.stop>
      <PlayerPanel mode="drawer" @close="player.closeDrawer()" />
    </div>
  </div>

  <ToastContainer />
</template>

<style scoped>
.global-player-drawer-overlay {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: var(--bg-overlay);
  backdrop-filter: blur(5px);
  -webkit-backdrop-filter: blur(5px);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.global-player-drawer-sheet {
  width: 100%;
  max-width: 520px;
}
</style>
