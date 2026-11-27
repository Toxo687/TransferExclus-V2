<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { RouterLink, useRouter, useRoute } from 'vue-router'
import { showToast } from '../utils/toast'
import UiIcon from './UiIcon.vue'

const router = useRouter()
const route = useRoute()

const isLoggedIn = ref(false)
const pseudo = ref('')
const isAdmin = ref(false)
const isPremium = ref(false)
const isArtiste = ref(false)

const showNotifMenu = ref(false)
const nonLues = ref(0)
const notifications = ref([])
const bellWrapperRef = ref(null)
let pollTimer = null
let dejaInitialise = false

const masquerBarre = computed(() => {
    return ['/connexion', '/creation-compte', '/mot-de-passe-oublie'].includes(route.path)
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
        nonLues.value = 0
        notifications.value = []
        return
    }

    isLoggedIn.value = true
    pseudo.value = pseudoStocke
    if (pseudoStocke.toLowerCase() === 'toxo687') {
        isAdmin.value = true
    }

    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/moi', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            const me = await res.json()
            isAdmin.value = !!me.est_admin
            isPremium.value = !!me.est_premium
            isArtiste.value = !!me.est_artiste
        }
    } catch (e) {
        // Hors ligne
    }
}

const chargerNotifications = async (silencieux = true) => {
    const token = localStorage.getItem('token')
    if (!token) return

    try {
        const res = await fetch('http://localhost:8000/api/notifications', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) return
        const data = await res.json()

        if (dejaInitialise && data.non_lues > nonLues.value) {
            const derniere = data.notifications?.[0]
            if (derniere) {
                showToast(derniere.titre, 'success', 4500)
            }
        }

        nonLues.value = data.non_lues || 0
        notifications.value = data.notifications || []
        dejaInitialise = true
    } catch (e) {
        if (!silencieux) console.error(e)
    }
}

const basculerMenuCloche = async () => {
    showNotifMenu.value = !showNotifMenu.value
    if (showNotifMenu.value) {
        await chargerNotifications(false)
    }
}

const toutMarquerLu = async () => {
    const token = localStorage.getItem('token')
    if (!token) return
    try {
        await fetch('http://localhost:8000/api/notifications/tout-lire', {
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
            await fetch(`http://localhost:8000/api/notifications/${notif.id}/lire`, {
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
}

const deconnexion = () => {
    localStorage.removeItem('token')
    localStorage.removeItem('pseudo')
    isLoggedIn.value = false
    isAdmin.value = false
    isPremium.value = false
    isArtiste.value = false
    showNotifMenu.value = false
    dejaInitialise = false
    showToast("Vous avez été déconnecté.", 'info')
    router.push('/')
}

watch(() => route.fullPath, async () => {
    showNotifMenu.value = false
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
    <header v-if="!masquerBarre" class="global-topbar-wrap">
        <div class="global-topbar">
            <!-- IDENTITÉ VISUELLE À GAUCHE -->
            <RouterLink to="/" class="brand-pill">
                <span class="brand-mark">
                    <UiIcon name="logo" :size="18" />
                </span>
                <span class="brand-name">TransferExclus</span>
                <span v-if="isLoggedIn && isArtiste" class="artiste-chip">
                    <UiIcon name="badge-check" :size="12" />
                    <span>ARTISTE</span>
                </span>
                <span v-else-if="isLoggedIn && isPremium" class="premium-chip">PREMIUM</span>
            </RouterLink>

            <!-- NAVIGATION & CLOCHE À DROITE -->
            <div class="nav-links-group">
                <template v-if="isLoggedIn">
                    <RouterLink
                        v-if="isArtiste"
                        to="/espace-artiste"
                        class="profile-btn profile-btn-artiste"
                        :class="{ 'nav-active-gold': route.path.startsWith('/espace-artiste') }"
                    >
                        <UiIcon name="badge-check" :size="16" />
                        <span>Espace Artiste</span>
                    </RouterLink>

                    <RouterLink
                        to="/recherches"
                        class="profile-btn"
                        :class="{ 'nav-active-gold': route.path.startsWith('/recherches') || route.path.startsWith('/quetes') }"
                    >
                        <UiIcon name="radar" :size="16" />
                        <span>Recherches</span>
                    </RouterLink>

                    <RouterLink
                        to="/annuaire"
                        class="profile-btn"
                        :class="{ 'nav-active-green': route.path.startsWith('/annuaire') }"
                    >
                        <UiIcon name="users" :size="16" />
                        <span>Annuaire</span>
                    </RouterLink>

                    <RouterLink
                        to="/bibliotheque"
                        class="profile-btn"
                        :class="{ 'nav-active-green': route.path === '/bibliotheque' }"
                    >
                        <UiIcon name="disc" :size="16" />
                        <span>Bibliothèque ({{ pseudo }})</span>
                    </RouterLink>

                    <RouterLink
                        to="/mes-echanges"
                        class="profile-btn"
                        :class="{ 'nav-active-gold': route.path === '/mes-echanges' }"
                    >
                        <UiIcon name="clock" :size="16" />
                        <span>Historique</span>
                    </RouterLink>

                    <RouterLink v-if="isAdmin" to="/admin" class="profile-btn profile-btn-admin">
                        <UiIcon name="shield" :size="15" />
                        <span>Admin</span>
                    </RouterLink>

                    <div class="nav-sep"></div>

                    <RouterLink
                        to="/parametres"
                        class="icon-nav-btn"
                        :class="{ 'nav-active-gold': route.path === '/parametres' }"
                        title="Paramètres du compte"
                    >
                        <UiIcon name="settings" :size="17" />
                    </RouterLink>

                    <!-- CLOCHE DE NOTIFICATIONS TEMPS RÉEL -->
                    <div class="notif-bell-container" ref="bellWrapperRef">
                        <button
                            type="button"
                            class="icon-nav-btn"
                            :class="{ 'has-unread': nonLues > 0 }"
                            @click.stop="basculerMenuCloche"
                            title="Notifications"
                        >
                            <UiIcon name="bell" :size="17" />
                            <span v-if="nonLues > 0" class="notif-badge-dot">
                                {{ nonLues > 9 ? '9+' : nonLues }}
                            </span>
                        </button>

                        <div v-if="showNotifMenu" class="notif-dropdown-panel" @click.stop>
                            <div class="notif-dropdown-header">
                                <div style="display: flex; align-items: center; gap: 8px;">
                                    <strong>Notifications</strong>
                                    <span v-if="nonLues > 0" class="notif-unread-count">{{ nonLues }}</span>
                                </div>
                                <div style="display: flex; align-items: center; gap: 12px;">
                                    <button v-if="nonLues > 0" type="button" class="notif-mark-all" @click="toutMarquerLu">
                                        Tout marquer lu
                                    </button>
                                    <button type="button" class="notif-close-x" @click="showNotifMenu = false" aria-label="Fermer">
                                        <UiIcon name="x" :size="15" />
                                    </button>
                                </div>
                            </div>

                            <div class="notif-dropdown-body">
                                <div v-if="notifications.length === 0" class="notif-empty">
                                    <UiIcon name="bell" :size="22" style="opacity: 0.35; margin-bottom: 8px;" />
                                    <div>Aucune notification pour le moment.</div>
                                </div>

                                <div
                                    v-else
                                    v-for="n in notifications"
                                    :key="n.id"
                                    class="notif-card-row"
                                    :class="{ 'is-unread': !n.est_lue }"
                                    @click="cliquerNotification(n)"
                                >
                                    <div class="notif-row-top">
                                        <div style="display: flex; align-items: center; gap: 8px;">
                                            <span v-if="!n.est_lue" class="unread-indicator"></span>
                                            <span class="notif-row-title">{{ n.titre }}</span>
                                        </div>
                                        <span class="notif-row-date">{{ n.date }}</span>
                                    </div>
                                    <p class="notif-row-msg">{{ n.message }}</p>
                                </div>
                            </div>
                        </div>
                    </div>

                    <button @click="deconnexion" class="logout-btn" title="Se déconnecter">
                        <UiIcon name="logout" :size="15" />
                        <span>Déconnexion</span>
                    </button>
                </template>

                <template v-else>
                    <RouterLink to="/connexion" class="profile-btn">
                        <UiIcon name="user" :size="16" />
                        <span>Se connecter</span>
                    </RouterLink>
                    <RouterLink to="/creation-compte" class="profile-btn profile-btn-signup">
                        <span>S'inscrire</span>
                    </RouterLink>
                </template>
            </div>
        </div>
    </header>
</template>

<style scoped>
.global-topbar-wrap {
    width: 100%;
    padding: 20px 24px 0 24px;
    position: relative;
    z-index: 900;
}

.global-topbar {
    max-width: 1120px;
    margin: 0 auto;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    background: rgba(21, 24, 23, 0.78);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 16px;
    padding: 11px 18px;
    backdrop-filter: blur(14px);
}

.brand-pill {
    display: inline-flex;
    align-items: center;
    gap: 11px;
    text-decoration: none;
}

.brand-mark {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    background: linear-gradient(135deg, rgba(244, 196, 87, 0.18), rgba(244, 196, 87, 0.05));
    border: 1px solid rgba(244, 196, 87, 0.28);
    color: #F4C457;
    display: flex;
    align-items: center;
    justify-content: center;
}

.brand-name {
    color: #f4f6f5;
    font-weight: 800;
    font-size: 1.02rem;
    letter-spacing: -0.02em;
}

.premium-chip {
    background: rgba(244, 196, 87, 0.12);
    border: 1px solid rgba(244, 196, 87, 0.35);
    color: #F4C457;
    font-size: 0.65rem;
    font-weight: 800;
    padding: 3px 8px;
    border-radius: 999px;
    letter-spacing: 0.08em;
}

.artiste-chip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    background: linear-gradient(135deg, rgba(244, 196, 87, 0.2), rgba(80, 227, 128, 0.14));
    border: 1px solid rgba(244, 196, 87, 0.45);
    color: #F4C457;
    font-size: 0.65rem;
    font-weight: 800;
    padding: 3px 9px;
    border-radius: 999px;
    letter-spacing: 0.08em;
}

.profile-btn-artiste {
    border-color: rgba(244, 196, 87, 0.28) !important;
    color: #F4C457 !important;
}

.nav-links-group {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
}

.nav-sep {
    width: 1px;
    height: 22px;
    background: rgba(255, 255, 255, 0.08);
    margin: 0 4px;
}

.nav-active-gold {
    color: #F4C457 !important;
    background: rgba(244, 196, 87, 0.09) !important;
    border-color: rgba(244, 196, 87, 0.24) !important;
}

.nav-active-green {
    color: #50E380 !important;
    background: rgba(80, 227, 128, 0.09) !important;
    border-color: rgba(80, 227, 128, 0.24) !important;
}

.icon-nav-btn {
    position: relative;
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.08);
    color: #98a09c;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    text-decoration: none;
    transition: all 0.18s ease;
}

.icon-nav-btn:hover {
    color: #f4f6f5;
    background: rgba(255, 255, 255, 0.08);
}

.icon-nav-btn.has-unread {
    color: #F4C457;
    border-color: rgba(244, 196, 87, 0.45);
    background: rgba(244, 196, 87, 0.1);
}

.notif-bell-container {
    position: relative;
}

.notif-badge-dot {
    position: absolute;
    top: -5px;
    right: -5px;
    min-width: 18px;
    height: 18px;
    padding: 0 5px;
    border-radius: 999px;
    background: #50E380;
    color: #0e100f;
    font-size: 0.68rem;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 0 12px rgba(80, 227, 128, 0.65);
}

.notif-dropdown-panel {
    position: absolute;
    top: calc(100% + 12px);
    right: 0;
    width: 380px;
    max-width: calc(100vw - 32px);
    background: #151817;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 16px;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.72);
    overflow: hidden;
    z-index: 9990;
}

.notif-dropdown-header {
    padding: 15px 18px;
    background: rgba(0, 0, 0, 0.3);
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
    display: flex;
    align-items: center;
    justify-content: space-between;
    color: #f4f6f5;
    font-size: 0.9rem;
}

.notif-unread-count {
    font-size: 0.72rem;
    font-weight: 700;
    color: #50E380;
    background: rgba(80, 227, 128, 0.12);
    padding: 2px 8px;
    border-radius: 999px;
}

.notif-mark-all {
    background: none;
    border: none;
    color: #F4C457;
    font-size: 0.78rem;
    font-weight: 600;
    cursor: pointer;
    font-family: inherit;
}

.notif-close-x {
    background: none;
    border: none;
    color: #98a09c;
    cursor: pointer;
    display: flex;
    align-items: center;
}

.notif-dropdown-body {
    max-height: 360px;
    overflow-y: auto;
}

.notif-empty {
    padding: 38px 20px;
    text-align: center;
    color: #626965;
    font-size: 0.88rem;
}

.notif-card-row {
    padding: 15px 18px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
    cursor: pointer;
    transition: background 0.15s;
}

.notif-card-row:hover {
    background: rgba(255, 255, 255, 0.03);
}

.notif-card-row.is-unread {
    background: rgba(80, 227, 128, 0.05);
}

.unread-indicator {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #50E380;
    flex-shrink: 0;
}

.notif-row-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 6px;
}

.notif-row-title {
    color: #f4f6f5;
    font-weight: 700;
    font-size: 0.86rem;
}

.notif-row-date {
    color: #626965;
    font-size: 0.73rem;
    font-family: 'JetBrains Mono', monospace;
    flex-shrink: 0;
}

.notif-row-msg {
    color: #98a09c;
    font-size: 0.82rem;
    line-height: 1.5;
    margin: 0;
}

@media (max-width: 768px) {
    .global-topbar-wrap {
        padding: 12px 14px 0 14px;
    }

    .global-topbar {
        flex-direction: column;
        align-items: stretch;
        padding: 14px;
        gap: 12px;
    }

    .brand-pill {
        justify-content: center;
    }

    .nav-links-group {
        justify-content: center;
    }

    .nav-sep {
        display: none;
    }

    .notif-dropdown-panel {
        position: fixed;
        top: 84px;
        left: 14px;
        right: 14px;
        width: auto;
    }
}
</style>
