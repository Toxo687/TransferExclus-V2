const API_URL = 'http://localhost:8000'

export function isRealAccountLoggedIn() {
    return !!localStorage.getItem('token')
}

export function getActiveToken() {
    return localStorage.getItem('token') || sessionStorage.getItem('guest_token')
}

export async function ensureAuthOrGuestToken() {
    const existing = getActiveToken()
    if (existing) return existing

    const response = await fetch(`${API_URL}/api/utilisateurs/invite`, {
        method: 'POST'
    })
    if (!response.ok) {
        throw new Error("Impossible d'initialiser la session invité.")
    }

    const data = await response.json()
    sessionStorage.setItem('guest_token', data.access_token)
    sessionStorage.setItem('guest_pseudo', data.pseudo)
    sessionStorage.setItem('mode_invite', 'true')
    return data.access_token
}

export function clearGuestSession() {
    sessionStorage.removeItem('guest_token')
    sessionStorage.removeItem('guest_pseudo')
}
