const API_URL = ''

// Cache mémoire court pour les jetons média éphémères (jamais persistés)
const mediaTokenCache = new Map()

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
    mediaTokenCache.clear()
}

/**
 * Demande au backend un jeton média éphémère (`mt`) strictement scopé à UNE ressource audio.
 * Évite d'exposer le JWT de session ou le JWT Admin dans les URL `<audio src="...?mt=...">`.
 */
export async function obtenirJetonMedia(scope, resourceId, authToken = null) {
    const bearer = authToken || getActiveToken()
    if (!bearer) return ''

    const cacheKey = `${scope}:${resourceId}:${bearer.slice(-10)}`
    const cached = mediaTokenCache.get(cacheKey)
    if (cached && cached.exp > Date.now()) {
        return cached.token
    }

    try {
        const res = await fetch(`${API_URL}/api/media/token`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${bearer}`,
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                scope: String(scope),
                resource_id: String(resourceId),
            }),
        })
        if (!res.ok) return ''
        const data = await res.json().catch(() => ({}))
        const mt = data.media_token || ''
        if (mt) {
            mediaTokenCache.set(cacheKey, { token: mt, exp: Date.now() + 240_000 })
        }
        return mt
    } catch (e) {
        return ''
    }
}
