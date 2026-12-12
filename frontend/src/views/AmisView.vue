<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { isRealAccountLoggedIn } from '../utils/auth'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'
import SearchableTrackPicker from '../components/SearchableTrackPicker.vue'

const route = useRoute()
const router = useRouter()

const estConnecte = ref(isRealAccountLoggedIn())
const isLoading = ref(true)

const monCodeAmi = ref('')
const amis = ref([])
const demandesRecues = ref([])
const demandesEnvoyees = ref([])
const bloques = ref([])
const afficherBloques = ref(false)

// Recherche d'amis par pseudo
const recherchePseudo = ref('')
const resultatsRecherche = ref([])
const isSearching = ref(false)
let searchTimer = null

// Modale d'envoi d'une demande d'ami (avec message d'accroche unique)
const cibleAjoutModal = ref(null)
const messageAccrocheSaisi = ref('')
const isSendingDemande = ref(false)

// Invitation via lien `/ami/:code`
const profilInvitationLien = ref(null)
const parrainPublicInvit = ref(null)

// Conversation active
const amitieActiveId = ref(null)
const convData = ref(null)
const isLoadingConv = ref(false)
const texteMessage = ref('')
const isSendingMsg = ref(false)
const messagesScrollRef = ref(null)
const showOptionsAmi = ref(false)

// Bouton '+' dans la conversation
const showPlusMenu = ref(false)
const showSendMusicModal = ref(false)
const mesPistes = ref([])
const pisteTransfertChoisieId = ref('')
const usageUniqueTransfert = ref(false)
const motAccompagnementTransfert = ref('')
const isCreatingAction = ref(false)

const copieLienOk = ref(false)
const peutPartagerNatif = typeof navigator !== 'undefined' && typeof navigator.share === 'function'
let pollId = null

const monLienInvitationAmi = computed(() => {
    if (!monCodeAmi.value) return ''
    return `${window.location.origin}/ami/${encodeURIComponent(monCodeAmi.value)}`
})

const dernierMessageEnvoyeParMoiId = computed(() => {
    const msgs = convData.value?.messages || []
    for (let i = msgs.length - 1; i >= 0; i--) {
        if (msgs[i].est_moi) return msgs[i].id
    }
    return null
})

const scrollerEnBas = async () => {
    await nextTick()
    if (messagesScrollRef.value) {
        messagesScrollRef.value.scrollTop = messagesScrollRef.value.scrollHeight
    }
}

const chargerListeAmis = async (silencieux = false) => {
    const token = localStorage.getItem('token')
    if (!token || !estConnecte.value) {
        isLoading.value = false
        return
    }
    try {
        const res = await fetch('/api/amis', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            const data = await res.json()
            monCodeAmi.value = data.mon_code_ami || ''
            amis.value = data.amis || []
            demandesRecues.value = data.demandes_recues || []
            demandesEnvoyees.value = data.demandes_envoyees || []
            bloques.value = data.bloques || []
        }
    } catch (e) {
        if (!silencieux) showToast("Impossible de charger vos contacts.", 'error')
    } finally {
        if (!silencieux) isLoading.value = false
    }
}

const ouvrirConversation = async (amitieId, silencieux = false) => {
    const token = localStorage.getItem('token')
    if (!token || !amitieId) return

    const changementConv = amitieActiveId.value !== amitieId
    amitieActiveId.value = amitieId
    if (changementConv) {
        showPlusMenu.value = false
        showOptionsAmi.value = false
        if (!silencieux) isLoadingConv.value = true
    }

    try {
        const ancienDernierId = convData.value?.messages?.length
            ? convData.value.messages[convData.value.messages.length - 1].id
            : 0

        const res = await fetch(`/api/amis/${amitieId}/messages`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) {
            if (res.status === 404) {
                amitieActiveId.value = null
                convData.value = null
            }
            return
        }
        const data = await res.json()
        convData.value = data

        // Mettre à zéro le compteur non-lu localement
        const fiche = amis.value.find(a => a.amitie_id === amitieId)
        if (fiche) fiche.nb_non_lus = 0

        const nouveauDernierId = data.messages?.length
            ? data.messages[data.messages.length - 1].id
            : 0
        if (changementConv || nouveauDernierId !== ancienDernierId) {
            scrollerEnBas()
        }
    } catch (e) {
        // Silencieux en polling
    } finally {
        isLoadingConv.value = false
    }
}

const fermerConversationMobile = () => {
    amitieActiveId.value = null
    convData.value = null
    showPlusMenu.value = false
    showOptionsAmi.value = false
}

const surSaisieRecherchePseudo = () => {
    if (searchTimer) clearTimeout(searchTimer)
    const q = recherchePseudo.value.trim()
    if (q.length < 2) {
        resultatsRecherche.value = []
        return
    }
    searchTimer = setTimeout(async () => {
        const token = localStorage.getItem('token')
        if (!token) return
        isSearching.value = true
        try {
            const res = await fetch(`/api/amis/rechercher?q=${encodeURIComponent(q)}`, {
                headers: { 'Authorization': `Bearer ${token}` }
            })
            if (res.ok) {
                resultatsRecherche.value = await res.json()
            }
        } catch (e) {
            // Silencieux
        } finally {
            isSearching.value = false
        }
    }, 240)
}

const preparerAjoutAmi = (membre) => {
    cibleAjoutModal.value = membre
    messageAccrocheSaisi.value = ''
}

const confirmerEnvoiDemandeAmi = async () => {
    if (!cibleAjoutModal.value || isSendingDemande.value) return
    const token = localStorage.getItem('token')
    if (!token) return

    isSendingDemande.value = true
    try {
        const res = await fetch('/api/amis/demander', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                cible_utilisateur_id: cibleAjoutModal.value.id,
                message_accroche: messageAccrocheSaisi.value.trim() || null
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible d'envoyer la demande.", 'warning')
            return
        }
        showToast(data.message || "Demande d'ami envoyée.", 'success')
        cibleAjoutModal.value = null
        profilInvitationLien.value = null
        recherchePseudo.value = ''
        resultatsRecherche.value = []
        await chargerListeAmis()
        if (data.amitie_id) {
            await ouvrirConversation(data.amitie_id)
        }
        if (route.params.code) {
            router.replace('/amis')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isSendingDemande.value = false
    }
}

const accepterDemande = async (amitieId) => {
    const token = localStorage.getItem('token')
    if (!token) return
    try {
        const res = await fetch(`/api/amis/${amitieId}/accepter`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            showToast("Ami ajouté ! La discussion est ouverte.", 'success')
            await chargerListeAmis()
            await ouvrirConversation(amitieId)
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const refuserOuAnnulerDemande = async (amitieId) => {
    const token = localStorage.getItem('token')
    if (!token) return
    try {
        const res = await fetch(`/api/amis/${amitieId}/refuser`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            if (amitieActiveId.value === amitieId) {
                fermerConversationMobile()
            }
            await chargerListeAmis()
            showToast("Demande retirée.", 'info')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const retirerAmiActif = async () => {
    if (!convData.value) return
    const pseudoAmi = convData.value.ami.pseudo
    const ok = await askConfirm({
        title: `Retirer ${pseudoAmi} de vos amis ?`,
        message: "La discussion actuelle sera effacée. Vous pourrez toujours vous ré-inviter plus tard.",
        confirmText: 'Retirer',
        danger: true
    })
    if (!ok) return

    const token = localStorage.getItem('token')
    try {
        const res = await fetch(`/api/amis/${convData.value.amitie_id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            fermerConversationMobile()
            await chargerListeAmis()
            showToast(`${pseudoAmi} a été retiré de votre liste d'amis.`, 'info')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const bloquerCompte = async (userId, pseudoCible) => {
    const ok = await askConfirm({
        title: `Bloquer ${pseudoCible} ?`,
        message: `${pseudoCible} ne pourra plus vous envoyer de demande d'ami ni vous contacter.`,
        confirmText: 'Bloquer',
        danger: true
    })
    if (!ok) return

    const token = localStorage.getItem('token')
    try {
        const res = await fetch(`/api/amis/bloquer/${userId}`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            fermerConversationMobile()
            await chargerListeAmis()
            showToast(`${pseudoCible} a été bloqué.`, 'info')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const debloquerCompte = async (userId) => {
    const token = localStorage.getItem('token')
    try {
        const res = await fetch(`/api/amis/bloquer/${userId}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            await chargerListeAmis()
            showToast("Compte débloqué.", 'info')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const envoyerMessageTexte = async () => {
    const txt = texteMessage.value.trim()
    if (!txt || !amitieActiveId.value || isSendingMsg.value) return

    const token = localStorage.getItem('token')
    isSendingMsg.value = true
    try {
        const res = await fetch(`/api/amis/${amitieActiveId.value}/messages`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ contenu: txt })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Message refusé.", 'warning', 4200)
            return
        }
        texteMessage.value = ''
        await ouvrirConversation(amitieActiveId.value, true)
        await chargerListeAmis(true)
    } catch (e) {
        showToast("Impossible d'envoyer le message.", 'error')
    } finally {
        isSendingMsg.value = false
    }
}

// BOUTON '+' : ACTION 1 — DÉMARRER UNE SALLE D'ÉCHANGE EN 1 TAP
const lancerSalleEchangeDirecte = async () => {
    if (!amitieActiveId.value || isCreatingAction.value) return
    const token = localStorage.getItem('token')
    isCreatingAction.value = true
    showPlusMenu.value = false

    try {
        const res = await fetch(`/api/amis/${amitieActiveId.value}/action-salle`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({})
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible de créer la salle.", 'error')
            return
        }
        await ouvrirConversation(amitieActiveId.value, true)
        await chargerListeAmis(true)
        showToast("Salle d'échange créée et envoyée dans la discussion !", 'success')
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isCreatingAction.value = false
    }
}

// BOUTON '+' : ACTION 2 — ENVOYER UNE MUSIQUE PAR CARTE
const ouvrirModaleEnvoiMusique = async () => {
    showPlusMenu.value = false
    pisteTransfertChoisieId.value = ''
    usageUniqueTransfert.value = false
    motAccompagnementTransfert.value = ''
    showSendMusicModal.value = true

    const token = localStorage.getItem('token')
    if (!token) return
    try {
        const res = await fetch('/api/bibliotheque/mes-pistes', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            mesPistes.value = await res.json()
        }
    } catch (e) {
        // Silencieux
    }
}

const envoyerCarteMusiqueDansConv = async () => {
    if (!pisteTransfertChoisieId.value || !amitieActiveId.value || isCreatingAction.value) return
    const token = localStorage.getItem('token')
    isCreatingAction.value = true

    try {
        const res = await fetch(`/api/amis/${amitieActiveId.value}/action-transfert`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                piste_id: parseInt(pisteTransfertChoisieId.value),
                usage_unique: usageUniqueTransfert.value,
                texte: motAccompagnementTransfert.value.trim() || null
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible d'envoyer cette musique.", 'error')
            return
        }
        showSendMusicModal.value = false
        await ouvrirConversation(amitieActiveId.value, true)
        await chargerListeAmis(true)
        showToast("Musique envoyée dans la conversation.", 'success')
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isCreatingAction.value = false
    }
}

const ajoutBiblioEnCours = ref({})
const ajoutesBiblio = ref({})

// Catalogue partagé dans la conversation (même si la bibliothèque est privée)
const showCatalogueModal = ref(false)
const isLoadingCatalogue = ref(false)
const cataloguePartage = ref(null)
const rechercheCatalogueModal = ref('')
const interetCatalogueEnCoursId = ref(null)

const cataloguePistesFiltrees = computed(() => {
    const pistes = cataloguePartage.value?.pistes || []
    const q = rechercheCatalogueModal.value.trim().toLowerCase()
    if (!q) return pistes
    return pistes.filter(p =>
        (p.nom_fichier || '').toLowerCase().includes(q) ||
        (p.artiste_certifie_pseudo || '').toLowerCase().includes(q)
    )
})

const partagerMonCatalogueDansTchat = async () => {
    if (!amitieActiveId.value || isCreatingAction.value) return
    const token = localStorage.getItem('token')
    if (!token) return
    isCreatingAction.value = true
    showPlusMenu.value = false
    try {
        const res = await fetch(`/api/amis/${amitieActiveId.value}/action-catalogue`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible de partager votre catalogue.", 'warning')
            return
        }
        await ouvrirConversation(amitieActiveId.value, true)
        await chargerListeAmis(true)
        showToast("Votre catalogue a été partagé dans cette conversation.", 'success')
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isCreatingAction.value = false
    }
}

const ouvrirCataloguePartage = async (proprietaireId) => {
    if (!amitieActiveId.value || !proprietaireId) return
    const token = localStorage.getItem('token')
    if (!token) return
    showCatalogueModal.value = true
    isLoadingCatalogue.value = true
    cataloguePartage.value = null
    rechercheCatalogueModal.value = ''
    try {
        const res = await fetch(`/api/amis/${amitieActiveId.value}/catalogue/${proprietaireId}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showCatalogueModal.value = false
            showToast(data.detail || "Ce catalogue n'est plus accessible.", 'warning')
            return
        }
        cataloguePartage.value = data
    } catch (e) {
        showCatalogueModal.value = false
        showToast("Impossible de charger le catalogue.", 'error')
    } finally {
        isLoadingCatalogue.value = false
    }
}

const signalerInteretCatalogue = async (piste) => {
    if (!amitieActiveId.value || !piste || interetCatalogueEnCoursId.value) return
    const token = localStorage.getItem('token')
    if (!token) return
    interetCatalogueEnCoursId.value = piste.fichier_id
    try {
        const res = await fetch(`/api/amis/${amitieActiveId.value}/interet-catalogue`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ piste_id: piste.fichier_id })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Action impossible.", 'error')
            return
        }
        showCatalogueModal.value = false
        await ouvrirConversation(amitieActiveId.value, true)
        await chargerListeAmis(true)
        showToast("Morceau indiqué dans la conversation.", 'success')
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        interetCatalogueEnCoursId.value = null
    }
}

const ajouterTransfertChatBiblio = async (carte) => {
    if (!carte || !carte.code) return
    const code = carte.code
    if (ajoutBiblioEnCours.value[code] || ajoutesBiblio.value[code]) return
    const token = localStorage.getItem('token')
    if (!token) return
    ajoutBiblioEnCours.value = { ...ajoutBiblioEnCours.value, [code]: true }
    try {
        const res = await fetch(`/api/transferts/${encodeURIComponent(code)}/reclamer`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible d'ajouter cette piste.", 'error')
            return
        }
        ajoutesBiblio.value = { ...ajoutesBiblio.value, [code]: true }
        showToast(data.message || "Morceau ajouté à votre bibliothèque.", 'success')
        await ouvrirConversation(amitieActiveId.value, true)
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        ajoutBiblioEnCours.value = { ...ajoutBiblioEnCours.value, [code]: false }
    }
}

const cliquerCarteInteractive = (carte) => {
    if (!carte || !carte.cliquable) return
    if (carte.type === 'echange') {
        router.push(`/e/${carte.code}`)
    } else if (carte.type === 'transfert') {
        router.push(`/t/${carte.code}`)
    } else if (carte.type === 'catalogue') {
        ouvrirCataloguePartage(carte.proprietaire_id || carte.code)
    }
}

const copierMonLienAmi = async () => {
    if (!monLienInvitationAmi.value) return
    try {
        await navigator.clipboard.writeText(monLienInvitationAmi.value)
        copieLienOk.value = true
        showToast("Votre lien d'ami personnel est copié.", 'success')
        setTimeout(() => { copieLienOk.value = false }, 2600)
    } catch (e) {
        showToast("Impossible de copier le lien.", 'error')
    }
}

const partagerMonLienAmi = async () => {
    if (!monLienInvitationAmi.value || !peutPartagerNatif) {
        await copierMonLienAmi()
        return
    }
    try {
        await navigator.share({
            title: 'Ajoute-moi sur TrackDeck',
            text: "Rejoins-moi dans mes amis sur TrackDeck pour s'envoyer nos sons et codes en un tap :",
            url: monLienInvitationAmi.value
        })
    } catch (e) {
        // Annulé
    }
}

const gererCodeInvitationUrl = async () => {
    const codeUrl = route.params.code ? String(route.params.code).trim().toUpperCase() : ''
    if (!codeUrl) return

    // Mémoriser aussi le code pour le parrainage + amitié auto si la personne n'est pas encore inscrite !
    localStorage.setItem('parrain_code', codeUrl)

    if (!estConnecte.value) {
        try {
            const resPub = await fetch(`/api/parrainage/verifier/${encodeURIComponent(codeUrl)}`)
            if (resPub.ok) {
                parrainPublicInvit.value = await resPub.json()
            }
        } catch (e) {
            // Silencieux
        }
        return
    }

    const token = localStorage.getItem('token')
    try {
        const res = await fetch(`/api/amis/profil-code/${encodeURIComponent(codeUrl)}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) return
        const prof = await res.json()
        if (prof.est_moi) {
            router.replace('/amis')
            return
        }
        if (prof.statut_relation === 'ami' && prof.amitie_id) {
            router.replace('/amis')
            await ouvrirConversation(prof.amitie_id)
        } else if (prof.statut_relation === 'demande_recue' && prof.amitie_id) {
            await accepterDemande(prof.amitie_id)
            router.replace('/amis')
        } else {
            profilInvitationLien.value = prof
        }
    } catch (e) {
        // Silencieux
    }
}

onMounted(async () => {
    await chargerListeAmis()
    await gererCodeInvitationUrl()

    if (estConnecte.value && route.query.conv) {
        await ouvrirConversation(parseInt(route.query.conv))
    } else if (estConnecte.value && window.innerWidth > 860 && amis.value.length > 0 && !amitieActiveId.value) {
        await ouvrirConversation(amis.value[0].amitie_id)
    }

    pollId = setInterval(() => {
        if (estConnecte.value) {
            chargerListeAmis(true)
            if (amitieActiveId.value) {
                ouvrirConversation(amitieActiveId.value, true)
            }
        }
    }, 3500)
})

onUnmounted(() => {
    if (pollId) clearInterval(pollId)
    if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
    <div class="amis-shell">
        <!-- CAS 1 : VISITEUR NON CONNECTÉ (AVEC OU SANS LIEN D'INVITATION D'AMI) -->
        <div v-if="!estConnecte" class="card card-yellow" style="max-width: 500px; margin: 24px auto; text-align: center;">
            <div class="icon icon-yellow" style="margin: 0 auto 16px auto; width: 48px; height: 48px;">
                <UiIcon name="user-plus" :size="22" />
            </div>

            <template v-if="parrainPublicInvit">
                <h1 style="font-size: 1.4rem; margin-bottom: 8px;">
                    {{ parrainPublicInvit.parrain_pseudo }} vous invite dans ses amis
                </h1>
                <p style="margin-bottom: 22px;">
                    Créez votre compte gratuit en 15 secondes : vos deux profils seront reliés automatiquement dès votre inscription pour échanger en un tap.
                </p>
                <div style="display: flex; flex-direction: column; gap: 10px;">
                    <RouterLink :to="`/creation-compte?ref=${encodeURIComponent(parrainPublicInvit.code)}`" class="btn btn-primary" style="width: 100%;">
                        <UiIcon name="user-plus" :size="16" />
                        <span>Créer mon compte et l'ajouter en ami</span>
                    </RouterLink>
                    <RouterLink :to="`/connexion`" class="btn btn-ghost" style="width: 100%;">
                        <span>J'ai déjà un compte TrackDeck</span>
                    </RouterLink>
                </div>
            </template>

            <template v-else>
                <h1 style="font-size: 1.4rem; margin-bottom: 8px;">Amis & Messagerie rapide</h1>
                <p style="margin-bottom: 22px;">
                    Retrouvez vos contacts réguliers, envoyez des morceaux et ouvrez des salles d'échange en un tap sans quitter TrackDeck.
                </p>
                <div style="display: flex; gap: 10px; justify-content: center; flex-wrap: wrap;">
                    <RouterLink to="/creation-compte" class="btn btn-primary">Créer un compte gratuit</RouterLink>
                    <RouterLink to="/connexion" class="btn btn-ghost">Se connecter</RouterLink>
                </div>
            </template>
        </div>

        <!-- CAS 2 : MEMBRE CONNECTÉ — ARCHITECTURE MASTER / DETAIL RESPONSIVE -->
        <template v-else>
            <!-- MODALE AJOUT EN AMI + MESSAGE D'ACCROCHE UNIQUE -->
            <div v-if="cibleAjoutModal" class="modal-overlay" style="display: flex;" @click="cibleAjoutModal = null">
                <div class="card card-yellow" style="max-width: 430px; width: 100%;" @click.stop>
                    <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px;">
                        <h3 style="margin: 0; font-size: 1.15rem;">Ajouter {{ cibleAjoutModal.pseudo }}</h3>
                        <button type="button" class="icon-mini-btn" @click="cibleAjoutModal = null">
                            <UiIcon name="x" :size="16" />
                        </button>
                    </div>
                    <p style="font-size: 0.84rem; margin-bottom: 14px;">
                        Vous avez droit à <strong>un seul message d'introduction</strong> pour vous présenter avant que {{ cibleAjoutModal.pseudo }} n'accepte votre demande.
                    </p>
                    <input
                        v-model="messageAccrocheSaisi"
                        type="text"
                        maxlength="240"
                        placeholder="Ex : Salut c'est moi de TikTok !"
                        class="input-field"
                        style="margin-bottom: 14px;"
                        @keyup.enter="confirmerEnvoiDemandeAmi"
                    >
                    <div style="display: flex; gap: 8px;">
                        <button type="button" class="btn btn-ghost" style="flex: 1;" @click="cibleAjoutModal = null">Annuler</button>
                        <button type="button" class="btn btn-primary" style="flex: 1;" :disabled="isSendingDemande" @click="confirmerEnvoiDemandeAmi">
                            <UiIcon name="user-plus" :size="15" />
                            <span>{{ isSendingDemande ? 'Envoi...' : 'Envoyer la demande' }}</span>
                        </button>
                    </div>
                </div>
            </div>

            <!-- MODALE CATALOGUE PARTAGÉ DANS LA CONVERSATION (PLUS RÉCENTS -> PLUS ANCIENS) -->
            <div v-if="showCatalogueModal" class="modal-overlay" style="display: flex;" @click="showCatalogueModal = false">
                <div class="card card-green catalog-chat-modal" @click.stop>
                    <div class="catalog-modal-head">
                        <div style="display: flex; align-items: center; gap: 12px; min-width: 0;">
                            <span class="conv-avatar" style="width: 40px; height: 40px; font-size: 1rem;">
                                {{ (cataloguePartage?.proprietaire_pseudo || 'C').slice(0, 1).toUpperCase() }}
                            </span>
                            <div style="min-width: 0;">
                                <div style="display: flex; align-items: center; gap: 7px; flex-wrap: wrap;">
                                    <h3 style="margin: 0; font-size: 1.08rem; color: var(--text-primary);">
                                        Catalogue de {{ cataloguePartage?.proprietaire_pseudo || '...' }}
                                    </h3>
                                    <UiIcon v-if="cataloguePartage?.est_artiste" name="badge-check" :size="15" style="color: var(--accent-mango-ink);" />
                                </div>
                                <span style="font-size: 0.77rem; color: var(--text-secondary);">
                                    <template v-if="cataloguePartage">
                                        {{ cataloguePartage.total }} titre{{ cataloguePartage.total > 1 ? 's' : '' }} · Plus récents d'abord
                                    </template>
                                    <template v-else>Chargement...</template>
                                </span>
                            </div>
                        </div>
                        <button type="button" class="icon-mini-btn" @click="showCatalogueModal = false" aria-label="Fermer">
                            <UiIcon name="x" :size="17" />
                        </button>
                    </div>

                    <div v-if="isLoadingCatalogue" style="text-align: center; padding: 40px 16px; color: var(--text-muted); font-size: 0.88rem;">
                        Chargement des morceaux...
                    </div>

                    <template v-else-if="cataloguePartage">
                        <div v-if="cataloguePartage.pistes.length > 5" class="catalog-search-bar">
                            <UiIcon name="search" :size="15" style="color: var(--text-muted); flex-shrink: 0;" />
                            <input
                                v-model="rechercheCatalogueModal"
                                type="text"
                                placeholder="Filtrer par titre..."
                                class="catalog-search-input"
                            >
                            <button v-if="rechercheCatalogueModal" type="button" class="icon-mini-btn" @click="rechercheCatalogueModal = ''">
                                <UiIcon name="x" :size="13" />
                            </button>
                        </div>

                        <div v-if="cataloguePistesFiltrees.length === 0" style="text-align: center; padding: 34px 16px; color: var(--text-muted); font-size: 0.86rem;">
                            Aucun morceau ne correspond à votre recherche.
                        </div>

                        <div v-else class="catalog-tracks-scroll">
                            <div v-for="p in cataloguePistesFiltrees" :key="p.id" class="catalog-track-item">
                                <div class="catalog-track-left">
                                    <span class="catalog-track-dot">
                                        <UiIcon name="music" :size="14" />
                                    </span>
                                    <div style="min-width: 0; flex: 1;">
                                        <div class="catalog-track-title">{{ p.nom_fichier }}</div>
                                        <div class="catalog-track-meta">
                                            <span v-if="p.date_ajout" class="mono">{{ p.date_ajout }}</span>
                                            <CertifiedStamp :artiste="p.artiste_certifie_pseudo" compact />
                                            <span v-if="p.deja_possede" class="status-pill pill-muted" style="font-size: 0.67rem; padding: 2px 8px;">Déjà dans ma biblio</span>
                                            <span v-else-if="p.verrouille_par_artiste" class="status-pill pill-gold" style="font-size: 0.67rem; padding: 2px 8px;">Écoute seule</span>
                                        </div>
                                    </div>
                                </div>

                                <button
                                    v-if="!cataloguePartage.est_moi && !p.deja_possede && !p.verrouille_par_artiste"
                                    type="button"
                                    class="catalog-interest-btn"
                                    :disabled="interetCatalogueEnCoursId === p.fichier_id"
                                    @click="signalerInteretCatalogue(p)"
                                >
                                    <UiIcon name="message-square" :size="13" />
                                    <span>{{ interetCatalogueEnCoursId === p.fichier_id ? 'Envoi...' : "Ça m'intéresse" }}</span>
                                </button>
                            </div>
                        </div>
                    </template>
                </div>
            </div>

            <!-- MODALE BOUTON '+' -> ENVOYER UNE MUSIQUE PAR CARTE -->
            <div v-if="showSendMusicModal" class="modal-overlay" style="display: flex;" @click="showSendMusicModal = false">
                <div class="card card-green" style="max-width: 460px; width: 100%;" @click.stop>
                    <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px;">
                        <h3 style="margin: 0; font-size: 1.15rem;">Envoyer une musique à {{ convData?.ami?.pseudo }}</h3>
                        <button type="button" class="icon-mini-btn" @click="showSendMusicModal = false">
                            <UiIcon name="x" :size="16" />
                        </button>
                    </div>

                    <div v-if="mesPistes.length === 0" style="padding: 18px; text-align: center; background: var(--bg-input); border-radius: 12px; margin-bottom: 14px; font-size: 0.86rem;">
                        Votre bibliothèque est vide. Importez d'abord un titre dans l'onglet Bibliothèque.
                    </div>

                    <template v-else>
                        <SearchableTrackPicker
                            v-model="pisteTransfertChoisieId"
                            :tracks="mesPistes"
                            placeholder="Choisir un son de ma bibliothèque"
                        />

                        <label class="single-use-row" :class="{ 'is-checked': usageUniqueTransfert }">
                            <input type="checkbox" v-model="usageUniqueTransfert" style="width: 17px; height: 17px; accent-color: var(--accent-lagoon);">
                            <div>
                                <strong style="color: var(--text-primary); font-size: 0.85rem; display: block;">Lien à usage unique</strong>
                                <span style="font-size: 0.76rem; color: var(--text-secondary);">Autodestruction dès que votre ami récupère le fichier</span>
                            </div>
                        </label>

                        <input
                            v-model="motAccompagnementTransfert"
                            type="text"
                            maxlength="220"
                            placeholder="Petit message avec la carte (facultatif)..."
                            class="input-field green-focus"
                            style="margin-top: 10px;"
                        >

                        <button
                            type="button"
                            class="btn btn-lagoon"
                            style="width: 100%; margin-top: 14px;"
                            :disabled="!pisteTransfertChoisieId || isCreatingAction"
                            @click="envoyerCarteMusiqueDansConv"
                        >
                            <UiIcon name="send" :size="15" />
                            <span>{{ isCreatingAction ? 'Envoi...' : 'Envoyer la carte cliquable' }}</span>
                        </button>
                    </template>
                </div>
            </div>

            <!-- BANNIÈRE DE CONFIRMATION QUAND ON OUVRE `/ami/:code` EN ÉTANT CONNECTÉ -->
            <section v-if="profilInvitationLien" class="invite-confirm-banner">
                <div style="display: flex; align-items: center; gap: 12px;">
                    <span class="ami-avatar">{{ profilInvitationLien.pseudo.slice(0, 1).toUpperCase() }}</span>
                    <div>
                        <strong style="color: var(--text-primary); font-size: 0.96rem;">
                            Ajouter {{ profilInvitationLien.pseudo }} à vos amis ?
                        </strong>
                        <span style="display: block; font-size: 0.79rem; color: var(--text-secondary);">
                            {{ profilInvitationLien.echanges_reussis }} {{ profilInvitationLien.echanges_reussis > 1 ? 'échanges réussis' : 'échange réussi' }}
                        </span>
                    </div>
                </div>
                <div style="display: flex; gap: 8px;">
                    <button type="button" class="btn btn-ghost" style="min-height: 38px; padding: 8px 12px !important;" @click="profilInvitationLien = null; router.replace('/amis')">
                        Ignorer
                    </button>
                    <button type="button" class="btn btn-primary" style="min-height: 38px; padding: 8px 14px !important;" @click="preparerAjoutAmi(profilInvitationLien)">
                        <UiIcon name="user-plus" :size="15" />
                        <span>Ajouter en ami</span>
                    </button>
                </div>
            </section>

            <div class="amis-messenger-grid" :class="{ 'has-open-conv': !!amitieActiveId }">
                <!-- COLONNE GAUCHE : LISTE D'AMIS, DEMANDES & RECHERCHE -->
                <aside class="amis-sidebar">
                    <div class="amis-sidebar-top">
                        <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px;">
                            <h1 style="font-size: 1.35rem; margin: 0;">Amis</h1>
                            <div style="display: flex; gap: 6px;">
                                <button type="button" class="mini-share-btn" @click="copierMonLienAmi" title="Copier mon lien d'ami">
                                    <UiIcon :name="copieLienOk ? 'check' : 'link'" :size="14" />
                                    <span>{{ copieLienOk ? 'Copié' : 'Mon lien d’ami' }}</span>
                                </button>
                                <button v-if="peutPartagerNatif" type="button" class="mini-share-btn" @click="partagerMonLienAmi" aria-label="Partager mon lien">
                                    <UiIcon name="share" :size="14" />
                                </button>
                            </div>
                        </div>

                        <!-- BARRE DE RECHERCHE PAR PSEUDO -->
                        <div class="ami-search-box">
                            <UiIcon name="search" :size="15" style="color: var(--text-muted); flex-shrink: 0;" />
                            <input
                                v-model="recherchePseudo"
                                type="text"
                                placeholder="Ajouter un ami par pseudo..."
                                class="ami-search-input"
                                @input="surSaisieRecherchePseudo"
                            >
                            <button v-if="recherchePseudo" type="button" class="icon-mini-btn" @click="recherchePseudo = ''; resultatsRecherche = []">
                                <UiIcon name="x" :size="13" />
                            </button>
                        </div>

                        <!-- RÉSULTATS DE RECHERCHE DE PSEUDO -->
                        <ul v-if="recherchePseudo.trim().length >= 2" class="search-results-dropdown">
                            <li v-if="isSearching" class="search-empty-row">Recherche...</li>
                            <li v-else-if="resultatsRecherche.length === 0" class="search-empty-row">Aucun membre trouvé.</li>
                            <li v-for="m in resultatsRecherche" :key="m.id" class="search-result-item">
                                <div style="min-width: 0;">
                                    <div style="display: flex; align-items: center; gap: 5px;">
                                        <strong style="color: var(--text-primary); font-size: 0.86rem;">{{ m.pseudo }}</strong>
                                        <UiIcon v-if="m.est_artiste" name="badge-check" :size="13" style="color: var(--accent-mango-ink);" />
                                    </div>
                                    <span style="font-size: 0.72rem; color: var(--text-muted);">{{ m.echanges_reussis }} échange{{ m.echanges_reussis > 1 ? 's' : '' }} réussi{{ m.echanges_reussis > 1 ? 's' : '' }}</span>
                                </div>

                                <button
                                    v-if="m.statut_relation === 'aucune'"
                                    type="button"
                                    class="mini-add-btn"
                                    @click="preparerAjoutAmi(m)"
                                >
                                    <UiIcon name="user-plus" :size="13" />
                                    <span>Ajouter</span>
                                </button>
                                <button
                                    v-else-if="m.statut_relation === 'ami'"
                                    type="button"
                                    class="mini-add-btn is-lagoon"
                                    @click="recherchePseudo = ''; resultatsRecherche = []; ouvrirConversation(m.amitie_id)"
                                >
                                    Discuter
                                </button>
                                <span v-else class="status-pill pill-muted" style="font-size: 0.68rem;">En attente</span>
                            </li>
                        </ul>
                    </div>

                    <div class="amis-list-scroll">
                        <!-- SECTION : DEMANDES EN ATTENTE REÇUES -->
                        <div v-if="demandesRecues.length > 0" class="pending-requests-block">
                            <div class="sidebar-section-label">
                                <span>Demandes reçues</span>
                                <span class="status-pill pill-gold">{{ demandesRecues.length }}</span>
                            </div>

                            <div v-for="req in demandesRecues" :key="req.amitie_id" class="pending-req-card">
                                <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px;">
                                    <div style="display: flex; align-items: center; gap: 9px; min-width: 0;">
                                        <span class="ami-avatar is-sunset">{{ req.pseudo.slice(0, 1).toUpperCase() }}</span>
                                        <div style="min-width: 0;">
                                            <div style="display: flex; align-items: center; gap: 5px;">
                                                <strong style="color: var(--text-primary); font-size: 0.88rem;">{{ req.pseudo }}</strong>
                                                <UiIcon v-if="req.est_artiste" name="badge-check" :size="13" style="color: var(--accent-mango-ink);" />
                                            </div>
                                            <span style="font-size: 0.72rem; color: var(--text-secondary);">{{ req.echanges_reussis }} échange{{ req.echanges_reussis > 1 ? 's' : '' }} réussi{{ req.echanges_reussis > 1 ? 's' : '' }}</span>
                                        </div>
                                    </div>
                                    <button type="button" class="icon-mini-btn" title="Bloquer ce compte" @click="bloquerCompte(req.ami_id, req.pseudo)">
                                        <UiIcon name="ban" :size="13" />
                                    </button>
                                </div>

                                <p v-if="req.dernier_apercu" class="intro-quote-box">
                                    « {{ req.dernier_apercu }} »
                                </p>

                                <div style="display: flex; gap: 6px; margin-top: 8px;">
                                    <button type="button" class="btn btn-lagoon" style="flex: 1; min-height: 35px; padding: 6px 10px !important; font-size: 0.78rem !important;" @click="accepterDemande(req.amitie_id)">
                                        Accepter
                                    </button>
                                    <button type="button" class="btn btn-ghost" style="flex: 1; min-height: 35px; padding: 6px 10px !important; font-size: 0.78rem !important;" @click="refuserOuAnnulerDemande(req.amitie_id)">
                                        Refuser
                                    </button>
                                </div>
                            </div>
                        </div>

                        <!-- LISTE DES AMIS ACCEPTÉS -->
                        <div v-if="amis.length > 0">
                            <div class="sidebar-section-label">
                                <span>Mes amis ({{ amis.length }})</span>
                            </div>

                            <button
                                v-for="ami in amis"
                                :key="ami.amitie_id"
                                type="button"
                                class="ami-conv-row"
                                :class="{ 'is-active': amitieActiveId === ami.amitie_id }"
                                @click="ouvrirConversation(ami.amitie_id)"
                            >
                                <span class="ami-avatar">{{ ami.pseudo.slice(0, 1).toUpperCase() }}</span>
                                <div class="ami-conv-text">
                                    <div class="ami-conv-top">
                                        <span class="ami-conv-name">
                                            {{ ami.pseudo }}
                                            <UiIcon v-if="ami.est_artiste" name="badge-check" :size="13" style="color: var(--accent-mango-ink);" />
                                        </span>
                                        <span v-if="ami.derniere_heure" class="mono ami-conv-time">{{ ami.derniere_heure }}</span>
                                    </div>
                                    <div class="ami-conv-bottom">
                                        <span class="ami-conv-preview">
                                            {{ ami.dernier_apercu || 'Appuyer pour discuter ou échanger' }}
                                        </span>
                                        <span v-if="ami.nb_non_lus > 0" class="unread-conv-dot">{{ ami.nb_non_lus }}</span>
                                    </div>
                                </div>
                            </button>
                        </div>

                        <!-- DEMANDES ENVOYÉES EN ATTENTE -->
                        <div v-if="demandesEnvoyees.length > 0" style="margin-top: 12px;">
                            <div class="sidebar-section-label">
                                <span>Invitations envoyées ({{ demandesEnvoyees.length }})</span>
                            </div>

                            <button
                                v-for="env in demandesEnvoyees"
                                :key="env.amitie_id"
                                type="button"
                                class="ami-conv-row is-pending-sent"
                                :class="{ 'is-active': amitieActiveId === env.amitie_id }"
                                @click="ouvrirConversation(env.amitie_id)"
                            >
                                <span class="ami-avatar is-muted">{{ env.pseudo.slice(0, 1).toUpperCase() }}</span>
                                <div class="ami-conv-text">
                                    <div class="ami-conv-top">
                                        <span class="ami-conv-name">{{ env.pseudo }}</span>
                                        <span class="status-pill pill-muted" style="font-size: 0.65rem;">En attente</span>
                                    </div>
                                    <span class="ami-conv-preview">{{ env.dernier_apercu || 'En attente de validation' }}</span>
                                </div>
                            </button>
                        </div>

                        <!-- ÉTAT VIDE SI AUCUN AMI ENCORE -->
                        <div v-if="!isLoading && amis.length === 0 && demandesRecues.length === 0 && demandesEnvoyees.length === 0" class="empty-friends-state">
                            <UiIcon name="users" :size="24" style="color: var(--text-muted); margin-bottom: 8px;" />
                            <p style="margin: 0 0 6px 0; color: var(--text-primary); font-weight: 700; font-size: 0.92rem;">Aucun ami pour le moment</p>
                            <span style="font-size: 0.8rem; color: var(--text-secondary); line-height: 1.45;">
                                Recherchez le pseudo d'un pote ci-dessus ou envoyez-lui votre lien d'ami personnel.
                            </span>
                        </div>

                        <!-- COMPTES BLOQUÉS (REPLIABLE) -->
                        <div v-if="bloques.length > 0" style="padding: 12px 10px;">
                            <button type="button" class="blocked-toggle-btn" @click="afficherBloques = !afficherBloques">
                                <span>Comptes bloqués ({{ bloques.length }})</span>
                                <UiIcon name="chevron-down" :size="13" />
                            </button>
                            <div v-if="afficherBloques" style="margin-top: 8px; display: flex; flex-direction: column; gap: 6px;">
                                <div v-for="b in bloques" :key="b.utilisateur_id" class="blocked-row">
                                    <span>{{ b.pseudo }}</span>
                                    <button type="button" class="mini-add-btn" @click="debloquerCompte(b.utilisateur_id)">Débloquer</button>
                                </div>
                            </div>
                        </div>
                    </div>
                </aside>

                <!-- COLONNE DROITE : CONVERSATION OUVERTE -->
                <main class="amis-chat-pane">
                    <div v-if="!amitieActiveId || !convData" class="chat-placeholder-desktop">
                        <div class="icon icon-yellow" style="width: 48px; height: 48px; margin-bottom: 12px;">
                            <UiIcon name="message-square" :size="22" />
                        </div>
                        <h3 style="font-size: 1.1rem; margin-bottom: 6px;">Sélectionnez un ami</h3>
                        <p style="max-width: 340px; font-size: 0.85rem; color: var(--text-secondary);">
                            Ouvrez une discussion pour lancer une salle d'échange ou partager un son en deux secondes avec le bouton « + ».
                        </p>
                    </div>

                    <template v-else>
                        <!-- EN-TÊTE DE LA CONVERSATION -->
                        <header class="conv-header">
                            <div style="display: flex; align-items: center; gap: 10px; min-width: 0;">
                                <button type="button" class="mobile-back-conv-btn" @click="fermerConversationMobile" aria-label="Retour aux amis">
                                    <UiIcon name="arrow-left" :size="18" />
                                </button>
                                <span class="ami-avatar">{{ convData.ami.pseudo.slice(0, 1).toUpperCase() }}</span>
                                <div style="min-width: 0;">
                                    <div style="display: flex; align-items: center; gap: 6px;">
                                        <strong style="color: var(--text-primary); font-size: 0.96rem;">{{ convData.ami.pseudo }}</strong>
                                        <UiIcon v-if="convData.ami.est_artiste" name="badge-check" :size="14" style="color: var(--accent-mango-ink);" />
                                    </div>
                                    <span style="font-size: 0.73rem; color: var(--text-muted);">
                                        {{ convData.ami.echanges_reussis }} {{ convData.ami.echanges_reussis > 1 ? 'échanges réussis' : 'échange réussi' }}
                                    </span>
                                </div>
                            </div>

                            <div style="position: relative;">
                                <button type="button" class="icon-mini-btn" @click="showOptionsAmi = !showOptionsAmi" aria-label="Options du contact">
                                    <UiIcon name="settings" :size="16" />
                                </button>
                                <div v-if="showOptionsAmi" class="conv-options-popover">
                                    <button v-if="convData.statut === 'acceptee'" type="button" class="pop-opt-item" @click="retirerAmiActif">
                                        <UiIcon name="trash" :size="14" />
                                        <span>Retirer de mes amis</span>
                                    </button>
                                    <button v-else type="button" class="pop-opt-item" @click="refuserOuAnnulerDemande(convData.amitie_id)">
                                        <UiIcon name="x" :size="14" />
                                        <span>Annuler la demande</span>
                                    </button>
                                    <button type="button" class="pop-opt-item is-danger" @click="bloquerCompte(convData.ami.id, convData.ami.pseudo)">
                                        <UiIcon name="ban" :size="14" />
                                        <span>Bloquer ce compte</span>
                                    </button>
                                </div>
                            </div>
                        </header>

                        <!-- REPÈRE DISCRET D'ÉPHÉMÉRITÉ 48H APRÈS LECTURE -->
                        <div class="ephemeral-48h-notice">
                            <UiIcon name="clock" :size="13" style="color: var(--accent-lagoon); flex-shrink: 0;" />
                            <span>Messagerie éphémère : les messages s'effacent 2 jours après avoir été lus.</span>
                        </div>

                        <!-- FLUX DES MESSAGES & CARTES CLIQUABLES -->
                        <div class="conv-messages-area" ref="messagesScrollRef">
                            <div v-if="convData.messages.length === 0" class="conv-empty-hint">
                                <span v-if="convData.statut === 'acceptee'">
                                    Appuyez sur le bouton <strong>+</strong> en bas à gauche pour lancer un échange sécurisé ou envoyer une musique en un tap.
                                </span>
                                <span v-else>
                                    Envoyez un unique message d'introduction pour vous présenter à {{ convData.ami.pseudo }}.
                                </span>
                            </div>

                            <div
                                v-for="msg in convData.messages"
                                :key="msg.id"
                                class="dm-row"
                                :class="msg.est_moi ? 'is-mine' : 'is-theirs'"
                            >
                                <!-- CARTE INTERACTIVE AUTOMATIQUE (SALLE D'ÉCHANGE OU TRANSFERT SIMPLE) -->
                                <div
                                    v-if="msg.carte"
                                    class="interactive-code-card"
                                    :class="[
                                        msg.carte.type === 'echange'
                                            ? 'card-type-room'
                                            : (msg.carte.type === 'interet_piste'
                                                ? 'card-type-interest'
                                                : (msg.carte.type === 'catalogue' ? 'card-type-catalog' : 'card-type-music')),
                                        {
                                            'is-clickable': msg.carte.cliquable,
                                            'is-finished': msg.carte.type !== 'interet_piste' && (!msg.carte.cliquable || (msg.carte.statut !== 'actif' && msg.carte.statut !== 'pret'))
                                        }
                                    ]"
                                    @click="cliquerCarteInteractive(msg.carte)"
                                >
                                    <!-- Carte Transfert Simple -->
                                    <template v-if="msg.carte.type === 'transfert'">
                                        <div class="icc-head">
                                            <span class="icc-icon icc-lagoon">
                                                <UiIcon name="music" :size="16" />
                                            </span>
                                            <div style="min-width: 0; flex: 1;">
                                                <span class="icc-eyebrow">Musique partagée</span>
                                                <strong class="icc-title">{{ msg.carte.titre }}</strong>
                                            </div>
                                        </div>

                                        <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 6px;">
                                            <CertifiedStamp :artiste="msg.carte.artiste_certifie" compact />
                                            <span v-if="msg.carte.usage_unique" class="status-pill pill-gold" style="font-size: 0.66rem;">
                                                Usage unique
                                            </span>
                                        </div>

                                        <div class="icc-footer" style="gap: 8px; flex-wrap: wrap;">
                                            <template v-if="msg.carte.statut === 'actif'">
                                                <button
                                                    v-if="!msg.est_moi"
                                                    type="button"
                                                    class="icc-biblio-btn"
                                                    :class="{ 'is-saved': ajoutesBiblio[msg.carte.code] }"
                                                    :disabled="ajoutBiblioEnCours[msg.carte.code] || ajoutesBiblio[msg.carte.code]"
                                                    @click.stop="ajouterTransfertChatBiblio(msg.carte)"
                                                >
                                                    <UiIcon :name="ajoutesBiblio[msg.carte.code] ? 'check' : 'plus'" :size="13" />
                                                    <span>
                                                        {{
                                                            ajoutesBiblio[msg.carte.code]
                                                                ? 'Dans ma biblio'
                                                                : (ajoutBiblioEnCours[msg.carte.code] ? 'Ajout...' : 'Ajouter à ma bibliothèque')
                                                        }}
                                                    </span>
                                                </button>
                                                <span class="icc-cta icc-cta-lagoon">
                                                    <span>Ouvrir</span>
                                                    <UiIcon name="arrow-right" :size="14" />
                                                </span>
                                            </template>
                                            <span v-else-if="msg.carte.statut === 'recupere'" class="icc-status-done">
                                                <UiIcon name="check" :size="13" />
                                                <span>Récupéré</span>
                                            </span>
                                            <span v-else class="icc-status-expired">
                                                <span>Expiré</span>
                                            </span>
                                        </div>
                                    </template>

                                    <!-- Carte Salle d'Échange -->
                                    <template v-else-if="msg.carte.type === 'echange'">
                                        <div class="icc-head">
                                            <span class="icc-icon icc-sunset">
                                                <UiIcon name="lock" :size="16" />
                                            </span>
                                            <div style="min-width: 0; flex: 1;">
                                                <span class="icc-eyebrow">
                                                    {{ msg.carte.statut === 'pret' ? "Salle d'échange prête" : "Salle d'échange" }}
                                                </span>
                                                <strong class="icc-title">{{ msg.carte.nom_salle }}</strong>
                                            </div>
                                        </div>

                                        <div class="icc-footer">
                                            <span v-if="msg.carte.statut === 'pret'" class="icc-cta icc-cta-sunset">
                                                <span>Rejoindre la salle</span>
                                                <UiIcon name="arrow-right" :size="14" />
                                            </span>
                                            <span v-else-if="msg.carte.statut === 'termine'" class="icc-status-done">
                                                <UiIcon name="check" :size="13" />
                                                <span>Échange terminé</span>
                                            </span>
                                            <span v-else class="icc-status-expired">
                                                <span>Échange annulé</span>
                                            </span>
                                        </div>
                                    </template>

                                    <!-- Carte Intérêt pour un morceau de la bibliothèque publique -->
                                    <template v-else-if="msg.carte.type === 'interet_piste'">
                                        <div class="icc-head">
                                            <span class="icc-icon icc-mango">
                                                <UiIcon name="disc" :size="16" />
                                            </span>
                                            <div style="min-width: 0; flex: 1;">
                                                <span class="icc-eyebrow">
                                                    {{ msg.est_moi ? 'Musique qui vous intéresse' : 'Intéressé par votre musique' }}
                                                </span>
                                                <strong class="icc-title" style="white-space: normal; overflow-wrap: anywhere;">{{ msg.carte.titre }}</strong>
                                            </div>
                                        </div>

                                        <div v-if="msg.carte.artiste_certifie" style="margin-top: 6px;">
                                            <CertifiedStamp :artiste="msg.carte.artiste_certifie" compact />
                                        </div>
                                    </template>

                                    <!-- Carte Catalogue partagé en conversation -->
                                    <template v-else-if="msg.carte.type === 'catalogue'">
                                        <div class="icc-head">
                                            <span class="icc-icon icc-lagoon">
                                                <UiIcon name="disc" :size="16" />
                                            </span>
                                            <div style="min-width: 0; flex: 1;">
                                                <span class="icc-eyebrow">Catalogue partagé</span>
                                                <strong class="icc-title">Bibliothèque de {{ msg.carte.proprietaire_pseudo }}</strong>
                                            </div>
                                        </div>

                                        <div style="font-size: 0.76rem; color: var(--text-secondary); margin-top: 6px;">
                                            {{ msg.carte.nb_pistes }} titre{{ msg.carte.nb_pistes > 1 ? 's' : '' }} · Plus récents d'abord
                                        </div>

                                        <div class="icc-footer">
                                            <span v-if="msg.carte.cliquable" class="icc-cta icc-cta-lagoon">
                                                <span>Consulter le catalogue</span>
                                                <UiIcon name="arrow-right" :size="14" />
                                            </span>
                                            <span v-else class="icc-status-expired">
                                                <span>Catalogue indisponible</span>
                                            </span>
                                        </div>
                                    </template>
                                </div>

                                <!-- BULLE DE TEXTE -->
                                <div v-if="msg.contenu" class="dm-bubble">
                                    {{ msg.contenu }}
                                </div>

                                <!-- HORODATAGE + REPÈRE DISCRET ENVOYÉ / VU SUR LE DERNIER MESSAGE -->
                                <div class="dm-meta-line">
                                    <span class="mono">{{ msg.heure }}</span>
                                    <template v-if="msg.est_moi && msg.id === dernierMessageEnvoyeParMoiId">
                                        <span>·</span>
                                        <span :class="msg.est_lu ? 'seen-tag' : 'sent-tag'">
                                            {{ msg.est_lu ? 'Vu' : 'Envoyé' }}
                                        </span>
                                    </template>
                                </div>
                            </div>
                        </div>

                        <!-- BARRE DU BAS : DEMANDE REÇUE, VERROUILLAGE ANTI-SPAM OU BOUTON '+' + SAISIE -->
                        <footer class="conv-composer-wrap">
                            <!-- Cas A : Demande reçue en attente d'acceptation -->
                            <div v-if="convData.raison_verrouillage === 'accepter_avant_repondre'" class="locked-composer-bar">
                                <span style="font-size: 0.83rem; color: var(--text-primary); font-weight: 600;">
                                    Acceptez {{ convData.ami.pseudo }} pour ouvrir la discussion :
                                </span>
                                <div style="display: flex; gap: 8px;">
                                    <button type="button" class="btn btn-lagoon" style="min-height: 36px; padding: 6px 14px !important;" @click="accepterDemande(convData.amitie_id)">
                                        Accepter
                                    </button>
                                    <button type="button" class="btn btn-ghost" style="min-height: 36px; padding: 6px 12px !important;" @click="refuserOuAnnulerDemande(convData.amitie_id)">
                                        Refuser
                                    </button>
                                </div>
                            </div>

                            <!-- Cas B : Premier message unique déjà envoyé -> verrouillé anti-spam -->
                            <div v-else-if="convData.raison_verrouillage === 'accroche_deja_envoyee'" class="locked-composer-bar">
                                <UiIcon name="lock" :size="15" style="color: var(--accent-mango-ink); flex-shrink: 0;" />
                                <span style="font-size: 0.81rem; color: var(--text-secondary);">
                                    Message d'accroche envoyé. La messagerie se débloquera dès que <strong>{{ convData.ami.pseudo }}</strong> acceptera votre demande.
                                </span>
                            </div>

                            <!-- Cas C : Écriture ouverte (+ menu rapide '+' si amis acceptés) -->
                            <div v-else class="active-composer-box">
                                <!-- MENU DU BOUTON '+' -->
                                <div v-if="showPlusMenu && convData.bouton_plus_actif" class="plus-actions-sheet">
                                    <button type="button" class="plus-action-item item-sunset" @click="lancerSalleEchangeDirecte" :disabled="isCreatingAction">
                                        <span class="plus-act-icon icon-sunset-bg">
                                            <UiIcon name="exchange" :size="17" />
                                        </span>
                                        <div>
                                            <strong>Démarrer un échange sécurisé</strong>
                                            <span>Crée une salle et poste la carte cliquable ici</span>
                                        </div>
                                    </button>

                                    <button type="button" class="plus-action-item item-lagoon" @click="ouvrirModaleEnvoiMusique" :disabled="isCreatingAction">
                                        <span class="plus-act-icon icon-lagoon-bg">
                                            <UiIcon name="music" :size="17" />
                                        </span>
                                        <div>
                                            <strong>Envoyer une musique par code</strong>
                                            <span>Choisir un son de ma bibliothèque (usage unique dispo)</span>
                                        </div>
                                    </button>

                                    <button type="button" class="plus-action-item item-mango" @click="partagerMonCatalogueDansTchat" :disabled="isCreatingAction">
                                        <span class="plus-act-icon icon-mango-bg">
                                            <UiIcon name="disc" :size="17" />
                                        </span>
                                        <div>
                                            <strong>Partager mon catalogue</strong>
                                            <span>Affiche vos musiques dans cette discussion (même en privé)</span>
                                        </div>
                                    </button>
                                </div>

                                <form @submit.prevent="envoyerMessageTexte" class="composer-form-row">
                                    <button
                                        v-if="convData.bouton_plus_actif"
                                        type="button"
                                        class="composer-plus-btn"
                                        :class="{ 'is-open': showPlusMenu }"
                                        @click="showPlusMenu = !showPlusMenu"
                                        aria-label="Actions rapides d'échange et de partage"
                                    >
                                        <UiIcon :name="showPlusMenu ? 'x' : 'plus'" :size="18" />
                                    </button>

                                    <input
                                        v-model="texteMessage"
                                        type="text"
                                        maxlength="450"
                                        :placeholder="convData.raison_verrouillage === 'premier_message_unique' ? 'Votre unique message de présentation...' : 'Message ou coller un code TrackDeck...'"
                                        class="composer-input"
                                        :disabled="isSendingMsg"
                                        @focus="showPlusMenu = false"
                                    >

                                    <button
                                        type="submit"
                                        class="composer-send-btn"
                                        :disabled="isSendingMsg || !texteMessage.trim()"
                                        aria-label="Envoyer"
                                    >
                                        <UiIcon name="send" :size="16" />
                                    </button>
                                </form>
                            </div>
                        </footer>
                    </template>
                </main>
            </div>
        </template>
    </div>
</template>

<style scoped>
.amis-shell {
    flex: 1;
    width: 100%;
    max-width: 1080px;
    margin: 0 auto;
    padding: 20px 20px 36px 20px;
}

.invite-confirm-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding: 14px 18px;
    border-radius: 18px;
    background: var(--accent-mango-soft);
    border: 1px solid var(--accent-mango-border);
    margin-bottom: 14px;
}

.amis-messenger-grid {
    display: grid;
    grid-template-columns: 330px minmax(0, 1fr);
    height: min(74dvh, 660px);
    min-height: 500px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 22px;
    overflow: hidden;
    box-shadow: 0 4px 20px rgba(23, 21, 18, 0.05);
}

/* SIDEBAR LISTE D'AMIS */
.amis-sidebar {
    border-right: 1px solid var(--border-subtle);
    display: flex;
    flex-direction: column;
    min-height: 0;
    background: var(--bg-surface);
}

.amis-sidebar-top {
    padding: 16px 14px 12px 14px;
    border-bottom: 1px solid var(--border-subtle);
    position: relative;
}

.mini-share-btn {
    padding: 6px 11px;
    border-radius: 10px;
    border: 1px solid var(--accent-coral-border);
    background: var(--accent-coral-soft);
    color: var(--accent-coral-ink);
    font-family: inherit;
    font-size: 0.74rem;
    font-weight: 700;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
}

.ami-search-box {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 0 10px;
    min-height: 42px;
    border-radius: 12px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
}

.ami-search-input {
    flex: 1;
    min-width: 0;
    border: none;
    background: transparent;
    color: var(--text-primary);
    font-size: 16px !important;
    outline: none;
}

.ami-search-input::placeholder {
    color: var(--text-muted);
}

.search-results-dropdown {
    list-style: none;
    padding: 6px;
    margin: 8px 0 0 0;
    border-radius: 14px;
    background: var(--bg-surface);
    border: 1px solid var(--border-strong);
    box-shadow: 0 12px 28px rgba(23, 21, 18, 0.12);
    max-height: 220px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 4px;
}

.search-empty-row {
    padding: 10px;
    text-align: center;
    font-size: 0.81rem;
    color: var(--text-muted);
}

.search-result-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 10px;
    border-radius: 10px;
    background: var(--bg-deep);
}

.mini-add-btn {
    padding: 6px 11px;
    border-radius: 9px;
    border: none;
    background: var(--accent-coral);
    color: #FFFFFF;
    font-family: inherit;
    font-size: 0.75rem;
    font-weight: 700;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    flex-shrink: 0;
}

.mini-add-btn.is-lagoon {
    background: var(--accent-lagoon);
    color: #FFFFFF;
}

.amis-list-scroll {
    flex: 1;
    overflow-y: auto;
    padding: 8px;
}

.sidebar-section-label {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 6px 8px;
    font-size: 0.72rem;
    font-weight: 700;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
}

.pending-requests-block {
    margin-bottom: 10px;
}

.pending-req-card {
    padding: 12px;
    border-radius: 14px;
    background: var(--bg-pending);
    border: 1px solid var(--accent-mango-border);
    margin-bottom: 8px;
}

.intro-quote-box {
    margin: 8px 0 0 0;
    padding: 8px 10px;
    border-radius: 10px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    font-size: 0.81rem;
    line-height: 1.4;
    word-break: break-word;
}

.ami-avatar {
    width: 38px;
    height: 38px;
    border-radius: 50%;
    background: var(--accent-lagoon);
    color: #FFFFFF;
    font-weight: 800;
    font-size: 0.9rem;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.ami-avatar.is-sunset {
    background: var(--accent-coral);
    color: #FFFFFF;
}

.ami-avatar.is-muted {
    background: var(--bg-surface-elevated);
    color: var(--text-secondary);
}

.ami-conv-row {
    width: 100%;
    padding: 10px;
    border-radius: 13px;
    border: 1px solid transparent;
    background: transparent;
    display: flex;
    align-items: center;
    gap: 10px;
    text-align: left;
    font-family: inherit;
    cursor: pointer;
    transition: background-color 0.14s ease;
    margin-bottom: 3px;
}

.ami-conv-row:hover {
    background: var(--bg-deep);
}

.ami-conv-row.is-active {
    background: var(--accent-coral-soft);
    border-color: var(--accent-coral-border);
}

.ami-conv-text {
    flex: 1;
    min-width: 0;
}

.ami-conv-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
}

.ami-conv-name {
    color: var(--text-primary);
    font-weight: 700;
    font-size: 0.89rem;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.ami-conv-time {
    font-size: 0.69rem;
    color: var(--text-muted);
    flex-shrink: 0;
}

.ami-conv-bottom {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    margin-top: 2px;
}

.ami-conv-preview {
    font-size: 0.78rem;
    color: var(--text-secondary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.unread-conv-dot {
    min-width: 19px;
    height: 19px;
    padding: 0 5px;
    border-radius: 999px;
    background: var(--accent-coral);
    color: #FFFFFF;
    font-size: 0.68rem;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.empty-friends-state {
    padding: 36px 16px;
    text-align: center;
}

.blocked-toggle-btn {
    width: 100%;
    padding: 7px 10px;
    border-radius: 9px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-secondary);
    font-family: inherit;
    font-size: 0.76rem;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.blocked-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 7px 10px;
    border-radius: 9px;
    background: var(--bg-deep);
    font-size: 0.81rem;
    color: var(--text-primary);
}

/* PANNEAU CONVERSATION */
.amis-chat-pane {
    display: flex;
    flex-direction: column;
    min-width: 0;
    min-height: 0;
    background: var(--bg-deep);
}

.chat-placeholder-desktop {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 32px;
}

.conv-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 12px 16px;
    border-bottom: 1px solid var(--border-subtle);
    background: var(--bg-surface);
}

.mobile-back-conv-btn {
    display: none;
    width: 36px;
    height: 36px;
    border-radius: 10px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-primary);
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
}

.icon-mini-btn {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-secondary);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
}

.conv-options-popover {
    position: absolute;
    top: calc(100% + 6px);
    right: 0;
    width: 204px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 14px;
    padding: 6px;
    z-index: 30;
    box-shadow: 0 14px 36px rgba(23, 21, 18, 0.14);
}

.pop-opt-item {
    width: 100%;
    padding: 9px 10px;
    border-radius: 9px;
    border: none;
    background: none;
    color: var(--text-primary);
    font-family: inherit;
    font-size: 0.81rem;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 8px;
    text-align: left;
}

.pop-opt-item:hover {
    background: var(--bg-deep);
}

.pop-opt-item.is-danger {
    color: var(--accent-danger);
}

.ephemeral-48h-notice {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    padding: 7px 14px;
    background: var(--accent-lagoon-soft);
    border-bottom: 1px solid var(--accent-lagoon-border);
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--accent-lagoon-ink);
    text-align: center;
}

.conv-messages-area {
    flex: 1;
    overflow-y: auto;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.conv-empty-hint {
    margin: auto;
    max-width: 320px;
    text-align: center;
    font-size: 0.83rem;
    color: var(--text-muted);
    line-height: 1.5;
}

.dm-row {
    display: flex;
    flex-direction: column;
    max-width: min(82%, 370px);
    gap: 5px;
}

.dm-row.is-mine {
    align-self: flex-end;
    align-items: flex-end;
}

.dm-row.is-theirs {
    align-self: flex-start;
    align-items: flex-start;
}

.dm-bubble {
    padding: 10px 14px;
    border-radius: 16px;
    font-size: 0.89rem;
    line-height: 1.46;
    word-break: break-word;
}

.dm-row.is-mine .dm-bubble {
    background: var(--accent-coral);
    color: #FFFFFF;
    border-bottom-right-radius: 4px;
}

.dm-row.is-theirs .dm-bubble {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    border-bottom-left-radius: 4px;
}

.dm-meta-line {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.69rem;
    color: var(--text-muted);
    padding: 0 3px;
}

.seen-tag {
    color: var(--accent-lagoon);
    font-weight: 700;
}

.sent-tag {
    color: var(--text-muted);
    font-weight: 600;
}

/* CARTES INTERACTIVES DANS LE TCHAT */
.interactive-code-card {
    width: 268px;
    max-width: 100%;
    padding: 14px 15px;
    border-radius: 16px;
    background: var(--bg-surface);
    text-align: left;
    box-shadow: 0 2px 10px rgba(23, 21, 18, 0.05);
    transition: transform 0.14s ease, border-color 0.14s ease;
}

.interactive-code-card.is-clickable {
    cursor: pointer;
}

.interactive-code-card.is-clickable:hover {
    transform: translateY(-1px);
}

.card-type-music {
    border: 1.5px solid var(--accent-lagoon-border);
    border-top: 4px solid var(--accent-lagoon);
}

.card-type-room {
    border: 1.5px solid var(--accent-coral-border);
    border-top: 4px solid var(--accent-coral);
}

.card-type-interest {
    border: 1.5px solid var(--accent-mango-border);
    border-top: 4px solid var(--accent-mango);
    background: var(--accent-mango-soft);
    cursor: default;
}

.card-type-catalog {
    border: 1.5px solid var(--accent-lagoon-border);
    border-top: 4px solid var(--accent-lagoon);
}

.icon-mango-bg {
    background: var(--accent-mango-soft);
    color: var(--accent-mango-ink);
}

.catalog-chat-modal {
    max-width: 560px;
    width: 100%;
    max-height: 84dvh;
    display: flex;
    flex-direction: column;
    padding: 22px 22px 18px 22px;
}

.catalog-modal-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--border-subtle);
    margin-bottom: 14px;
}

.catalog-search-bar {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 12px;
    border-radius: 12px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    margin-bottom: 12px;
}

.catalog-search-input {
    border: none;
    background: transparent;
    color: var(--text-primary);
    font-family: inherit;
    font-size: 0.88rem;
    flex: 1;
    min-width: 0;
    outline: none;
}

.catalog-tracks-scroll {
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-right: 2px;
}

.catalog-track-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 11px 13px;
    border-radius: 13px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    flex-wrap: wrap;
}

.catalog-track-left {
    display: flex;
    align-items: center;
    gap: 11px;
    min-width: 0;
    flex: 1 1 220px;
}

.catalog-track-dot {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--accent-lagoon);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.catalog-track-title {
    font-size: 0.88rem;
    font-weight: 700;
    color: var(--text-primary);
    overflow-wrap: anywhere;
    line-height: 1.35;
}

.catalog-track-meta {
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
    margin-top: 3px;
    font-size: 0.72rem;
    color: var(--text-muted);
}

.catalog-interest-btn {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 7px 12px;
    border-radius: 999px;
    border: 1px solid var(--accent-coral-border);
    background: var(--accent-coral-soft);
    color: var(--accent-coral-ink);
    font-family: inherit;
    font-size: 0.76rem;
    font-weight: 700;
    cursor: pointer;
    flex-shrink: 0;
    transition: background-color 0.14s ease, color 0.14s ease;
}

.catalog-interest-btn:hover:not(:disabled) {
    background: var(--accent-coral);
    color: #FFFFFF;
    border-color: var(--accent-coral);
}

.icc-mango {
    background: var(--bg-surface);
    color: var(--accent-mango-ink);
    border: 1px solid var(--accent-mango-border);
}

.interactive-code-card.is-finished {
    opacity: 0.72;
    border-color: var(--border-subtle);
}

.icc-head {
    display: flex;
    align-items: center;
    gap: 10px;
}

.icc-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.icc-lagoon {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.icc-sunset {
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.icc-eyebrow {
    display: block;
    font-size: 0.69rem;
    font-weight: 700;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.03em;
}

.icc-title {
    display: block;
    color: var(--text-primary);
    font-size: 0.89rem;
    font-weight: 700;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.icc-footer {
    margin-top: 11px;
    padding-top: 9px;
    border-top: 1px solid var(--bg-surface-elevated);
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.icc-cta {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.81rem;
    font-weight: 700;
}

.icc-cta-lagoon {
    color: var(--accent-lagoon);
}

.icc-biblio-btn {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 6px 11px;
    border-radius: 999px;
    border: 1px solid var(--accent-lagoon-border);
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon-ink);
    font-family: inherit;
    font-size: 0.76rem;
    font-weight: 700;
    cursor: pointer;
    transition: background-color 0.14s ease, border-color 0.14s ease;
}

.icc-biblio-btn:hover:not(:disabled) {
    background: var(--accent-lagoon);
    color: #FFFFFF;
    border-color: var(--accent-lagoon);
}

.icc-biblio-btn.is-saved {
    background: var(--bg-deep);
    color: var(--text-secondary);
    border-color: var(--border-subtle);
    cursor: default;
}

.icc-cta-sunset {
    color: var(--accent-coral);
}

.icc-status-done {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.77rem;
    font-weight: 700;
    color: var(--accent-lagoon);
}

.icc-status-expired {
    font-size: 0.77rem;
    font-weight: 600;
    color: var(--text-muted);
}

/* COMPOSER & BOUTON '+' */
.conv-composer-wrap {
    border-top: 1px solid var(--border-subtle);
    background: var(--bg-surface);
    padding: 10px 12px;
    position: relative;
}

.locked-composer-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    padding: 6px 8px;
}

.active-composer-box {
    position: relative;
}

.plus-actions-sheet {
    position: absolute;
    left: 0;
    right: 0;
    bottom: calc(100% + 10px);
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 18px;
    padding: 8px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    box-shadow: 0 18px 44px rgba(23, 21, 18, 0.16);
    z-index: 25;
}

.plus-action-item {
    width: 100%;
    padding: 11px 12px;
    border-radius: 13px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    display: flex;
    align-items: center;
    gap: 12px;
    text-align: left;
    font-family: inherit;
    cursor: pointer;
    transition: border-color 0.14s ease, background-color 0.14s ease;
}

.plus-action-item strong {
    display: block;
    color: var(--text-primary);
    font-size: 0.88rem;
}

.plus-action-item span {
    font-size: 0.76rem;
    color: var(--text-secondary);
}

.item-sunset:hover {
    border-color: var(--accent-coral-border);
    background: var(--accent-coral-soft);
}

.item-lagoon:hover {
    border-color: var(--accent-lagoon-border);
    background: var(--accent-lagoon-soft);
}

.plus-act-icon {
    width: 38px;
    height: 38px;
    border-radius: 11px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.icon-sunset-bg {
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.icon-lagoon-bg {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.composer-form-row {
    display: flex;
    align-items: center;
    gap: 8px;
}

.composer-plus-btn {
    width: 42px;
    height: 42px;
    border-radius: 12px;
    border: 1px solid var(--accent-coral-border);
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
    transition: transform 0.14s ease, background-color 0.14s ease;
}

.composer-plus-btn.is-open {
    background: var(--accent-coral);
    border-color: transparent;
    color: #FFFFFF;
}

.composer-input {
    flex: 1;
    min-width: 0;
    min-height: 42px;
    padding: 9px 13px;
    border-radius: 12px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-primary);
    font-size: 16px !important;
    outline: none;
}

.composer-input:focus {
    border-color: var(--accent-coral);
    background: var(--bg-surface);
}

.composer-send-btn {
    width: 42px;
    height: 42px;
    border-radius: 12px;
    border: none;
    background: var(--accent-coral);
    color: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
}

.composer-send-btn:disabled {
    opacity: 0.38;
    cursor: not-allowed;
}

.single-use-row {
    margin-top: 12px;
    padding: 11px 13px;
    border-radius: 13px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    display: flex;
    align-items: center;
    gap: 11px;
    cursor: pointer;
}

.single-use-row.is-checked {
    border-color: var(--accent-lagoon-border);
    background: var(--accent-lagoon-soft);
}

/* RESPONSIVE MOBILE PLEIN ÉCRAN (LISTE OU CONVERSATION) */
@media (max-width: 860px) {
    .amis-shell {
        padding: 12px 12px 20px 12px;
    }

    .amis-messenger-grid {
        grid-template-columns: 1fr;
        height: calc(100dvh - 56px - var(--mobile-nav-h) - env(safe-area-inset-bottom, 0px) - 28px);
        min-height: 430px;
    }

    .amis-messenger-grid:not(.has-open-conv) .amis-chat-pane {
        display: none;
    }

    .amis-messenger-grid.has-open-conv .amis-sidebar {
        display: none;
    }

    .mobile-back-conv-btn {
        display: inline-flex;
    }
}
</style>
