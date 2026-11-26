import { reactive } from 'vue'

export const toastState = reactive({
    toasts: [],
    confirmDialog: {
        visible: false,
        title: '',
        message: '',
        confirmText: 'Confirmer',
        cancelText: 'Annuler',
        danger: false,
        resolve: null
    }
})

let nextId = 1

export function showToast(message, type = 'info', duration = 4000) {
    const id = nextId++
    toastState.toasts.push({ id, message, type })

    if (duration > 0) {
        setTimeout(() => {
            removeToast(id)
        }, duration)
    }
}

export function removeToast(id) {
    const idx = toastState.toasts.findIndex(t => t.id === id)
    if (idx !== -1) {
        toastState.toasts.splice(idx, 1)
    }
}

export function askConfirm({
    title = 'Confirmation',
    message = 'Êtes-vous sûr de vouloir continuer ?',
    confirmText = 'Confirmer',
    cancelText = 'Annuler',
    danger = false
} = {}) {
    return new Promise((resolve) => {
        toastState.confirmDialog = {
            visible: true,
            title,
            message,
            confirmText,
            cancelText,
            danger,
            resolve
        }
    })
}

export function resolveConfirm(choice) {
    const resolver = toastState.confirmDialog.resolve
    toastState.confirmDialog.visible = false
    toastState.confirmDialog.resolve = null
    if (resolver) resolver(choice)
}
