<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { uploadAudioCustomEndpoint, validerFichierAudio, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const accesNonArtiste = ref(false)
const statutDemande = ref('aucune')

// Profil Artiste & Disponibilité Dédicaces
const artistePseudo = ref(localStorage.getItem('pseudo') || '')
const dedicacesOuvertes = ref(false)
const messageDedicaces = ref('')
const isSavingDedicaces = ref(false)

// Cercle Proche
const cercleProche = ref([])
const nouveauMembrePseudo = ref('')
const isAddingMembre = ref(false)
const pseudosCercleCoches = ref([])

// Studio de Livraison en 10s
const modeSource = ref('upload') // 'upload' | 'existant'
const fichierStudio = ref(null)
const isDragging = ref(false)
const fichierExistantId = ref('')
const saisiePseudosClients = ref('')
const creerLienExterne = ref(false)
const nomDestinataireLien = ref('')
const lienUsageUnique = ref(true)
const verrouillerEcouteSeule = ref(false)
const togglingLockId = ref(null)

const isSendingLivraison = ref(false)
const uploadPercent = ref(0)
const uploadDetail = ref('')
const derniereLivraison = ref(null)
const codeCopie = ref('')

// Statistiques 100 % privées & Modale Story Mobile
const recherchesGlobalesArtiste = ref(0)
const pistesCertifiees = ref([])
const liensLivraison = ref([])
const pisteStoryActive = ref(null)

const tousMembresSelectionnes = computed(() => {
    if (cercleProche.value.length === 0) return false
    return cercleProche.value.every(m => pseudosCercleCoches.value.includes(m.pseudo))
})

const chargerEspaceArtiste = async () => {
    if (!token) {
        router.push('/connexion')
        return
    }

    isLoading.value = true
    try {
        const resMoi = await fetch('/api/utilisateurs/moi', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!resMoi.ok) {
            router.push('/connexion')
            return
        }
        const moi = await resMoi.json()
        artistePseudo.value = moi.pseudo
        statutDemande.value = moi.statut_demande_artiste || 'aucune'

        if (!moi.est_artiste) {
            accesNonArtiste.value = true
            isLoading.value = false
            return
        }

        accesNonArtiste.value = false
        dedicacesOuvertes.value = !!moi.dedicaces_ouvertes
        messageDedicaces.value = moi.message_dedicaces || ''

        const [resCercle, resStats] = await Promise.all([
            fetch('/api/artiste/cercle-proche', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('/api/artiste/mes-statistiques', {
                headers: { 'Authorization': `Bearer ${token}` }
            })
        ])

        if (resCercle.ok) {
            cercleProche.value = await resCercle.json()
        }
        if (resStats.ok) {
            const stats = await resStats.json()
            recherchesGlobalesArtiste.value = stats.recherches_globales_artiste || 0
            pistesCertifiees.value = stats.pistes || []
            liensLivraison.value = stats.liens_livraison || []
        }
    } catch (e) {
        showToast("Impossible de charger votre Espace Artiste.", 'error')
    } finally {
        isLoading.value = false
    }
}

const basculerDedicaces = async () => {
    dedicacesOuvertes.value = !dedicacesOuvertes.value
    await enregistrerDisponibilite(true)
}

const enregistrerDisponibilite = async (depuisToggle = false) => {
    isSavingDedicaces.value = true
    try {
        const res = await fetch('/api/artiste/dedicaces', {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                dedicaces_ouvertes: dedicacesOuvertes.value,
                message_dedicaces: messageDedicaces.value
            })
        })
        if (res.ok) {
            const data = await res.json()
            dedicacesOuvertes.value = !!data.dedicaces_ouvertes
            messageDedicaces.value = data.message_dedicaces || ''
            showToast(
                depuisToggle
                    ? (dedicacesOuvertes.value ? "Indicateur passé sur : Dédicaces Ouvertes." : "Indicateur passé sur : Dédicaces Fermées.")
                    : "Note de disponibilité mise à jour.",
                'success'
            )
        }
    } catch (e) {
        showToast("Erreur lors de la sauvegarde.", 'error')
    } finally {
        isSavingDedicaces.value = false
    }
}

const ajouterAuCercle = async () => {
    const p = nouveauMembrePseudo.value.trim()
    if (!p) return
    isAddingMembre.value = true
    try {
        const res = await fetch('/api/artiste/cercle-proche', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ pseudo: p })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible d'ajouter ce membre.", 'error')
        } else {
            cercleProche.value.push(data)
            nouveauMembrePseudo.value = ''
            showToast(`@${data.pseudo} ajouté à votre Cercle Proche.`, 'success')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isAddingMembre.value = false
    }
}

const retirerDuCercle = async (membre) => {
    try {
        const res = await fetch(`/api/artiste/cercle-proche/${membre.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            cercleProche.value = cercleProche.value.filter(m => m.id !== membre.id)
            pseudosCercleCoches.value = pseudosCercleCoches.value.filter(p => p !== membre.pseudo)
            showToast(`@${membre.pseudo} retiré du Cercle Proche.`, 'info')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const basculerSelectionMembre = (pseudo) => {
    if (pseudosCercleCoches.value.includes(pseudo)) {
        pseudosCercleCoches.value = pseudosCercleCoches.value.filter(p => p !== pseudo)
    } else {
        pseudosCercleCoches.value.push(pseudo)
    }
}

const basculerToutLeCercle = () => {
    if (tousMembresSelectionnes.value) {
        pseudosCercleCoches.value = []
    } else {
        pseudosCercleCoches.value = cercleProche.value.map(m => m.pseudo)
    }
}

const affecterFichierStudio = (f) => {
    if (!f) return
    const err = validerFichierAudio(f)
    if (err) {
        showToast(err, 'error')
        fichierStudio.value = null
        return
    }
    fichierStudio.value = f
}

const surChoixFichier = (e) => {
    affecterFichierStudio(e.target.files[0])
}

const surDropStudio = (e) => {
    isDragging.value = false
    if (e.dataTransfer?.files?.length) {
        affecterFichierStudio(e.dataTransfer.files[0])
    }
}

const construireListeDestinataires = () => {
    const saisis = saisiePseudosClients.value
        .split(/[,;\n]+/)
        .map(s => s.trim().replace(/^@+/, '').trim())
        .filter(Boolean)

    const fusion = [...pseudosCercleCoches.value, ...saisis]
    return [...new Set(fusion)]
}

const envoyerLivraisonStudio = async () => {
    const destinataires = construireListeDestinataires()

    if (modeSource.value === 'upload' && !fichierStudio.value) {
        showToast("Sélectionnez d'abord le fichier audio à certifier et livrer.", 'warning')
        return
    }
    if (modeSource.value === 'existant' && !fichierExistantId.value) {
        showToast("Choisissez un morceau certifié dans la liste.", 'warning')
        return
    }
    if (destinataires.length === 0 && !creerLienExterne.value) {
        showToast("Cochez au moins un proche, saisissez un @pseudo ou activez le lien sans compte.", 'warning')
        return
    }

    isSendingLivraison.value = true
    uploadPercent.value = 0
    uploadDetail.value = 'Préparation...'
    derniereLivraison.value = null

    try {
        let resultat = null

        if (modeSource.value === 'upload') {
            resultat = await uploadAudioCustomEndpoint({
                url: '/api/artiste/livrer-upload',
                fichier: fichierStudio.value,
                token,
                extraFields: {
                    pseudos_destinataires: destinataires.join(','),
                    creer_lien_externe: creerLienExterne.value,
                    nom_destinataire_lien: nomDestinataireLien.value,
                    lien_usage_unique: lienUsageUnique.value,
                    verrouiller_ecoute_seule: verrouillerEcouteSeule.value
                },
                onProgress: ({ percent, loadedMB, totalMB, processing }) => {
                    uploadPercent.value = percent
                    uploadDetail.value = processing
                        ? 'Finalisation et préparation de l\'aperçu...'
                        : `${percent}% (${loadedMB} / ${totalMB} Mo)`
                }
            })
        } else {
            const res = await fetch('/api/artiste/livrer-existant', {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    fichier_id: parseInt(fichierExistantId.value),
                    pseudos_destinataires: destinataires,
                    creer_lien_externe: creerLienExterne.value,
                    nom_destinataire_lien: nomDestinataireLien.value || null,
                    lien_usage_unique: lienUsageUnique.value,
                    verrouiller_ecoute_seule: verrouillerEcouteSeule.value
                })
            })
            const data = await res.json().catch(() => ({}))
            if (!res.ok) {
                throw new Error(data.detail || "Erreur lors de la livraison.")
            }
            resultat = data
        }

        derniereLivraison.value = resultat
        fichierStudio.value = null
        saisiePseudosClients.value = ''
        pseudosCercleCoches.value = []
        nomDestinataireLien.value = ''
        verrouillerEcouteSeule.value = false

        showToast("Livraison officielle effectuée avec succès.", 'success', 4500)
        await chargerEspaceArtiste()
    } catch (err) {
        showToast(err.message || "Erreur lors de l'envoi de la livraison.", 'error')
    } finally {
        isSendingLivraison.value = false
        uploadPercent.value = 0
        uploadDetail.value = ''
    }
}

const basculerVerrouillagePiste = async (piste) => {
    if (!piste || togglingLockId.value) return
    const cibleVerrou = !piste.verrouille_par_artiste
    togglingLockId.value = piste.fichier_id
    try {
        const res = await fetch(`/api/artiste/pistes/${piste.fichier_id}/verrouillage`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ verrouille: cibleVerrou })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible de modifier le verrouillage.", 'error')
            return
        }
        piste.verrouille_par_artiste = !!data.verrouille_par_artiste
        showToast(
            data.message || (cibleVerrou ? "Mode Écoute seule activé." : "Morceau déverrouillé."),
            cibleVerrou ? 'info' : 'success',
            4000
        )
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        togglingLockId.value = null
    }
}

const construireUrlLivraison = (code) => `${window.location.origin}/livraison/${code}`

const copierLienLivraison = (code) => {
    navigator.clipboard.writeText(construireUrlLivraison(code))
    codeCopie.value = code
    showToast("Lien de livraison copié.", 'success', 2500)
    setTimeout(() => {
        if (codeCopie.value === code) codeCopie.value = ''
    }, 2600)
}

const revoquerLienLivraison = async (lien) => {
    const ok = await askConfirm({
        title: 'Révoquer ce lien de livraison ?',
        message: `Le lien destiné à ${lien.nom_destinataire || 'votre client'} (${lien.nom_fichier}) sera désactivé.`,
        confirmText: 'Révoquer',
        danger: true
    })
    if (!ok) return

    try {
        const res = await fetch(`/api/artiste/livraisons/${lien.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            liensLivraison.value = liensLivraison.value.filter(l => l.id !== lien.id)
            showToast("Lien révoqué.", 'info')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

onMounted(() => {
    chargerEspaceArtiste()
})
</script>

<template>
    <div class="page-shell">
        <header class="main-header">
            <h1>Studio de {{ artistePseudo }}</h1>
            <p>Certifiez vos masters, livrez vos exclusivités en mode privé et suivez leur diffusion réelle.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 60px 20px;">
            Chargement de votre Studio Artiste...
        </div>

        <!-- COMPTE NON ENCORE VALIDÉ PAR L'ADMIN -->
        <div v-else-if="accesNonArtiste" class="card card-yellow" style="max-width: 600px; margin: 0 auto; text-align: center;">
            <div class="icon icon-yellow" style="margin: 0 auto 16px auto; width: 50px; height: 50px;">
                <UiIcon name="badge-check" :size="24" />
            </div>
            <h2 style="color: var(--text-primary); margin-bottom: 10px;">Accès réservé aux Artistes Vérifiés</h2>
            <p v-if="statutDemande === 'en_attente'" style="color: var(--text-secondary); margin-bottom: 24px;">
                Votre demande de statut Artiste est actuellement en attente de validation manuelle par l'administrateur. Vous recevrez une notification dès son activation.
            </p>
            <p v-else style="color: var(--text-secondary); margin-bottom: 24px;">
                Vous pouvez soumettre une demande de certification officielle depuis les paramètres de votre compte.
            </p>
            <button type="button" @click="router.push('/parametres')" class="btn btn-yellow">
                <UiIcon name="settings" :size="16" />
                <span>Ouvrir mes paramètres</span>
            </button>
        </div>

        <template v-else>
            <!-- 1. INDICATEUR DE DISPONIBILITÉ DÉDICACES -->
            <section class="card" style="max-width: 1060px; width: 100%; margin: 0 auto 28px auto; padding: 26px 28px;">
                <div style="display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap;">
                    <div style="display: flex; align-items: center; gap: 16px; flex: 1; min-width: 260px;">
                        <div :class="dedicacesOuvertes ? 'icon icon-green' : 'icon icon-yellow'">
                            <UiIcon name="waveform" :size="20" />
                        </div>
                        <div>
                            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                                <h3 style="color: var(--text-primary); font-size: 1.06rem; margin: 0;">Disponibilité de vos commandes :</h3>
                                <span
                                    class="dedicace-status-badge"
                                    :class="dedicacesOuvertes ? 'is-open' : 'is-closed'"
                                >
                                    <span class="dedicace-dot"></span>
                                    <span>{{ dedicacesOuvertes ? 'Dédicaces : Ouvertes' : 'Dédicaces : Fermées' }}</span>
                                </span>
                            </div>
                            <p style="font-size: 0.85rem; color: var(--text-secondary); margin: 5px 0 0 0;">
                                Affiché sur votre carte dans l'Annuaire et sur vos pages de livraison.
                            </p>
                        </div>
                    </div>

                    <button
                        type="button"
                        @click="basculerDedicaces"
                        class="btn"
                        :class="dedicacesOuvertes ? 'btn-ghost' : 'btn-green'"
                        :disabled="isSavingDedicaces"
                    >
                        <span>{{ dedicacesOuvertes ? 'Fermer les dédicaces' : 'Ouvrir les dédicaces' }}</span>
                    </button>
                </div>

                <form @submit.prevent="enregistrerDisponibilite(false)" style="margin-top: 18px; padding-top: 18px; border-top: 1px solid var(--border-subtle); display: flex; gap: 12px; flex-wrap: wrap;">
                    <input
                        v-model="messageDedicaces"
                        type="text"
                        maxlength="180"
                        placeholder="Précision libre (ex : Ouvert — 2 places cette semaine)"
                        class="input-field green-focus"
                        style="flex: 1; min-width: 240px;"
                    >
                    <button type="submit" class="btn btn-ghost" :disabled="isSavingDedicaces">
                        <UiIcon name="check" :size="15" />
                        <span>Enregistrer la note</span>
                    </button>
                </form>
            </section>

            <!-- CONFIRMATION DERNIÈRE LIVRAISON -->
            <section
                v-if="derniereLivraison"
                class="card card-green"
                style="max-width: 1060px; width: 100%; margin: 0 auto 28px auto; padding: 24px 28px;"
            >
                <div style="display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap;">
                    <div>
                        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px;">
                            <span class="status-pill pill-green">
                                <UiIcon name="check" :size="13" />
                                <span>Livraison envoyée</span>
                            </span>
                            <CertifiedStamp :artiste="derniereLivraison.artiste_certifie_pseudo" compact />
                        </div>
                        <h3 style="color: var(--text-primary); font-size: 1.12rem; margin: 0 0 6px 0;">
                            {{ derniereLivraison.nom_fichier }}
                        </h3>
                        <p v-if="derniereLivraison.destinataires_livres?.length" style="color: var(--text-secondary); font-size: 0.88rem; margin: 0;">
                            Rangé en mode <strong style="color: var(--text-primary);">Privé</strong> chez :
                            <strong style="color: var(--accent-lagoon);">{{ derniereLivraison.destinataires_livres.map(p => '@' + p).join(', ') }}</strong>
                        </p>
                    </div>
                    <button type="button" @click="derniereLivraison = null" class="btn-icon-plain" aria-label="Fermer">
                        <UiIcon name="x" :size="17" />
                    </button>
                </div>

                <div
                    v-if="derniereLivraison.lien_livraison"
                    style="margin-top: 16px; padding: 14px 18px; background: var(--bg-deep); border: 1px solid var(--accent-lagoon-border); border-radius: 13px; display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;"
                >
                    <div style="min-width: 220px; flex: 1;">
                        <div style="font-size: 0.79rem; color: var(--text-secondary); margin-bottom: 3px;">
                            Lien propre sans compte
                            <span v-if="derniereLivraison.lien_livraison.nom_destinataire">pour <strong style="color: var(--text-primary);">{{ derniereLivraison.lien_livraison.nom_destinataire }}</strong></span>
                            ({{ derniereLivraison.lien_livraison.usage_unique ? 'Usage unique — 1 téléchargement' : 'Multi-usages' }}) :
                        </div>
                        <div class="mono" style="color: var(--accent-lagoon-ink); font-size: 0.86rem; word-break: break-all;">
                            {{ construireUrlLivraison(derniereLivraison.lien_livraison.code) }}
                        </div>
                    </div>
                    <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                        <button type="button" @click="copierLienLivraison(derniereLivraison.lien_livraison.code)" class="btn btn-green" style="padding: 9px 15px !important; font-size: 0.84rem !important;">
                            <UiIcon :name="codeCopie === derniereLivraison.lien_livraison.code ? 'check' : 'copy'" :size="15" />
                            <span>{{ codeCopie === derniereLivraison.lien_livraison.code ? 'Lien copié' : 'Copier le lien client' }}</span>
                        </button>
                        <button type="button" @click="router.push(`/livraison/${derniereLivraison.lien_livraison.code}`)" class="btn btn-ghost" style="padding: 9px 14px !important; font-size: 0.84rem !important;">
                            <span>Aperçu</span>
                        </button>
                    </div>
                </div>
            </section>

            <!-- 2. STUDIO D'ENVOI DIRECT EN 10 SECONDES -->
            <main class="dashboard" style="margin-bottom: 34px; align-items: stretch;">
                <!-- COLONNE GAUCHE : SOURCE AUDIO CERTIFIÉE -->
                <div class="card card-yellow" style="display: flex; flex-direction: column; justify-content: space-between;">
                    <div>
                        <div class="card-title" style="justify-content: space-between; flex-wrap: wrap;">
                            <div style="display: flex; align-items: center; gap: 12px;">
                                <div class="icon icon-yellow">
                                    <UiIcon name="disc" :size="20" />
                                </div>
                                <h2>1. Master à certifier & livrer</h2>
                            </div>
                            <CertifiedStamp :artiste="artistePseudo" compact />
                        </div>

                        <div style="display: flex; gap: 8px; margin-bottom: 20px;">
                            <button
                                type="button"
                                @click="modeSource = 'upload'"
                                class="btn"
                                :class="modeSource === 'upload' ? 'btn-yellow' : 'btn-ghost'"
                                style="flex: 1; padding: 10px 14px !important; font-size: 0.84rem !important;"
                            >
                                <UiIcon name="upload" :size="15" />
                                <span>Nouveau fichier</span>
                            </button>
                            <button
                                type="button"
                                @click="modeSource = 'existant'"
                                class="btn"
                                :class="modeSource === 'existant' ? 'btn-yellow' : 'btn-ghost'"
                                style="flex: 1; padding: 10px 14px !important; font-size: 0.84rem !important;"
                                :disabled="pistesCertifiees.length === 0"
                            >
                                <UiIcon name="folder" :size="15" />
                                <span>Déjà certifié ({{ pistesCertifiees.length }})</span>
                            </button>
                        </div>

                        <template v-if="modeSource === 'upload'">
                            <p style="margin-bottom: 14px; font-size: 0.88rem;">
                                Le morceau reçoit automatiquement votre tampon officiel et reste rangé en mode <strong>Privé</strong> dans votre coffre.
                            </p>

                            <input
                                type="file"
                                id="upload-studio-artiste"
                                accept=".mp3,.wav,.flac"
                                style="display: none;"
                                @change="surChoixFichier"
                                :disabled="isSendingLivraison"
                            >
                            <label
                                for="upload-studio-artiste"
                                class="upload-area"
                                style="display: block; margin-top: 8px;"
                                :style="isDragging || fichierStudio ? 'border-color: var(--accent-coral); background: var(--accent-coral-soft);' : ''"
                                @dragover.prevent="isDragging = true"
                                @dragleave.prevent="isDragging = false"
                                @drop.prevent="surDropStudio"
                            >
                                <div class="upload-icon-circle">
                                    <UiIcon :name="fichierStudio ? 'music' : 'upload'" :size="22" />
                                </div>
                                <p v-if="fichierStudio" style="color: var(--accent-coral); word-break: break-word;">
                                    {{ fichierStudio.name }}
                                    <span style="display: block; color: var(--text-secondary); margin-top: 4px;">
                                        {{ (fichierStudio.size / (1024 * 1024)).toFixed(1) }} Mo
                                    </span>
                                </p>
                                <p v-else>Glissez votre export studio ou cliquez ici</p>
                                <span>MP3, WAV, FLAC • Max {{ MAX_UPLOAD_MB }} Mo</span>
                            </label>
                        </template>

                        <template v-else>
                            <p style="margin-bottom: 14px; font-size: 0.88rem;">
                                Renvoyez en un clic un morceau déjà certifié par votre compte à de nouveaux destinataires.
                            </p>
                            <select v-model="fichierExistantId" class="custom-select" :disabled="isSendingLivraison">
                                <option value="">Choisir un morceau certifié ({{ pistesCertifiees.length }})</option>
                                <option v-for="p in pistesCertifiees" :key="p.fichier_id" :value="p.fichier_id">
                                    {{ p.nom_fichier }} ({{ p.taille_mo }} Mo)
                                </option>
                            </select>
                        </template>

                        <div v-if="isSendingLivraison && modeSource === 'upload'" class="upload-progress-card" style="margin-top: 18px; margin-bottom: 0;">
                            <div style="display: flex; justify-content: space-between; font-size: 0.83rem; margin-bottom: 8px; color: var(--text-primary);">
                                <span>Import studio</span>
                                <span style="color: var(--accent-coral); font-weight: 700;">{{ uploadDetail }}</span>
                            </div>
                            <div class="progress-track">
                                <div class="progress-fill fill-yellow" :style="{ width: `${uploadPercent}%` }"></div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- COLONNE DROITE : CERCLE PROCHE, @DESTINATAIRE & LIEN SANS COMPTE -->
                <div class="card card-green" style="display: flex; flex-direction: column; justify-content: space-between;">
                    <div>
                        <div class="card-title">
                            <div class="icon icon-green">
                                <UiIcon name="send" :size="19" />
                            </div>
                            <h2>2. Destinataires (Livraison Privée)</h2>
                        </div>

                        <!-- CERCLE PROCHE -->
                        <div class="cercle-box">
                            <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; flex-wrap: wrap;">
                                <span style="font-size: 0.84rem; font-weight: 700; color: var(--text-primary); display: inline-flex; align-items: center; gap: 6px;">
                                    <UiIcon name="users" :size="15" style="color: var(--accent-lagoon);" />
                                    <span>Mon Cercle Proche ({{ cercleProche.length }})</span>
                                </span>
                                <button
                                    v-if="cercleProche.length > 0"
                                    type="button"
                                    @click="basculerToutLeCercle"
                                    style="background: none; border: none; color: var(--accent-lagoon); font-size: 0.78rem; font-weight: 700; cursor: pointer; font-family: inherit;"
                                >
                                    {{ tousMembresSelectionnes ? 'Tout décocher' : 'Tout sélectionner' }}
                                </button>
                            </div>

                            <div v-if="cercleProche.length > 0" style="display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px;">
                                <div
                                    v-for="m in cercleProche"
                                    :key="m.id"
                                    class="cercle-chip"
                                    :class="{ 'is-selected': pseudosCercleCoches.includes(m.pseudo) }"
                                    @click="basculerSelectionMembre(m.pseudo)"
                                >
                                    <UiIcon v-if="pseudosCercleCoches.includes(m.pseudo)" name="check" :size="13" :stroke-width="2.5" />
                                    <span>@{{ m.pseudo }}</span>
                                    <button
                                        type="button"
                                        class="cercle-remove-x"
                                        title="Retirer du Cercle Proche"
                                        @click.stop="retirerDuCercle(m)"
                                    >
                                        <UiIcon name="x" :size="12" />
                                    </button>
                                </div>
                            </div>
                            <p v-else style="font-size: 0.81rem; color: var(--text-muted); margin: 0 0 10px 0;">
                                Pré-enregistrez vos DJs proches une seule fois pour leur envoyer vos prochains sons en un clic.
                            </p>

                            <form @submit.prevent="ajouterAuCercle" style="display: flex; gap: 8px;">
                                <input
                                    v-model="nouveauMembrePseudo"
                                    type="text"
                                    placeholder="Ajouter un proche (@pseudo)"
                                    class="input-field green-focus"
                                    style="padding: 9px 12px; font-size: 16px;"
                                >
                                <button type="submit" class="btn btn-ghost" style="padding: 9px 14px !important; font-size: 0.82rem !important;" :disabled="isAddingMembre || !nouveauMembrePseudo.trim()">
                                    <UiIcon name="plus" :size="15" />
                                    <span>Ajouter</span>
                                </button>
                            </form>
                        </div>

                        <!-- DESTINATAIRE PONCTUEL @PSEUDO -->
                        <div style="margin-top: 16px;">
                            <label class="field-label">Client ou DJ sur TrackDeck (@pseudo)</label>
                            <input
                                v-model="saisiePseudosClients"
                                type="text"
                                placeholder="Ex : @Jean (plusieurs possibles séparés par une virgule)"
                                class="input-field green-focus"
                            >
                            <span style="display: block; font-size: 0.77rem; color: var(--text-muted); margin-top: 5px;">
                                Arrive directement en mode Privé dans sa bibliothèque avec notification instantanée.
                            </span>
                        </div>

                        <!-- VERROUILLAGE ÉCOUTE SEULE (BLOQUE ÉCHANGES & TÉLÉCHARGEMENT) -->
                        <div class="external-link-toggle-box" :class="{ 'is-active': verrouillerEcouteSeule }" style="margin-top: 12px;">
                            <label style="display: flex; align-items: flex-start; gap: 10px; cursor: pointer; user-select: none;">
                                <input v-model="verrouillerEcouteSeule" type="checkbox" style="width: 17px; height: 17px; margin-top: 2px; accent-color: var(--accent-coral); cursor: pointer;">
                                <span>
                                    <span style="display: block; font-weight: 700; color: var(--text-primary); font-size: 0.88rem;">
                                        Verrouiller en mode Écoute seule
                                    </span>
                                    <span style="display: block; font-size: 0.78rem; color: var(--text-secondary); margin-top: 2px; line-height: 1.45;">
                                        Le destinataire peut écouter le morceau dans le lecteur mais ne peut ni l'échanger ni le télécharger tant que vous ne l'aurez pas déverrouillé.
                                    </span>
                                </span>
                            </label>
                        </div>

                        <!-- LIEN PROPRE CLIENT SANS COMPTE -->
                        <div class="external-link-toggle-box" :class="{ 'is-active': creerLienExterne }">
                            <label style="display: flex; align-items: center; gap: 10px; cursor: pointer; user-select: none;">
                                <input v-model="creerLienExterne" type="checkbox" style="width: 17px; height: 17px; accent-color: var(--accent-lagoon); cursor: pointer;">
                                <span style="font-weight: 700; color: var(--text-primary); font-size: 0.88rem;">
                                    Générer un lien de livraison (client sans compte)
                                </span>
                            </label>

                            <div v-if="creerLienExterne" style="margin-top: 12px; display: flex; flex-direction: column; gap: 10px;">
                                <input
                                    v-model="nomDestinataireLien"
                                    type="text"
                                    placeholder="Nom du destinataire affiché sur la page (ex : Kevin)"
                                    class="input-field green-focus"
                                    style="padding: 10px 13px;"
                                >
                                <label style="display: flex; align-items: center; gap: 9px; cursor: pointer; font-size: 0.82rem; color: var(--text-secondary); user-select: none;">
                                    <input v-model="lienUsageUnique" type="checkbox" style="width: 16px; height: 16px; accent-color: var(--accent-coral); cursor: pointer;">
                                    <span>Lien à usage unique <strong style="color: var(--accent-mango-ink);">(1 seul téléchargement — autodestruction immédiate)</strong></span>
                                </label>
                            </div>
                        </div>
                    </div>

                    <button
                        type="button"
                        @click="envoyerLivraisonStudio"
                        class="btn btn-green"
                        style="width: 100%; margin-top: 22px;"
                        :disabled="isSendingLivraison"
                    >
                        <UiIcon name="send" :size="16" />
                        <span>{{ isSendingLivraison ? 'Certification et envoi en cours...' : 'Certifier et livrer en mode Privé' }}</span>
                    </button>
                </div>
            </main>

            <!-- 3. STATISTIQUES PRIVÉES DE PROPAGATION -->
            <section class="card card-yellow" style="max-width: 1060px; width: 100%; margin: 0 auto 28px auto;">
                <div style="display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin-bottom: 22px;">
                    <div style="display: flex; align-items: center; gap: 14px;">
                        <div class="icon icon-yellow">
                            <UiIcon name="bar-chart" :size="20" />
                        </div>
                        <div>
                            <h2 style="color: var(--text-primary); font-size: 1.25rem; margin: 0;">Propagation de mes morceaux</h2>
                            <p style="font-size: 0.84rem; color: var(--text-secondary); margin: 3px 0 0 0;">
                                Statistiques strictement confidentielles — visibles uniquement par vous.
                            </p>
                        </div>
                    </div>

                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                        <span v-if="recherchesGlobalesArtiste > 0" class="status-pill pill-green">
                            <UiIcon name="radar" :size="13" />
                            <span>{{ recherchesGlobalesArtiste }} recherche(s) active(s) mentionnent {{ artistePseudo }}</span>
                        </span>
                        <span class="status-pill pill-gold">
                            <UiIcon name="lock" :size="12" />
                            <span>100 % Privé</span>
                        </span>
                    </div>
                </div>

                <div v-if="pistesCertifiees.length === 0" style="padding: 40px 20px; text-align: center; color: var(--text-muted); background: var(--bg-deep); border-radius: 14px; border: 1px dashed var(--border-strong);">
                    Aucun morceau certifié pour le moment. Utilisez le studio ci-dessus pour envoyer votre première livraison officielle.
                </div>

                <div v-else class="artist-stats-list">
                    <article
                        v-for="p in pistesCertifiees"
                        :key="p.fichier_id"
                        class="artist-track-stat-card"
                    >
                        <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; margin-bottom: 14px;">
                            <div>
                                <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 6px;">
                                    <h3 style="color: var(--text-primary); font-size: 1.1rem; margin: 0; word-break: break-word;">{{ p.nom_fichier }}</h3>
                                    <CertifiedStamp :artiste="artistePseudo" compact />
                                    <span v-if="p.verrouille_par_artiste" class="status-pill pill-gold">
                                        <UiIcon name="lock" :size="11" />
                                        <span>Écoute seule</span>
                                    </span>
                                    <span v-else class="status-pill pill-green">
                                        <span>Libre circulation</span>
                                    </span>
                                </div>
                                <div class="propagation-summary-line">
                                    {{ p.phrase_propagation }}
                                </div>
                            </div>

                            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                <button
                                    type="button"
                                    @click="basculerVerrouillagePiste(p)"
                                    class="btn"
                                    :class="p.verrouille_par_artiste ? 'btn-green' : 'btn-ghost'"
                                    style="padding: 9px 14px !important; font-size: 0.82rem !important;"
                                    :disabled="togglingLockId === p.fichier_id"
                                >
                                    <UiIcon :name="p.verrouille_par_artiste ? 'check' : 'lock'" :size="14" />
                                    <span>
                                        {{
                                            togglingLockId === p.fichier_id
                                                ? 'Mise à jour...'
                                                : (p.verrouille_par_artiste ? 'Déverrouiller (autoriser circulation)' : 'Verrouiller (Écoute seule)')
                                        }}
                                    </span>
                                </button>

                                <button
                                    type="button"
                                    @click="pisteStoryActive = p"
                                    class="btn btn-ghost"
                                    style="padding: 9px 14px !important; font-size: 0.82rem !important;"
                                >
                                    <UiIcon name="smartphone" :size="15" />
                                    <span>Format Story</span>
                                </button>
                            </div>
                        </div>

                        <div class="metrics-four-grid">
                            <div class="metric-tile">
                                <span class="metric-value text-green">{{ p.nb_bibliotheques }}</span>
                                <span class="metric-label">Bibliothèques DJ</span>
                            </div>
                            <div class="metric-tile">
                                <span class="metric-value text-gold">{{ p.nb_echanges_generes }}</span>
                                <span class="metric-label">Échanges générés</span>
                            </div>
                            <div class="metric-tile">
                                <span class="metric-value">{{ p.nb_telechargements_directs }}</span>
                                <span class="metric-label">Téléch. directs</span>
                            </div>
                            <div class="metric-tile">
                                <span class="metric-value" :class="p.demande_recherches > 0 ? 'text-green' : ''">{{ p.demande_recherches }}</span>
                                <span class="metric-label">Recherches actives</span>
                            </div>
                        </div>
                    </article>
                </div>
            </section>

            <!-- 4. LIENS DE LIVRAISON SANS COMPTE GÉNÉRÉS -->
            <section v-if="liensLivraison.length > 0" class="card card-green" style="max-width: 1060px; width: 100%; margin: 0 auto;">
                <div class="card-title" style="margin-bottom: 18px;">
                    <div class="icon icon-green">
                        <UiIcon name="link" :size="19" />
                    </div>
                    <h2>Liens clients sans compte ({{ liensLivraison.length }})</h2>
                </div>

                <div style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 14px; padding: 6px 14px;">
                    <ul style="list-style: none; padding: 0; margin: 0;">
                        <li v-for="l in liensLivraison" :key="l.id" class="biblio-row">
                            <div style="flex: 1; min-width: 220px;">
                                <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                    <strong style="color: var(--text-primary);">{{ l.nom_fichier }}</strong>
                                    <span v-if="l.nom_destinataire" class="status-pill pill-gold">Pour {{ l.nom_destinataire }}</span>
                                    <span v-if="l.est_consomme" class="status-pill pill-muted">Déjà utilisé</span>
                                    <span v-else class="status-pill pill-green">Actif</span>
                                </div>
                                <div class="mono" style="font-size: 0.76rem; color: var(--text-muted); margin-top: 4px;">
                                    Code {{ l.code }} • {{ l.usage_unique ? 'Usage unique' : 'Multi-usages' }} • {{ l.telechargements }} téléch.
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <button v-if="!l.est_consomme" type="button" @click="copierLienLivraison(l.code)" class="btn btn-ghost" style="padding: 8px 13px !important; font-size: 0.82rem !important;">
                                    <UiIcon :name="codeCopie === l.code ? 'check' : 'copy'" :size="14" />
                                    <span>{{ codeCopie === l.code ? 'Copié' : 'Copier le lien' }}</span>
                                </button>
                                <button type="button" @click="revoquerLienLivraison(l)" class="btn btn-danger-soft" style="padding: 8px 11px !important;" title="Révoquer ce lien">
                                    <UiIcon name="trash" :size="15" />
                                </button>
                            </div>
                        </li>
                    </ul>
                </div>
            </section>

            <!-- MODALE CARTE PORTRAIT STORY (CALIBRÉE MOBILE TIKTOK / INSTAGRAM) -->
            <div v-if="pisteStoryActive" class="modal-overlay" style="display: flex;" @click="pisteStoryActive = null">
                <div style="display: flex; flex-direction: column; align-items: center; gap: 14px; max-width: 100%;" @click.stop>
                    <div class="story-portrait-card">
                        <div class="story-top-brand">
                            <span class="story-logo-dot">
                                <UiIcon name="logo" :size="14" />
                            </span>
                            <span>TrackDeck</span>
                        </div>

                        <div style="margin: 22px 0 14px 0;">
                            <CertifiedStamp :artiste="artistePseudo" />
                        </div>

                        <h2 class="story-track-title">{{ pisteStoryActive.nom_fichier }}</h2>

                        <div class="story-propagation-pill">
                            {{ pisteStoryActive.phrase_propagation }}
                        </div>

                        <div class="story-metrics-grid">
                            <div class="story-metric-box">
                                <span class="story-num text-green">{{ pisteStoryActive.nb_bibliotheques }}</span>
                                <span class="story-lbl">Bibliothèques DJ</span>
                            </div>
                            <div class="story-metric-box">
                                <span class="story-num text-gold">{{ pisteStoryActive.nb_echanges_generes }}</span>
                                <span class="story-lbl">Échanges générés</span>
                            </div>
                            <div class="story-metric-box">
                                <span class="story-num">{{ pisteStoryActive.nb_telechargements_directs }}</span>
                                <span class="story-lbl">Téléch. directs</span>
                            </div>
                            <div class="story-metric-box">
                                <span class="story-num">{{ pisteStoryActive.demande_recherches }}</span>
                                <span class="story-lbl">Recherches actives</span>
                            </div>
                        </div>

                        <div class="story-footer-sig">
                            Master studio officiel vérifié
                        </div>
                    </div>

                    <div style="display: flex; align-items: center; gap: 12px;">
                        <span style="color: #FFFFFF; font-size: 0.82rem; font-weight: 600;">Format vertical calibré pour Story / TikTok</span>
                        <button type="button" @click="pisteStoryActive = null" class="btn btn-ghost" style="padding: 8px 16px !important; font-size: 0.84rem !important; background: var(--bg-surface) !important;">
                            <span>Fermer</span>
                        </button>
                    </div>
                </div>
            </div>
        </template>
    </div>
</template>

<style scoped>
.dedicace-status-badge {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 5px 12px;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 700;
}

.dedicace-status-badge.is-open {
    background: var(--accent-lagoon-soft);
    border: 1px solid var(--accent-lagoon-border);
    color: var(--accent-lagoon-ink);
}

.dedicace-status-badge.is-closed {
    background: var(--accent-danger-soft);
    border: 1px solid var(--accent-danger-border);
    color: var(--accent-danger-ink);
}

.dedicace-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: currentColor;
}

.cercle-box {
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    border-radius: 15px;
    padding: 15px 16px;
}

.cercle-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 10px 6px 12px;
    border-radius: 999px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    font-size: 0.82rem;
    font-weight: 600;
    cursor: pointer;
    user-select: none;
    transition: all 0.15s ease;
}

.cercle-chip.is-selected {
    background: var(--accent-lagoon-soft);
    border-color: var(--accent-lagoon);
    color: var(--accent-lagoon-ink);
}

.cercle-remove-x {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    padding: 2px;
    display: inline-flex;
    align-items: center;
}

.cercle-remove-x:hover {
    color: var(--accent-danger);
}

.external-link-toggle-box {
    margin-top: 16px;
    padding: 14px 15px;
    border-radius: 13px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
}

.external-link-toggle-box.is-active {
    background: var(--accent-lagoon-soft);
    border-color: var(--accent-lagoon-border);
}

.artist-stats-list {
    display: flex;
    flex-direction: column;
    gap: 16px;
}

.artist-track-stat-card {
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    border-radius: 16px;
    padding: 20px 22px;
}

.propagation-summary-line {
    display: inline-block;
    color: var(--accent-mango-ink);
    font-size: 0.86rem;
    font-weight: 600;
    background: var(--accent-mango-soft);
    border: 1px solid var(--accent-mango-border);
    padding: 5px 12px;
    border-radius: 9px;
}

.metrics-four-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
}

.metric-tile {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 13px;
    padding: 14px 12px;
    text-align: center;
    display: flex;
    flex-direction: column;
    gap: 4px;
}

.metric-value {
    font-size: 1.55rem;
    font-weight: 800;
    color: var(--text-primary);
    font-family: 'JetBrains Mono', monospace;
}

.metric-label {
    font-size: 0.78rem;
    color: var(--text-secondary);
    font-weight: 600;
}

.text-green {
    color: var(--accent-lagoon) !important;
}

.text-gold {
    color: var(--accent-coral) !important;
}

/* CARTE FORMAT STORY PORTRAIT (ÉDITORIAL SOLAIRE) */
.story-portrait-card {
    width: 350px;
    max-width: calc(100vw - 32px);
    background: var(--bg-deep);
    border: 2px solid var(--border-subtle);
    border-top: 6px solid var(--accent-coral);
    border-radius: 26px;
    padding: 30px 24px;
    text-align: center;
    box-shadow: 0 28px 70px rgba(23, 21, 18, 0.35);
}

.story-top-brand {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    color: var(--text-secondary);
    font-size: 0.76rem;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
}

.story-logo-dot {
    width: 24px;
    height: 24px;
    border-radius: 7px;
    background: var(--accent-coral);
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.story-track-title {
    color: var(--text-primary);
    font-size: 1.3rem;
    font-weight: 800;
    line-height: 1.25;
    margin: 0 0 16px 0;
    word-break: break-word;
}

.story-propagation-pill {
    background: var(--accent-lagoon-soft);
    border: 1px solid var(--accent-lagoon-border);
    color: var(--accent-lagoon-ink);
    font-size: 0.81rem;
    font-weight: 700;
    line-height: 1.45;
    padding: 10px 14px;
    border-radius: 12px;
    margin-bottom: 20px;
}

.story-metrics-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-bottom: 24px;
}

.story-metric-box {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 16px;
    padding: 18px 12px;
    display: flex;
    flex-direction: column;
    gap: 5px;
}

.story-num {
    font-size: 1.75rem;
    font-weight: 800;
    color: var(--text-primary);
    font-family: 'JetBrains Mono', monospace;
}

.story-lbl {
    font-size: 0.75rem;
    color: var(--text-secondary);
    font-weight: 600;
}

.story-footer-sig {
    font-size: 0.72rem;
    color: var(--text-muted);
    letter-spacing: 0.04em;
    text-transform: uppercase;
    font-weight: 700;
}

@media (max-width: 768px) {
    .metrics-four-grid {
        grid-template-columns: repeat(2, 1fr);
    }
}
</style>
