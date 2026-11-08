<script setup>
import { ref } from 'vue'
import { RouterLink } from 'vue-router'

const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')

// Données simulées
const echanges = ref([
    { code: '77JSUG', statut: 'en_attente', date: '2026-11-08', partenaire: 'En attente...' },
    { code: 'A1B2C3', statut: 'termine', date: '2026-11-07', partenaire: 'DJ Test' },
    { code: 'X9Y8Z7', statut: 'annule', date: '2026-11-01', partenaire: 'Inconnu' }
])

// Logique du Modal de Signalement
const showModal = ref(false)
const codeEnCours = ref('')
const partenaireEnCours = ref('')
const motifSignalement = ref('Aperçu trompeur (Fausse musique après 20s)')

const ouvrirSignalement = (code, partenaire) => {
    codeEnCours.value = code
    partenaireEnCours.value = partenaire
    showModal.value = true
}

const envoyerSignalement = () => {
    alert(`✅ Signalement simulé pour l'échange ${codeEnCours.value} !\nEn production, cela contactera l'API.`)
    showModal.value = false
}
</script>

<template>
    <div style="min-height: 100vh; padding: 20px;">
        <div style="margin-bottom: 20px;">
            <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-weight: bold;">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Historique de <span class="highlight">{{ pseudo }}</span></h1>
            <p>Retrouvez vos échanges passés et signalez tout comportement frauduleux.</p>
        </header>

        <main class="dashboard">
            <div class="card card-green" style="width: 100%;">
                <div class="card-title">
                    <div class="icon icon-green">📜</div>
                    <h2>Mes Échanges ({{ echanges.length }})</h2>
                </div>
                
                <div style="background: rgba(0,0,0,0.2); border: 1px solid rgba(255,255,255,0.05); border-radius: 8px; padding: 20px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="echanges.length > 0">
                        <li v-for="e in echanges" :key="e.code" style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; padding: 15px; border-bottom: 1px solid rgba(255,255,255,0.05); gap: 15px;">
                            
                            <div style="display: flex; flex-direction: column; gap: 5px; flex: 1; min-width: 200px;">
                                <span style="color: white; font-weight: 600;">Code : <span style="color: #F4C457;">{{ e.code }}</span></span>
                                <span style="color: #a3a8a5; font-size: 0.85rem;">Partenaire : {{ e.partenaire }} ({{ e.date }})</span>
                            </div>
                            
                            <div style="display: flex; align-items: center; gap: 15px; flex-shrink: 0;">
                                <span v-if="e.statut === 'termine'" style="color: #50E380; font-size: 0.85rem; font-weight: bold;">Terminé</span>
                                <span v-else-if="e.statut === 'annule'" style="color: #E35050; font-size: 0.85rem; font-weight: bold;">Annulé</span>
                                <span v-else style="color: #F4C457; font-size: 0.85rem; font-weight: bold;">En cours</span>

                                <button v-if="e.statut === 'termine' || e.statut === 'annule'" 
                                        @click="ouvrirSignalement(e.code, e.partenaire)" 
                                        class="btn" 
                                        style="background: rgba(227, 80, 80, 0.1) !important; color: #E35050 !important; border: 1px solid #E35050 !important; padding: 8px 12px !important;">
                                    🚩 Signaler
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #a3a8a5; font-style: italic; margin: 20px 0;">Aucun échange pour le moment.</p>
                </div>
            </div>
        </main>

        <!-- FENÊTRE (MODAL) DE SIGNALEMENT VUE.JS -->
        <div v-if="showModal" class="modal-overlay" style="display: flex;">
            <div class="modal-content" style="max-width: 400px; text-align: left;">
                <h3 style="color: #E35050; margin: 0 0 10px 0;">🚩 Signaler une arnaque</h3>
                <p style="color: #a3a8a5; font-size: 0.85rem; margin-bottom: 20px;">Vous signalez l'échange <strong style="color: white;">{{ codeEnCours }}</strong> avec <strong style="color: white;">{{ partenaireEnCours }}</strong>. Le compte sera suspendu en attendant l'enquête.</p>
                
                <label style="display: block; margin-bottom: 5px; color: white;">Motif de l'arnaque :</label>
                <select v-model="motifSignalement" class="custom-select" style="margin-bottom: 20px;">
                    <option value="Aperçu trompeur (Fausse musique après 20s)">Aperçu trompeur (Fausse musique après 20s)</option>
                    <option value="Mauvaise qualité audio (Rip YouTube)">Mauvaise qualité audio (Rip YouTube)</option>
                    <option value="Troll / Fichier corrompu">Troll / Fichier corrompu</option>
                    <option value="Autre fraude">Autre fraude</option>
                </select>

                <div style="display: flex; gap: 10px; width: 100%;">
                    <button @click="envoyerSignalement" class="btn" style="flex: 1; background: #E35050 !important; color: white !important;">Envoyer la plainte</button>
                    <button @click="showModal = false" class="btn" style="flex: 1; background: transparent !important; border: 1px solid rgba(255,255,255,0.2) !important; color: #a3a8a5 !important;">Annuler</button>
                </div>
            </div>
        </div>
    </div>
</template>