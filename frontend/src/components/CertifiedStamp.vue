<script setup>
import UiIcon from './UiIcon.vue'

defineProps({
    artiste: {
        type: String,
        default: ''
    },
    compact: {
        type: Boolean,
        default: false
    }
})
</script>

<template>
    <span
        v-if="artiste"
        class="certified-stamp"
        :class="{ 'is-compact': compact }"
        :title="`Fichier studio original certifié par ${artiste} (empreinte SHA-256 vérifiée)`"
    >
        <span class="certified-seal-icon">
            <UiIcon name="badge-check" :size="compact ? 12 : 13" :stroke-width="2.1" />
        </span>
        <span class="certified-label">Officiel — {{ artiste }}</span>
    </span>
</template>

<style scoped>
.certified-stamp {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px 4px 8px;
    border-radius: 999px;
    background: linear-gradient(135deg, rgba(244, 196, 87, 0.16), rgba(80, 227, 128, 0.1));
    border: 1px solid rgba(244, 196, 87, 0.42);
    color: #F4C457;
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.01em;
    line-height: 1.1;
    white-space: nowrap;
    box-shadow: 0 2px 10px rgba(244, 196, 87, 0.08);
}

.certified-stamp.is-compact {
    padding: 3px 8px 3px 6px;
    font-size: 0.7rem;
    gap: 5px;
}

.certified-seal-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: #50E380;
}

.certified-label {
    color: #f7db91;
}
</style>
