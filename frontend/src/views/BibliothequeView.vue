<script setup>
import { ref } from 'vue'
import { RouterLink } from 'vue-router'

// On récupère le pseudo et surtout le TOKEN de sécurité depuis la mémoire
const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const token = localStorage.getItem('token')

// On garde quelques fausses pistes pour l'instant (on fera la vraie lecture juste après)
const pistes = ref([
    { id: 1, nom: 'ssstik.io_1792041537360.mp3', date: '2026-11-08' },
    { id: 2, nom: '[ADMIN]_Reno Soleil apres la pluie.wav', date: '2026-11-05' }
])

// Variables pour l'interface de chargement
const uploadMessage = ref('')
const typeMessage = ref('') // 'success' ou 'error' ou 'info'
const isUploading = ref(false)

// LA FONCTION D'UPLOAD MAGIQUE
const uploaderFichier = async (event) => {
    const fichier = event.target.files[0]
    if (!fichier) return // Si l'utilisateur annule la sélection

    if (!token) {
        typeMessage.value = 'error'
        uploadMessage.value = "🚨 Vous devez être connecté pour uploader une musique."
        return
    }

    isUploading.value = true
    typeMessage.value = 'info'
    uploadMessage.value = `Envoi de ${fichier.name} en cours... ⏳`

    // C'est ici qu'on prépare le colis physique
    const formData = new FormData()
    formData.append('fichier', fichier)

    try {
        const response = await fetch('http://localhost:8000/api/bibliotheque/upload', {
            method: 'POST',
            headers: {
                // On montre patte blanche avec notre JWT
                'Authorization': `Bearer ${token}`
                // ⚠️ ATTENTION : Avec FormData, on ne met SURTOUT PAS de 'Content-Type'. 
                // Le navigateur va le générer tout seul avec les bonnes délimitations de fichier.
            },
            body: formData
        })

        const data = await response.json()

        if (!response.ok) {
            typeMessage.value = 'error'
            uploadMessage.value = data.detail || "🚨 Erreur lors de l'upload."
        } else {
            typeMessage.value = 'success'
            uploadMessage.value = "✅ Piste sauvegardée avec succès !"
            
            // On triche un peu en ajoutant visuellement la piste à la liste sans recharger la page
            pistes.value.unshift({
                id: data.id_piste,
                nom: fichier.name,
                date: new Date().toISOString().split('T')[0] // Date du jour
            })
        }
    } catch (error) {
        typeMessage.value = 'error'
        uploadMessage.value = "🚨 Impossible de joindre le serveur FastAPI."
    } finally {
        isUploading.value = false
        // On vide le champ pour pouvoir re-sélectionner le même fichier si besoin
        event.target.value = ''
        
        // On efface le message de succès au bout de 4 secondes pour que ça reste propre
        if (typeMessage.value === 'success') {
            setTimeout(() => { uploadMessage.value = '' }, 4000)
        }
    }
}
</script>

<template>
    <div style="min-height: 100vh; padding: 20px;">
        <div style="margin-bottom: 20px;">
            <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-weight: bold;">⬅️ Retour à l'accueil</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Bibliothèque de <span class="highlight">{{ pseudo }}</span></h1>
            <p>Gérez vos pistes et envoyez-les directement dans vos échanges.</p>
        </header>

        <main class="dashboard">
            <div class="card card-green" style="width: 100%;">
                <div class="card-title">
                    <div class="icon icon-green">📚</div>
                    <h2>Mes Musiques ({{ pistes.length }})</h2>
                </div>
                
                <!-- Zone Upload -->
                <div style="margin-bottom: 20px; padding: 20px; background: rgba(0,0,0,0.2); border: 1px dashed rgba(255,255,255,0.2); border-radius: 8px; text-align: center;">
                    <p style="color: #a3a8a5; margin-bottom: 15px;">Ajouter une nouvelle musique à ma bibliothèque</p>
                    
                    <!-- L'input déclenche la fonction uploaderFichier dès qu'un fichier est choisi (@change) -->
                    <input type="file" accept=".mp3,.wav,.flac" style="display: none;" id="upload-biblio" @change="uploaderFichier" :disabled="isUploading">
                    
                    <label for="upload-biblio" class="btn btn-green" :style="isUploading ? 'cursor: not-allowed; opacity: 0.7;' : 'cursor: pointer;'">
                        {{ isUploading ? 'Chargement...' : '+ Sélectionner un fichier audio' }}
                    </label>

                    <!-- Affichage du résultat de l'upload -->
                    <div v-if="uploadMessage" :style="{
                        marginTop: '15px', 
                        fontWeight: 'bold',
                        color: typeMessage === 'error' ? '#E35050' : (typeMessage === 'success' ? '#50E380' : '#F4C457')
                    }">
                        {{ uploadMessage }}
                    </div>
                </div>

                <!-- Liste des musiques -->
                <div style="background: rgba(0,0,0,0.2); border: 1px solid rgba(255,255,255,0.05); border-radius: 8px; padding: 20px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="pistes.length > 0">
                        <li v-for="piste in pistes" :key="piste.id" style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; padding: 15px; border-bottom: 1px solid rgba(255,255,255,0.05); gap: 15px;">
                            
                            <!-- Bloc Gauche : Icône + Titre -->
                            <div style="display: flex; align-items: center; gap: 15px; flex: 1; min-width: 200px;">
                                <div class="icon-green" style="width: 35px; height: 35px; font-size: 1rem; border-radius: 8px; flex-shrink: 0; display: flex; align-items: center; justify-content: center;">🎵</div>
                                <span style="color: white; font-weight: 600; line-height: 1.4; word-break: break-word;">{{ piste.nom }}</span>
                            </div>
                            
                            <!-- Bloc Droit : Date + Bouton Télécharger -->
                            <div style="display: flex; align-items: center; gap: 15px; flex-shrink: 0;">
                                <span style="color: #a3a8a5; font-size: 0.85rem;">{{ piste.date }}</span>
                                <button class="btn btn-green" style="padding: 8px 12px !important; font-size: 1rem !important; display: flex; align-items: center; justify-content: center;">⬇️</button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #a3a8a5; font-style: italic; margin: 20px 0;">Votre bibliothèque est vide.</p>
                </div>
            </div>
        </main>
    </div>
</template>