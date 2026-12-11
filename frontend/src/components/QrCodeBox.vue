<script setup>
import { computed } from 'vue'
import { genererMatriceQr } from '../utils/qrcode'

const props = defineProps({
  value: {
    type: String,
    required: true,
  },
  size: {
    type: Number,
    default: 220,
  },
})

const quietZone = 4

const qrData = computed(() => {
  const mat = genererMatriceQr(props.value || '')
  const n = mat.length
  const paths = []
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      if (mat[r][c]) {
        paths.push(`M${c + quietZone},${r + quietZone}h1v1h-1z`)
      }
    }
  }
  return {
    viewBoxSize: n + quietZone * 2,
    pathD: paths.join(''),
  }
})
</script>

<template>
  <svg
    :width="size"
    :height="size"
    :viewBox="`0 0 ${qrData.viewBoxSize} ${qrData.viewBoxSize}`"
    shape-rendering="crispEdges"
    role="img"
    aria-label="QR Code"
    style="display: block; background: #FFFFFF;"
  >
    <rect width="100%" height="100%" fill="#FFFFFF" />
    <path :d="qrData.pathD" fill="#171512" />
  </svg>
</template>
