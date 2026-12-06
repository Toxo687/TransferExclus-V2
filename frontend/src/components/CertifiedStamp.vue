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
        :title="`Master original certifié par ${artiste} (empreinte SHA-256 vérifiée)`"
    >
        <span class="certified-seal-icon">
            <UiIcon name="badge-check" :size="compact ? 11 : 12" :stroke-width="2.2" />
        </span>
        <span class="certified-label">Officiel · {{ artiste }}</span>
    </span>
</template>

<style scoped>
.certified-stamp {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 10px 3px 7px;
    border-radius: 999px;
    background: var(--accent-mango-soft);
    border: 1px solid var(--accent-mango-border);
    color: var(--accent-mango-ink);
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.01em;
    line-height: 1.15;
    white-space: nowrap;
}

.certified-stamp.is-compact {
    padding: 2px 8px 2px 6px;
    font-size: 0.68rem;
    gap: 4px;
}

.certified-seal-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: var(--accent-lagoon);
}

.certified-label {
    color: var(--accent-mango-ink);
}
</style>
