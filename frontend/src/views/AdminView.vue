<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const ongletActif = ref('utilisateurs')

const stats = ref({ total_utilisateurs: 0, total_pistes: 0, total_echanges: 0, total_transferts: 0 })
const utilisateurs = ref([])
const pistes = ref([])
const echanges = ref([])
const transferts = ref([])

const chargerDashboard = async () => {
    if (!token) {
        router.push('/connexion')
        return
    }

    try {
        const response = await fetch('http://localhost:8000/api/admin/dashboard', {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (!response.ok) {
            showToast("Accès réservé aux administrateurs.", 'error')
            router.push('/')
            return
        }

        const data = await response.json()
        stats.value = data.stats
        utilisateurs.value = data.utilisateurs
        pistes.value = data.pistes
        echanges.value = data.echanges
        transferts.value = data.transferts || []
    } catch (error) {
        showToast("Impossible de charger le panneau Admin.", 'error')
    } finally {
        isLoading.value = false
    }
}

const basculerQuarantaine = async (user) => {
    try {
        const response = await fetch(`http://localhost:8000/api/admin/utilisateurs/${user.id}/quarantaine`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            const resData = await response.json()
            showToast(
                resData.en_quarantaine ? `${user.pseudo} a été placé en quarantaine.` : `${user.pseudo} a été réhabilité.`,
                resData.en_quarantaine ? 'warning' : 'success'
            )
            await chargerDashboard()
        } else {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Action impossible.", 'error')
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

// NOUVEAU : Téléchargement Admin de n'importe quelle musique pour contrôle de sécurité
const telechargerPisteAdmin = async (piste) => {
    try {
        const response = await fetch(`http://localhost:8000/api/admin/pistes/${piste.id}/telecharger`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (!response.ok) {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Fichier introuvable sur le serveur.", 'error')
            return
        }

        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = `[AUDIT_ADMIN]_${piste.nom_fichier}`
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
        a.remove()

        showToast(`Téléchargement de contrôle lancé : ${piste.nom_fichier}`, 'success')
    } catch (error) {
        showToast("Impossible de télécharger ce fichier.", 'error')
    }
}

const supprimerPiste = async (piste) => {
    const confirme = await askConfirm({
        title: 'Supprimer cette piste du serveur ?',
        message: `Le fichier « ${piste.nom_fichier} » (propriétaire : ${piste.proprietaire}) ainsi que son extrait 20s seront définitivement supprimés.`,
        confirmText: 'Supprimer du serveur',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/admin/pistes/${piste.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Piste supprimée définitivement.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la suppression.", 'error')
    }
}

const supprimerEchange = async (echange) => {
    const confirme = await askConfirm({
        title: 'Fermer cette salle d’échange ?',
        message: `La salle ${echange.code}${echange.nom ? ` (${echange.nom})` : ''} sera définitivement fermée et supprimée.`,
        confirmText: 'Fermer la salle',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/admin/echanges/${echange.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Salle d'échange supprimée.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la suppression.", 'error')
    }
}

const supprimerTransfert = async (transfert) => {
    const confirme = await askConfirm({
        title: 'Supprimer ce lien de transfert ?',
        message: `Le code direct ${transfert.code} (${transfert.nom_fichier}) sera immédiatement révoqué.`,
        confirmText: 'Révoquer le lien',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/admin/transferts/${transfert.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Lien de transfert révoqué.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la révocation.", 'error')
    }
}

onMounted(() => {
    chargerDashboard()
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row" style="max-width: 1000px;">
            <RouterLink to="/" class="back-link">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px; max-width: 1000px;">
            <h1>Tour de Contrôle <span class="highlight">Admin</span></h1>
            <p>Gérez les DJs, téléchargez/modérez n'importe quel fichier audio et supervisez les salles et transferts.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 40px;">
            Chargement du panneau d'administration... ⏳
        </div>

        <main v-else style="max-width: 1000px; width: 100%; margin: 0 auto;">
            <!-- CARTES STATISTIQUES -->
            <div class="admin-stats-grid">
                <div class="card card-green" style="padding: 20px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #50E380;">{{ stats.total_utilisateurs }}</div>
                    <div style="color: #a3a8a5; font-size: 0.9rem; margin-top: 5px;">DJs Inscrits</div>
                </div>
                <div class="card card-yellow" style="padding: 20px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #F4C457;">{{ stats.total_pistes }}</div>
                    <div style="color: #a3a8a5; font-size: 0.9rem; margin-top: 5px;">Pistes Stockées</div>
                </div>
                <div class="card card-green" style="padding: 20px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #50E380;">{{ stats.total_echanges }}</div>
                    <div style="color: #a3a8a5; font-size: 0.9rem; margin-top: 5px;">Salles d'Échange</div>
                </div>
                <div class="card card-yellow" style="padding: 20px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #F4C457;">{{ stats.total_transferts }}</div>
                    <div style="color: #a3a8a5; font-size: 0.9rem; margin-top: 5px;">Transferts Directs</div>
                </div>
            </div>

            <!-- NAVIGATION ONGLETS -->
            <div class="admin-tabs-bar">
                <button @click="ongletActif = 'utilisateurs'" class="btn" :class="ongletActif === 'utilisateurs' ? 'btn-yellow' : ''" :style="ongletActif !== 'utilisateurs' ? 'background: rgba(255,255,255,0.08) !important; color: white !important;' : ''">
                    👥 Utilisateurs ({{ utilisateurs.length }})
                </button>
                <button @click="ongletActif = 'pistes'" class="btn" :class="ongletActif === 'pistes' ? 'btn-green' : ''" :style="ongletActif !== 'pistes' ? 'background: rgba(255,255,255,0.08) !important; color: white !important;' : ''">
                    🎵 Pistes Audio ({{ pistes.length }})
                </button>
                <button @click="ongletActif = 'echanges'" class="btn" :class="ongletActif === 'echanges' ? 'btn-yellow' : ''" :style="ongletActif !== 'echanges' ? 'background: rgba(255,255,255,0.08) !important; color: white !important;' : ''">
                    🤝 Salles d'Échange ({{ echanges.length }})
                </button>
                <button @click="ongletActif = 'transferts'" class="btn" :class="ongletActif === 'transferts' ? 'btn-green' : ''" :style="ongletActif !== 'transferts' ? 'background: rgba(255,255,255,0.08) !important; color: white !important;' : ''">
                    📤 Transferts Directs ({{ transferts.length }})
                </button>
            </div>

            <!-- ONGLET 1 : UTILISATEURS -->
            <div v-if="ongletActif === 'utilisateurs'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: white; margin-bottom: 20px;">Gestion des Comptes</h3>
                <div class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Pseudo</th>
                                <th>Email</th>
                                <th>Statut</th>
                                <th class="col-right">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="u in utilisateurs" :key="u.id">
                                <td data-label="Pseudo" style="color: white; font-weight: bold;">
                                    {{ u.pseudo }}
                                    <span v-if="u.est_admin" style="color: #F4C457; font-size: 0.72rem; margin-left: 6px; border: 1px solid #F4C457; padding: 2px 6px; border-radius: 8px;">ADMIN</span>
                                    <span v-else-if="u.est_invite" style="color: #a3a8a5; font-size: 0.72rem; margin-left: 6px; border: 1px solid rgba(255,255,255,0.2); padding: 2px 6px; border-radius: 8px;">INVITÉ</span>
                                </td>
                                <td data-label="Email" style="color: #a3a8a5; word-break: break-all;">{{ u.est_invite ? 'Session temporaire' : u.email }}</td>
                                <td data-label="Statut">
                                    <span v-if="u.en_quarantaine" style="color: #E35050; font-weight: bold;">🚫 En quarantaine</span>
                                    <span v-else style="color: #50E380;">✅ Actif</span>
                                </td>
                                <td data-label="Action" class="col-right">
                                    <button v-if="!u.est_admin" @click="basculerQuarantaine(u)" class="btn" :style="u.en_quarantaine ? 'background: #50E380 !important; color: #121312 !important; padding: 7px 12px !important; font-size: 0.8rem !important;' : 'background: #E35050 !important; color: white !important; padding: 7px 12px !important; font-size: 0.8rem !important;'">
                                        {{ u.en_quarantaine ? 'Réhabiliter' : 'Quarantaine 🚫' }}
                                    </button>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 2 : PISTES AUDIO (AVEC TÉLÉCHARGEMENT DE CONTRÔLE ADMIN) -->
            <div v-if="ongletActif === 'pistes'" class="card card-green" style="width: 100%;">
                <h3 style="color: white; margin-bottom: 20px;">Audit & Modération des Fichiers Audio</h3>
                <div class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Fichier</th>
                                <th>Propriétaire</th>
                                <th>Date</th>
                                <th class="col-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="p in pistes" :key="p.id">
                                <td data-label="Fichier" style="color: white; word-break: break-word; font-weight: 600;">🎵 {{ p.nom_fichier }}</td>
                                <td data-label="Propriétaire" style="color: #50E380; font-weight: bold;">{{ p.proprietaire }}</td>
                                <td data-label="Date" style="color: #a3a8a5;">{{ p.date }}</td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <button @click="telechargerPisteAdmin(p)" class="btn btn-green" style="padding: 7px 12px !important; font-size: 0.8rem !important;" title="Télécharger la musique complète pour contrôle de sécurité">
                                            ⬇️ Télécharger
                                        </button>
                                        <button @click="supprimerPiste(p)" class="btn" style="background: #E35050 !important; color: white !important; padding: 7px 12px !important; font-size: 0.8rem !important;" title="Supprimer définitivement du serveur">
                                            🗑️ Supprimer
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 3 : SALLES D'ÉCHANGE -->
            <div v-if="ongletActif === 'echanges'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: white; margin-bottom: 20px;">Supervision des Salles</h3>
                <div class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Salle / Code</th>
                                <th>Participants</th>
                                <th>Statut</th>
                                <th class="col-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="e in echanges" :key="e.id">
                                <td data-label="Salle / Code">
                                    <div v-if="e.nom" style="color: white; font-weight: 600; margin-bottom: 2px;">{{ e.nom }}</div>
                                    <span style="color: #F4C457; font-family: monospace; font-weight: bold; font-size: 1rem;">{{ e.code }}</span>
                                </td>
                                <td data-label="Participants" style="color: white;">{{ e.createur }} <span style="color: #a3a8a5;">vs</span> {{ e.invite }}</td>
                                <td data-label="Statut">
                                    <span v-if="e.statut === 'termine'" style="color: #50E380;">✅ Terminé</span>
                                    <span v-else style="color: #F4C457;">⏳ En cours</span>
                                </td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <button @click="router.push(`/e/${e.code}`)" class="btn btn-yellow" style="padding: 7px 12px !important; font-size: 0.8rem !important;">
                                            Ouvrir
                                        </button>
                                        <button @click="supprimerEchange(e)" class="btn" style="background: #E35050 !important; color: white !important; padding: 7px 12px !important; font-size: 0.8rem !important;">
                                            🗑️
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 4 : TRANSFERTS DIRECTS -->
            <div v-if="ongletActif === 'transferts'" class="card card-green" style="width: 100%;">
                <h3 style="color: white; margin-bottom: 20px;">Liens de Transferts Directs</h3>
                <div class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Code</th>
                                <th>Fichier</th>
                                <th>Créateur</th>
                                <th>Téléch.</th>
                                <th class="col-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="t in transferts" :key="t.id">
                                <td data-label="Code">
                                    <span style="color: #50E380; font-family: monospace; font-weight: bold;">{{ t.code }}</span>
                                    <span v-if="t.est_expire" style="color: #E35050; font-size: 0.72rem; margin-left: 6px; border: 1px solid #E35050; padding: 1px 5px; border-radius: 6px;">EXPIRÉ</span>
                                </td>
                                <td data-label="Fichier" style="color: white; word-break: break-word;">🎵 {{ t.nom_fichier }}</td>
                                <td data-label="Créateur" style="color: #a3a8a5;">{{ t.createur }}</td>
                                <td data-label="Téléchargements" style="color: white; font-weight: bold;">
                                    ⬇️ {{ t.telechargements }}<template v-if="t.max_telechargements"> / {{ t.max_telechargements }}</template>
                                </td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <button @click="router.push(`/t/${t.code}`)" class="btn btn-green" style="padding: 7px 12px !important; font-size: 0.8rem !important;">
                                            Ouvrir
                                        </button>
                                        <button @click="supprimerTransfert(t)" class="btn" style="background: #E35050 !important; color: white !important; padding: 7px 12px !important; font-size: 0.8rem !important;">
                                            🗑️
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </main>
    </div>
</template>
