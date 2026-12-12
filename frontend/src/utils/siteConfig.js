import { ref, computed } from 'vue'

export const premiumActifPlateforme = ref(true)
export const configSiteChargee = ref(false)
export const estAdminSession = ref(false)

export const premiumVisiblePourMoi = computed(() => {
    return premiumActifPlateforme.value || estAdminSession.value
})

let promesseEnCours = null

export function definirEtatAdminSession(val) {
    estAdminSession.value = !!val
}

export function definirPremiumPlateforme(val) {
    premiumActifPlateforme.value = !!val
    configSiteChargee.value = true
}

export async function chargerConfigSite(forcer = false) {
    if (configSiteChargee.value && !forcer) {
        return premiumActifPlateforme.value
    }
    if (promesseEnCours && !forcer) {
        return promesseEnCours
    }
    promesseEnCours = (async () => {
        try {
            const res = await fetch('/api/config-publique')
            if (res.ok) {
                const data = await res.json()
                premiumActifPlateforme.value = data.premium_actif !== false
            }
        } catch (e) {
            // Garde la valeur par défaut si hors ligne
        } finally {
            configSiteChargee.value = true
            promesseEnCours = null
        }
        return premiumActifPlateforme.value
    })()
    return promesseEnCours
}
