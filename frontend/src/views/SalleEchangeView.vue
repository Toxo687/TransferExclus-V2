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

const showQrModal = ref(false)
const roomUrl = `${window.location.origin}/e/${codeEchange}`
const tokenStr = localStorage.getItem('token')

const audioCreateur = ref(null)
const audioInvite = ref(null)
const isPlayingCreateur = ref(false)
const isPlayingInvite = ref(false)
const currentTimeCreateur = ref(30)
const currentTimeInvite = ref(30)

const DEBUT_EXTRAIT = 30
const FIN_EXTRAIT = 50

const formatTime = (secondes) => {
    const s = Math.floor(secondes)
    const min = Math.floor(s / 60)
    const sec = s % 60
    return `${min}:${sec < 10 ? '0' : ''}${sec}`
}

const initAudio = (event, role) => {
    const audio = event.target
    // VOLUME INITIAL À 20% POUR ÉVITER LES SURPRISES 🎧
    audio.volume = 0.2
    
    const start = audio.duration > DEBUT_EXTRAIT ? DEBUT_EXTRAIT : 0
    audio.currentTime = start
    if (role === 'createur') currentTimeCreateur.value = start
    else currentTimeInvite.value = start
}

const togglePlay = (role) => {
    const isCreateur = role === 'createur'
    const audio = isCreateur ? audioCreateur.value : audioInvite.value
    const autreAudio = isCreateur ? audioInvite.value : audioCreateur.value

    if (!audio) return

    if (audio.paused) {
        if (autreAudio && !autreAudio.paused) {
            autreAudio.pause()
            if (isCreateur) isPlayingInvite.value = false
            else isPlayingCreateur.value = false
        }

        const start = audio.duration > DEBUT_EXTRAIT ? DEBUT_EXTRAIT : 0
        if (audio.currentTime < start || audio.currentTime >= FIN_EXTRAIT) {
            audio.currentTime = start
        }

        audio.play()
        if (isCreateur) isPlayingCreateur.value = true
        else isPlayingInvite.value = true
    } else {
        audio.pause()
        if (isCreateur) isPlayingCreateur.value = false
        else isPlayingInvite.value = false
    }
}

const verifierTemps = (event, role) => {
    const audio = event.target
    const isCreateur = role === 'createur'
    const start = audio.duration > DEBUT_EXTRAIT ? DEBUT_EXTRAIT : 0

    if (audio.currentTime < start) {
        audio.currentTime = start
    } else if (audio.currentTime >= FIN_EXTRAIT) {
        audio.pause()
        audio.currentTime = start
        if (isCreateur) isPlayingCreateur.value = false
        else isPlayingInvite.value = false
    }

    if (isCreateur) currentTimeCreateur.value = audio.currentTime
    else currentTimeInvite.value = audio.currentTime
}

const changerTemps = (event, role) => {
    const nouvelleValeur = parseFloat(event.target.value)
    const isCreateur = role === 'createur'
    const audio = isCreateur ? audioCreateur.value : audioInvite.value

    if (audio) {
        audio.currentTime = nouvelleValeur
        if (isCreateur) currentTimeCreateur.value = nouvelleValeur
        else currentTimeInvite.value = nouvelleValeur
    }
}

const chargerSalle = async (silencieux = false) => {
    if (!tokenStr) {
        router.push({ path: '/', query: { erreur: 'quarantaine' } })
        return
    }

    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}`, {
            headers: { 'Authorization': `Bearer ${tokenStr}` }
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
    try {
        const response = await fetch('http://localhost:8000/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${tokenStr}` }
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

    try {
        await fetch(`http://localhost:8000/api/echanges/${codeEchange}/choisir-piste`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${tokenStr}`,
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
    try {
        await fetch(`http://localhost:8000/api/echanges/${codeEchange}/valider`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${tokenStr}` }
        })
        await chargerSalle()
    } catch (error) {
        console.error("Erreur lors de la validation", error)
    }
}

const telechargerExclu = async () => {
    try {
        const response = await fetch(`http://localhost:8000/api/echanges/${codeEchange}/telecharger`, {
            headers: { 'Authorization': `Bearer ${tokenStr}` }
        })

        if (!response.ok) {
            const errorData = await response.json()
            alert(`🚨 Erreur du serveur :\n${errorData.detail}`)
            return
        }

        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        const nomFichier = echange.value.mon_role === 'createur' ? echange.value.piste_invite_nom : echange.value.piste_createur_nom
        
        const a = document.createElement('a')
        a.href = url
        a.download = `EXCLU_${nomFichier}`
        document.body.appendChild(a)
        a.click()
        
        window.URL.revokeObjectURL(url)
        a.remove()
    } catch (error) {
        alert("🚨 Impossible de contacter le serveur.")
        console.error(error)
    }
}

onMounted(async () => {
    await chargerSalle()
    await chargerMesPistes()
    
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

        <header class="main-header" style="margin-bottom: 30px; display: flex; flex-direction: column; align-items: center; gap: 15px;">
            <h1>Salle d'Échange</h1>
            
            <div style="display: flex; align-items: center; justify-content: center; gap: 20px; background: rgba(0,0,0,0.2); padding: 15px 25px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.05);">
                <div>
                    <p style="margin: 0; color: #a3a8a5; font-size: 0.9rem; margin-bottom: 5px;">Code d'invitation :</p>
                    <span class="highlight" style="font-family: monospace; font-size: 1.5em; padding: 5px 10px; background: rgba(244, 196, 87, 0.2); border-radius: 5px; letter-spacing: 2px;">{{ codeEchange }}</span>
                </div>
                
                <div style="width: 1px; height: 60px; background: rgba(255,255,255,0.1);"></div>
                
                <div @click="showQrModal = true" style="text-align: center; cursor: pointer; transition: transform 0.2s;" title="Cliquez pour agrandir le QR Code">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=100x100&data=${roomUrl}`" alt="QR Code" style="border-radius: 8px; border: 2px solid rgba(244,196,87,0.5); padding: 4px; background: white; width: 70px; height: 70px; display: block; margin: 0 auto;">
                    <span style="color: #F4C457; font-size: 0.75rem; display: block; margin-top: 4px;">🔍 Agrandir</span>
                </div>
            </div>
        </header>

        <div v-if="showQrModal" @click="showQrModal = false" style="position: fixed; inset: 0; background: rgba(0, 0, 0, 0.85); display: flex; align-items: center; justify-content: center; z-index: 1000; padding: 20px;">
            <div @click.stop class="card card-yellow" style="max-width: 360px; width: 100%; text-align: center; padding: 30px;">
                <h3 style="color: white; margin-bottom: 10px;">Scanner pour rejoindre</h3>
                <p style="color: #a3a8a5; font-size: 0.9rem; margin-bottom: 20px;">Salle : <strong style="color: #F4C457; font-family: monospace; letter-spacing: 2px;">{{ codeEchange }}</strong></p>
                
                <div style="background: white; padding: 15px; border-radius: 12px; display: inline-block; margin-bottom: 20px; border: 3px solid #F4C457;">
                    <img :src="`https://api.qrserver.com/v1/create-qr-code/?size=260x260&data=${roomUrl}`" alt="QR Code" style="width: 240px; height: 240px; display: block;">
                </div>

                <button @click="showQrModal = false" class="btn btn-yellow" style="width: 100%;">
                    Fermer ✖️
                </button>
            </div>
        </div>

        <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 40px; font-size: 1.2rem;">
            Ouverture de la porte... ⏳
        </div>

        <main class="dashboard" v-else>
            <div class="card card-yellow" style="width: 100%; max-width: 800px; margin: 0 auto;">
                <div class="card-title" style="justify-content: center; margin-bottom: 30px;">
                    <div class="icon icon-yellow">🤝</div>
                    <h2>Échange Sécurisé</h2>
                </div>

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

                <div v-if="echange?.statut === 'termine'" style="text-align: center; padding: 30px; background: rgba(80, 227, 128, 0.1); border: 1px solid rgba(80, 227, 128, 0.3); border-radius: 12px; margin-bottom: 30px;">
                    <div style="font-size: 3rem; margin-bottom: 15px;">🎉</div>
                    <h3 style="color: #50E380; margin-bottom: 10px;">Échange réussi !</h3>
                    <p style="color: white; margin-bottom: 25px;">Vous pouvez maintenant télécharger l'exclusivité de {{ echange.mon_role === 'createur' ? echange.invite_pseudo : echange.createur_pseudo }}.</p>
                    <button @click="telechargerExclu" class="btn btn-green" style="font-size: 1.1rem; padding: 12px 25px;">
                        ⬇️ Télécharger la piste
                    </button>
                </div>

                <div v-else style="display: flex; gap: 20px; flex-wrap: wrap;">
                    
                    <div style="flex: 1; min-width: 250px; border: 1px dashed rgba(244, 196, 87, 0.4); border-radius: 8px; padding: 20px; text-align: center; position: relative;">
                        <div v-if="echange?.validation_createur" style="position: absolute; top: 10px; right: 10px; font-size: 1.2rem;">🔒</div>
                        <h4 style="color: #F4C457; margin-bottom: 15px;">Musique de {{ echange ? echange.createur_pseudo : 'Créateur' }}</h4>
                        
                        <div v-if="echange?.piste_createur_nom" style="background: rgba(244, 196, 87, 0.1); padding: 15px; border-radius: 8px;">
                            <div style="font-size: 1.5rem; margin-bottom: 10px;">🎵</div>
                            <p style="color: white; word-break: break-word;">{{ echange.piste_createur_nom }}</p>
                            <span v-if="echange?.validation_createur" style="color: #F4C457; font-size: 0.8rem; display: block; margin-top: 5px;">Verrouillé</span>
                            <span v-else style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 5px;">Prêt ✓</span>
                            
                            <div style="margin-top: 15px; background: rgba(0,0,0,0.35); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(244, 196, 87, 0.3);" @contextmenu.prevent>
                                <div style="font-size: 0.75rem; color: #F4C457; margin-bottom: 8px; font-weight: bold;">
                                    🎧 Extrait d'écoute (0:30 - 0:50)
                                </div>
                                <div style="display: flex; align-items: center; gap: 10px;">
                                    <button type="button" @click="togglePlay('createur')" class="btn btn-yellow" style="padding: 6px 12px !important; font-size: 0.9rem !important; min-width: 40px;">
                                        {{ isPlayingCreateur ? '⏸️' : '▶️' }}
                                    </button>
                                    <input 
                                        type="range" 
                                        :min="DEBUT_EXTRAIT" 
                                        :max="FIN_EXTRAIT" 
                                        step="0.1" 
                                        :value="currentTimeCreateur" 
                                        @input="(e) => changerTemps(e, 'createur')"
                                        style="flex: 1; cursor: pointer; accent-color: #F4C457;"
                                    >
                                    <span style="color: #a3a8a5; font-size: 0.75rem; font-family: monospace; min-width: 70px;">
                                        {{ formatTime(currentTimeCreateur) }} / 0:50
                                    </span>
                                </div>
                                <audio 
                                    ref="audioCreateur" 
                                    :src="`http://localhost:8000/api/echanges/${codeEchange}/ecouter/createur?token=${tokenStr}`" 
                                    preload="metadata"
                                    controlslist="nodownload"
                                    @loadedmetadata="(e) => initAudio(e, 'createur')"
                                    @timeupdate="(e) => verifierTemps(e, 'createur')"
                                    style="display: none;"
                                ></audio>
                            </div>
                        </div>
                        
                        <div v-else>
                            <select v-if="echange?.mon_role === 'createur'" @change="envoyerChoixPiste" class="input-field yellow-focus" style="width: 100%; cursor: pointer; padding: 10px; background-color: #2a2d2a; color: white;">
                                <option value="">+ Choisir une piste</option>
                                <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                            </select>
                            <button v-else class="btn btn-yellow" disabled style="opacity: 0.5;">En attente de piste...</button>
                        </div>
                    </div>

                    <div style="flex: 1; min-width: 250px; border: 1px dashed rgba(80, 227, 128, 0.4); border-radius: 8px; padding: 20px; text-align: center; position: relative;">
                        <div v-if="echange?.validation_invite" style="position: absolute; top: 10px; right: 10px; font-size: 1.2rem;">🔒</div>
                        <h4 style="color: #50E380; margin-bottom: 15px;">Musique de {{ (echange && echange.invite_pseudo) ? echange.invite_pseudo : 'Invité' }}</h4>
                        
                        <div v-if="echange?.piste_invite_nom" style="background: rgba(80, 227, 128, 0.1); padding: 15px; border-radius: 8px;">
                            <div style="font-size: 1.5rem; margin-bottom: 10px;">🎵</div>
                            <p style="color: white; word-break: break-word;">{{ echange.piste_invite_nom }}</p>
                            <span v-if="echange?.validation_invite" style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 5px;">Verrouillé</span>
                            <span v-else style="color: #50E380; font-size: 0.8rem; display: block; margin-top: 5px;">Prêt ✓</span>
                            
                            <div style="margin-top: 15px; background: rgba(0,0,0,0.35); padding: 10px 12px; border-radius: 8px; border: 1px solid rgba(80, 227, 128, 0.3);" @contextmenu.prevent>
                                <div style="font-size: 0.75rem; color: #50E380; margin-bottom: 8px; font-weight: bold;">
                                    🎧 Extrait d'écoute (0:30 - 0:50)
                                </div>
                                <div style="display: flex; align-items: center; gap: 10px;">
                                    <button type="button" @click="togglePlay('invite')" class="btn btn-green" style="padding: 6px 12px !important; font-size: 0.9rem !important; min-width: 40px;">
                                        {{ isPlayingInvite ? '⏸️' : '▶️' }}
                                    </button>
                                    <input 
                                        type="range" 
                                        :min="DEBUT_EXTRAIT" 
                                        :max="FIN_EXTRAIT" 
                                        step="0.1" 
                                        :value="currentTimeInvite" 
                                        @input="(e) => changerTemps(e, 'invite')"
                                        style="flex: 1; cursor: pointer; accent-color: #50E380;"
                                    >
                                    <span style="color: #a3a8a5; font-size: 0.75rem; font-family: monospace; min-width: 70px;">
                                        {{ formatTime(currentTimeInvite) }} / 0:50
                                    </span>
                                </div>
                                <audio 
                                    ref="audioInvite" 
                                    :src="`http://localhost:8000/api/echanges/${codeEchange}/ecouter/invite?token=${tokenStr}`" 
                                    preload="metadata"
                                    controlslist="nodownload"
                                    @loadedmetadata="(e) => initAudio(e, 'invite')"
                                    @timeupdate="(e) => verifierTemps(e, 'invite')"
                                    style="display: none;"
                                ></audio>
                            </div>
                        </div>
                        
                        <div v-else>
                            <select v-if="echange?.mon_role === 'invite'" @change="envoyerChoixPiste" class="input-field green-focus" style="width: 100%; cursor: pointer; padding: 10px; background-color: #2a2d2a; color: white;">
                                <option value="">+ Choisir une piste</option>
                                <option v-for="piste in mesPistes" :key="piste.id" :value="piste.id">{{ piste.nom_fichier }}</option>
                            </select>
                            <button v-else class="btn btn-green" disabled style="opacity: 0.5;">En attente de piste...</button>
                        </div>
                    </div>
                </div>

                <div v-if="echange?.statut !== 'termine'" style="text-align: center; margin-top: 30px;">
                    <button v-if="echange?.mon_role === 'createur' && echange?.piste_createur_nom && !echange?.validation_createur" 
                            @click="validerEchange" class="btn btn-yellow" style="width: 100%; max-width: 300px;">
                        Verrouiller mon choix 🔒
                    </button>
                    
                    <button v-else-if="echange?.mon_role === 'invite' && echange?.piste_invite_nom && !echange?.validation_invite" 
                            @click="validerEchange" class="btn een" style="width: 100%; max-width: 300px;">
                        Verrouiller mon choix 🔒
                    </button>
                    
                    <div v-if="(echange?.mon_role === 'createur' && echange?.validation_createur) || (echange?.mon_role === 'invite' && echange?.validation_invite)" 
                         style="color: #a3a8a5; font-style: italic;">
                        En attente de la validation de l'autre DJ... ⏳
                    </div>

                    <button v-else class="btn btn-yellow" style="width: 100%; max-width: 300px; opacity: 0.5; cursor: not-allowed;" disabled>
                        Verrouiller mon choix 🔒
                    </button>
                </div>

            </div>
        </main>
    </div>
</template>