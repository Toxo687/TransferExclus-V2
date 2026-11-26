<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { uploadAudioWithProgress, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast, askConfirm } from '../utils/toast'

const router = useRouter()
const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const token = localStorage.getItem('token')

const pistes = ref([])

const isUploading = ref(false)
const uploadPercent = ref(0)
const uploadDetail = ref('')
const currentUploadName = ref('')
const isLoading = ref(true)

const chargerMesPistes = async () => {
    if (!token) {
        isLoading.value = false
        return
    }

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
        showToast("Erreur de chargement de votre bibliothèque.", 'error')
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
        showToast("Vous devez être connecté pour uploader une musique.", 'error')
        return
    }

    isUploading.value = true
    uploadPercent.value = 0
    currentUploadName.value = fichier.name
    uploadDetail.value = '0%'

    try {
        await uploadAudioWithProgress(fichier, token, ({ percent, loadedMB, totalMB, processing }) => {
            uploadPercent.value = percent
            uploadDetail.value = processing
                ? "Génération de l'extrait 20s..."
                : `${percent}% (${loadedMB} / ${totalMB} Mo)`
        })

        showToast("Piste sauvegardée dans votre bibliothèque !", 'success')
        await chargerMesPistes()
    } catch (error) {
        showToast(error.message || "Erreur lors de l'upload.", 'error')
    } finally {
        isUploading.value = false
        uploadPercent.value = 0
        uploadDetail.value = ''
        currentUploadName.value = ''
        event.target.value = ''
    }
}

const telechargerFichier = async (piste) => {
    if (!token) return

    try {
        const response = await fetch(`http://localhost:8000/api/bibliotheque/telecharger/${piste.id}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (!response.ok) {
            showToast("Le fichier est introuvable ou vous n'avez pas les droits.", 'error')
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
        showToast("Téléchargement lancé !", 'success')
    } catch (error) {
        showToast("Impossible de contacter le serveur.", 'error')
    }
}

const creerLienTransfert = async (piste) => {
    if (!token) return

    try {
        const response = await fetch('http://localhost:8000/api/transferts/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ piste_id: piste.id, duree_heures: 168 }) // 7 jours par défaut
        })

        if (response.ok) {
            const data = await response.json()
            showToast("Lien de partage (valable 7 jours) créé !", 'success')
            router.push(`/t/${data.code}`)
        } else {
            showToast("Impossible de créer le lien de transfert.", 'error')
        }
    } catch (error) {
        showToast("Erreur réseau lors de la création du lien.", 'error')
    }
}

const supprimerPiste = async (piste) => {
    if (!token) return
    const confirme = await askConfirm({
        title: 'Supprimer cette piste ?',
        message: `Voulez-vous supprimer définitivement « ${piste.nom} » de votre bibliothèque et du serveur ?`,
        confirmText: 'Supprimer définitivement',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`http://localhost:8000/api/bibliotheque/pistes/${piste.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (response.ok) {
            pistes.value = pistes.value.filter(p => p.id !== piste.id)
            showToast("Piste supprimée de votre bibliothèque.", 'success')
        } else {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Impossible de supprimer cette piste.", 'error')
        }
    } catch (error) {
        showToast("Impossible de joindre le serveur FastAPI.", 'error')
    }
}
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row">
            <RouterLink to="/" class="back-link">⬅️ Retour à l'accueil</RouterLink>
            <RouterLink to="/parametres" class="back-link">⚙️ Paramètres du compte</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Bibliothèque de <span class="highlight">{{ pseudo }}</span></h1>
            <p>Gérez vos pistes (jusqu'à {{ MAX_UPLOAD_MB }} Mo en MP3, WAV ou FLAC) et partagez-les en 1 clic.</p>
        </header>

        <main class="dashboard">
            <div class="card card-green" style="width: 100%;">
                <div class="card-title">
                    <div class="icon icon-green">📚</div>
                    <h2>Mes Musiques ({{ pistes.length }})</h2>
                </div>

                <!-- Zone Upload + Barre de progression réelle -->
                <div style="margin-bottom: 20px; padding: 24px; background: rgba(0,0,0,0.2); border: 1px dashed rgba(255,255,255,0.2); border-radius: 10px; text-align: center;">
                    <p style="color: #a3a8a5; margin-bottom: 15px;">
                        Ajouter une nouvelle musique à ma bibliothèque (MP3, WAV, FLAC • Max {{ MAX_UPLOAD_MB }} Mo)
                    </p>

                    <input type="file" accept=".mp3,.wav,.flac" style="display: none;" id="upload-biblio" @change="uploaderFichier" :disabled="isUploading">

                    <label for="upload-biblio" class="btn btn-green" style="display: inline-block;" :style="isUploading ? 'cursor: not-allowed; opacity: 0.7;' : 'cursor: pointer;'">
                        {{ isUploading ? `Envoi en cours (${uploadPercent}%)...` : '+ Sélectionner un fichier audio' }}
                    </label>

                    <!-- BARRE DE PROGRESSION -->
                    <div v-if="isUploading" style="max-width: 520px; margin: 18px auto 0 auto; text-align: left;">
                        <div style="display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 6px; color: white; gap: 8px; flex-wrap: wrap;">
                            <span style="word-break: break-all;">🎵 {{ currentUploadName }}</span>
                            <span style="color: #50E380; font-weight: bold;">{{ uploadDetail }}</span>
                        </div>
                        <div class="progress-track">
                            <div class="progress-fill fill-green" :style="{ width: `${uploadPercent}%` }"></div>
                        </div>
                    </div>
                </div>

                <!-- Liste des musiques -->
                <div style="background: rgba(0,0,0,0.2); border: 1px solid rgba(255,255,255,0.05); border-radius: 8px; padding: 16px;">
                    <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 20px;">Chargement de vos exclusivités... ⏳</div>

                    <ul style="list-style: none; padding: 0; margin: 0;" v-else-if="pistes.length > 0">
                        <li v-for="piste in pistes" :key="piste.id" class="biblio-row">
                            <div style="display: flex; align-items: center; gap: 14px; flex: 1; min-width: 200px;">
                                <div class="icon-green" style="width: 36px; height: 36px; font-size: 1rem; border-radius: 8px; flex-shrink: 0; display: flex; align-items: center; justify-content: center;">🎵</div>
                                <div>
                                    <div style="color: white; font-weight: 600; line-height: 1.4; word-break: break-word;">{{ piste.nom }}</div>
                                    <div style="color: #a3a8a5; font-size: 0.8rem; margin-top: 2px;">Ajouté le {{ piste.date }}</div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <button @click="creerLienTransfert(piste)" class="btn btn-yellow" style="padding: 8px 13px !important; font-size: 0.85rem !important;" title="Créer un lien de téléchargement direct (7j)">
                                    🔗 Partager
                                </button>

                                <button @click="telechargerFichier(piste)" class="btn btn-green" style="padding: 8px 12px !important; font-size: 1rem !important;" title="Télécharger sur mon PC">
                                    ⬇️
                                </button>

                                <button @click="supprimerPiste(piste)" class="btn" style="background: rgba(227, 80, 80, 0.15) !important; color: #E35050 !important; border: 1px solid rgba(227, 80, 80, 0.4) !important; padding: 8px 12px !important; font-size: 1rem !important;" title="Supprimer de ma bibliothèque">
                                    🗑️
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
