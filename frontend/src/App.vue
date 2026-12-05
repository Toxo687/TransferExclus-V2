<script setup>
import { watch } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import GlobalNavBar from './components/GlobalNavBar.vue'
import GlobalFooter from './components/GlobalFooter.vue'
import MiniPlayerBar from './components/MiniPlayerBar.vue'
import ToastContainer from './components/ToastContainer.vue'

const route = useRoute()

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
</script>

<template>
  <GlobalNavBar />
  <RouterView />
  <GlobalFooter />
  <MiniPlayerBar />
  <ToastContainer />
</template>
