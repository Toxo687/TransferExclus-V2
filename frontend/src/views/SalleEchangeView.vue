<script setup>
import { ref, onMounted } from 'vue'
import { useRoute, RouterLink } from 'vue-router'

const route = useRoute()
const codeEchange = ref(route.params.code) // Récupère le code depuis l'URL

// --- VARIABLES D'ÉTAT (Simulation en attendant FastAPI) ---
// États possibles : 'en_attente', 'fichiers_charges', 'termine', 'annule'
const statut = ref('en_attente') 

const monFichier = ref(null)
const sonFichier = ref(null)
const maValidation = ref(false)
const saValidation = ref(false)

// --- ACTIONS ---
const simulerUpload = (event) => {
    const file = event.target.files[0]
    if (file) {
        monFichier.value = file.name
        // On simule que l'autre personne a aussi envoyé son fichier 2 secondes plus tard
        setTimeout(() => {
            sonFichier.value = "Son_Exclusif_Master.wav"
            statut.value = 'fichiers_charges'
        }, 1500)
    }
}

const validerEchange = () => {
    maValidation.value = true
    // On simule que l'autre valide en même temps pour l'exemple
    saValidation.value = true 
    
    if (maValidation.value && saValidation.value) {
        statut.value = 'termine'
    }
}

const refuserEchange = () => {
    if(confirm("Annuler cet échange ? Les fichiers seront détruits.")) {
        statut.value = 'annule'
    }
}
</script>

<template>
    <div style="min-height: 100vh; padding: 20px; display: flex; flex-direction: column;">
        <div style="margin-bottom: 20px;">
            <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-weight: bold;">⬅️ Quitter la salle</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 40px;">
            <h2 style="color: #a3a8a5; font-size: 1rem; text-transform: uppercase; letter-spacing: 2px;">Salle d'échange sécurisée</h2>
            <h1 style="font-size: 3.5rem; margin: 10px 0; color: #F4C457; letter-spacing: 5px;">{{ codeEchange }}</h1>
            
            <div v-if="statut === 'en_attente'" style="display: inline-block; background: rgba(244, 196, 87, 0.1); border: 1px solid #F4C457; color: #F4C457; padding: 8px 20px; border-radius: 20px; font-weight: bold; margin-top: 10px;">
                ⏳ En attente de fichiers
            </div>
            <div v-else-if="statut === 'fichiers_charges'" style="display: inline-block; background: rgba(80, 227, 128, 0.1); border: 1px solid #50E380; color: #50E380; padding: 8px 20px; border-radius: 20px; font-weight: bold; margin-top: 10px;">
                🎧 Fichiers prêts pour l'écoute
            </div>
            <div v-else-if="statut === 'termine'" style="display: inline-block; background: rgba(80, 227, 128, 0.1); border: 1px solid #50E380; color: #50E380; padding: 8px 20px; border-radius: 20px; font-weight: bold; margin-top: 10px;">
                ✅ Échange Terminé !
            </div>
            <div v-else-if="statut === 'annule'" style="display: inline-block; background: rgba(227, 80, 80, 0.1); border: 1px solid #E35050; color: #E35050; padding: 8px 20px; border-radius: 20px; font-weight: bold; margin-top: 10px;">
                🚨 Échange Annulé
            </div>
        </header>

        <main class="dashboard" style="max-width: 900px; margin: 0 auto; width: 100%;">
            
            <!-- ÉTAPE 1 : DÉPÔT DU FICHIER -->
            <div v-if="statut === 'en_attente' && !monFichier" class="card" style="width: 100%; text-align: center; border-style: dashed; padding: 50px 20px;">
                <div style="font-size: 3rem; margin-bottom: 20px;">📁</div>
                <h3 style="color: white; margin-bottom: 10px;">Déposez votre exclusivité</h3>
                <p style="color: #a3a8a5; margin-bottom: 25px;">Format accepté : WAV, FLAC, MP3 (Max 60 Mo)</p>
                
                <input type="file" id="upload-track" @change="simulerUpload" accept=".mp3,.wav,.flac" style="display: none;">
                <label for="upload-track" class="btn btn-yellow" style="cursor: pointer; display: inline-block; margin-bottom: 15px;">Parcourir mes fichiers</label>
                <br>
                <button class="btn btn-green" style="background: transparent !important; border: 1px solid #50E380 !important; color: #50E380 !important;">Importer depuis ma bibliothèque</button>
            </div>

            <!-- ÉTAPE 2 : ÉCOUTE ET VALIDATION -->
            <div v-if="statut === 'fichiers_charges' || statut === 'termine' || monFichier" style="width: 100%; display: flex; flex-direction: column; gap: 20px;">
                
                <!-- Le fichier de l'autre personne (L'aperçu) -->
                <div class="card card-green" style="width: 100%;">
                    <div class="card-title">
                        <div class="icon icon-green">🎧</div>
                        <h3>Piste proposée par l'autre DJ</h3>
                    </div>
                    
                    <div v-if="sonFichier">
                        <p style="color: white; font-weight: bold; margin-bottom: 15px; word-break: break-all;">{{ sonFichier }}</p>
                        
                        <!-- Lecteur Audio Simulé -->
                        <div style="background: rgba(0,0,0,0.3); padding: 15px; border-radius: 8px; display: flex; align-items: center; gap: 15px; margin-bottom: 20px;">
                            <button style="background: #50E380; border: none; width: 40px; height: 40px; border-radius: 50%; display: flex; justify-content: center; align-items: center; cursor: pointer; font-size: 1.2rem;">▶️</button>
                            <div style="flex: 1; height: 6px; background: rgba(255,255,255,0.1); border-radius: 3px;">
                                <div style="width: 0%; height: 100%; background: #50E380; border-radius: 3px;"></div>
                            </div>
                            <span style="color: #a3a8a5; font-size: 0.85rem;">0:00 / 0:20</span>
                        </div>

                        <!-- Boutons d'action -->
                        <div v-if="statut === 'fichiers_charges'" style="display: flex; gap: 10px;">
                            <button @click="validerEchange" :disabled="maValidation" :class="maValidation ? 'btn' : 'btn btn-green'" :style="maValidation ? 'flex: 1; background: rgba(80, 227, 128, 0.2) !important; color: #50E380 !important; cursor: not-allowed;' : 'flex: 1;'">
                                {{ maValidation ? '✅ Validé (En attente de sa réponse)' : '✅ Confirmer cette piste' }}
                            </button>
                            <button v-if="!maValidation" @click="refuserEchange" class="btn" style="background: transparent !important; border: 1px solid #E35050 !important; color: #E35050 !important; padding: 10px 20px;">Refuser</button>
                        </div>
                        
                        <!-- Téléchargement si terminé -->
                        <button v-if="statut === 'termine'" class="btn btn-green" style="width: 100%;">⬇️ Télécharger le fichier complet</button>
                    </div>
                    
                    <div v-else style="text-align: center; padding: 30px 0;">
                        <div class="loader" style="width: 30px; height: 30px; border: 3px solid rgba(80, 227, 128, 0.2); border-top: 3px solid #50E380; border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 15px auto;"></div>
                        <p style="color: #a3a8a5; margin: 0;">L'autre personne prépare son fichier...</p>
                    </div>
                </div>

                <!-- Mon propre fichier -->
                <div class="card card-yellow" style="width: 100%;">
                    <div class="card-title">
                        <div class="icon icon-yellow">📤</div>
                        <h3>Ma piste</h3>
                    </div>
                    <p style="color: white; font-weight: bold; margin: 0; word-break: break-all;">{{ monFichier }}</p>
                </div>
            </div>
            
        </main>
    </div>
    
</template>

<style scoped>
    @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
</style>