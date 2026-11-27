<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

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
    showToast("Lien de transfert copié.", 'success', 2400)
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
        confirmText: 'Désactiver',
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
        <header class="main-header">
            <div class="eyebrow-tag eyebrow-gold">
                <UiIcon name="clock" :size="14" />
                <span>Activité du compte</span>
            </div>
            <h1>Historique de <span class="highlight">{{ pseudo }}</span></h1>
            <p>Retrouvez vos salles d'échange ainsi que le suivi des téléchargements de vos liens directs.</p>

            <div style="display: flex; justify-content: center; gap: 10px; margin-top: 28px; flex-wrap: wrap;">
                <button
                    @click="filtreActif = 'tous'"
                    class="btn"
                    :class="filtreActif === 'tous' ? 'btn-yellow' : 'btn-ghost'"
                    style="padding: 10px 18px !important;"
                >
                    <span>Tout ({{ historique.length + mesTransferts.length }})</span>
                </button>
                <button
                    @click="filtreActif = 'echanges'"
                    class="btn"
                    :class="filtreActif === 'echanges' ? 'btn-yellow' : 'btn-ghost'"
                    style="padding: 10px 18px !important;"
                >
                    <UiIcon name="exchange" :size="15" />
                    <span>Salles d'échange ({{ historique.length }})</span>
                </button>
                <button
                    @click="filtreActif = 'transferts'"
                    class="btn"
                    :class="filtreActif === 'transferts' ? 'btn-green' : 'btn-ghost'"
                    style="padding: 10px 18px !important;"
                >
                    <UiIcon name="upload" :size="15" />
                    <span>Transferts directs ({{ mesTransferts.length }})</span>
                </button>
            </div>
        </header>

        <main class="dashboard" style="flex-direction: column; gap: 32px;">
            <!-- SECTION 1 : SALLES D'ÉCHANGE -->
            <div v-if="filtreActif === 'tous' || filtreActif === 'echanges'" class="card card-yellow" style="width: 100%;">
                <div class="card-title" style="margin-bottom: 20px;">
                    <div class="icon icon-yellow">
                        <UiIcon name="exchange" :size="20" />
                    </div>
                    <h2>Mes Salles d'Échange ({{ historique.length }})</h2>
                </div>

                <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 28px;">
                    Chargement de vos salles...
                </div>

                <div v-else style="background: rgba(11,13,12,0.45); border: 1px solid rgba(255,255,255,0.05); border-radius: 14px; padding: 8px 14px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="historique.length > 0">
                        <li v-for="salle in historique" :key="salle.id" class="biblio-row">
                            <div style="display: flex; align-items: center; gap: 16px; flex: 1; min-width: 220px;">
                                <div :class="salle.statut === 'termine' ? 'icon icon-green' : 'icon icon-yellow'" style="width: 40px; height: 40px;">
                                    <UiIcon :name="salle.statut === 'termine' ? 'check' : 'clock'" :size="18" />
                                </div>
                                <div>
                                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                                        <span v-if="salle.nom" style="color: #f4f6f5; font-weight: 700; font-size: 1.02rem;">{{ salle.nom }}</span>
                                        <span class="mono" style="color: #F4C457; font-weight: 700; font-size: 0.9rem; letter-spacing: 0.08em; background: rgba(244, 196, 87, 0.1); padding: 2px 9px; border-radius: 6px;">
                                            {{ salle.code }}
                                        </span>
                                    </div>
                                    <div style="color: #98a09c; font-size: 0.86rem; margin-top: 4px;">
                                        Avec <span style="color: #f4f6f5; font-weight: 600;">{{ salle.autre_dj }}</span>
                                        <span style="margin-left: 8px; color: #626965;">• {{ salle.mon_role }}</span>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <span class="mono" style="color: #626965; font-size: 0.8rem;">{{ salle.date }}</span>
                                <button @click="retournerSalle(salle.code)" class="btn btn-yellow" style="padding: 9px 16px !important; font-size: 0.85rem !important;">
                                    <span>Ouvrir</span>
                                    <UiIcon name="arrow-right" :size="15" />
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #626965; padding: 34px 20px;">Vous n'avez participé à aucun échange pour le moment.</p>
                </div>
            </div>

            <!-- SECTION 2 : TRANSFERTS DIRECTS -->
            <div v-if="filtreActif === 'tous' || filtreActif === 'transferts'" class="card card-green" style="width: 100%;">
                <div class="card-title" style="justify-content: space-between; flex-wrap: wrap; margin-bottom: 20px;">
                    <div style="display: flex; align-items: center; gap: 14px;">
                        <div class="icon icon-green">
                            <UiIcon name="upload" :size="20" />
                        </div>
                        <h2>Mes Transferts Directs ({{ mesTransferts.length }})</h2>
                    </div>
                    <RouterLink to="/transfert-simple" class="btn btn-green" style="padding: 9px 15px !important; font-size: 0.84rem !important;">
                        <UiIcon name="plus" :size="15" />
                        <span>Nouveau lien</span>
                    </RouterLink>
                </div>

                <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 28px;">
                    Chargement de vos liens...
                </div>

                <div v-else style="background: rgba(11,13,12,0.45); border: 1px solid rgba(255,255,255,0.05); border-radius: 14px; padding: 8px 14px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="mesTransferts.length > 0">
                        <li v-for="t in mesTransferts" :key="t.id" class="biblio-row">
                            <div style="display: flex; align-items: center; gap: 16px; flex: 1; min-width: 220px;">
                                <div class="icon icon-green" style="width: 40px; height: 40px;">
                                    <UiIcon name="music" :size="18" />
                                </div>
                                <div>
                                    <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px;">
                                        <span style="color: #f4f6f5; font-weight: 600; word-break: break-word;">{{ t.nom_fichier }}</span>
                                        <CertifiedStamp :artiste="t.artiste_certifie_pseudo" compact />
                                    </div>
                                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                                        <span class="mono" style="color: #50E380; font-weight: 700; letter-spacing: 0.08em; background: rgba(80, 227, 128, 0.1); padding: 2px 9px; border-radius: 6px; font-size: 0.85rem;">
                                            {{ t.code }}
                                        </span>
                                        <span v-if="t.est_expire" class="status-pill pill-danger">Expiré</span>
                                        <span v-else class="status-pill pill-green">Actif</span>
                                        <span style="color: #98a09c; font-size: 0.82rem;">
                                            <strong style="color: #f4f6f5;">{{ t.telechargements }}</strong><template v-if="t.max_telechargements"> / {{ t.max_telechargements }}</template> téléch.
                                        </span>
                                        <span v-if="t.date_expiration" style="color: #626965; font-size: 0.78rem;">
                                            • Expire le {{ t.date_expiration }}
                                        </span>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <span class="mono" style="color: #626965; font-size: 0.8rem;">{{ t.date }}</span>

                                <button v-if="!t.est_expire" @click="copierLienTransfert(t.code)" class="btn btn-ghost" style="padding: 8px 13px !important; font-size: 0.83rem !important;">
                                    <UiIcon :name="codeCopie === t.code ? 'check' : 'copy'" :size="14" />
                                    <span>{{ codeCopie === t.code ? 'Copié' : 'Copier' }}</span>
                                </button>

                                <button v-if="!t.est_expire" @click="ouvrirTransfert(t.code)" class="btn btn-green" style="padding: 8px 14px !important; font-size: 0.83rem !important;">
                                    <span>Ouvrir</span>
                                </button>

                                <button @click="supprimerTransfert(t)" class="btn btn-danger-soft" style="padding: 8px 11px !important;" title="Supprimer ce lien">
                                    <UiIcon name="trash" :size="15" />
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #626965; padding: 34px 20px;">Vous n'avez encore créé aucun lien de transfert direct.</p>
                </div>
            </div>
        </main>
    </div>
</template>
