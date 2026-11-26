<script setup>
import { toastState, removeToast, resolveConfirm } from '../utils/toast'

const iconeParType = (type) => {
    if (type === 'success') return '✅'
    if (type === 'error') return '🚨'
    if (type === 'warning') return '⚠️'
    return '🎧'
}
</script>

<template>
    <!-- CONTENEUR DES TOASTS EN BAS À DROITE -->
    <div class="te-toast-stack" aria-live="polite">
        <TransitionGroup name="te-toast">
            <div
                v-for="t in toastState.toasts"
                :key="t.id"
                class="te-toast-item"
                :class="`te-toast-${t.type}`"
            >
                <span class="te-toast-icon">{{ iconeParType(t.type) }}</span>
                <span class="te-toast-msg">{{ t.message }}</span>
                <button type="button" class="te-toast-close" @click="removeToast(t.id)" aria-label="Fermer">✕</button>
            </div>
        </TransitionGroup>
    </div>

    <!-- MODALE DE CONFIRMATION MODERNE (REMPLACE window.confirm) -->
    <div v-if="toastState.confirmDialog.visible" class="te-confirm-overlay" @click="resolveConfirm(false)">
        <div class="te-confirm-box" @click.stop>
            <div class="te-confirm-header">
                <span class="te-confirm-badge" :class="toastState.confirmDialog.danger ? 'is-danger' : 'is-yellow'">
                    {{ toastState.confirmDialog.danger ? '🗑️' : '🔒' }}
                </span>
                <h3>{{ toastState.confirmDialog.title }}</h3>
            </div>
            <p class="te-confirm-text">{{ toastState.confirmDialog.message }}</p>
            <div class="te-confirm-actions">
                <button type="button" class="btn te-btn-cancel" @click="resolveConfirm(false)">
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
    right: 20px;
    bottom: 20px;
    z-index: 10050;
    display: flex;
    flex-direction: column;
    gap: 10px;
    max-width: 390px;
    width: calc(100vw - 40px);
    pointer-events: none;
}

.te-toast-item {
    pointer-events: auto;
    display: flex;
    align-items: center;
    gap: 12px;
    background: #181A19;
    color: #ffffff;
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-left: 4px solid #F4C457;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
    font-size: 0.92rem;
    line-height: 1.4;
}

.te-toast-success {
    border-left-color: #50E380;
}

.te-toast-error {
    border-left-color: #E35050;
}

.te-toast-warning,
.te-toast-info {
    border-left-color: #F4C457;
}

.te-toast-icon {
    font-size: 1.15rem;
    flex-shrink: 0;
}

.te-toast-msg {
    flex: 1;
    word-break: break-word;
}

.te-toast-close {
    background: none;
    border: none;
    color: #a3a8a5;
    cursor: pointer;
    font-size: 0.95rem;
    padding: 4px;
    line-height: 1;
}

.te-toast-close:hover {
    color: #ffffff;
}

.te-toast-enter-active,
.te-toast-leave-active {
    transition: all 0.25s ease;
}

.te-toast-enter-from,
.te-toast-leave-to {
    opacity: 0;
    transform: translateY(15px) scale(0.97);
}

/* Modale Confirmation */
.te-confirm-overlay {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.82);
    backdrop-filter: blur(4px);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10060;
    padding: 20px;
}

.te-confirm-box {
    background: #181A19;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 16px;
    padding: 28px;
    max-width: 430px;
    width: 100%;
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.6);
}

.te-confirm-header {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 14px;
}

.te-confirm-header h3 {
    color: #ffffff;
    font-size: 1.2rem;
    margin: 0;
}

.te-confirm-badge {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.1rem;
    flex-shrink: 0;
}

.te-confirm-badge.is-danger {
    background: rgba(227, 80, 80, 0.15);
    color: #E35050;
}

.te-confirm-badge.is-yellow {
    background: rgba(244, 196, 87, 0.15);
    color: #F4C457;
}

.te-confirm-text {
    color: #a3a8a5;
    font-size: 0.95rem;
    line-height: 1.55;
    margin-bottom: 24px;
    white-space: pre-line;
}

.te-confirm-actions {
    display: flex;
    gap: 12px;
    justify-content: flex-end;
}

.te-btn-cancel {
    background: rgba(255, 255, 255, 0.08) !important;
    color: #ffffff !important;
    padding: 12px 18px !important;
}

.te-btn-danger {
    background: #E35050 !important;
    color: #ffffff !important;
    padding: 12px 18px !important;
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
