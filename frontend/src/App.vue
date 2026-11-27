<script setup>
import { RouterView } from 'vue-router'
import GlobalNavBar from './components/GlobalNavBar.vue'
import GlobalFooter from './components/GlobalFooter.vue'
import ToastContainer from './components/ToastContainer.vue'
</script>

<template>
  <GlobalNavBar />
  <RouterView />
  <GlobalFooter />
  <ToastContainer />
</template>
