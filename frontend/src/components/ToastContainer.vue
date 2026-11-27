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
                    <UiIcon :name="iconeParType(t.type)" :size="16" />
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
                <span class="te-confirm-badge" :class="toastState.confirmDialog.danger ? 'is-danger' : 'is-yellow'">
                    <UiIcon :name="toastState.confirmDialog.danger ? 'trash' : 'shield'" :size="18" />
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
                    :class="toastState.confirmDialog.danger ? 'te-btn-danger' : 'btn-yellow'"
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
    right: 22px;
    bottom: 22px;
    z-index: 10050;
    display: flex;
    flex-direction: column;
    gap: 10px;
    max-width: 390px;
    width: calc(100vw - 44px);
    pointer-events: none;
}

.te-toast-item {
    pointer-events: auto;
    display: flex;
    align-items: center;
    gap: 12px;
    background: #161918;
    color: #f4f6f5;
    padding: 14px 16px;
    border-radius: 14px;
    border: 1px solid rgba(255, 255, 255, 0.1);
    box-shadow: 0 18px 44px rgba(0, 0, 0, 0.58);
    font-size: 0.88rem;
    line-height: 1.45;
}

.te-toast-icon {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.icon-tone-success {
    background: rgba(80, 227, 128, 0.14);
    color: #50E380;
}

.icon-tone-error {
    background: rgba(227, 80, 80, 0.15);
    color: #E35050;
}

.icon-tone-warning,
.icon-tone-info {
    background: rgba(244, 196, 87, 0.14);
    color: #F4C457;
}

.te-toast-msg {
    flex: 1;
    word-break: break-word;
}

.te-toast-close {
    background: none;
    border: none;
    color: #626965;
    cursor: pointer;
    padding: 4px;
    display: flex;
    align-items: center;
}

.te-toast-close:hover {
    color: #f4f6f5;
}

.te-toast-enter-active,
.te-toast-leave-active {
    transition: all 0.22s ease;
}

.te-toast-enter-from,
.te-toast-leave-to {
    opacity: 0;
    transform: translateY(12px) scale(0.98);
}

.te-confirm-overlay {
    position: fixed;
    inset: 0;
    background: rgba(6, 8, 7, 0.82);
    backdrop-filter: blur(6px);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10060;
    padding: 20px;
}

.te-confirm-box {
    background: #161918;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 18px;
    padding: 30px;
    max-width: 430px;
    width: 100%;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
}

.te-confirm-header {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 14px;
}

.te-confirm-header h3 {
    color: #f4f6f5;
    font-size: 1.15rem;
    margin: 0;
}

.te-confirm-badge {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.te-confirm-badge.is-danger {
    background: rgba(227, 80, 80, 0.14);
    color: #E35050;
}

.te-confirm-badge.is-yellow {
    background: rgba(244, 196, 87, 0.14);
    color: #F4C457;
}

.te-confirm-text {
    color: #98a09c;
    font-size: 0.92rem;
    line-height: 1.6;
    margin-bottom: 26px;
    white-space: pre-line;
}

.te-confirm-actions {
    display: flex;
    gap: 12px;
    justify-content: flex-end;
}

.te-btn-danger {
    background: #E35050 !important;
    color: #ffffff !important;
}

@media (max-width: 600px) {
    .te-toast-stack {
        right: 12px;
        left: 12px;
        bottom: 14px;
        width: auto;
        max-width: none;
    }

    .te-confirm-actions {
        flex-direction: column-reverse;
    }

    .te-confirm-actions .btn {
        width: 100%;
    }
}
</style>
