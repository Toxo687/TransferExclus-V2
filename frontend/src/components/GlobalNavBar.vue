<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { RouterLink, useRouter, useRoute } from 'vue-router'
import { usePlayerStore } from '../stores/player'
import { showToast } from '../utils/toast'
import {
    premiumVisiblePourMoi,
    chargerConfigSite,
    definirEtatAdminSession,
    definirPremiumPlateforme
} from '../utils/siteConfig'
import UiIcon from './UiIcon.vue'

const router = useRouter()
const route = useRoute()
const player = usePlayerStore()

const isLoggedIn = ref(false)
const pseudo = ref('')
const isAdmin = ref(false)
const isPremium = ref(false)
const isArtiste = ref(false)

const showNotifMenu = ref(false)
const showAccountMenu = ref(false)
const nonLues = ref(0)
const amisNonLus = ref(0)
const notifications = ref([])
const bellWrapperRef = ref(null)
const accountWrapperRef = ref(null)
let pollTimer = null
let dejaInitialise = false

const masquerBarre = computed(() => {
    return ['/connexion', '/creation-compte', '/mot-de-passe-oublie'].includes(route.path)
})

const estSurAccueilOuEchange = computed(() => {
    return route.path === '/' || route.path.startsWith('/e/') || route.path.startsWith('/t/') || route.path === '/transfert-simple'
})

const estSurExplorer = computed(() => {
    return route.path.startsWith('/explorer') || route.path.startsWith('/annuaire') || route.path.startsWith('/recherches')
})

const estSurAmis = computed(() => {
    return route.path.startsWith('/amis') || route.path.startsWith('/ami/')
})

const estSurProfilOuSecondaire = computed(() => {
    return ['/profil', '/mes-echanges', '/parametres', '/premium', '/admin'].includes(route.path)
})

const rafraichirSessionLocale = async () => {
    const token = localStorage.getItem('token')
    const pseudoStocke = localStorage.getItem('pseudo')

    if (!token || !pseudoStocke) {
        isLoggedIn.value = false
        pseudo.value = ''
        isAdmin.value = false
        isPremium.value = false
        isArtiste.value = false
        definirEtatAdminSession(false)
        nonLues.value = 0
        notifications.value = []
        chargerConfigSite()
        return
    }

    isLoggedIn.value = true
    pseudo.value = pseudoStocke

    try {
        const res = await fetch('/api/utilisateurs/moi', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            const me = await res.json()
            isAdmin.value = !!me.est_admin
            isPremium.value = !!me.est_premium
            isArtiste.value = !!me.est_artiste
            definirEtatAdminSession(!!me.est_admin)
            if (typeof me.premium_actif_plateforme === 'boolean') {
                definirPremiumPlateforme(me.premium_actif_plateforme)
            }
        }
    } catch (e) {
        // Hors ligne
    }
}

const chargerNotifications = async (silencieux = true) => {
    const token = localStorage.getItem('token')
    if (!token) return

    try {
        const res = await fetch('/api/notifications', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) return
        const data = await res.json()

        if (dejaInitialise && data.non_lues > nonLues.value) {
            const derniere = data.notifications?.[0]
            if (derniere) {
                showToast(derniere.titre, 'info', 4200)
            }
        }

        nonLues.value = data.non_lues || 0
        amisNonLus.value = data.amis_non_lus || 0
        notifications.value = data.notifications || []
        dejaInitialise = true
    } catch (e) {
        if (!silencieux) console.error(e)
    }
}

const basculerMenuCloche = async () => {
    showAccountMenu.value = false
    showNotifMenu.value = !showNotifMenu.value
    if (showNotifMenu.value) {
        await chargerNotifications(false)
    }
}

const basculerMenuCompte = () => {
    showNotifMenu.value = false
    showAccountMenu.value = !showAccountMenu.value
}

const toutMarquerLu = async () => {
    const token = localStorage.getItem('token')
    if (!token) return
    try {
        await fetch('/api/notifications/tout-lire', {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        nonLues.value = 0
        notifications.value = notifications.value.map(n => ({ ...n, est_lue: true }))
    } catch (e) {
        // Ignorer
    }
}

const cliquerNotification = async (notif) => {
    const token = localStorage.getItem('token')
    if (token && !notif.est_lue) {
        try {
            await fetch(`/api/notifications/${notif.id}/lire`, {
                method: 'PUT',
                headers: { 'Authorization': `Bearer ${token}` }
            })
            notif.est_lue = true
            nonLues.value = Math.max(0, nonLues.value - 1)
        } catch (e) {
            // Ignorer
        }
    }
    showNotifMenu.value = false
    const cible = notif.lien === '/quetes' ? '/recherches' : notif.lien
    if (cible && cible !== route.path) {
        router.push(cible)
    }
}

const gererClicExterieur = (event) => {
    if (showNotifMenu.value && bellWrapperRef.value && !bellWrapperRef.value.contains(event.target)) {
        showNotifMenu.value = false
    }
    if (showAccountMenu.value && accountWrapperRef.value && !accountWrapperRef.value.contains(event.target)) {
        showAccountMenu.value = false
    }
}

const deconnexion = () => {
    player.stopAndReset()
    localStorage.removeItem('token')
    localStorage.removeItem('pseudo')
    isLoggedIn.value = false
    isAdmin.value = false
    isPremium.value = false
    isArtiste.value = false
    definirEtatAdminSession(false)
    showNotifMenu.value = false
    showAccountMenu.value = false
    dejaInitialise = false
    showToast("Session fermée.", 'info')
    router.push('/')
}

watch(() => route.fullPath, async () => {
    showNotifMenu.value = false
    showAccountMenu.value = false
    await rafraichirSessionLocale()
    if (isLoggedIn.value) {
        await chargerNotifications(true)
    }
})

onMounted(async () => {
    document.addEventListener('click', gererClicExterieur)
    await rafraichirSessionLocale()
    if (isLoggedIn.value) {
        await chargerNotifications(true)
    }
    pollTimer = setInterval(() => {
        if (isLoggedIn.value) {
            chargerNotifications(true)
        }
    }, 6000)
})

onUnmounted(() => {
    document.removeEventListener('click', gererClicExterieur)
    if (pollTimer) clearInterval(pollTimer)
})
</script>

<template>
    <template v-if="!masquerBarre">
        <!-- EN-TÊTE SUPÉRIEUR MINIMALISTE (56PX MOBILE / 60PX DESKTOP) -->
        <header class="app-header">
            <div class="app-header-inner">
                <RouterLink to="/" class="brand-link">
                    <span class="brand-glyph">
                        <UiIcon name="logo" :size="16" />
                    </span>
                    <span class="brand-wordmark">TrackDeck</span>
                </RouterLink>

                <!-- LIENS CENTRAUX ÉPURÉS SUR ORDINATEUR -->
                <nav v-if="isLoggedIn" class="desktop-nav" aria-label="Navigation principale">
                    <RouterLink to="/" class="desktop-nav-link" :class="{ 'is-active': estSurAccueilOuEchange }">
                        Échanger
                    </RouterLink>
                    <RouterLink to="/explorer" class="desktop-nav-link" :class="{ 'is-active': estSurExplorer }">
                        Explorer
                    </RouterLink>
                    <RouterLink to="/amis" class="desktop-nav-link" :class="{ 'is-active': estSurAmis }">
                        <span>Amis</span>
                        <span v-if="amisNonLus > 0" class="nav-inline-pill">{{ amisNonLus > 9 ? '9+' : amisNonLus }}</span>
                    </RouterLink>
                    <RouterLink to="/bibliotheque" class="desktop-nav-link" :class="{ 'is-active': route.path === '/bibliotheque' || route.path === '/lecteur' }">
                        <UiIcon name="headphones" :size="14" />
                        <span>Bibliothèque</span>
                    </RouterLink>
                    <RouterLink to="/mes-echanges" class="desktop-nav-link" :class="{ 'is-active': route.path === '/mes-echanges' }">
                        Activité
                    </RouterLink>
                    <RouterLink
                        v-if="isArtiste"
                        to="/espace-artiste"
                        class="desktop-nav-link desktop-nav-artiste"
                        :class="{ 'is-active': route.path.startsWith('/espace-artiste') }"
                    >
                        <UiIcon name="badge-check" :size="14" />
                        <span>Studio</span>
                    </RouterLink>
                </nav>

                <!-- ACTIONS DROITE : CLOCHE + MENU COMPTE COMPACT -->
                <div class="header-actions">
                    <template v-if="isLoggedIn">
                        <!-- CLOCHE NOTIFICATIONS -->
                        <div class="popover-anchor" ref="bellWrapperRef">
                            <button
                                type="button"
                                class="header-icon-btn"
                                :class="{ 'has-unread': nonLues > 0 }"
                                @click.stop="basculerMenuCloche"
                                aria-label="Notifications"
                            >
                                <UiIcon name="bell" :size="17" />
                                <span v-if="nonLues > 0" class="unread-count-badge">
                                    {{ nonLues > 9 ? '9+' : nonLues }}
                                </span>
                            </button>

                            <div v-if="showNotifMenu" class="header-dropdown notif-panel" @click.stop>
                                <div class="dropdown-top">
                                    <div style="display: flex; align-items: center; gap: 8px;">
                                        <strong>Notifications</strong>
                                        <span v-if="nonLues > 0" class="status-pill pill-gold">{{ nonLues }}</span>
                                    </div>
                                    <button v-if="nonLues > 0" type="button" class="text-action-btn" @click="toutMarquerLu">
                                        Tout marquer lu
                                    </button>
                                </div>

                                <div class="notif-scroll">
                                    <div v-if="notifications.length === 0" class="notif-empty-state">
                                        Aucune notification récente.
                                    </div>
                                    <div
                                        v-else
                                        v-for="n in notifications"
                                        :key="n.id"
                                        class="notif-item"
                                        :class="{ 'is-unread': !n.est_lue }"
                                        @click="cliquerNotification(n)"
                                    >
                                        <div class="notif-item-head">
                                            <span class="notif-item-title">
                                                <span v-if="!n.est_lue" class="unread-dot"></span>
                                                {{ n.titre }}
                                            </span>
                                            <span class="notif-item-date mono">{{ n.date }}</span>
                                        </div>
                                        <p class="notif-item-body">{{ n.message }}</p>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <!-- MENU PROFIL COMPACT -->
                        <div class="popover-anchor" ref="accountWrapperRef">
                            <button type="button" class="account-trigger" @click.stop="basculerMenuCompte">
                                <span class="account-avatar">{{ pseudo.slice(0, 1).toUpperCase() }}</span>
                                <span class="account-pseudo">{{ pseudo }}</span>
                                <UiIcon v-if="isArtiste" name="badge-check" :size="13" style="color: var(--accent-mango-ink);" />
                                <UiIcon name="chevron-down" :size="14" style="color: var(--text-muted);" />
                            </button>

                            <div v-if="showAccountMenu" class="header-dropdown account-panel" @click.stop>
                                <div class="account-summary">
                                    <div class="account-summary-name">{{ pseudo }}</div>
                                    <div class="account-summary-role">
                                        <template v-if="isAdmin">Administrateur</template>
                                        <template v-else-if="isArtiste">Artiste Vérifié</template>
                                        <template v-else>Membre TrackDeck</template>
                                    </div>
                                </div>

                                <div class="account-menu-list">
                                    <RouterLink to="/profil" class="account-menu-item">
                                        <UiIcon name="user" :size="15" />
                                        <span>Mon espace Profil</span>
                                    </RouterLink>
                                    <RouterLink v-if="premiumVisiblePourMoi" to="/premium" class="account-menu-item item-premium">
                                        <UiIcon name="gift" :size="15" />
                                        <span>Premium & Parrainage</span>
                                    </RouterLink>
                                    <RouterLink v-if="isArtiste" to="/espace-artiste" class="account-menu-item">
                                        <UiIcon name="badge-check" :size="15" style="color: var(--accent-mango-ink);" />
                                        <span>Mon Studio Artiste</span>
                                    </RouterLink>
                                    <RouterLink to="/mes-echanges" class="account-menu-item">
                                        <UiIcon name="clock" :size="15" />
                                        <span>Historique & Signalements</span>
                                    </RouterLink>
                                    <RouterLink to="/parametres" class="account-menu-item">
                                        <UiIcon name="settings" :size="15" />
                                        <span>Paramètres du compte</span>
                                    </RouterLink>
                                    <RouterLink v-if="isAdmin" to="/admin" class="account-menu-item item-admin">
                                        <UiIcon name="shield" :size="15" />
                                        <span>Administration</span>
                                    </RouterLink>
                                    <button type="button" @click="deconnexion" class="account-menu-item item-danger">
                                        <UiIcon name="logout" :size="15" />
                                        <span>Se déconnecter</span>
                                    </button>
                                </div>
                            </div>
                        </div>
                    </template>

                    <template v-else>
                        <RouterLink to="/connexion" class="auth-link-subtle">Connexion</RouterLink>
                        <RouterLink to="/creation-compte" class="auth-btn-chalk">S'inscrire</RouterLink>
                    </template>
                </div>
            </div>
        </header>

        <!-- BARRE D'ONGLETS NATIVE FIXE EN BAS SUR MOBILE : 5 PILIERS CLAIRS -->
        <nav class="mobile-bottom-nav" aria-label="Navigation mobile">
            <template v-if="isLoggedIn">
                <RouterLink to="/" class="mobile-tab" :class="{ 'is-active': estSurAccueilOuEchange }">
                    <UiIcon name="exchange" :size="19" />
                    <span>Échanger</span>
                </RouterLink>

                <RouterLink to="/explorer" class="mobile-tab" :class="{ 'is-active': estSurExplorer }">
                    <UiIcon name="compass" :size="19" />
                    <span>Explorer</span>
                </RouterLink>

                <RouterLink to="/amis" class="mobile-tab" :class="{ 'is-active': estSurAmis }">
                    <span class="mobile-tab-icon-wrap">
                        <UiIcon name="message-square" :size="19" />
                        <span v-if="amisNonLus > 0" class="mobile-tab-badge">
                            {{ amisNonLus > 9 ? '9+' : amisNonLus }}
                        </span>
                    </span>
                    <span>Amis</span>
                </RouterLink>

                <RouterLink to="/bibliotheque" class="mobile-tab" :class="{ 'is-active': route.path === '/bibliotheque' || route.path === '/lecteur' }">
                    <UiIcon name="headphones" :size="19" />
                    <span>Bibliothèque</span>
                </RouterLink>
            </template>

            <template v-else>
                <RouterLink to="/" class="mobile-tab" :class="{ 'is-active': route.path === '/' || route.path.startsWith('/e/') }">
                    <UiIcon name="exchange" :size="19" />
                    <span>Échanger</span>
                </RouterLink>
                <RouterLink to="/transfert-simple" class="mobile-tab" :class="{ 'is-active': route.path === '/transfert-simple' || route.path.startsWith('/t/') }">
                    <UiIcon name="upload" :size="19" />
                    <span>Envoyer</span>
                </RouterLink>
                <RouterLink to="/connexion" class="mobile-tab">
                    <UiIcon name="user" :size="19" />
                    <span>Compte</span>
                </RouterLink>
            </template>
        </nav>
    </template>
</template>

<style scoped>
.app-header {
    position: sticky;
    top: 0;
    z-index: 920;
    width: 100%;
    height: 62px;
    background: var(--bg-header);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border-bottom: 1px solid var(--border-subtle);
}

.app-header-inner {
    max-width: 1020px;
    height: 100%;
    margin: 0 auto;
    padding: 0 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
}

.brand-link {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    text-decoration: none;
    flex-shrink: 0;
}

.brand-glyph {
    width: 32px;
    height: 32px;
    border-radius: 10px;
    background: var(--accent-coral);
    color: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
}

.brand-wordmark {
    font-family: 'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif;
    color: var(--text-primary);
    font-weight: 800;
    font-size: 1.06rem;
    letter-spacing: -0.03em;
}

.desktop-nav {
    display: flex;
    align-items: center;
    gap: 4px;
}

.desktop-nav-link {
    color: var(--text-secondary);
    text-decoration: none;
    font-size: 0.87rem;
    font-weight: 600;
    padding: 7px 13px;
    border-radius: 10px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    transition: color 0.15s ease, background-color 0.15s ease;
}

.desktop-nav-link:hover {
    color: var(--text-primary);
    background: var(--bg-surface-elevated);
}

.desktop-nav-link.is-active {
    color: var(--accent-coral);
    background: var(--accent-coral-soft);
}

.desktop-nav-artiste {
    color: var(--accent-mango-ink);
}

.nav-inline-pill {
    min-width: 18px;
    height: 18px;
    padding: 0 5px;
    border-radius: 999px;
    background: var(--accent-coral);
    color: #FFFFFF;
    font-size: 0.66rem;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.mobile-tab-icon-wrap {
    position: relative;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.mobile-tab-badge {
    position: absolute;
    top: -5px;
    right: -9px;
    min-width: 16px;
    height: 16px;
    padding: 0 4px;
    border-radius: 999px;
    background: var(--accent-coral);
    color: #FFFFFF;
    font-size: 0.62rem;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.header-actions {
    display: flex;
    align-items: center;
    gap: 8px;
}

.popover-anchor {
    position: relative;
}

.header-icon-btn {
    position: relative;
    width: 38px;
    height: 38px;
    border-radius: 11px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    transition: all 0.15s ease;
}

.header-icon-btn:hover {
    color: var(--text-primary);
    border-color: var(--border-strong);
    background: var(--bg-subtle);
}

.header-icon-btn.has-unread {
    color: var(--text-primary);
    border-color: var(--accent-coral-border);
    background: var(--accent-coral-soft);
}

.unread-count-badge {
    position: absolute;
    top: -4px;
    right: -4px;
    min-width: 17px;
    height: 17px;
    padding: 0 4px;
    border-radius: 999px;
    background: var(--accent-coral);
    color: #FFFFFF;
    font-size: 0.64rem;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
}

.account-trigger {
    height: 38px;
    padding: 0 11px 0 6px;
    border-radius: 999px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    font-family: inherit;
    font-size: 0.84rem;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 7px;
    transition: border-color 0.15s ease, background-color 0.15s ease;
}

.account-trigger:hover {
    background: var(--bg-subtle);
    border-color: var(--border-strong);
}

.account-avatar {
    width: 26px;
    height: 26px;
    border-radius: 50%;
    background: var(--accent-lagoon);
    color: #FFFFFF;
    font-size: 0.74rem;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.account-pseudo {
    max-width: 110px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.header-dropdown {
    position: absolute;
    top: calc(100% + 10px);
    right: 0;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 18px;
    box-shadow: 0 18px 44px rgba(23, 21, 18, 0.14);
    overflow: hidden;
    z-index: 9990;
}

.notif-panel {
    width: 350px;
    max-width: calc(100vw - 24px);
}

.account-panel {
    width: 242px;
}

.dropdown-top {
    padding: 14px 16px;
    border-bottom: 1px solid var(--border-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    color: var(--text-primary);
    font-size: 0.88rem;
}

.text-action-btn {
    background: none;
    border: none;
    color: var(--accent-coral);
    font-size: 0.76rem;
    font-weight: 700;
    cursor: pointer;
    font-family: inherit;
}

.text-action-btn:hover {
    text-decoration: underline;
}

.notif-scroll {
    max-height: 330px;
    overflow-y: auto;
}

.notif-empty-state {
    padding: 32px 18px;
    text-align: center;
    color: var(--text-muted);
    font-size: 0.85rem;
}

.notif-item {
    padding: 13px 16px;
    border-bottom: 1px solid var(--bg-surface-elevated);
    cursor: pointer;
    transition: background-color 0.14s;
}

.notif-item:hover {
    background: var(--bg-deep);
}

.notif-item.is-unread {
    background: var(--bg-unread);
}

.notif-item-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
}

.notif-item-title {
    color: var(--text-primary);
    font-weight: 700;
    font-size: 0.84rem;
    display: inline-flex;
    align-items: center;
    gap: 7px;
}

.unread-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--accent-coral);
    flex-shrink: 0;
}

.notif-item-date {
    color: var(--text-muted);
    font-size: 0.71rem;
}

.notif-item-body {
    color: var(--text-secondary);
    font-size: 0.81rem;
    line-height: 1.45;
    margin: 0;
}

.account-summary {
    padding: 14px 16px;
    border-bottom: 1px solid var(--border-subtle);
    background: var(--bg-deep);
}

.account-summary-name {
    color: var(--text-primary);
    font-weight: 700;
    font-size: 0.9rem;
}

.account-summary-role {
    color: var(--text-muted);
    font-size: 0.75rem;
    margin-top: 2px;
}

.account-menu-list {
    padding: 6px;
    display: flex;
    flex-direction: column;
    gap: 2px;
}

.account-menu-item {
    width: 100%;
    padding: 10px 11px;
    border-radius: 11px;
    background: none;
    border: none;
    color: var(--text-secondary);
    text-decoration: none;
    font-family: inherit;
    font-size: 0.85rem;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 9px;
    text-align: left;
    transition: background-color 0.14s, color 0.14s;
}

.account-menu-item:hover {
    background: var(--bg-deep);
    color: var(--text-primary);
}

.item-premium {
    color: var(--accent-mango-ink);
}

.item-admin {
    color: var(--accent-lagoon);
}

.item-danger {
    color: var(--accent-danger);
}

.auth-link-subtle {
    color: var(--text-secondary);
    text-decoration: none;
    font-size: 0.86rem;
    font-weight: 600;
    padding: 7px 11px;
    border-radius: 9px;
}

.auth-link-subtle:hover {
    color: var(--text-primary);
    background: var(--bg-surface-elevated);
}

.auth-btn-chalk {
    background: var(--accent-coral);
    color: #FFFFFF;
    text-decoration: none;
    font-size: 0.84rem;
    font-weight: 700;
    padding: 8px 15px;
    border-radius: 10px;
}

.auth-btn-chalk:hover {
    background: var(--accent-coral-hover);
}

/* BARRE MOBILE BASSE (CACHÉE SUR DESKTOP) */
.mobile-bottom-nav {
    display: none;
}

@media (max-width: 820px) {
    .app-header {
        height: 56px;
    }

    .app-header-inner {
        padding: 0 16px;
    }

    .desktop-nav {
        display: none;
    }

    .account-pseudo {
        max-width: 78px;
    }

    .notif-panel {
        position: fixed;
        top: 62px;
        left: 12px;
        right: 12px;
        width: auto;
    }

    .mobile-bottom-nav {
        position: fixed;
        left: 0;
        right: 0;
        bottom: 0;
        z-index: 930;
        height: calc(var(--mobile-nav-h) + env(safe-area-inset-bottom, 0px));
        padding: 6px 8px calc(6px + env(safe-area-inset-bottom, 0px)) 8px;
        background: var(--bg-bottom-nav);
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        border-top: 1px solid var(--border-subtle);
        display: flex;
        align-items: center;
        justify-content: space-around;
    }

    .mobile-tab {
        position: relative;
        flex: 1;
        min-width: 0;
        height: 100%;
        text-decoration: none;
        color: var(--text-muted);
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 3px;
        font-size: 0.67rem;
        font-weight: 700;
        letter-spacing: -0.01em;
        border-radius: 12px;
        transition: color 0.15s ease;
    }

    .mobile-tab.is-active {
        color: var(--accent-coral);
    }

    .mobile-tab.is-active::before {
        content: '';
        position: absolute;
        top: -6px;
        width: 24px;
        height: 3px;
        border-radius: 0 0 4px 4px;
        background: var(--accent-coral);
    }
}
</style>
