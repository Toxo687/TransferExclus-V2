const API_URL = ''
export const MAX_UPLOAD_MB = 100
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

const EXTENSIONS_DANGEREUSES = new Set([
    'exe', 'dll', 'bat', 'cmd', 'ps1', 'vbs', 'vbe', 'js', 'jse', 'mjs', 'cjs',
    'wsf', 'wsh', 'scr', 'pif', 'com', 'msi', 'msp', 'hta', 'cpl', 'jar', 'apk',
    'sh', 'bash', 'php', 'phtml', 'py', 'rb', 'pl', 'cgi', 'asp', 'aspx', 'jsp',
    'html', 'htm', 'xhtml', 'svg', 'xml', 'swf', 'lnk', 'reg'
])

export function validerFichierAudio(fichier) {
    if (!fichier) {
        return "Veuillez sélectionner un fichier audio."
    }
    const extensionsValides = ['.mp3', '.wav', '.flac', '.m4a', '.aac']
    const nomMinuscule = String(fichier.name || '').toLowerCase()
    const segments = nomMinuscule.split('.').filter(Boolean)
    if (segments.length >= 2 && segments.slice(1).some(seg => EXTENSIONS_DANGEREUSES.has(seg))) {
        return "Fichier refusé pour raisons de sécurité (extension exécutable ou script détectée)."
    }
    if (!extensionsValides.some(ext => nomMinuscule.endsWith(ext))) {
        return "Format non autorisé. MP3, WAV, FLAC, M4A et AAC uniquement."
    }
    if (fichier.size > MAX_UPLOAD_BYTES) {
        const tailleMo = (fichier.size / (1024 * 1024)).toFixed(1)
        return `Fichier trop lourd (${tailleMo} Mo). La limite est de ${MAX_UPLOAD_MB} Mo par piste.`
    }
    return null
}

/**
 * Envoie un fichier audio vers une URL FastAPI via XMLHttpRequest avec suivi temps réel 0 % -> 100 %.
 */
export function uploadAudioCustomEndpoint({
    url,
    fichier,
    token,
    extraFields = {},
    onProgress
}) {
    return new Promise((resolve, reject) => {
        const erreurValidation = validerFichierAudio(fichier)
        if (erreurValidation) {
            reject(new Error(erreurValidation))
            return
        }

        const xhr = new XMLHttpRequest()
        const formData = new FormData()
        formData.append('fichier', fichier)
        Object.entries(extraFields).forEach(([key, val]) => {
            if (val !== undefined && val !== null) {
                formData.append(key, String(val))
            }
        })

        xhr.open('POST', url, true)
        xhr.setRequestHeader('Authorization', `Bearer ${token}`)

        xhr.upload.onprogress = (event) => {
            if (event.lengthComputable && onProgress) {
                const percent = Math.min(100, Math.round((event.loaded / event.total) * 100))
                const loadedMB = (event.loaded / (1024 * 1024)).toFixed(1)
                const totalMB = (event.total / (1024 * 1024)).toFixed(1)
                onProgress({
                    percent,
                    loadedMB,
                    totalMB,
                    processing: percent >= 100
                })
            }
        }

        xhr.onload = () => {
            let data = {}
            try {
                data = JSON.parse(xhr.responseText || '{}')
            } catch (e) {
                data = {}
            }

            if (xhr.status >= 200 && xhr.status < 300) {
                resolve(data)
            } else {
                reject(new Error(data.detail || `Erreur serveur (${xhr.status}) lors de l'envoi.`))
            }
        }

        xhr.onerror = () => {
            reject(new Error("Impossible de joindre le serveur FastAPI."))
        }

        xhr.send(formData)
    })
}

export function uploadAudioWithProgress(fichier, token, onProgress, extraFields = {}) {
    return uploadAudioCustomEndpoint({
        url: `${API_URL}/api/bibliotheque/upload`,
        fichier,
        token,
        extraFields,
        onProgress
    })
}
