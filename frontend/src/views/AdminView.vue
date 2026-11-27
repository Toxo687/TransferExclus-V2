<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const ongletActif = ref('utilisateurs')

const stats = ref({
    total_utilisateurs: 0,
    total_pistes: 0,
    espace_total_mo: 0,
    total_echanges: 0,
    total_transferts: 0,
    total_quetes_actives: 0
})
const utilisateurs = ref([])
const pistes = ref([])
const echanges = ref([])
const transferts = ref([])
const recherches = ref([])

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
        recherches.value = data.quetes || []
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

const basculerPremium = async (user) => {
    try {
        const response = await fetch(`http://localhost:8000/api/admin/utilisateurs/${user.id}/premium`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            const resData = await response.json()
            showToast(
                resData.est_premium ? `${user.pseudo} est désormais Premium.` : `${user.pseudo} est repassé en compte Gratuit.`,
                'info'
            )
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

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
        a.download = piste.nom_fichier
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
        a.remove()

        showToast(`Téléchargement lancé : ${piste.nom_fichier}`, 'success')
    } catch (error) {
        showToast("Impossible de télécharger ce fichier.", 'error')
    }
}

const supprimerPiste = async (piste) => {
    const confirme = await askConfirm({
        title: 'Supprimer ce fichier pour tous les DJs ?',
        message: `Le fichier maître « ${piste.nom_fichier} » (${piste.nb_possesseurs} possesseur(s) : ${piste.possesseurs}) sera supprimé physiquement du serveur pour tout le monde.`,
        confirmText: 'Supprimer définitivement',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/admin/pistes/${piste.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Piste supprimée.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la suppression.", 'error')
    }
}

const supprimerEchange = async (echange) => {
    const confirme = await askConfirm({
        title: 'Fermer cette salle d’échange ?',
        message: `La salle ${echange.code}${echange.nom ? ` (${echange.nom})` : ''} sera définitivement fermée.`,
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
            showToast("Salle supprimée.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la suppression.", 'error')
    }
}

const supprimerTransfert = async (transfert) => {
    const confirme = await askConfirm({
        title: 'Révoquer ce lien de transfert ?',
        message: `Le code direct ${transfert.code} (${transfert.nom_fichier}) sera désactivé.`,
        confirmText: 'Révoquer',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/admin/transferts/${transfert.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Lien révoqué.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la révocation.", 'error')
    }
}

const supprimerRechercheAdmin = async (item) => {
    const confirme = await askConfirm({
        title: 'Supprimer cette recherche ?',
        message: `L'annonce « ${item.titre_recherche} » publiée par ${item.createur} sera retirée.`,
        confirmText: 'Supprimer',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/quetes/${item.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Recherche supprimée.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

onMounted(() => {
    chargerDashboard()
})
</script>

<template>
    <div class="page-shell">
        <header class="main-header" style="max-width: 1060px;">
            <div class="eyebrow-tag eyebrow-gold">
                <UiIcon name="shield" :size="14" />
                <span>Supervision & Modération</span>
            </div>
            <h1>Panneau <span class="highlight">Administrateur</span></h1>
            <p>Gérez les comptes DJs, contrôlez n'importe quel fichier audio et supervisez l'activité de la plateforme.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 52px;">
            Chargement des données d'administration...
        </div>

        <main v-else style="max-width: 1060px; width: 100%; margin: 0 auto;">
            <div class="admin-stats-grid">
                <div class="card card-green" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #50E380;">{{ stats.total_utilisateurs }}</div>
                    <div style="color: #98a09c; font-size: 0.85rem; margin-top: 6px;">DJs Inscrits</div>
                </div>
                <div class="card card-yellow" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #F4C457;">{{ stats.total_pistes }}</div>
                    <div style="color: #98a09c; font-size: 0.85rem; margin-top: 6px;">Fichiers uniques ({{ stats.espace_total_mo || 0 }} Mo)</div>
                </div>
                <div class="card card-green" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #50E380;">{{ stats.total_quetes_actives }}</div>
                    <div style="color: #98a09c; font-size: 0.85rem; margin-top: 6px;">Recherches Actives</div>
                </div>
                <div class="card card-yellow" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #F4C457;">{{ stats.total_echanges }}</div>
                    <div style="color: #98a09c; font-size: 0.85rem; margin-top: 6px;">Salles en Direct</div>
                </div>
                <div class="card card-green" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #50E380;">{{ stats.total_transferts }}</div>
                    <div style="color: #98a09c; font-size: 0.85rem; margin-top: 6px;">Transferts Directs</div>
                </div>
            </div>

            <div class="admin-tabs-bar">
                <button @click="ongletActif = 'utilisateurs'" class="btn" :class="ongletActif === 'utilisateurs' ? 'btn-yellow' : 'btn-ghost'">
                    <UiIcon name="users" :size="15" />
                    <span>Utilisateurs ({{ utilisateurs.length }})</span>
                </button>
                <button @click="ongletActif = 'pistes'" class="btn" :class="ongletActif === 'pistes' ? 'btn-green' : 'btn-ghost'">
                    <UiIcon name="disc" :size="15" />
                    <span>Pistes ({{ pistes.length }})</span>
                </button>
                <button @click="ongletActif = 'recherches'" class="btn" :class="ongletActif === 'recherches' ? 'btn-yellow' : 'btn-ghost'">
                    <UiIcon name="radar" :size="15" />
                    <span>Recherches ({{ recherches.length }})</span>
                </button>
                <button @click="ongletActif = 'echanges'" class="btn" :class="ongletActif === 'echanges' ? 'btn-green' : 'btn-ghost'">
                    <UiIcon name="exchange" :size="15" />
                    <span>Salles ({{ echanges.length }})</span>
                </button>
                <button @click="ongletActif = 'transferts'" class="btn" :class="ongletActif === 'transferts' ? 'btn-yellow' : 'btn-ghost'">
                    <UiIcon name="upload" :size="15" />
                    <span>Transferts ({{ transferts.length }})</span>
                </button>
            </div>

            <!-- ONGLET 1 : UTILISATEURS -->
            <div v-if="ongletActif === 'utilisateurs'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: #f4f6f5; margin-bottom: 20px;">Gestion des Comptes</h3>
                <div class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Pseudo</th>
                                <th>Email</th>
                                <th>Statut</th>
                                <th class="col-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="u in utilisateurs" :key="u.id">
                                <td data-label="Pseudo" style="color: #f4f6f5; font-weight: 700;">
                                    {{ u.pseudo }}
                                    <span v-if="u.est_admin" class="status-pill pill-gold" style="margin-left: 6px;">Admin</span>
                                    <span v-else-if="u.est_invite" class="status-pill pill-muted" style="margin-left: 6px;">Invité</span>
                                    <span v-if="u.est_premium && !u.est_invite" class="status-pill pill-green" style="margin-left: 6px;">Premium</span>
                                </td>
                                <td data-label="Email" style="color: #98a09c; word-break: break-all;">{{ u.est_invite ? 'Session temporaire' : u.email }}</td>
                                <td data-label="Statut">
                                    <span v-if="u.en_quarantaine" class="status-pill pill-danger">Quarantaine</span>
                                    <span v-else class="status-pill pill-green">Actif</span>
                                </td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <button
                                            v-if="!u.est_invite && !u.est_admin"
                                            @click="basculerPremium(u)"
                                            class="btn"
                                            :class="u.est_premium ? 'btn-ghost' : 'btn-yellow'"
                                            style="padding: 7px 12px !important; font-size: 0.78rem !important;"
                                        >
                                            <span>{{ u.est_premium ? 'Passer Gratuit' : 'Activer Premium' }}</span>
                                        </button>
                                        <button
                                            v-if="!u.est_admin"
                                            @click="basculerQuarantaine(u)"
                                            class="btn"
                                            :class="u.en_quarantaine ? 'btn-green' : 'btn-danger-soft'"
                                            style="padding: 7px 12px !important; font-size: 0.78rem !important;"
                                        >
                                            <span>{{ u.en_quarantaine ? 'Réhabiliter' : 'Quarantaine' }}</span>
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 2 : COFFRE-FORT FICHIERS AUDIO DÉDUPLIQUÉS -->
            <div v-if="ongletActif === 'pistes'" class="card card-green" style="width: 100%;">
                <h3 style="color: #f4f6f5; margin-bottom: 20px;">Coffre-fort Audio Dédupliqué (SHA-256)</h3>
                <div class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Fichier d'origine</th>
                                <th>1er Uploadeur</th>
                                <th>Possesseurs</th>
                                <th class="col-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="p in pistes" :key="p.id">
                                <td data-label="Fichier" style="color: #f4f6f5; word-break: break-word; font-weight: 600;">
                                    <div>{{ p.nom_fichier }}</div>
                                    <div class="mono" style="color: #626965; font-size: 0.73rem; margin-top: 3px;">
                                        SHA-256: {{ p.hash_court }}... • {{ p.taille_mo }} Mo
                                    </div>
                                </td>
                                <td data-label="1er Uploadeur" style="color: #50E380; font-weight: 600;">{{ p.proprietaire }}</td>
                                <td data-label="Possesseurs" style="color: #98a09c; font-size: 0.84rem;">
                                    <strong style="color: #f4f6f5;">{{ p.nb_possesseurs }}</strong> DJ(s)
                                    <span style="display: block; font-size: 0.76rem; color: #626965;">{{ p.possesseurs }}</span>
                                </td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <button @click="telechargerPisteAdmin(p)" class="btn btn-green" style="padding: 7px 12px !important; font-size: 0.8rem !important;">
                                            <UiIcon name="download" :size="14" />
                                            <span>Télécharger</span>
                                        </button>
                                        <button @click="supprimerPiste(p)" class="btn btn-danger-soft" style="padding: 7px 11px !important; font-size: 0.8rem !important;" title="Supprimer physiquement pour tous les DJs">
                                            <UiIcon name="trash" :size="14" />
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 3 : RECHERCHES -->
            <div v-if="ongletActif === 'recherches'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: #f4f6f5; margin-bottom: 20px;">Supervision des Recherches Musicales</h3>
                <div class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Titre recherché</th>
                                <th>Demandeur</th>
                                <th>Mode</th>
                                <th>Statut</th>
                                <th class="col-right">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="r in recherches" :key="r.id">
                                <td data-label="Titre" style="color: #f4f6f5; font-weight: 600;">{{ r.titre_recherche }}</td>
                                <td data-label="Demandeur" style="color: #F4C457;">{{ r.createur }}</td>
                                <td data-label="Mode">
                                    <span v-if="r.verification_auto" class="status-pill pill-green">Auto TikTok</span>
                                    <span v-else class="status-pill pill-muted">Manuel 20s</span>
                                </td>
                                <td data-label="Statut">
                                    <span v-if="r.statut === 'terminee'" class="status-pill pill-green">Terminée</span>
                                    <span v-else class="status-pill pill-gold">Active</span>
                                </td>
                                <td data-label="Action" class="col-right">
                                    <button @click="supprimerRechercheAdmin(r)" class="btn btn-danger-soft" style="padding: 7px 11px !important;">
                                        <UiIcon name="trash" :size="14" />
                                    </button>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 4 : SALLES D'ÉCHANGE -->
            <div v-if="ongletActif === 'echanges'" class="card card-green" style="width: 100%;">
                <h3 style="color: #f4f6f5; margin-bottom: 20px;">Supervision des Salles en Direct</h3>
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
                                    <div v-if="e.nom" style="color: #f4f6f5; font-weight: 600; margin-bottom: 2px;">{{ e.nom }}</div>
                                    <span class="mono" style="color: #F4C457; font-weight: 700;">{{ e.code }}</span>
                                </td>
                                <td data-label="Participants" style="color: #f4f6f5;">{{ e.createur }} <span style="color: #626965;">vs</span> {{ e.invite }}</td>
                                <td data-label="Statut">
                                    <span v-if="e.statut === 'termine'" class="status-pill pill-green">Terminé</span>
                                    <span v-else class="status-pill pill-gold">En cours</span>
                                </td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <button @click="router.push(`/e/${e.code}`)" class="btn btn-ghost" style="padding: 7px 12px !important; font-size: 0.8rem !important;">
                                            Ouvrir
                                        </button>
                                        <button @click="supprimerEchange(e)" class="btn btn-danger-soft" style="padding: 7px 11px !important;">
                                            <UiIcon name="trash" :size="14" />
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 5 : TRANSFERTS DIRECTS -->
            <div v-if="ongletActif === 'transferts'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: #f4f6f5; margin-bottom: 20px;">Liens de Transferts Directs</h3>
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
                                    <span class="mono" style="color: #50E380; font-weight: 700;">{{ t.code }}</span>
                                    <span v-if="t.est_expire" class="status-pill pill-danger" style="margin-left: 6px;">Expiré</span>
                                </td>
                                <td data-label="Fichier" style="color: #f4f6f5; word-break: break-word;">{{ t.nom_fichier }}</td>
                                <td data-label="Créateur" style="color: #98a09c;">{{ t.createur }}</td>
                                <td data-label="Téléchargements" style="color: #f4f6f5; font-weight: 700;">
                                    {{ t.telechargements }}<template v-if="t.max_telechargements"> / {{ t.max_telechargements }}</template>
                                </td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <button @click="router.push(`/t/${t.code}`)" class="btn btn-ghost" style="padding: 7px 12px !important; font-size: 0.8rem !important;">
                                            Ouvrir
                                        </button>
                                        <button @click="supprimerTransfert(t)" class="btn btn-danger-soft" style="padding: 7px 11px !important;">
                                            <UiIcon name="trash" :size="14" />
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
