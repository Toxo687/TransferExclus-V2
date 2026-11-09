<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'

const route = useRoute()
const router = useRouter()

const codeEchange = route.params.code
const echange = ref(null)
const isLoading = ref(true)
const mesPistes = ref([])
let intervalId = null

const chargerSalle = async (silencieux = false) => {
    const token = localStorage.getItem('token')
    if (!token) {
        router.push({ path: '/', query: { erreur: 'quarantaine' } })
        return
    }

    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (response.ok) {
            echange.value = await response.json()
        } else if (!silencieux) {
            router.push({ path: '/', query: { erreur: 'echange_invalide' } })
        }
    } catch (error) {
        console.error("Erreur de connexion", error)
    } finally {
        if (!silencieux) isLoading.value = false
    }
}

const chargerMesPistes = async () => {
    const token = localStorage.getItem('token')
    try {
        const response = await fetch('http://localhost:8000/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            mesPistes.value = await response.json()
        }
    } catch (error) {
        console.error("Erreur chargement bibliothèque", error)
    }
}

const envoyerChoixPiste = async (event) => {
    const pisteId = event.target.value
    if (!pisteId) return

    const token = localStorage.getItem('token')
    try {
        await fetch(`http://localhost:8000/api/echanges/${codeEchange}/choisir-piste`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ piste_id: parseInt(pisteId) })
        })
        await chargerSalle()
    } catch (error) {
        console.error("Erreur lors de l'envoi de la piste", error)
    }
}

const validerEchange = async () => {
    const token = localStorage.getItem('token')
    try {
        await fetch(`http://localhost:8000/api/echanges/${codeEchange}/valider`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        await chargerSalle()
    } catch (error) {
        console.error("Erreur lors de la validation", error)
    }
}

const telechargerExclu = async () => {
    const token = localStorage.getItem('token')
    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/telecharger`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (!response.ok) {
            alert("Erreur lors du téléchargement.")
            return
        }

        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        
        // Déduire le nom du fichier à télécharger
        const nomFichier = echange.value.mon_role === 'createur' ? echange.value.piste_invite_nom : echange.value.piste_createur_nom
        
        const a = document.createElement('a')
        a.href = url
        a.download = `EXCLU_${nomFichier}`
        document.body.appendChild(a)
        a.click()
        
        window.URL.revokeObjectURL(url)
        a.remove()
    } catch (error) {
        console.error("Impossible de télécharger la piste", error)
    }
}

onMounted(async () => {
    await chargerSalle()
    await chargerMesPistes()
    
    // Rafraîchissement automatique toutes les 3 secondes
    intervalId = setInterval(() => {
        if (echange.value && echange.value.statut !== 'termine') {
            chargerSalle(true)
        }
    }, 3000)
})

onUnmounted(() => {
    if (intervalId) clearInterval(intervalId)
})
</script>

<template>
    <div style="min-height: 100vh; padding: 20px;">
        <div style="margin-bottom: 20px;">
            <RouterLink to="/" style="color: #a3a8a5; text-decoration: none; font-weight: bold;">⬅️ Quitter la salle</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 30px;">
            <h1>Salle d'Échange</h1>
            <p>Code de la salle : <span class="highlight" style="font-family: monospace; font-size: 1.2em; padding: 5px 10px; background: rgba(244, 196, 87, 0.2); border-radius: 5px; letter-spacing: 2px;">{{ codeEchange }}</span></p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 40px; font-size: 1.2rem;">
            Ouverture de la porte... ⏳
        </div>

        <main class="dashboard" v-else>
            <div class="card card-yellow" style="width: 100%; max-width: 800px; margin: 0 auto;">
                <div class="card-title" style="justify-content: center; margin-bottom: 30px;">
                    <div class="icon icon-yellow">🤝</div>
                    <h2>Échange Sécurisé</h2>
                </div>

                <!-- ZONE 1 : LES PARTICIPANTS -->
                <div style="display: flex; justify-content: space-around; align-items: center; background: rgba(0,0,0,0.2); padding: 20px; border-radius: 12px; margin-bottom: 30px; flex-wrap: wrap; gap: 20px;">
                    <div style="text-align: center; flex: 1; min-width: 150px;">
                        <div style="font-size: 3rem; margin-bottom: 10px;">👑</div>
                        <h3 style="color: white; margin-bottom: 5px; font-size: 1.2rem;">{{ echange ? echange.createur_pseudo : 'Chargement...' }}</h3>
                        <span style="color: #F4C457; font-size: 0.8rem; border: 1px solid rgba(244, 196, 87, 0.3); padding: 3px 8px; border-radius: 12px;">Créateur</span>
                    </div>

                    <div style="font-weight: 900; font-size: 1.5rem; color: #a3a8a5; background: rgba(255,255,255,0.05); width: 50px; height: 50px; display: flex; align-items: center; justify-content: center; border-radius: 50%;">
                        VS
                    </div>

                    <div style="text-align: center; flex: 1; min-width: 150px;">
                        <div style="font-size: 3rem; margin-bottom: 10px;">👤</div>
                        <h3 style="color: white; margin-bottom: 5px; font-size: 1.2rem;">{{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'En attente...' }}</h3>
                        <span v-if="echange && echange.invite_pseudo" style="color: #50E380; font-size: 0.8rem; border: 1px solid rgba(80, 227, 128, 0.3); padding: 3px 8px; border-radius: 12px;">Connecté</span>
                        <span v-else style="color: #a3a8a5; font-size: 0.8rem; border: 1px dashed rgba(163, 168, 165, 0.3); padding: 3px 8px; border-radius: 12px;">En attente d'un DJ...</span>
                    </div>
                </div>

                <!-- ZONE 2 : L'ÉCHANGE EST TERMINÉ -->
                <div v-if="echange?.statut === 'termine'" style="text-align: center; padding: 30px; background: rgba(80, 227, 128, 0.1); border: 1px solid rgba(80, 227, 128, 0.3); border-radius: 12px; margin-bottom: 30px;">
                    <div style="font-size: 3rem; margin-bottom: 15px;">🎉</div>
                    <h3 style="color: #50E380; margin-bottom: 10px;">Échange réussi !</h3>
                    <p style="color: white; margin-bottom: 25px;">Vous pouvez maintenant télécharger l'exclusivité de {{ echange.mon_role === 'createur' ? echange.invite_pseudo : echange.createur_pseudo }}.</p>
                    <button @click="telechargerExclu" class="btn btn-green" style="font-size: 1.1rem; padding: 12px 25px;">
                        ⬇️ Télécharger la piste
                    </button>
                </div>

                <!-- ZONE 3 : DÉPÔT DES MUSIQUES (S'affiche si l'échange n'est pas terminé) -->
                <div v-else style="display: flex; gap: 20px; flex-wrap: wrap;">
                    
                    <!-- Boîte Créateur -->
                    <div style="flex: 1; min-width: 250px; border: 1px dashed rgba(244, 196, 87, 0.4); border-radius: 8px; padding: 20px; text-align: center; position: relative;">
                        <div v-if="echange?.validation_createur" style="position: absolute; top: 10px; right: 10px; font-size: 1.2rem;">🔒</div>
                        <h4 style="color: #F4C457; margin-bottom: 15px;">Musique de {{ echange ? echange.createur_pseudo : 'Créateur' }}</h4>
                        
                        <div v-if="echange?.piste_createur_nom" style="background: rgba(244, 196, 87, 0.1); padding: 15px; border-radius: 8px;">
                            <div style="font-size: 1.5rem; margin-bottom: 10px;">🎵</div>
                            <p style="color: white; word-break: break-word;">{{ echange.piste_createur_nom }}</p>
                            <span v-if="echange?.validation_createur" style="color: #F4C457; font-size: 0.8rem; display: block; margin-top: 10px;">Vérouillé</span>
                            <span v-else style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 10px;">Prêt ✓</span>
                        </div>
                        <div v-else>
                            <select v-if="echange?.mon_role === 'createur'" @change="envoyerChoixPiste" class="input-field yellow-focus" style="width: 100%; cursor: pointer; padding: 10px; background-color: #2a2d2a; color: white;">
                                <option value="">+ Choisir une piste de la bibliothèque</option>
                                <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                            </select>
                            <button v-else class="btn btn-yellow" disabled style="opacity: 0.5;">En attente de piste...</button>
                        </div>
                    </div>

                    <!-- Boîte Invité -->
                    <div style="flex: 1; min-width: 250px; border: 1px dashed rgba(80, 227, 128, 0.4); border-radius: 8px; padding: 20px; text-align: center; position: relative;">
                        <div v-if="echange?.validation_invite" style="position: absolute; top: 10px; right: 10px; font-size: 1.2rem;">🔒</div>
                        <h4 style="color: #50E380; margin-bottom: 15px;">Musique de {{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'Invité' }}</h4>
                        
                        <div v-if="echange?.piste_invite_nom" style="background: rgba(80, 227, 128, 0.1); padding: 15px; border-radius: 8px;">
                            <div style="font-size: 1.5rem; margin-bottom: 10px;">🎵</div>
                            <p style="color: white; word-break: break-word;">{{ echange.piste_invite_nom }}</p>
                            <span v-if="echange?.validation_invite" style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 10px;">Vérouillé</span>
                            <span v-else style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 10px;">Prêt ✓</span>
                        </div>
                        <div v-else>
                            <select v-if="echange?.mon_role === 'invite'" @change="envoyerChoixPiste" class="input-field green-focus" style="width: 100%; cursor: pointer; padding: 10px; background-color: #2a2d2a; color: white;">
                                <option value="">+ Choisir une piste de la bibliothèque</option>
                                <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                            </select>
                            <button v-else class="btn btn-green" disabled style="opacity: 0.5;">En attente de piste...</button>
                        </div>
                    </div>
                </div>

                <!-- ZONE 4 : BOUTON DE VALIDATION GLOBALE -->
                <div v-if="echange?.statut !== 'termine'" style="text-align: center; margin-top: 30px;">
                    
                    <!-- Bouton Actif pour le Créateur -->
                    <button v-if="echange?.mon_role === 'createur' && echange?.piste_createur_nom && !echange?.validation_createur" 
                            @click="validerEchange" class="btn btn-yellow" style="width: 100%; max-width: 300px;">
                        Verrouiller mon choix 🔒
                    </button>
                    
                    <!-- Bouton Actif pour l'Invité -->
                    <button v-else-if="echange?.mon_role === 'invite' && echange?.piste_invite_nom && !echange?.validation_invite" 
                            @click="validerEchange" class="btn btn-green" style="width: 100%; max-width: 300px;">
                        Verrouiller mon choix 🔒
                    </button>
                    
                    <!-- Message d'attente si j'ai validé mais pas l'autre -->
                    <div v-else-if="(echange?.mon_role === 'createur' && echange?.validation_createur) || (echange?.mon_role === 'invite' && echange?.validation_invite)" 
                         style="color: #a3a8a5; font-style: italic;">
                        En attente de la validation de l'autre DJ... ⏳
                    </div>

                    <!-- Bouton Désactivé par défaut -->
                    <button v-else class="btn btn-yellow" style="width: 100%; max-width: 300px; opacity: 0.5; cursor: not-allowed;" disabled>
                        Verrouiller mon choix 🔒
                    </button>

                </div>

            </div>
        </main>
    </div>
</template>