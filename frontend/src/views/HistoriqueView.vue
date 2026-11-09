<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const historique = ref([])
const isLoading = ref(true)
const router = useRouter()

const chargerHistorique = async () => {
    const token = localStorage.getItem('token')
    if (!token) {
        isLoading.value = false
        return
    }

    try {
        const response = await fetch('http://localhost:8000/api/echanges/historique/mes-salles', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            historique.value = await response.json()
        }
    } catch (error) {
        console.error("Erreur de chargement de l'historique", error)
    } finally {
        isLoading.value = false
    }
}

const retournerSalle = (code) => {
    router.push(`/e/${code}`)
}

onMounted(() => {
    chargerHistorique()
})
</script>

<template>
    <div style="min-height: 100vh; padding: 20px;">
        <div style="margin-bottom: 20px;">
            <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-weight: bold;">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Historique de <span class="highlight">{{ pseudo }}</span></h1>
            <p>Retrouvez toutes vos salles d'échange passées et en cours.</p>
        </header>

        <main class="dashboard">
            <div class="card card-yellow" style="width: 100%;">
                <div class="card-title">
                    <div class="icon icon-yellow">📜</div>
                    <h2>Mes Échanges ({{ historique.length }})</h2>
                </div>

                <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 20px;">
                    Recherche dans les archives... ⏳
                </div>

                <div v-else style="background: rgba(0,0,0,0.2); border: 1px solid rgba(255,255,255,0.05); border-radius: 8px; padding: 20px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="historique.length > 0">
                        <li v-for="salle in historique" :key="salle.id" 
                            style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; padding: 15px; border-bottom: 1px solid rgba(255,255,255,0.05); gap: 15px;">
                            
                            <!-- Bloc Gauche : Icône + Infos -->
                            <div style="display: flex; align-items: center; gap: 15px; flex: 1; min-width: 250px;">
                                <div class="icon-yellow" style="width: 45px; height: 45px; font-size: 1.2rem; border-radius: 8px; display: flex; align-items: center; justify-content: center; background: rgba(244, 196, 87, 0.1);">
                                    {{ salle.statut === 'termine' ? '✅' : '⏳' }}
                                </div>
                                <div>
                                    <div style="color: white; font-weight: bold; font-family: monospace; font-size: 1.2rem; letter-spacing: 2px;">{{ salle.code }}</div>
                                    <div style="color: #a3a8a5; font-size: 0.9rem; margin-top: 3px;">
                                        Avec : <span style="color: #F4C457; font-weight: bold;">{{ salle.autre_dj }}</span>
                                    </div>
                                </div>
                            </div>
                            
                            <!-- Bloc Droit : Date + Bouton -->
                            <div style="display: flex; align-items: center; gap: 20px; flex-shrink: 0;">
                                <span style="color: #a3a8a5; font-size: 0.9rem; background: rgba(255,255,255,0.05); padding: 5px 10px; border-radius: 5px;">{{ salle.date }}</span>
                                <button @click="retournerSalle(salle.code)" class="btn btn-yellow" style="padding: 8px 15px; font-size: 0.9rem;">
                                    Ouvrir 🚪
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #a3a8a5; font-style: italic; margin: 20px 0;">Vous n'avez participé à aucun échange pour le moment.</p>
                </div>
            </div>
        </main>
    </div>
</template>