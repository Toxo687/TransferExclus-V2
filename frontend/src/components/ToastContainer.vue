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
    background: rgba(18, 29, 38, 0.95);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    color: #FAF6F0;
    padding: 12px 14px;
    border-radius: 13px;
    border: 1px solid rgba(255, 244, 230, 0.12);
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.55);
    font-size: 0.85rem;
    line-height: 1.4;
}

.te-toast-icon {
    width: 26px;
    height: 26px;
    border-radius: 7px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.icon-tone-success {
    background: rgba(21, 203, 184, 0.16);
    color: #15CBB8;
}

.icon-tone-error {
    background: rgba(255, 90, 95, 0.16);
    color: #FF7A7E;
}

.icon-tone-warning,
.icon-tone-info {
    background: rgba(255, 165, 59, 0.16);
    color: #FFC04D;
}

.te-toast-msg {
    flex: 1;
    word-break: break-word;
}

.te-toast-close {
    background: none;
    border: none;
    color: #657B8A;
    cursor: pointer;
    padding: 4px;
    display: flex;
    align-items: center;
}

.te-toast-close:hover {
    color: #FAF6F0;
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
    background: rgba(0, 0, 0, 0.76);
    backdrop-filter: blur(7px);
    -webkit-backdrop-filter: blur(7px);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10060;
    padding: 20px;
}

.te-confirm-box {
    background: #141418;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 18px;
    padding: 26px;
    max-width: 410px;
    width: 100%;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.7);
}

.te-confirm-header {
    display: flex;
    align-items: center;
    gap: 11px;
    margin-bottom: 12px;
}

.te-confirm-header h3 {
    color: #FAF6F0;
    font-size: 1.08rem;
    margin: 0;
}

.te-confirm-badge {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.te-confirm-badge.is-danger {
    background: rgba(239, 68, 68, 0.14);
    color: #F87171;
}

.te-confirm-badge.is-neutral {
    background: rgba(255, 255, 255, 0.06);
    color: #FAF6F0;
}

.te-confirm-text {
    color: #9FB2BF;
    font-size: 0.89rem;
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
    background: #EF4444 !important;
    border-color: #EF4444 !important;
    color: #ffffff !important;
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
