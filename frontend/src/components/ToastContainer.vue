<script setup>
import { toastState, removeToast, resolveConfirm } from '../utils/toast'
import UiIcon from './UiIcon.vue'

const iconeParType = (type) => {
    if (type === 'success') return 'check'
    if (type === 'error') return 'alert'
    if (type === 'warning') return 'alert'
    return 'waveform'
}
</script>

<template>
    <div class="te-toast-stack" aria-live="polite">
        <TransitionGroup name="te-toast">
            <div
                v-for="t in toastState.toasts"
                :key="t.id"
                class="te-toast-item"
                :class="`te-toast-${t.type}`"
            >
                <span class="te-toast-icon" :class="`icon-tone-${t.type}`">
                    <UiIcon :name="iconeParType(t.type)" :size="15" />
                </span>
                <span class="te-toast-msg">{{ t.message }}</span>
                <button type="button" class="te-toast-close" @click="removeToast(t.id)" aria-label="Fermer">
                    <UiIcon name="x" :size="14" />
                </button>
            </div>
        </TransitionGroup>
    </div>

    <div v-if="toastState.confirmDialog.visible" class="te-confirm-overlay" @click="resolveConfirm(false)">
        <div class="te-confirm-box" @click.stop>
            <div class="te-confirm-header">
                <span class="te-confirm-badge" :class="toastState.confirmDialog.danger ? 'is-danger' : 'is-neutral'">
                    <UiIcon :name="toastState.confirmDialog.danger ? 'trash' : 'shield'" :size="17" />
                </span>
                <h3>{{ toastState.confirmDialog.title }}</h3>
            </div>
            <p class="te-confirm-text">{{ toastState.confirmDialog.message }}</p>
            <div class="te-confirm-actions">
                <button type="button" class="btn btn-ghost" @click="resolveConfirm(false)">
                    {{ toastState.confirmDialog.cancelText }}
                </button>
                <button
                    type="button"
                    class="btn"
                    :class="toastState.confirmDialog.danger ? 'te-btn-danger' : 'btn-primary'"
                    @click="resolveConfirm(true)"
                >
                    {{ toastState.confirmDialog.confirmText }}
                </button>
            </div>
        </div>
    </div>
</template>

<style scoped>
.te-toast-stack {
    position: fixed;
    right: 20px;
    bottom: 20px;
    z-index: 10050;
    display: flex;
    flex-direction: column;
    gap: 8px;
    max-width: 370px;
    width: calc(100vw - 40px);
    pointer-events: none;
}

.te-toast-item {
    pointer-events: auto;
    display: flex;
    align-items: center;
    gap: 11px;
    background: var(--bg-surface);
    color: var(--text-primary);
    padding: 13px 15px;
    border-radius: 14px;
    border: 1px solid var(--border-subtle);
    box-shadow: 0 12px 32px rgba(23, 21, 18, 0.14);
    font-size: 0.86rem;
    font-weight: 500;
    line-height: 1.4;
}

.te-toast-icon {
    width: 28px;
    height: 28px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.icon-tone-success {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.icon-tone-error {
    background: var(--accent-danger-soft);
    color: var(--accent-danger);
}

.icon-tone-warning,
.icon-tone-info {
    background: var(--accent-mango-soft);
    color: var(--accent-mango-ink);
}

.te-toast-msg {
    flex: 1;
    word-break: break-word;
}

.te-toast-close {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    padding: 4px;
    display: flex;
    align-items: center;
}

.te-toast-close:hover {
    color: var(--text-primary);
}

.te-toast-enter-active,
.te-toast-leave-active {
    transition: all 0.2s ease;
}

.te-toast-enter-from,
.te-toast-leave-to {
    opacity: 0;
    transform: translateY(10px) scale(0.98);
}

.te-confirm-overlay {
    position: fixed;
    inset: 0;
    background: var(--bg-overlay);
    backdrop-filter: blur(5px);
    -webkit-backdrop-filter: blur(5px);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10060;
    padding: 20px;
}

.te-confirm-box {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 20px;
    padding: 26px;
    max-width: 410px;
    width: 100%;
    box-shadow: 0 24px 60px rgba(23, 21, 18, 0.22);
}

.te-confirm-header {
    display: flex;
    align-items: center;
    gap: 11px;
    margin-bottom: 12px;
}

.te-confirm-header h3 {
    color: var(--text-primary);
    font-size: 1.08rem;
    margin: 0;
}

.te-confirm-badge {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.te-confirm-badge.is-danger {
    background: var(--accent-danger-soft);
    color: var(--accent-danger);
}

.te-confirm-badge.is-neutral {
    background: var(--bg-deep);
    color: var(--text-primary);
}

.te-confirm-text {
    color: var(--text-secondary);
    font-size: 0.9rem;
    line-height: 1.58;
    margin-bottom: 22px;
    white-space: pre-line;
}

.te-confirm-actions {
    display: flex;
    gap: 10px;
    justify-content: flex-end;
}

.te-btn-danger {
    background: var(--accent-danger) !important;
    border-color: var(--accent-danger) !important;
    color: #FFFFFF !important;
}

@media (max-width: 820px) {
    .te-toast-stack {
        right: 12px;
        left: 12px;
        top: 66px;
        bottom: auto;
        width: auto;
        max-width: none;
    }

    .te-toast-enter-from,
    .te-toast-leave-to {
        transform: translateY(-10px) scale(0.98);
    }
}

@media (max-width: 600px) {
    .te-confirm-overlay {
        padding: 0;
        align-items: flex-end;
    }

    .te-confirm-box {
        max-width: 100%;
        border-radius: 22px 22px 0 0;
        border-bottom: none;
        padding: 24px 20px calc(24px + env(safe-area-inset-bottom, 0px)) 20px;
    }

    .te-confirm-actions {
        flex-direction: column-reverse;
    }

    .te-confirm-actions .btn {
        width: 100%;
    }
}
</style>
