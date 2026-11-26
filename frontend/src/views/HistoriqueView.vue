<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'

const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const historique = ref([])
const mesTransferts = ref([])
const isLoading = ref(true)
const filtreActif = ref('tous')
const codeCopie = ref(null)
const router = useRouter()

const chargerHistorique = async () => {
    const token = localStorage.getItem('token')
    if (!token) {
        isLoading.value = false
        return
    }

    try {
        const [resEchanges, resTransferts] = await Promise.all([
            fetch('http://localhost:8000/api/echanges/historique/mes-salles', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('http://localhost:8000/api/transferts/historique/mes-transferts', {
                headers: { 'Authorization': `Bearer ${token}` }
            })
        ])

        if (resEchanges.ok) {
            historique.value = await resEchanges.json()
        }
        if (resTransferts.ok) {
            mesTransferts.value = await resTransferts.json()
        }
    } catch (error) {
        showToast("Erreur lors du chargement de l'historique.", 'error')
    } finally {
        isLoading.value = false
    }
}

const retournerSalle = (code) => {
    router.push(`/e/${code}`)
}

const ouvrirTransfert = (code) => {
    router.push(`/t/${code}`)
}

const copierLienTransfert = (code) => {
    const url = `${window.location.origin}/t/${code}`
    navigator.clipboard.writeText(url)
    codeCopie.value = code
    showToast("Lien de transfert copié !", 'success', 2500)
    setTimeout(() => {
        if (codeCopie.value === code) codeCopie.value = null
    }, 2500)
}

const supprimerTransfert = async (transfert) => {
    const token = localStorage.getItem('token')
    if (!token) return

    const confirme = await askConfirm({
        title: 'Désactiver ce lien de transfert ?',
        message: `Le lien ${transfert.code} (${transfert.nom_fichier}) ne sera plus accessible.\nVotre piste restera conservée dans votre bibliothèque.`,
        confirmText: 'Désactiver le lien',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/transferts/${transfert.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            mesTransferts.value = mesTransferts.value.filter(t => t.id !== transfert.id)
            showToast("Lien de transfert désactivé.", 'success')
        }
    } catch (error) {
        showToast("Erreur lors de la suppression du lien.", 'error')
    }
}

onMounted(() => {
    chargerHistorique()
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row">
            <RouterLink to="/" class="back-link">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Historique de <span class="highlight">{{ pseudo }}</span></h1>
            <p>Retrouvez vos salles d'échange sécurisées ainsi que vos liens de transfert direct et leurs statistiques.</p>

            <div style="display: flex; justify-content: center; gap: 10px; margin-top: 25px; flex-wrap: wrap;">
                <button
                    @click="filtreActif = 'tous'"
                    class="btn"
                    :class="filtreActif === 'tous' ? 'btn-yellow' : ''"
                    :style="filtreActif !== 'tous' ? 'background: rgba(255,255,255,0.08) !important; color: white !important; padding: 10px 18px !important;' : 'padding: 10px 18px !important;'"
                >
                    📋 Tout voir ({{ historique.length + mesTransferts.length }})
                </button>
                <button
                    @click="filtreActif = 'echanges'"
                    class="btn"
                    :class="filtreActif === 'echanges' ? 'btn-yellow' : ''"
                    :style="filtreActif !== 'echanges' ? 'background: rgba(255,255,255,0.08) !important; color: white !important; padding: 10px 18px !important;' : 'padding: 10px 18px !important;'"
                >
                    🤝 Mes Échanges ({{ historique.length }})
                </button>
                <button
                    @click="filtreActif = 'transferts'"
                    class="btn"
                    :class="filtreActif === 'transferts' ? 'btn-green' : ''"
                    :style="filtreActif !== 'transferts' ? 'background: rgba(255,255,255,0.08) !important; color: white !important; padding: 10px 18px !important;' : 'padding: 10px 18px !important;'"
                >
                    📤 Mes Transferts Directs ({{ mesTransferts.length }})
                </button>
            </div>
        </header>

        <main class="dashboard" style="flex-direction: column; gap: 30px;">
            <!-- SECTION 1 : SALLES D'ÉCHANGE -->
            <div v-if="filtreActif === 'tous' || filtreActif === 'echanges'" class="card card-yellow" style="width: 100%;">
                <div class="card-title">
                    <div class="icon icon-yellow">🤝</div>
                    <h2>Mes Salles d'Échange ({{ historique.length }})</h2>
                </div>

                <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 20px;">
                    Recherche dans les archives... ⏳
                </div>

                <div v-else style="background: rgba(0,0,0,0.2); border: 1px solid rgba(255,255,255,0.05); border-radius: 8px; padding: 16px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="historique.length > 0">
                        <li v-for="salle in historique" :key="salle.id" class="biblio-row">
                            <div style="display: flex; align-items: center; gap: 15px; flex: 1; min-width: 220px;">
                                <div class="icon-yellow" style="width: 44px; height: 44px; font-size: 1.2rem; border-radius: 8px; display: flex; align-items: center; justify-content: center; background: rgba(244, 196, 87, 0.1); flex-shrink: 0;">
                                    {{ salle.statut === 'termine' ? '✅' : '⏳' }}
                                </div>
                                <div>
                                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                                        <span v-if="salle.nom" style="color: white; font-weight: 700; font-size: 1.05rem;">{{ salle.nom }}</span>
                                        <span style="color: #F4C457; font-weight: bold; font-family: monospace; font-size: 1rem; letter-spacing: 2px; background: rgba(244, 196, 87, 0.12); padding: 2px 8px; border-radius: 5px;">
                                            {{ salle.code }}
                                        </span>
                                    </div>
                                    <div style="color: #a3a8a5; font-size: 0.9rem; margin-top: 4px;">
                                        Avec : <span style="color: #F4C457; font-weight: bold;">{{ salle.autre_dj }}</span>
                                        <span style="margin-left: 8px; font-size: 0.8rem; opacity: 0.8;">({{ salle.mon_role }})</span>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <span style="color: #a3a8a5; font-size: 0.85rem; background: rgba(255,255,255,0.05); padding: 5px 10px; border-radius: 5px;">{{ salle.date }}</span>
                                <button @click="retournerSalle(salle.code)" class="btn btn-yellow" style="padding: 8px 15px !important; font-size: 0.9rem !important;">
                                    Ouvrir 🚪
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #a3a8a5; font-style: italic; margin: 20px 0;">Vous n'avez participé à aucun échange pour le moment.</p>
                </div>
            </div>

            <!-- SECTION 2 : TRANSFERTS DIRECTS -->
            <div v-if="filtreActif === 'tous' || filtreActif === 'transferts'" class="card card-green" style="width: 100%;">
                <div class="card-title" style="justify-content: space-between; flex-wrap: wrap;">
                    <div style="display: flex; align-items: center; gap: 15px;">
                        <div class="icon icon-green">📤</div>
                        <h2>Mes Transferts Directs ({{ mesTransferts.length }})</h2>
                    </div>
                    <RouterLink to="/transfert-simple" class="btn btn-green" style="text-decoration: none; padding: 8px 14px !important; font-size: 0.85rem !important;">
                        + Nouveau lien
                    </RouterLink>
                </div>

                <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 20px;">
                    Chargement de vos liens de partage... ⏳
                </div>

                <div v-else style="background: rgba(0,0,0,0.2); border: 1px solid rgba(255,255,255,0.05); border-radius: 8px; padding: 16px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="mesTransferts.length > 0">
                        <li v-for="t in mesTransferts" :key="t.id" class="biblio-row">
                            <div style="display: flex; align-items: center; gap: 15px; flex: 1; min-width: 220px;">
                                <div class="icon-green" style="width: 44px; height: 44px; font-size: 1.2rem; border-radius: 8px; display: flex; align-items: center; justify-content: center; flex-shrink: 0;">
                                    🎵
                                </div>
                                <div>
                                    <div style="color: white; font-weight: 600; word-break: break-word; margin-bottom: 5px;">
                                        {{ t.nom_fichier }}
                                    </div>
                                    <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                        <span style="color: #50E380; font-family: monospace; font-weight: bold; letter-spacing: 2px; background: rgba(80, 227, 128, 0.12); padding: 2px 8px; border-radius: 5px; font-size: 0.9rem;">
                                            {{ t.code }}
                                        </span>
                                        <span v-if="t.est_expire" style="color: #E35050; font-size: 0.75rem; border: 1px solid rgba(227, 80, 80, 0.4); padding: 1px 6px; border-radius: 6px;">
                                            Expiré
                                        </span>
                                        <span v-else style="color: #50E380; font-size: 0.75rem; border: 1px solid rgba(80, 227, 128, 0.35); padding: 1px 6px; border-radius: 6px;">
                                            Actif
                                        </span>
                                        <span style="color: #a3a8a5; font-size: 0.84rem;">
                                            ⬇️ <strong style="color: white;">{{ t.telechargements }}</strong><template v-if="t.max_telechargements"> / {{ t.max_telechargements }}</template> téléch.
                                        </span>
                                        <span v-if="t.date_expiration" style="color: #a3a8a5; font-size: 0.78rem;">
                                            • Fin : {{ t.date_expiration }}
                                        </span>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <span style="color: #a3a8a5; font-size: 0.85rem; background: rgba(255,255,255,0.05); padding: 5px 10px; border-radius: 5px;">{{ t.date }}</span>

                                <button v-if="!t.est_expire" @click="copierLienTransfert(t.code)" class="btn" style="background: rgba(255,255,255,0.1) !important; color: white !important; padding: 8px 12px !important; font-size: 0.85rem !important;">
                                    {{ codeCopie === t.code ? '✅ Copié' : '🔗 Copier' }}
                                </button>

                                <button v-if="!t.est_expire" @click="ouvrirTransfert(t.code)" class="btn btn-green" style="padding: 8px 14px !important; font-size: 0.85rem !important;">
                                    Ouvrir 🚪
                                </button>

                                <button @click="supprimerTransfert(t)" class="btn" style="background: rgba(227, 80, 80, 0.15) !important; color: #E35050 !important; border: 1px solid rgba(227, 80, 80, 0.4) !important; padding: 8px 12px !important; font-size: 0.9rem !important;" title="Supprimer ce lien">
                                    🗑️
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #a3a8a5; font-style: italic; margin: 20px 0;">Vous n'avez encore créé aucun lien de transfert direct.</p>
                </div>
            </div>
        </main>
    </div>
</template>
