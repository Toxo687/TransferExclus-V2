<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

const router = useRouter()
const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const token = localStorage.getItem('token')

const pistes = ref([])

const uploadMessage = ref('')
const typeMessage = ref('')
const isUploading = ref(false)
const isLoading = ref(true)

const chargerMesPistes = async () => {
    if (!token) return

    try {
        const response = await fetch('http://localhost:8000/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            const data = await response.json()
            pistes.value = data.map(p => ({
                id: p.id,
                nom: p.nom_fichier,
                date: p.date_ajout.split('T')[0] 
            }))
        }
    } catch (error) {
        console.error("Erreur de chargement des pistes", error)
    } finally {
        isLoading.value = false
    }
}

onMounted(() => {
    chargerMesPistes()
})

const uploaderFichier = async (event) => {
    const fichier = event.target.files[0]
    if (!fichier) return 

    if (!token) {
        typeMessage.value = 'error'
        uploadMessage.value = "🚨 Vous devez être connecté pour uploader une musique."
        return
    }

    isUploading.value = true
    typeMessage.value = 'info'
    uploadMessage.value = `Envoi de ${fichier.name} en cours... ⏳`

    const formData = new FormData()
    formData.append('fichier', fichier)

    try {
        const response = await fetch('http://localhost:8000/api/bibliotheque/upload', {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` },
            body: formData
        })

        const data = await response.json()

        if (!response.ok) {
            typeMessage.value = 'error'
            uploadMessage.value = data.detail || "🚨 Erreur lors de l'upload."
        } else {
            typeMessage.value = 'success'
            uploadMessage.value = "✅ Piste sauvegardée avec succès !"
            await chargerMesPistes()
        }
    } catch (error) {
        typeMessage.value = 'error'
        uploadMessage.value = "🚨 Impossible de joindre le serveur FastAPI."
    } finally {
        isUploading.value = false
        event.target.value = ''
        if (typeMessage.value === 'success') {
            setTimeout(() => { uploadMessage.value = '' }, 4000)
        }
    }
}

const telechargerFichier = async (piste) => {
    if (!token) return

    try {
        const response = await fetch(`http://localhost:8000/api/bibliotheque/telecharger/${piste.id}`, {
            headers: { 'Authorization': `Bearer ${token}` } 
        })

        if (!response.ok) {
            alert("Erreur lors du téléchargement : Le fichier est introuvable ou vous n'avez pas les droits.")
            return
        }

        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        
        const a = document.createElement('a')
        a.href = url
        a.download = piste.nom
        document.body.appendChild(a)
        a.click()
        
        window.URL.revokeObjectURL(url)
        a.remove()
        
    } catch (error) {
        console.error("Impossible de contacter le serveur pour le téléchargement", error)
    }
}

// NOUVEAU : Générer un lien de transfert direct depuis la bibliothèque
const creerLienTransfert = async (piste) => {
    if (!token) return

    try {
        const response = await fetch('http://localhost:8000/api/transferts/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ piste_id: piste.id })
        })

        if (response.ok) {
            const data = await response.json()
            router.push(`/t/${data.code}`)
        } else {
            alert("🚨 Impossible de créer le lien de transfert.")
        }
    } catch (error) {
        console.error("Erreur création transfert", error)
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
            <p>Gérez vos pistes et envoyez-les directement dans vos échanges ou par lien direct.</p>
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
                    
                    <input type="file" accept=".mp3,.wav,.flac" style="display: none;" id="upload-biblio" @change="uploaderFichier" :disabled="isUploading">
                    
                    <label for="upload-biblio" class="btn btn-green" :style="isUploading ? 'cursor: not-allowed; opacity: 0.7;' : 'cursor: pointer;'">
                        {{ isUploading ? 'Chargement...' : '+ Sélectionner un fichier audio' }}
                    </label>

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
                    <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 20px;">Chargement de vos exclusivités... ⏳</div>
                    
                    <ul style="list-style: none; padding: 0; margin: 0;" v-else-if="pistes.length > 0">
                        <li v-for="piste in pistes" :key="piste.id" style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; padding: 15px; border-bottom: 1px solid rgba(255,255,255,0.05); gap: 15px;">
                            
                            <div style="display: flex; align-items: center; gap: 15px; flex: 1; min-width: 200px;">
                                <div class="icon-green" style="width: 35px; height: 35px; font-size: 1rem; border-radius: 8px; flex-shrink: 0; display: flex; align-items: center; justify-content: center;">🎵</div>
                                <span style="color: white; font-weight: 600; line-height: 1.4; word-break: break-word;">{{ piste.nom }}</span>
                            </div>
                            
                            <div style="display: flex; align-items: center; gap: 10px; flex-shrink: 0;">
                                <span style="color: #a3a8a5; font-size: 0.85rem; margin-right: 5px;">{{ piste.date }}</span>
                                
                                <!-- Bouton de partage direct -->
                                <button @click="creerLienTransfert(piste)" class="btn btn-yellow" style="padding: 8px 12px !important; font-size: 0.85rem !important;" title="Créer un lien de téléchargement direct">
                                    🔗 Partager
                                </button>

                                <!-- Bouton télécharger -->
                                <button @click="telechargerFichier(piste)" class="btn btn-green" style="padding: 8px 12px !important; font-size: 1rem !important; display: flex; align-items: center; justify-content: center;" title="Télécharger sur mon PC">
                                    ⬇️
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #a3a8a5; font-style: italic; margin: 20px 0;">Votre bibliothèque est vide.</p>
                </div>
            </div>
        </main>
    </div>
</template>