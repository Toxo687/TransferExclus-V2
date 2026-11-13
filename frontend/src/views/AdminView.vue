<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const ongletActif = ref('utilisateurs') // 'utilisateurs', 'pistes', 'echanges'

const stats = ref({ total_utilisateurs: 0, total_pistes: 0, total_echanges: 0, total_transferts: 0 })
const utilisateurs = ref([])
const pistes = ref([])
const echanges = ref([])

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
            router.push('/')
            return
        }

        const data = await response.json()
        stats.value = data.stats
        utilisateurs.value = data.utilisateurs
        pistes.value = data.pistes
        echanges.value = data.echanges
    } catch (error) {
        console.error("Erreur chargement admin", error)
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
            await chargerDashboard()
        } else {
            const err = await response.json()
            alert(err.detail || "Action impossible.")
        }
    } catch (error) {
        console.error(error)
    }
}

const supprimerPiste = async (pisteId) => {
    if (!confirm("Supprimer définitivement cette piste du serveur ?")) return
    try {
        const response = await fetch(`http://localhost:8000/api/admin/pistes/${pisteId}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) await chargerDashboard()
    } catch (error) {
        console.error(error)
    }
}

const supprimerEchange = async (echangeId) => {
    if (!confirm("Fermer et supprimer cette salle d'échange ?")) return
    try {
        const response = await fetch(`http://localhost:8000/api/admin/echanges/${echangeId}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) await chargerDashboard()
    } catch (error) {
        console.error(error)
    }
}

onMounted(() => {
    chargerDashboard()
})
</script>

<template>
    <div style="min-height: 100vh; padding: 20px;">
        <div style="margin-bottom: 20px;">
            <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-weight: bold;">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Tour de Contrôle <span class="highlight">Admin</span></h1>
            <p>Gérez les DJs, modérez les fichiers audio et supervisez les salles d'échange.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 40px;">
            Chargement du panneau d'administration... ⏳
        </div>

        <main v-else style="max-width: 1000px; margin: 0 auto;">
            <!-- CARTES STATISTIQUES -->
            <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-bottom: 30px;">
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
            <div style="display: flex; gap: 10px; margin-bottom: 20px; flex-wrap: wrap;">
                <button @click="ongletActif = 'utilisateurs'" class="btn" :class="ongletActif === 'utilisateurs' ? 'btn-yellow' : ''" :style="ongletActif !== 'utilisateurs' ? 'background: rgba(255,255,255,0.08); color: white;' : ''">
                    👥 Utilisateurs ({{ utilisateurs.length }})
                </button>
                <button @click="ongletActif = 'pistes'" class="btn" :class="ongletActif === 'pistes' ? 'btn-green' : ''" :style="ongletActif !== 'pistes' ? 'background: rgba(255,255,255,0.08); color: white;' : ''">
                    🎵 Pistes Audio ({{ pistes.length }})
                </button>
                <button @click="ongletActif = 'echanges'" class="btn" :class="ongletActif === 'echanges' ? 'btn-yellow' : ''" :style="ongletActif !== 'echanges' ? 'background: rgba(255,255,255,0.08); color: white;' : ''">
                    🤝 Salles d'Échange ({{ echanges.length }})
                </button>
            </div>

            <!-- ONGLET 1 : UTILISATEURS -->
            <div v-if="ongletActif === 'utilisateurs'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: white; margin-bottom: 20px;">Gestion des Comptes</h3>
                <div style="overflow-x: auto;">
                    <table style="width: 100%; border-collapse: collapse; text-align: left;">
                        <thead>
                            <tr style="border-bottom: 1px solid rgba(255,255,255,0.1); color: #a3a8a5; font-size: 0.85rem;">
                                <th style="padding: 12px;">Pseudo</th>
                                <th style="padding: 12px;">Email</th>
                                <th style="padding: 12px;">Statut</th>
                                <th style="padding: 12px; text-align: right;">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="u in utilisateurs" :key="u.id" style="border-bottom: 1px solid rgba(255,255,255,0.05);">
                                <td style="padding: 12px; color: white; font-weight: bold;">
                                    {{ u.pseudo }}
                                    <span v-if="u.est_admin" style="color: #F4C457; font-size: 0.75rem; margin-left: 6px; border: 1px solid #F4C457; padding: 2px 6px; border-radius: 8px;">ADMIN</span>
                                </td>
                                <td style="padding: 12px; color: #a3a8a5;">{{ u.email }}</td>
                                <td style="padding: 12px;">
                                    <span v-if="u.en_quarantaine" style="color: #E35050; font-weight: bold;">🚫 En quarantaine</span>
                                    <span v-else style="color: #50E380;">✅ Actif</span>
                                </td>
                                <td style="padding: 12px; text-align: right;">
                                    <button v-if="!u.est_admin" @click="basculerQuarantaine(u)" class="btn" :style="u.en_quarantaine ? 'background: #50E380; color: #121312; padding: 6px 12px; font-size: 0.8rem;' : 'background: #E35050; color: white; padding: 6px 12px; font-size: 0.8rem;'">
                                        {{ u.en_quarantaine ? 'Réhabiliter' : 'Quarantaine 🚫' }}
                                    </button>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 2 : PISTES AUDIO -->
            <div v-if="ongletActif === 'pistes'" class="card card-green" style="width: 100%;">
                <h3 style="color: white; margin-bottom: 20px;">Fichiers sur le Serveur</h3>
                <div style="overflow-x: auto;">
                    <table style="width: 100%; border-collapse: collapse; text-align: left;">
                        <thead>
                            <tr style="border-bottom: 1px solid rgba(255,255,255,0.1); color: #a3a8a5; font-size: 0.85rem;">
                                <th style="padding: 12px;">Fichier</th>
                                <th style="padding: 12px;">Propriétaire</th>
                                <th style="padding: 12px;">Date</th>
                                <th style="padding: 12px; text-align: right;">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="p in pistes" :key="p.id" style="border-bottom: 1px solid rgba(255,255,255,0.05);">
                                <td style="padding: 12px; color: white; word-break: break-word;">🎵 {{ p.nom_fichier }}</td>
                                <td style="padding: 12px; color: #50E380; font-weight: bold;">{{ p.proprietaire }}</td>
                                <td style="padding: 12px; color: #a3a8a5;">{{ p.date }}</td>
                                <td style="padding: 12px; text-align: right;">
                                    <button @click="supprimerPiste(p.id)" class="btn" style="background: #E35050; color: white; padding: 6px 12px; font-size: 0.8rem;">
                                        🗑️ Supprimer
                                    </button>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- ONGLET 3 : SALLES D'ÉCHANGE -->
            <div v-if="ongletActif === 'echanges'" class="card card-yellow" style="width: 100%;">
                <h3 style="color: white; margin-bottom: 20px;">Supervision des Salles</h3>
                <div style="overflow-x: auto;">
                    <table style="width: 100%; border-collapse: collapse; text-align: left;">
                        <thead>
                            <tr style="border-bottom: 1px solid rgba(255,255,255,0.1); color: #a3a8a5; font-size: 0.85rem;">
                                <th style="padding: 12px;">Code</th>
                                <th style="padding: 12px;">Participants</th>
                                <th style="padding: 12px;">Statut</th>
                                <th style="padding: 12px; text-align: right;">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="e in echanges" :key="e.id" style="border-bottom: 1px solid rgba(255,255,255,0.05);">
                                <td style="padding: 12px; color: #F4C457; font-family: monospace; font-weight: bold; font-size: 1.1rem;">{{ e.code }}</td>
                                <td style="padding: 12px; color: white;">{{ e.createur }} <span style="color: #a3a8a5;">vs</span> {{ e.invite }}</td>
                                <td style="padding: 12px;">
                                    <span v-if="e.statut === 'termine'" style="color: #50E380;">✅ Terminé</span>
                                    <span v-else style="color: #F4C457;">⏳ En cours</span>
                                </td>
                                <td style="padding: 12px; text-align: right; display: flex; gap: 8px; justify-content: flex-end;">
                                    <button @click="router.push(`/e/${e.code}`)" class="btn btn-yellow" style="padding: 6px 12px; font-size: 0.8rem;">
                                        Ouvrir
                                    </button>
                                    <button @click="supprimerEchange(e.id)" class="btn" style="background: #E35050; color: white; padding: 6px 12px; font-size: 0.8rem;">
                                        🗑️
                                    </button>
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </main>
    </div>
</template>