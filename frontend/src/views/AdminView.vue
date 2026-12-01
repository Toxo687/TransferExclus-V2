<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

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
    total_quetes_actives: 0,
    demandes_artistes_attente: 0,
    signalements_ouverts: 0
})
const utilisateurs = ref([])
const pistes = ref([])
const echanges = ref([])
const transferts = ref([])
const recherches = ref([])
const signalements = ref([])

const recherchePistesAdmin = ref('')
const pagePistesAdmin = ref(1)
const pistesAdminFiltrees = computed(() => {
    const q = recherchePistesAdmin.value.trim().toLowerCase()
    if (!q) return pistes.value
    return pistes.value.filter(p =>
        (p.nom_fichier || '').toLowerCase().includes(q) ||
        (p.proprietaire || '').toLowerCase().includes(q) ||
        (p.possesseurs || '').toLowerCase().includes(q)
    )
})
const totalPagesPistesAdmin = computed(() => Math.max(1, Math.ceil(pistesAdminFiltrees.value.length / 20)))
const pistesAdminPaginees = computed(() => {
    const start = (pagePistesAdmin.value - 1) * 20
    return pistesAdminFiltrees.value.slice(start, start + 20)
})
watch(recherchePistesAdmin, () => { pagePistesAdmin.value = 1 })

// Dossier d'enquête Admin ouvert
const dossierActif = ref(null)
const isLoadingDossier = ref(false)
const noteAdminDossier = ref('')
const isProcessingDecision = ref(false)

const chargerDashboard = async () => {
    if (!token) {
        router.push('/connexion')
        return
    }

    try {
        const response = await fetch('/api/admin/dashboard', {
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
        signalements.value = data.signalements || []
    } catch (error) {
        showToast("Impossible de charger le panneau Admin.", 'error')
    } finally {
        isLoading.value = false
    }
}

const ouvrirDossierSignalement = async (sigId) => {
    isLoadingDossier.value = true
    dossierActif.value = null
    noteAdminDossier.value = ''

    try {
        const res = await fetch(`/api/admin/signalements/${sigId}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) {
            showToast("Impossible de charger ce dossier de signalement.", 'error')
            return
        }
        const data = await res.json()
        dossierActif.value = data
        noteAdminDossier.value = data.note_admin || ''
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isLoadingDossier.value = false
    }
}

const appliquerSanctionArnaque = async () => {
    if (!dossierActif.value) return
    const accusePseudo = dossierActif.value.accuse?.pseudo || 'ce compte'
    const ok = await askConfirm({
        title: `Sanctionner ${accusePseudo} ?`,
        message: `La musique issue de l'échange sera immédiatement retirée de la bibliothèque de ${accusePseudo} et son compte sera placé en quarantaine (banni).`,
        confirmText: 'Retirer la piste & bannir',
        danger: true
    })
    if (!ok) return

    isProcessingDecision.value = true
    try {
        const res = await fetch(`/api/admin/signalements/${dossierActif.value.id}/sanctionner`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ note_admin: noteAdminDossier.value || null })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Erreur lors de l'application de la sanction.", 'error')
            return
        }
        showToast(data.message || "Sanction appliquée.", 'success', 4500)
        dossierActif.value = null
        await chargerDashboard()
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isProcessingDecision.value = false
    }
}

const classerSansSuite = async () => {
    if (!dossierActif.value) return
    isProcessingDecision.value = true
    try {
        const res = await fetch(`/api/admin/signalements/${dossierActif.value.id}/classer`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ note_admin: noteAdminDossier.value || null })
        })
        if (res.ok) {
            showToast("Dossier classé sans suite.", 'info')
            dossierActif.value = null
            await chargerDashboard()
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isProcessingDecision.value = false
    }
}

const reglerVolumeAdmin = (event) => {
    event.target.volume = 0.2
}

const basculerQuarantaine = async (user) => {
    try {
        const response = await fetch(`/api/admin/utilisateurs/${user.id}/quarantaine`, {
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
        const response = await fetch(`/api/admin/utilisateurs/${user.id}/premium`, {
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

const gererArtiste = async (user, action) => {
    try {
        const response = await fetch(`/api/admin/utilisateurs/${user.id}/artiste`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ action })
        })
        const resData = await response.json().catch(() => ({}))
        if (response.ok) {
            if (action === 'valider') {
                showToast(`${user.pseudo} est désormais Artiste Vérifié (avec statut Premium actif).`, 'success')
            } else if (action === 'refuser') {
                showToast(`Demande Artiste de ${user.pseudo} refusée.`, 'info')
            } else {
                showToast(`Statut Artiste retiré pour ${user.pseudo}.`, 'warning')
            }
            await chargerDashboard()
        } else {
            showToast(resData.detail || "Action impossible.", 'error')
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

const telechargerPisteAdmin = async (piste) => {
    try {
        const response = await fetch(`/api/admin/pistes/${piste.id}/telecharger`, {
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
        const response = await fetch(`/api/admin/pistes/${piste.id}`, {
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
        const response = await fetch(`/api/admin/echanges/${echange.id}`, {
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
        const response = await fetch(`/api/admin/transferts/${transfert.id}`, {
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
        const response = await fetch(`/api/quetes/${item.id}`, {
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
        <header class="main-header">
            <h1>Administration</h1>
            <p>Comptes, certifications artistes, coffre-fort audio et instruction des signalements.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: #9FB2BF; padding: 52px;">
            Chargement des données d'administration...
        </div>

        <main v-else style="max-width: 1060px; width: 100%; margin: 0 auto;">
            <div class="admin-stats-grid">
                <div class="card card-green" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #15CBB8;">{{ stats.total_utilisateurs }}</div>
                    <div style="color: #9FB2BF; font-size: 0.85rem; margin-top: 6px;">DJs Inscrits</div>
                </div>
                <div class="card card-yellow" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #FFC04D;">{{ stats.total_pistes }}</div>
                    <div style="color: #9FB2BF; font-size: 0.85rem; margin-top: 6px;">Fichiers uniques ({{ stats.espace_total_mo || 0 }} Mo)</div>
                </div>
                <div class="card card-green" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #15CBB8;">{{ stats.total_quetes_actives }}</div>
                    <div style="color: #9FB2BF; font-size: 0.85rem; margin-top: 6px;">Recherches Actives</div>
                </div>
                <div class="card card-yellow" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800; color: #FFC04D;">{{ stats.total_echanges }}</div>
                    <div style="color: #9FB2BF; font-size: 0.85rem; margin-top: 6px;">Salles en Direct</div>
                </div>
                <div class="card card-green" style="padding: 24px; text-align: center;">
                    <div style="font-size: 2rem; font-weight: 800;" :style="{ color: stats.signalements_ouverts > 0 ? '#E35050' : '#15CBB8' }">
                        {{ stats.signalements_ouverts }}
                    </div>
                    <div style="color: #9FB2BF; font-size: 0.85rem; margin-top: 6px;">Signalements Ouverts</div>
                </div>
            </div>

            <!-- BANDEAU SIGNALEMENTS OUVERTS -->
            <div
                v-if="stats.signalements_ouverts > 0"
                style="background: rgba(227, 80, 80, 0.09); border: 1px solid rgba(227, 80, 80, 0.35); border-radius: 14px; padding: 14px 20px; margin-bottom: 16px; display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap;"
            >
                <div style="display: flex; align-items: center; gap: 10px; color: #FAF6F0; font-size: 0.92rem;">
                    <UiIcon name="flag" :size="18" style="color: #E35050;" />
                    <span>
                        <strong style="color: #eb7b7b;">{{ stats.signalements_ouverts }}</strong>
                        signalement(s) d'échange en attente de vérification.
                    </span>
                </div>
                <button v-if="ongletActif !== 'signalements'" @click="ongletActif = 'signalements'" class="btn btn-danger-soft" style="width: auto; padding: 8px 14px !important; font-size: 0.82rem !important;">
                    <span>Ouvrir les dossiers</span>
                </button>
            </div>

            <!-- BANDEAU DEMANDES ARTISTES EN ATTENTE -->
            <div
                v-if="stats.demandes_artistes_attente > 0"
                style="background: rgba(255, 192, 77, 0.09); border: 1px solid rgba(255, 192, 77, 0.35); border-radius: 14px; padding: 14px 20px; margin-bottom: 22px; display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap;"
            >
                <div style="display: flex; align-items: center; gap: 10px; color: #FAF6F0; font-size: 0.92rem;">
                    <UiIcon name="badge-check" :size="18" style="color: #FFC04D;" />
                    <span>
                        <strong style="color: #FFC04D;">{{ stats.demandes_artistes_attente }}</strong>
                        demande(s) de certification Artiste en attente de validation manuelle.
                    </span>
                </div>
                <button v-if="ongletActif !== 'utilisateurs'" @click="ongletActif = 'utilisateurs'" class="btn btn-yellow" style="width: auto; padding: 8px 14px !important; font-size: 0.82rem !important;">
                    <span>Examiner</span>
                </button>
            </div>

            <div class="admin-tabs-bar">
                <button @click="ongletActif = 'utilisateurs'" class="btn" :class="ongletActif === 'utilisateurs' ? 'btn-yellow' : 'btn-ghost'">
                    <UiIcon name="users" :size="15" />
                    <span>Utilisateurs ({{ utilisateurs.length }})</span>
                </button>
                <button @click="ongletActif = 'signalements'" class="btn" :class="ongletActif === 'signalements' ? 'btn-yellow' : 'btn-ghost'">
                    <UiIcon name="flag" :size="15" />
                    <span>Signalements ({{ signalements.length }})</span>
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

            <!-- ONGLET SIGNALEMENTS D'ÉCHANGES -->
            <div v-if="ongletActif === 'signalements'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: #FAF6F0; margin-bottom: 8px;">Dossiers de Signalements (Échanges uniquement)</h3>
                <p style="font-size: 0.85rem; margin-bottom: 20px;">
                    Ouvrez un dossier pour écouter les pistes intégrales en mode 100 % invisible et consulter l'archive du tchat.
                </p>

                <div v-if="signalements.length === 0" style="padding: 36px 20px; text-align: center; color: #657B8A;">
                    Aucun signalement enregistré sur la plateforme.
                </div>

                <div v-else class="admin-table-wrap">
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Origine</th>
                                <th>Plaignant vs Mis en cause</th>
                                <th>Motif</th>
                                <th>Statut</th>
                                <th class="col-right">Enquête</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="s in signalements" :key="s.id">
                                <td data-label="Origine">
                                    <span class="mono" style="color: #FFC04D; font-weight: 700;">{{ s.reference }}</span>
                                    <span style="display: block; font-size: 0.75rem; color: #657B8A;">{{ s.date }}</span>
                                </td>
                                <td data-label="Participants" style="color: #FAF6F0;">
                                    <strong style="color: #15CBB8;">{{ s.plaignant }}</strong>
                                    <span style="color: #657B8A;"> signale </span>
                                    <strong style="color: #eb7b7b;">{{ s.accuse }}</strong>
                                </td>
                                <td data-label="Motif" style="color: #d6dcd9; font-size: 0.86rem;">
                                    {{ s.motif_libelle }}
                                </td>
                                <td data-label="Statut">
                                    <span v-if="s.statut === 'ouvert'" class="status-pill pill-danger">Ouvert</span>
                                    <span v-else-if="s.statut === 'sanctionne'" class="status-pill pill-green">Sanctionné</span>
                                    <span v-else class="status-pill pill-muted">Classé</span>
                                </td>
                                <td data-label="Enquête" class="col-right">
                                    <button @click="ouvrirDossierSignalement(s.id)" class="btn btn-yellow" style="padding: 7px 14px !important; font-size: 0.8rem !important;">
                                        <UiIcon name="eye" :size="14" />
                                        <span>Inspecter</span>
                                    </button>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 1 : UTILISATEURS -->
            <div v-if="ongletActif === 'utilisateurs'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: #FAF6F0; margin-bottom: 20px;">Gestion des Comptes</h3>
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
                                <td data-label="Pseudo" style="color: #FAF6F0; font-weight: 700;">
                                    <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
                                        <span>{{ u.pseudo }}</span>
                                        <span v-if="u.est_admin" class="status-pill pill-gold">Admin</span>
                                        <span v-else-if="u.est_invite" class="status-pill pill-muted">Invité</span>
                                        <span v-if="u.est_artiste" class="status-pill pill-gold">
                                            <UiIcon name="badge-check" :size="12" />
                                            <span>Artiste</span>
                                        </span>
                                        <span v-else-if="u.statut_demande_artiste === 'en_attente'" class="status-pill pill-gold">
                                            <UiIcon name="clock" :size="12" />
                                            <span>Demande Artiste</span>
                                        </span>
                                        <span v-if="u.est_premium && !u.est_invite" class="status-pill pill-green">
                                            Premium<template v-if="!u.premium_permanent && u.jours_premium_restants"> · {{ u.jours_premium_restants }}j</template>
                                        </span>
                                        <span v-else-if="!u.est_invite" class="status-pill pill-muted">Gratuit</span>
                                    </div>
                                    <div v-if="u.lien_reseau_artiste" style="margin-top: 5px; font-weight: 500; font-size: 0.78rem;">
                                        <a
                                            :href="u.lien_reseau_artiste.startsWith('http') ? u.lien_reseau_artiste : `https://${u.lien_reseau_artiste}`"
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            style="color: #FFC04D; text-decoration: underline;"
                                        >
                                            Profil réseau déclaré : {{ u.lien_reseau_artiste }}
                                        </a>
                                    </div>
                                </td>
                                <td data-label="Email" style="color: #9FB2BF; word-break: break-all;">{{ u.est_invite ? 'Session temporaire' : u.email }}</td>
                                <td data-label="Statut">
                                    <span v-if="u.en_quarantaine" class="status-pill pill-danger">Quarantaine</span>
                                    <span v-else class="status-pill pill-green">Actif</span>
                                </td>
                                <td data-label="Actions" class="col-right">
                                    <div class="admin-row-btns">
                                        <template v-if="!u.est_invite && u.statut_demande_artiste === 'en_attente' && !u.est_artiste">
                                            <button
                                                @click="gererArtiste(u, 'valider')"
                                                class="btn btn-green"
                                                style="padding: 7px 12px !important; font-size: 0.78rem !important;"
                                            >
                                                <UiIcon name="badge-check" :size="13" />
                                                <span>Valider Artiste</span>
                                            </button>
                                            <button
                                                @click="gererArtiste(u, 'refuser')"
                                                class="btn btn-danger-soft"
                                                style="padding: 7px 12px !important; font-size: 0.78rem !important;"
                                            >
                                                <span>Refuser</span>
                                            </button>
                                        </template>
                                        <button
                                            v-else-if="!u.est_invite && u.est_artiste"
                                            @click="gererArtiste(u, 'retirer')"
                                            class="btn btn-ghost"
                                            style="padding: 7px 12px !important; font-size: 0.78rem !important;"
                                        >
                                            <span>Retirer Artiste</span>
                                        </button>
                                        <button
                                            v-else-if="!u.est_invite"
                                            @click="gererArtiste(u, 'valider')"
                                            class="btn btn-ghost"
                                            style="padding: 7px 12px !important; font-size: 0.78rem !important;"
                                        >
                                            <UiIcon name="badge-check" :size="13" />
                                            <span>Certifier Artiste</span>
                                        </button>
                                        <button
                                            v-if="!u.est_invite && !u.est_admin && !u.est_artiste"
                                            @click="basculerPremium(u)"
                                            class="btn"
                                            :class="u.est_premium ? 'btn-ghost' : 'btn-yellow'"
                                            style="padding: 7px 12px !important; font-size: 0.78rem !important;"
                                        >
                                            <span>{{ u.est_premium ? 'Retirer Premium' : 'Donner Premium' }}</span>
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
                <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 18px;">
                    <h3 style="color: #FAF6F0; margin: 0;">Coffre-fort Audio Dédupliqué ({{ pistesAdminFiltrees.length }})</h3>
                    <input
                        v-model="recherchePistesAdmin"
                        type="text"
                        placeholder="Rechercher un titre ou un DJ..."
                        class="input-field green-focus"
                        style="max-width: 320px; min-height: 40px; padding: 8px 13px !important;"
                    >
                </div>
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
                            <tr v-for="p in pistesAdminPaginees" :key="p.id">
                                <td data-label="Fichier" style="color: #FAF6F0; word-break: break-word; font-weight: 600;">
                                    <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                        <span>{{ p.nom_fichier }}</span>
                                        <CertifiedStamp :artiste="p.artiste_certifie_pseudo" compact />
                                    </div>
                                    <div class="mono" style="color: #657B8A; font-size: 0.73rem; margin-top: 3px;">
                                        SHA-256: {{ p.hash_court }}... • {{ p.taille_mo }} Mo
                                    </div>
                                </td>
                                <td data-label="1er Uploadeur" style="color: #15CBB8; font-weight: 600;">{{ p.proprietaire }}</td>
                                <td data-label="Possesseurs" style="color: #9FB2BF; font-size: 0.84rem;">
                                    <strong style="color: #FAF6F0;">{{ p.nb_possesseurs }}</strong> DJ(s)
                                    <span style="display: block; font-size: 0.76rem; color: #657B8A;">{{ p.possesseurs }}</span>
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

                <div v-if="totalPagesPistesAdmin > 1" style="display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-top: 16px; margin-top: 8px; border-top: 1px solid rgba(255,244,230,0.08);">
                    <button type="button" class="btn btn-ghost" style="min-height: 36px; padding: 6px 12px !important;" :disabled="pagePistesAdmin <= 1" @click="pagePistesAdmin--">
                        <UiIcon name="chevron-left" :size="14" />
                        <span>Précédent</span>
                    </button>
                    <span class="mono" style="font-size: 0.8rem; color: #9FB2BF;">Page {{ pagePistesAdmin }} / {{ totalPagesPistesAdmin }}</span>
                    <button type="button" class="btn btn-ghost" style="min-height: 36px; padding: 6px 12px !important;" :disabled="pagePistesAdmin >= totalPagesPistesAdmin" @click="pagePistesAdmin++">
                        <span>Suivant</span>
                        <UiIcon name="chevron-right" :size="14" />
                    </button>
                </div>
            </div>

            <!-- ONGLET 3 : RECHERCHES -->
            <div v-if="ongletActif === 'recherches'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: #FAF6F0; margin-bottom: 20px;">Supervision des Recherches Musicales</h3>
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
                                <td data-label="Titre" style="color: #FAF6F0; font-weight: 600;">{{ r.titre_recherche }}</td>
                                <td data-label="Demandeur" style="color: #FFC04D;">{{ r.createur }}</td>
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
                <h3 style="color: #FAF6F0; margin-bottom: 20px;">Supervision des Salles en Direct</h3>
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
                                    <div v-if="e.nom" style="color: #FAF6F0; font-weight: 600; margin-bottom: 2px;">{{ e.nom }}</div>
                                    <span class="mono" style="color: #FFC04D; font-weight: 700;">{{ e.code }}</span>
                                </td>
                                <td data-label="Participants" style="color: #FAF6F0;">{{ e.createur }} <span style="color: #657B8A;">vs</span> {{ e.invite }}</td>
                                <td data-label="Statut">
                                    <span v-if="e.statut === 'termine'" class="status-pill pill-green">Terminé</span>
                                    <span v-else-if="e.statut === 'annule'" class="status-pill pill-muted">Annulé</span>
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
                <h3 style="color: #FAF6F0; margin-bottom: 20px;">Liens de Transferts Directs</h3>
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
                                    <span class="mono" style="color: #15CBB8; font-weight: 700;">{{ t.code }}</span>
                                    <span v-if="t.est_expire" class="status-pill pill-danger" style="margin-left: 6px;">Expiré</span>
                                </td>
                                <td data-label="Fichier" style="color: #FAF6F0; word-break: break-word;">{{ t.nom_fichier }}</td>
                                <td data-label="Créateur" style="color: #9FB2BF;">{{ t.createur }}</td>
                                <td data-label="Téléchargements" style="color: #FAF6F0; font-weight: 700;">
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

        <!-- MODALE D'ENQUÊTE INVISIBLE & SANCTION 1 CLIC -->
        <div v-if="isLoadingDossier || dossierActif" class="modal-overlay" style="display: flex;" @click="dossierActif = null">
            <div class="card card-yellow" style="max-width: 760px; width: 100%; max-height: 92vh; overflow-y: auto;" @click.stop>
                <div v-if="isLoadingDossier" style="text-align: center; padding: 40px; color: #9FB2BF;">
                    Ouverture du dossier sécurisé...
                </div>

                <template v-else-if="dossierActif">
                    <div style="display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 18px;">
                        <div>
                            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px;">
                                <span class="status-pill pill-gold">Dossier #{{ dossierActif.id }}</span>
                                <span v-if="dossierActif.statut === 'ouvert'" class="status-pill pill-danger">En attente de décision</span>
                                <span v-else-if="dossierActif.statut === 'sanctionne'" class="status-pill pill-green">Sanctionné</span>
                                <span v-else class="status-pill pill-muted">Classé sans suite</span>
                                <span class="mono" style="font-size: 0.76rem; color: #657B8A;">{{ dossierActif.date }}</span>
                            </div>
                            <h2 style="color: #FAF6F0; font-size: 1.3rem; margin: 0;">
                                {{ dossierActif.motif_libelle }}
                            </h2>
                        </div>
                        <button type="button" @click="dossierActif = null" style="background: none; border: none; color: #9FB2BF; cursor: pointer;">
                            <UiIcon name="x" :size="20" />
                        </button>
                    </div>

                    <!-- PLAIGNANT VS ACCUSÉ -->
                    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; margin-bottom: 18px;">
                        <div style="background: rgba(21,203,184,0.06); border: 1px solid rgba(21,203,184,0.24); border-radius: 12px; padding: 14px;">
                            <div style="font-size: 0.75rem; color: #9FB2BF; text-transform: uppercase; font-weight: 700;">Plaignant (Victime déclarée)</div>
                            <div style="color: #15CBB8; font-weight: 800; font-size: 1.05rem; margin-top: 4px;">{{ dossierActif.plaignant.pseudo }}</div>
                            <div style="color: #9FB2BF; font-size: 0.78rem;">{{ dossierActif.plaignant.email }}</div>
                        </div>

                        <div style="background: rgba(227,80,80,0.07); border: 1px solid rgba(227,80,80,0.28); border-radius: 12px; padding: 14px;">
                            <div style="display: flex; align-items: center; justify-content: space-between;">
                                <span style="font-size: 0.75rem; color: #9FB2BF; text-transform: uppercase; font-weight: 700;">Mis en cause</span>
                                <span v-if="dossierActif.accuse.en_quarantaine" class="status-pill pill-danger">Déjà banni</span>
                            </div>
                            <div style="color: #eb7b7b; font-weight: 800; font-size: 1.05rem; margin-top: 4px;">{{ dossierActif.accuse.pseudo }}</div>
                            <div style="color: #9FB2BF; font-size: 0.78rem;">{{ dossierActif.accuse.email }}</div>
                        </div>
                    </div>

                    <div v-if="dossierActif.details" style="background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 14px 16px; margin-bottom: 18px;">
                        <div style="font-size: 0.76rem; color: #FFC04D; font-weight: 700; margin-bottom: 4px;">Déclaration du plaignant :</div>
                        <p style="color: #e6eae8; font-size: 0.88rem; margin: 0; white-space: pre-line;">{{ dossierActif.details }}</p>
                    </div>

                    <!-- ÉCOUTE COMPLÈTE 100 % INVISIBLE DES DEUX PISTES -->
                    <div style="margin-bottom: 20px;">
                        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 10px;">
                            <UiIcon name="waveform" :size="16" style="color: #15CBB8;" />
                            <strong style="color: #FAF6F0; font-size: 0.94rem;">Écoute intégrale Admin (100 % fantôme — zéro impact stats)</strong>
                        </div>

                        <div style="display: flex; flex-direction: column; gap: 12px;">
                            <div style="background: rgba(13,13,16,0.6); border: 1px solid rgba(227,80,80,0.28); border-radius: 12px; padding: 14px 16px;">
                                <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-bottom: 8px;">
                                    <span style="font-size: 0.8rem; color: #eb7b7b; font-weight: 700;">
                                        1. Fichier suspect envoyé par {{ dossierActif.accuse.pseudo }} :
                                    </span>
                                    <CertifiedStamp v-if="dossierActif.piste_suspecte_recue?.artiste_certifie_pseudo" :artiste="dossierActif.piste_suspecte_recue.artiste_certifie_pseudo" compact />
                                </div>
                                <template v-if="dossierActif.piste_suspecte_recue && dossierActif.piste_suspecte_recue.disponible">
                                    <div style="color: #FAF6F0; font-weight: 600; font-size: 0.9rem; margin-bottom: 8px;">
                                        {{ dossierActif.piste_suspecte_recue.nom_fichier }} ({{ dossierActif.piste_suspecte_recue.taille_mo }} Mo)
                                    </div>
                                    <audio
                                        controls
                                        controlslist="nodownload"
                                        :src="`/api/admin/pistes/${dossierActif.piste_suspecte_recue.id}/ecouter-complet?token=${token}`"
                                        @loadedmetadata="reglerVolumeAdmin"
                                        style="width: 100%; height: 38px;"
                                    ></audio>
                                </template>
                                <div v-else style="color: #657B8A; font-size: 0.84rem;">Aucune piste déposée ou fichier purgé.</div>
                            </div>

                            <div style="background: rgba(13,13,16,0.6); border: 1px solid rgba(21,203,184,0.24); border-radius: 12px; padding: 14px 16px;">
                                <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-bottom: 8px;">
                                    <span style="font-size: 0.8rem; color: #15CBB8; font-weight: 700;">
                                        2. Fichier de {{ dossierActif.plaignant.pseudo }} récupéré par {{ dossierActif.accuse.pseudo }} :
                                    </span>
                                    <span v-if="dossierActif.piste_victime_obtenue?.encore_dans_biblio_accuse" class="status-pill pill-gold">
                                        Présent dans la biblio de {{ dossierActif.accuse.pseudo }}
                                    </span>
                                    <span v-else class="status-pill pill-muted">Retiré de sa bibliothèque</span>
                                </div>
                                <template v-if="dossierActif.piste_victime_obtenue && dossierActif.piste_victime_obtenue.disponible">
                                    <div style="color: #FAF6F0; font-weight: 600; font-size: 0.9rem; margin-bottom: 8px;">
                                        {{ dossierActif.piste_victime_obtenue.nom_fichier }} ({{ dossierActif.piste_victime_obtenue.taille_mo }} Mo)
                                    </div>
                                    <audio
                                        controls
                                        controlslist="nodownload"
                                        :src="`/api/admin/pistes/${dossierActif.piste_victime_obtenue.id}/ecouter-complet?token=${token}`"
                                        @loadedmetadata="reglerVolumeAdmin"
                                        style="width: 100%; height: 38px;"
                                    ></audio>
                                </template>
                                <div v-else style="color: #657B8A; font-size: 0.84rem;">Aucun fichier transmis.</div>
                            </div>
                        </div>
                    </div>

                    <!-- ARCHIVE DU TCHAT DE LA SALLE (OU CONTEXTE RECHERCHE) -->
                    <div style="margin-bottom: 20px;">
                        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 10px;">
                            <UiIcon name="message-square" :size="16" style="color: #FFC04D;" />
                            <strong style="color: #FAF6F0; font-size: 0.94rem;">
                                {{ dossierActif.type_source === 'echange_direct'
                                    ? `Archive confidentielle du tchat (Salle #${dossierActif.contexte?.code || '?'})`
                                    : `Contexte de la Recherche « ${dossierActif.contexte?.quete_titre || ''} »`
                                }}
                            </strong>
                        </div>

                        <div
                            v-if="dossierActif.type_source === 'echange_direct'"
                            style="max-height: 240px; overflow-y: auto; background: #0B1218; border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 12px 14px; display: flex; flex-direction: column; gap: 8px;"
                        >
                            <div v-if="dossierActif.messages_archives.length === 0" style="color: #657B8A; font-size: 0.84rem; text-align: center; padding: 16px;">
                                Aucun message archivé pour cette salle.
                            </div>
                            <div
                                v-for="m in dossierActif.messages_archives"
                                :key="m.id"
                                style="font-size: 0.83rem; padding: 7px 10px; border-radius: 8px;"
                                :style="m.type_message === 'systeme'
                                    ? 'background: rgba(255,255,255,0.03); color: #9FB2BF;'
                                    : (m.est_accuse
                                        ? 'background: rgba(227,80,80,0.1); border-left: 3px solid #E35050; color: #FAF6F0;'
                                        : 'background: rgba(21,203,184,0.08); border-left: 3px solid #15CBB8; color: #FAF6F0;')"
                            >
                                <div style="display: flex; justify-content: space-between; font-size: 0.72rem; opacity: 0.75; margin-bottom: 2px;">
                                    <strong>{{ m.auteur_pseudo }}</strong>
                                    <span class="mono">{{ m.horodatage }}</span>
                                </div>
                                <div>{{ m.contenu }}</div>
                            </div>
                        </div>

                        <div v-else style="background: #0B1218; border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 14px 16px; font-size: 0.85rem; color: #9FB2BF;">
                            Mode : <strong style="color: #FAF6F0;">{{ dossierActif.contexte?.verification_auto ? `Reconnaissance TikTok (${dossierActif.contexte.score_confiance} %)` : 'Validation manuelle 20s' }}</strong>
                            <div v-if="dossierActif.contexte?.lien_tiktok" style="margin-top: 6px;">
                                Lien TikTok de référence :
                                <a :href="dossierActif.contexte.lien_tiktok" target="_blank" rel="noopener noreferrer" style="color: #FFC04D;">
                                    {{ dossierActif.contexte.lien_tiktok }}
                                </a>
                            </div>
                        </div>
                    </div>

                    <!-- NOTE ADMIN & ACTIONS DE SANCTION EN 1 CLIC -->
                    <div style="padding-top: 16px; border-top: 1px solid rgba(255,255,255,0.08);">
                        <input
                            v-model="noteAdminDossier"
                            type="text"
                            maxlength="400"
                            placeholder="Note interne d'administration (optionnel)"
                            class="input-field yellow-focus"
                            style="margin-bottom: 14px;"
                        >

                        <div style="display: flex; gap: 10px; justify-content: flex-end; flex-wrap: wrap;">
                            <button
                                v-if="dossierActif.statut !== 'classe'"
                                type="button"
                                @click="classerSansSuite"
                                class="btn btn-ghost"
                                :disabled="isProcessingDecision"
                            >
                                <span>Classer sans suite</span>
                            </button>

                            <button
                                type="button"
                                @click="appliquerSanctionArnaque"
                                class="btn btn-yellow"
                                style="background: #E35050 !important; color: #ffffff !important;"
                                :disabled="isProcessingDecision"
                            >
                                <UiIcon name="shield" :size="16" />
                                <span>Retirer la piste volée & bannir {{ dossierActif.accuse.pseudo }}</span>
                            </button>
                        </div>
                    </div>
                </template>
            </div>
        </div>
    </div>
</template>
