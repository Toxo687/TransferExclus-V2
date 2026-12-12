<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'
import { sanitiserUrlExterne } from '../utils/safeUrl'
import { obtenirJetonMedia } from '../utils/auth'
import { definirEtatAdminSession, definirPremiumPlateforme } from '../utils/siteConfig'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const premiumActifPlateforme = ref(true)
const isTogglingPremium = ref(false)

// 4 pôles principaux aérés : 'membres' | 'moderation' | 'catalogue' | 'activite'
const poleActif = ref('membres')
const sousOngletModeration = ref('signalements') // 'signalements' | 'artistes'
const sousOngletCatalogue = ref('pistes') // 'pistes' | 'youtube'
const sousOngletActivite = ref('echanges') // 'echanges' | 'recherches' | 'transferts'

const stats = ref({
    total_utilisateurs: 0,
    total_premium: 0,
    total_artistes: 0,
    total_pistes: 0,
    espace_total_mo: 0,
    total_echanges: 0,
    total_transferts: 0,
    total_quetes_actives: 0,
    demandes_artistes_attente: 0,
    signalements_ouverts: 0,
    chaines_youtube_actives: 0,
    exclus_youtube_detectees: 0
})

const utilisateurs = ref([])
const pistes = ref([])
const echanges = ref([])
const transferts = ref([])
const recherches = ref([])
const signalements = ref([])

// Bot Scanner YouTube
const etatScannerYoutube = ref({ en_cours: false, intervalle_minutes: 15, dernier_scan: null, dernier_bilan: null })
const chainesYoutube = ref([])
const exclusYoutubeDetectees = ref([])
const nomNouvelleChaine = ref('')
const urlNouvelleChaine = ref('')
const urlVideoTest = ref('')
const isAddingChaine = ref(false)
const isScanningYoutube = ref(false)

// Recherche, filtres et tri avancés des Membres inscrits (zéro Invité)
const rechercheMembres = ref('')
const filtreStatutMembre = ref('tous') // 'tous' | 'premium' | 'gratuit' | 'artistes' | 'quarantaine'
const triMembres = ref('date_desc') // 'date_desc' | 'date_asc' | 'musiques_desc' | 'echanges_desc' | 'parrainages_desc' | 'pseudo_asc'
const pageMembres = ref(1)
const membresParPage = 15

// Recherche & pagination du Coffre-fort audio
const recherchePistesAdmin = ref('')
const pagePistesAdmin = ref(1)

// Recherche dans Activité
const rechercheActivite = ref('')

// Dossier d'enquête Admin ouvert (Signalement)
const dossierActif = ref(null)
const isLoadingDossier = ref(false)
const noteAdminDossier = ref('')
const isProcessingDecision = ref(false)

const normaliserTexte = (str) =>
    String(str || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()

const totalAlertesModeration = computed(() => {
    return (stats.value.signalements_ouverts || 0) + (stats.value.demandes_artistes_attente || 0)
})

const demandesArtistesEnAttente = computed(() => {
    return utilisateurs.value.filter(
        u => !u.est_artiste && u.statut_demande_artiste === 'en_attente'
    )
})

const membresFiltresEtTries = computed(() => {
    let liste = utilisateurs.value.filter(u => !u.est_invite)

    if (filtreStatutMembre.value === 'premium') {
        liste = liste.filter(u => u.est_premium)
    } else if (filtreStatutMembre.value === 'gratuit') {
        liste = liste.filter(u => !u.est_premium)
    } else if (filtreStatutMembre.value === 'artistes') {
        liste = liste.filter(u => u.est_artiste)
    } else if (filtreStatutMembre.value === 'quarantaine') {
        liste = liste.filter(u => u.en_quarantaine)
    }

    const q = normaliserTexte(rechercheMembres.value.trim())
    if (q) {
        liste = liste.filter(u =>
            normaliserTexte(u.pseudo).includes(q) ||
            normaliserTexte(u.email).includes(q)
        )
    }

    const copie = [...liste]
    copie.sort((a, b) => {
        if (triMembres.value === 'date_asc') {
            return String(a.date_creation_iso || a.date || '').localeCompare(String(b.date_creation_iso || b.date || ''))
        }
        if (triMembres.value === 'musiques_desc') {
            return (b.nb_musiques || 0) - (a.nb_musiques || 0) || (b.nb_echanges_reussis || 0) - (a.nb_echanges_reussis || 0)
        }
        if (triMembres.value === 'echanges_desc') {
            return (b.nb_echanges_reussis || 0) - (a.nb_echanges_reussis || 0) || (b.nb_musiques || 0) - (a.nb_musiques || 0)
        }
        if (triMembres.value === 'parrainages_desc') {
            return (b.nb_filleuls_valides || 0) - (a.nb_filleuls_valides || 0) || (b.nb_echanges_reussis || 0) - (a.nb_echanges_reussis || 0)
        }
        if (triMembres.value === 'pseudo_asc') {
            return String(a.pseudo || '').localeCompare(String(b.pseudo || ''), 'fr', { sensitivity: 'base' })
        }
        // Par défaut : date_desc (plus récents d'abord)
        return String(b.date_creation_iso || b.date || '').localeCompare(String(a.date_creation_iso || a.date || ''))
    })
    return copie
})

const totalPagesMembres = computed(() => Math.max(1, Math.ceil(membresFiltresEtTries.value.length / membresParPage)))
const membresPagines = computed(() => {
    const start = (pageMembres.value - 1) * membresParPage
    return membresFiltresEtTries.value.slice(start, start + membresParPage)
})

watch([rechercheMembres, filtreStatutMembre, triMembres], () => {
    pageMembres.value = 1
})

const pistesAdminFiltrees = computed(() => {
    const q = normaliserTexte(recherchePistesAdmin.value.trim())
    if (!q) return pistes.value
    return pistes.value.filter(p =>
        normaliserTexte(p.nom_fichier).includes(q) ||
        normaliserTexte(p.proprietaire).includes(q) ||
        normaliserTexte(p.possesseurs).includes(q)
    )
})
const totalPagesPistesAdmin = computed(() => Math.max(1, Math.ceil(pistesAdminFiltrees.value.length / 20)))
const pistesAdminPaginees = computed(() => {
    const start = (pagePistesAdmin.value - 1) * 20
    return pistesAdminFiltrees.value.slice(start, start + 20)
})
watch(recherchePistesAdmin, () => { pagePistesAdmin.value = 1 })

const echangesFiltres = computed(() => {
    const q = normaliserTexte(rechercheActivite.value.trim())
    if (!q) return echanges.value
    return echanges.value.filter(e =>
        normaliserTexte(e.code).includes(q) ||
        normaliserTexte(e.nom).includes(q) ||
        normaliserTexte(e.createur).includes(q) ||
        normaliserTexte(e.invite).includes(q)
    )
})

const recherchesFiltrees = computed(() => {
    const q = normaliserTexte(rechercheActivite.value.trim())
    if (!q) return recherches.value
    return recherches.value.filter(r =>
        normaliserTexte(r.titre_recherche).includes(q) ||
        normaliserTexte(r.createur).includes(q)
    )
})

const transfertsFiltres = computed(() => {
    const q = normaliserTexte(rechercheActivite.value.trim())
    if (!q) return transferts.value
    return transferts.value.filter(t =>
        normaliserTexte(t.code).includes(q) ||
        normaliserTexte(t.nom_fichier).includes(q) ||
        normaliserTexte(t.createur).includes(q)
    )
})

const ouvrirPole = (pole, sousOnglet = null) => {
    poleActif.value = pole
    if (pole === 'moderation' && sousOnglet) sousOngletModeration.value = sousOnglet
    if (pole === 'catalogue' && sousOnglet) sousOngletCatalogue.value = sousOnglet
    if (pole === 'activite' && sousOnglet) sousOngletActivite.value = sousOnglet
}

const chargerDashboard = async () => {
    if (!token) {
        router.push('/connexion')
        return
    }

    try {
        const response = await fetch('/api/admin/dashboard', {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (!response.ok) {
            showToast("Accès réservé aux administrateurs.", 'error')
            router.push('/')
            return
        }

        const data = await response.json()
        if (typeof data.premium_actif_plateforme === 'boolean') {
            premiumActifPlateforme.value = data.premium_actif_plateforme
            definirPremiumPlateforme(data.premium_actif_plateforme)
        }
        definirEtatAdminSession(true)
        stats.value = data.stats
        utilisateurs.value = data.utilisateurs || []
        pistes.value = data.pistes || []
        echanges.value = data.echanges || []
        transferts.value = data.transferts || []
        recherches.value = data.quetes || []
        signalements.value = data.signalements || []
        await chargerScannerYoutube()
    } catch (error) {
        showToast("Impossible de charger le panneau Admin.", 'error')
    } finally {
        isLoading.value = false
    }
}

const chargerScannerYoutube = async () => {
    if (!token) return
    try {
        const res = await fetch('/api/admin/youtube-scanner', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            const d = await res.json()
            etatScannerYoutube.value = d.etat_scanner || { en_cours: false, intervalle_minutes: 15 }
            chainesYoutube.value = d.chaines || []
            exclusYoutubeDetectees.value = d.exclus_detectees || []
        }
    } catch (e) {
        // Silencieux
    }
}

const ouvrirDossierSignalement = async (sigId) => {
    isLoadingDossier.value = true
    dossierActif.value = null
    noteAdminDossier.value = ''

    try {
        const res = await fetch(`/api/admin/signalements/${sigId}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) {
            showToast("Impossible de charger ce dossier de signalement.", 'error')
            return
        }
        const data = await res.json()
        const [mtSuspect, mtVictime] = await Promise.all([
            data.piste_suspecte_recue?.disponible
                ? obtenirJetonMedia('admin_piste', data.piste_suspecte_recue.id, token)
                : Promise.resolve(''),
            data.piste_victime_obtenue?.disponible
                ? obtenirJetonMedia('admin_piste', data.piste_victime_obtenue.id, token)
                : Promise.resolve(''),
        ])
        if (data.piste_suspecte_recue) {
            data.piste_suspecte_recue.media_token = mtSuspect
        }
        if (data.piste_victime_obtenue) {
            data.piste_victime_obtenue.media_token = mtVictime
        }
        dossierActif.value = data
        noteAdminDossier.value = data.note_admin || ''
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isLoadingDossier.value = false
    }
}

const appliquerSanctionArnaque = async () => {
    if (!dossierActif.value) return
    const accusePseudo = dossierActif.value.accuse?.pseudo || 'ce compte'
    const ok = await askConfirm({
        title: `Sanctionner ${accusePseudo} ?`,
        message: `La musique issue de l'échange sera immédiatement retirée de la bibliothèque de ${accusePseudo} et son compte sera placé en quarantaine (banni).`,
        confirmText: 'Retirer la piste & bannir',
        danger: true
    })
    if (!ok) return

    isProcessingDecision.value = true
    try {
        const res = await fetch(`/api/admin/signalements/${dossierActif.value.id}/sanctionner`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ note_admin: noteAdminDossier.value || null })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Erreur lors de l'application de la sanction.", 'error')
            return
        }
        showToast(data.message || "Sanction appliquée.", 'success', 4500)
        dossierActif.value = null
        await chargerDashboard()
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isProcessingDecision.value = false
    }
}

const classerSansSuite = async () => {
    if (!dossierActif.value) return
    isProcessingDecision.value = true
    try {
        const res = await fetch(`/api/admin/signalements/${dossierActif.value.id}/classer`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ note_admin: noteAdminDossier.value || null })
        })
        if (res.ok) {
            showToast("Dossier classé sans suite.", 'info')
            dossierActif.value = null
            await chargerDashboard()
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isProcessingDecision.value = false
    }
}

const reglerVolumeAdmin = (event) => {
    event.target.volume = 0.2
}

const basculerQuarantaine = async (user) => {
    try {
        const response = await fetch(`/api/admin/utilisateurs/${user.id}/quarantaine`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            const resData = await response.json()
            showToast(
                resData.en_quarantaine ? `${user.pseudo} a été placé en quarantaine.` : `${user.pseudo} a été réhabilité.`,
                resData.en_quarantaine ? 'warning' : 'success'
            )
            await chargerDashboard()
        } else {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Action impossible.", 'error')
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

const basculerPremium = async (user) => {
    try {
        const response = await fetch(`/api/admin/utilisateurs/${user.id}/premium`, {
            method: 'PUT',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            const resData = await response.json()
            showToast(
                resData.est_premium ? `${user.pseudo} est désormais Premium.` : `${user.pseudo} est repassé en compte Gratuit.`,
                'info'
            )
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

const gererArtiste = async (user, action) => {
    try {
        const response = await fetch(`/api/admin/utilisateurs/${user.id}/artiste`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ action })
        })
        const resData = await response.json().catch(() => ({}))
        if (response.ok) {
            if (action === 'valider') {
                showToast(`${user.pseudo} est désormais Artiste Vérifié (Premium inclus).`, 'success')
            } else if (action === 'refuser') {
                showToast(`Demande Artiste de ${user.pseudo} refusée.`, 'info')
            } else {
                showToast(`Statut Artiste retiré pour ${user.pseudo}.`, 'warning')
            }
            await chargerDashboard()
        } else {
            showToast(resData.detail || "Action impossible.", 'error')
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

const telechargerPisteAdmin = async (piste) => {
    try {
        const response = await fetch(`/api/admin/pistes/${piste.id}/telecharger`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })

        if (!response.ok) {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Fichier introuvable sur le serveur.", 'error')
            return
        }

        const blob = await response.blob()
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = piste.nom_fichier
        document.body.appendChild(a)
        a.click()
        window.URL.revokeObjectURL(url)
        a.remove()

        showToast(`Téléchargement lancé : ${piste.nom_fichier}`, 'success')
    } catch (error) {
        showToast("Impossible de télécharger ce fichier.", 'error')
    }
}

const supprimerPiste = async (piste) => {
    const confirme = await askConfirm({
        title: 'Supprimer ce fichier pour tous les DJs ?',
        message: `Le fichier maître « ${piste.nom_fichier} » (${piste.nb_possesseurs} possesseur(s)) sera supprimé physiquement du serveur pour tout le monde.`,
        confirmText: 'Supprimer définitivement',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`/api/admin/pistes/${piste.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Piste supprimée.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la suppression.", 'error')
    }
}

const supprimerEchange = async (echange) => {
    const confirme = await askConfirm({
        title: 'Fermer cette salle d’échange ?',
        message: `La salle ${echange.code}${echange.nom ? ` (${echange.nom})` : ''} sera définitivement fermée.`,
        confirmText: 'Fermer la salle',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`/api/admin/echanges/${echange.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Salle supprimée.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la suppression.", 'error')
    }
}

const supprimerTransfert = async (transfert) => {
    const confirme = await askConfirm({
        title: 'Révoquer ce lien de transfert ?',
        message: `Le code direct ${transfert.code} (${transfert.nom_fichier}) sera désactivé.`,
        confirmText: 'Révoquer',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`/api/admin/transferts/${transfert.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Lien révoqué.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur lors de la révocation.", 'error')
    }
}

const supprimerRechercheAdmin = async (item) => {
    const confirme = await askConfirm({
        title: 'Supprimer cette recherche ?',
        message: `L'annonce « ${item.titre_recherche} » publiée par ${item.createur} sera retirée.`,
        confirmText: 'Supprimer',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`/api/quetes/${item.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            showToast("Recherche supprimée.", 'success')
            await chargerDashboard()
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

const ajouterChaineSurveillee = async () => {
    const nom = nomNouvelleChaine.value.trim()
    const url = urlNouvelleChaine.value.trim()
    if (!nom || !url || isAddingChaine.value) return

    isAddingChaine.value = true
    try {
        const res = await fetch('/api/admin/youtube-scanner/chaines', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ nom, url_chaine: url })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible d'ajouter cette chaîne.", 'warning')
            return
        }
        nomNouvelleChaine.value = ''
        urlNouvelleChaine.value = ''
        showToast(data.message || "Chaîne ajoutée.", 'success')
        await chargerScannerYoutube()
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isAddingChaine.value = false
    }
}

const basculerChaineActive = async (chaine) => {
    try {
        const res = await fetch(`/api/admin/youtube-scanner/chaines/${chaine.id}`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ active: !chaine.active })
        })
        if (res.ok) {
            chaine.active = !chaine.active
            showToast(
                chaine.active ? `Veille réactivée sur ${chaine.nom}.` : `Veille mise en pause sur ${chaine.nom}.`,
                'info'
            )
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const supprimerChaineSurveillee = async (chaine) => {
    const ok = await askConfirm({
        title: `Retirer « ${chaine.nom} » ?`,
        message: "Cette chaîne ne sera plus surveillée par le Bot Scanner YouTube.",
        confirmText: 'Retirer',
        danger: true
    })
    if (!ok) return

    try {
        const res = await fetch(`/api/admin/youtube-scanner/chaines/${chaine.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            showToast("Chaîne retirée de la veille.", 'info')
            await chargerScannerYoutube()
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const lancerScanYoutubeMaintenant = async (testerUrlUnique = false) => {
    if (isScanningYoutube.value) return
    if (testerUrlUnique && !urlVideoTest.value.trim()) {
        showToast("Collez d'abord le lien d'une vidéo YouTube à analyser.", 'warning')
        return
    }

    isScanningYoutube.value = true
    try {
        const payload = testerUrlUnique
            ? { url_video_test: urlVideoTest.value.trim(), limite_par_chaine: 25, forcer_comparaison_cache: true }
            : { limite_par_chaine: 25, forcer_comparaison_cache: true }

        const res = await fetch('/api/admin/youtube-scanner/lancer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(payload)
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Échec de l'analyse YouTube.", 'error')
            return
        }
        if (testerUrlUnique) {
            urlVideoTest.value = ''
        }
        showToast(
            `Analyse terminée : ${data.videos_analysees || 0} vidéo(s) comparée(s), ${data.nouvelles_detections || 0} ex-exclu(s) détectée(s).`,
            (data.nouvelles_detections || 0) > 0 ? 'success' : 'info',
            4500
        )
        await chargerDashboard()
    } catch (e) {
        showToast("Impossible de contacter le serveur pendant l'analyse.", 'error')
    } finally {
        isScanningYoutube.value = false
    }
}

const basculerStatutYoutubePiste = async (fichierId, detecteActuel) => {
    try {
        const res = await fetch(`/api/admin/pistes/${fichierId}/youtube-statut`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ detecte: !detecteActuel })
        })
        if (res.ok) {
            showToast(
                !detecteActuel
                    ? "Piste signalée comme sortie sur YouTube (membres Premium notifiés)."
                    : "Marquage YouTube retiré sur cette piste.",
                'info'
            )
            await chargerDashboard()
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const supprimerCompteAdmin = async (user) => {
    if (!user || user.est_admin) return
    const confirme = await askConfirm({
        title: `Supprimer définitivement « ${user.pseudo} » ?`,
        message: `Le compte ${user.pseudo} (${user.email}), sa bibliothèque (${user.nb_musiques} son(s)), ses dossiers, ses messages et ses liens seront effacés définitivement. Tous les fichiers audio dont il est l'unique détenteur seront supprimés du serveur.`,
        confirmText: 'Supprimer le compte',
        danger: true
    })
    if (!confirme) return

    try {
        const res = await fetch(`/api/admin/utilisateurs/${user.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible de supprimer ce compte.", 'error')
            return
        }
        showToast(data.message || `Compte ${user.pseudo} supprimé.`, 'success', 4500)
        await chargerDashboard()
    } catch (e) {
        showToast("Erreur réseau lors de la suppression.", 'error')
    }
}

const basculerPremiumPlateforme = async () => {
    if (isTogglingPremium.value) return
    const cible = !premiumActifPlateforme.value
    const confirme = await askConfirm({
        title: cible ? 'Réactiver les fonctionnalités Premium ?' : 'Activer le mode 100 % gratuit (masquer le Premium) ?',
        message: cible
            ? "La page Explorer (Annuaire & Recherches), Parrainage & Premium, le multi-pistes et les alertes YouTube redeviendront visibles pour tous les membres."
            : "Tous les membres verront le site en mode 100 % gratuit : Explorer affichera « Bientôt disponible », Parrainage & Premium disparaîtra et les options Premium seront masquées. Vous seul (Admin) conserverez l'accès complet.",
        confirmText: cible ? 'Réactiver le Premium' : 'Masquer tout le Premium',
        danger: !cible
    })
    if (!confirme) return

    isTogglingPremium.value = true
    try {
        const res = await fetch('/api/admin/config/premium', {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ actif: cible })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible de modifier le mode de la plateforme.", 'error')
            return
        }
        premiumActifPlateforme.value = !!data.premium_actif_plateforme
        definirPremiumPlateforme(premiumActifPlateforme.value)
        showToast(data.message || "Mode mis à jour.", 'success', 4500)
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isTogglingPremium.value = false
    }
}

onMounted(() => {
    chargerDashboard()
})
</script>

<template>
    <div class="page-shell admin-cockpit">
        <!-- EN-TÊTE AÉRÉ -->
        <header class="admin-hero-head">
            <div>
                <div class="eyebrow-tag">
                    <UiIcon name="shield" :size="14" />
                    <span>Centre de pilotage TrackDeck</span>
                </div>
                <h1>Administration</h1>
                <p>Membres inscrits, modération, coffre-fort audio, veille YouTube et activité en direct.</p>
            </div>
            <button type="button" class="btn btn-ghost" style="min-height: 40px; padding: 9px 14px !important;" @click="chargerDashboard">
                <UiIcon name="refresh" :size="15" />
                <span>Actualiser</span>
            </button>
        </header>

        <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 64px 16px;">
            Chargement du panneau d'administration...
        </div>

        <main v-else class="admin-main-stack">
            <!-- INTERRUPTEUR GLOBAL : MODE 100 % GRATUIT VS FONCTIONNALITÉS PREMIUM -->
            <section
                class="card admin-premium-switch-card"
                :class="premiumActifPlateforme ? 'card-green' : 'card-yellow'"
            >
                <div class="admin-premium-switch-row">
                    <div style="display: flex; align-items: flex-start; gap: 14px; flex: 1; min-width: 240px;">
                        <div :class="premiumActifPlateforme ? 'icon icon-green' : 'icon icon-yellow'" style="width: 44px; height: 44px; flex-shrink: 0;">
                            <UiIcon :name="premiumActifPlateforme ? 'crown' : 'lock'" :size="20" />
                        </div>
                        <div>
                            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 4px;">
                                <strong style="color: var(--text-primary); font-size: 1rem;">Fonctionnalités Premium</strong>
                                <span class="status-pill" :class="premiumActifPlateforme ? 'pill-green' : 'pill-gold'">
                                    {{ premiumActifPlateforme ? 'Actives sur le site' : 'Masquées (Mode 100 % gratuit)' }}
                                </span>
                            </div>
                            <p style="margin: 0; font-size: 0.84rem; color: var(--text-secondary); line-height: 1.45;">
                                <template v-if="premiumActifPlateforme">
                                    Explorer, Parrainage &amp; Premium, les échanges multi-pistes, le catalogue public et les alertes YouTube sont accessibles selon le statut de chaque membre.
                                </template>
                                <template v-else>
                                    Le site fonctionne en mode <strong>100 % gratuit</strong> : Explorer affiche « Bientôt disponible » aux membres, Parrainage &amp; Premium est masqué, et toutes les options Premium sont invisibles. <strong>Seul votre compte Admin conserve l'accès complet.</strong>
                                </template>
                            </p>
                        </div>
                    </div>

                    <button
                        type="button"
                        class="btn"
                        :class="premiumActifPlateforme ? 'btn-danger-soft' : 'btn-green'"
                        style="min-height: 44px; padding: 10px 18px !important; flex-shrink: 0;"
                        :disabled="isTogglingPremium"
                        @click="basculerPremiumPlateforme"
                    >
                        <UiIcon :name="premiumActifPlateforme ? 'lock' : 'unlock'" :size="16" />
                        <span>
                            {{
                                isTogglingPremium
                                    ? 'Mise à jour...'
                                    : (premiumActifPlateforme ? 'Bloquer tout le Premium' : 'Réactiver le Premium')
                            }}
                        </span>
                    </button>
                </div>
            </section>

            <!-- 4 CARTES KPI CLIQUABLES & ESPACÉES -->
            <section class="kpi-grid-4">
                <button type="button" class="kpi-card" :class="{ 'is-focus': poleActif === 'membres' }" @click="ouvrirPole('membres')">
                    <div class="kpi-top">
                        <span class="kpi-label">Membres inscrits</span>
                        <span class="kpi-icon kpi-lagoon"><UiIcon name="users" :size="16" /></span>
                    </div>
                    <div class="kpi-value">{{ stats.total_utilisateurs }}</div>
                    <div class="kpi-sub">
                        {{ stats.total_premium || 0 }} Premium · {{ stats.total_artistes || 0 }} Artiste{{ (stats.total_artistes || 0) > 1 ? 's' : '' }}
                    </div>
                </button>

                <button
                    type="button"
                    class="kpi-card"
                    :class="{ 'is-focus': poleActif === 'moderation', 'has-alert': totalAlertesModeration > 0 }"
                    @click="ouvrirPole('moderation', stats.signalements_ouverts > 0 ? 'signalements' : 'artistes')"
                >
                    <div class="kpi-top">
                        <span class="kpi-label">Modération</span>
                        <span class="kpi-icon" :class="totalAlertesModeration > 0 ? 'kpi-danger' : 'kpi-lagoon'">
                            <UiIcon name="flag" :size="16" />
                        </span>
                    </div>
                    <div class="kpi-value" :style="{ color: totalAlertesModeration > 0 ? 'var(--accent-danger)' : 'var(--text-primary)' }">
                        {{ totalAlertesModeration }}
                    </div>
                    <div class="kpi-sub">
                        {{ stats.signalements_ouverts }} signalement(s) · {{ stats.demandes_artistes_attente }} demande(s) artiste
                    </div>
                </button>

                <button type="button" class="kpi-card" :class="{ 'is-focus': poleActif === 'catalogue' }" @click="ouvrirPole('catalogue', 'pistes')">
                    <div class="kpi-top">
                        <span class="kpi-label">Coffre-fort &amp; YouTube</span>
                        <span class="kpi-icon kpi-sun"><UiIcon name="disc" :size="16" /></span>
                    </div>
                    <div class="kpi-value">{{ stats.total_pistes }}</div>
                    <div class="kpi-sub">
                        {{ stats.espace_total_mo || 0 }} Mo · {{ stats.chaines_youtube_actives || 0 }} chaîne(s) YT
                    </div>
                </button>

                <button type="button" class="kpi-card" :class="{ 'is-focus': poleActif === 'activite' }" @click="ouvrirPole('activite', 'echanges')">
                    <div class="kpi-top">
                        <span class="kpi-label">Activité plateforme</span>
                        <span class="kpi-icon kpi-lagoon"><UiIcon name="exchange" :size="16" /></span>
                    </div>
                    <div class="kpi-value">{{ stats.total_echanges }}</div>
                    <div class="kpi-sub">
                        {{ stats.total_quetes_actives }} recherche(s) · {{ stats.total_transferts }} transfert(s)
                    </div>
                </button>
            </section>

            <!-- NAVIGATION PRINCIPALE EN 4 PÔLES CLAIRS (ZÉRO DÉBORDEMENT) -->
            <nav class="admin-pillars-nav" aria-label="Navigation administration">
                <button type="button" class="pillar-btn" :class="{ 'is-active': poleActif === 'membres' }" @click="ouvrirPole('membres')">
                    <UiIcon name="users" :size="16" />
                    <span>Membres</span>
                    <span class="pillar-count">{{ utilisateurs.length }}</span>
                </button>

                <button type="button" class="pillar-btn" :class="{ 'is-active': poleActif === 'moderation' }" @click="ouvrirPole('moderation')">
                    <UiIcon name="flag" :size="16" />
                    <span>Modération</span>
                    <span v-if="totalAlertesModeration > 0" class="pillar-badge-alert">{{ totalAlertesModeration }}</span>
                </button>

                <button type="button" class="pillar-btn" :class="{ 'is-active': poleActif === 'catalogue' }" @click="ouvrirPole('catalogue')">
                    <UiIcon name="disc" :size="16" />
                    <span>Catalogue &amp; YouTube</span>
                </button>

                <button type="button" class="pillar-btn" :class="{ 'is-active': poleActif === 'activite' }" @click="ouvrirPole('activite')">
                    <UiIcon name="exchange" :size="16" />
                    <span>Activité</span>
                </button>
            </nav>

            <!-- =========================================================
                 PÔLE 1 : MEMBRES INSCRITS (RECHERCHE, FILTRES & TRI)
                 ========================================================= -->
            <section v-if="poleActif === 'membres'" class="admin-section-card card">
                <div class="section-head-row">
                    <div>
                        <h2>Membres inscrits ({{ membresFiltresEtTries.length }})</h2>
                        <p>Les sessions Invité temporaires sont masquées automatiquement. Recherchez, filtrez et triez vos vrais membres.</p>
                    </div>
                </div>

                <!-- BARRE DE RECHERCHE + TRI + FILTRES -->
                <div class="members-toolbar">
                    <div class="search-field-box">
                        <UiIcon name="search" :size="16" class="search-field-icon" />
                        <input
                            v-model="rechercheMembres"
                            type="text"
                            placeholder="Rechercher un membre par pseudo ou email..."
                            class="search-field-input"
                        >
                        <button v-if="rechercheMembres" type="button" class="search-field-clear" @click="rechercheMembres = ''">
                            <UiIcon name="x" :size="14" />
                        </button>
                    </div>

                    <div class="sort-select-wrap">
                        <label for="tri-membres-select" class="sort-label">Trier par</label>
                        <select id="tri-membres-select" v-model="triMembres" class="custom-select sort-select">
                            <option value="date_desc">Inscription : récents d'abord</option>
                            <option value="date_asc">Inscription : anciens d'abord</option>
                            <option value="musiques_desc">Musiques en bibliothèque</option>
                            <option value="echanges_desc">Échanges réussis</option>
                            <option value="parrainages_desc">Amis parrainés validés</option>
                            <option value="pseudo_asc">Pseudo (A → Z)</option>
                        </select>
                    </div>
                </div>

                <div class="filter-chips-row">
                    <button type="button" class="chip-filter" :class="{ 'is-active': filtreStatutMembre === 'tous' }" @click="filtreStatutMembre = 'tous'">
                        Tous ({{ utilisateurs.length }})
                    </button>
                    <button type="button" class="chip-filter" :class="{ 'is-active': filtreStatutMembre === 'premium' }" @click="filtreStatutMembre = 'premium'">
                        Premium ({{ stats.total_premium || 0 }})
                    </button>
                    <button type="button" class="chip-filter" :class="{ 'is-active': filtreStatutMembre === 'gratuit' }" @click="filtreStatutMembre = 'gratuit'">
                        Gratuits ({{ Math.max(0, utilisateurs.length - (stats.total_premium || 0)) }})
                    </button>
                    <button type="button" class="chip-filter" :class="{ 'is-active': filtreStatutMembre === 'artistes' }" @click="filtreStatutMembre = 'artistes'">
                        Artistes ({{ stats.total_artistes || 0 }})
                    </button>
                    <button type="button" class="chip-filter" :class="{ 'is-active': filtreStatutMembre === 'quarantaine' }" @click="filtreStatutMembre = 'quarantaine'">
                        Quarantaine ({{ utilisateurs.filter(u => u.en_quarantaine).length }})
                    </button>
                </div>

                <!-- LISTE AÉRÉE DES MEMBRES -->
                <div v-if="membresPagines.length === 0" class="empty-block">
                    Aucun membre inscrit ne correspond à vos critères.
                </div>

                <div v-else class="members-cards-list">
                    <article v-for="u in membresPagines" :key="u.id" class="member-row-card" :class="{ 'is-banned': u.en_quarantaine }">
                        <div class="member-identity">
                            <span class="member-avatar" :class="{ 'is-artist': u.est_artiste, 'is-admin': u.est_admin }">
                                {{ u.pseudo.slice(0, 1).toUpperCase() }}
                            </span>
                            <div class="member-id-texts">
                                <div class="member-name-line">
                                    <strong>{{ u.pseudo }}</strong>
                                    <span v-if="u.est_admin" class="status-pill pill-gold">Admin</span>
                                    <span v-if="u.est_artiste" class="status-pill pill-gold">
                                        <UiIcon name="badge-check" :size="11" />
                                        <span>Artiste</span>
                                    </span>
                                    <span v-else-if="u.statut_demande_artiste === 'en_attente'" class="status-pill pill-gold">
                                        Demande Artiste
                                    </span>
                                    <span v-if="u.est_premium" class="status-pill pill-green">
                                        Premium<template v-if="!u.premium_permanent && u.jours_premium_restants"> · {{ u.jours_premium_restants }}j</template>
                                    </span>
                                    <span v-else class="status-pill pill-muted">Gratuit</span>
                                    <span v-if="u.en_quarantaine" class="status-pill pill-danger">Quarantaine</span>
                                </div>
                                <div class="member-email-line">
                                    <span>{{ u.email }}</span>
                                    <span class="dot-sep">·</span>
                                    <span class="mono">Inscrit le {{ u.date }}</span>
                                </div>
                                <div v-if="sanitiserUrlExterne(u.lien_reseau_artiste, true)" class="member-network-link">
                                    <a
                                        :href="sanitiserUrlExterne(u.lien_reseau_artiste, true)"
                                        target="_blank"
                                        rel="noopener noreferrer"
                                    >
                                        Réseau déclaré : {{ u.lien_reseau_artiste }}
                                    </a>
                                </div>
                            </div>
                        </div>

                        <!-- COMPTEURS CLAIRS PAR MEMBRE -->
                        <div class="member-metrics">
                            <div class="metric-pill">
                                <span class="metric-num">{{ u.nb_musiques }}</span>
                                <span class="metric-lbl">son{{ u.nb_musiques > 1 ? 's' : '' }}</span>
                            </div>
                            <div class="metric-pill">
                                <span class="metric-num">{{ u.nb_echanges_reussis }}</span>
                                <span class="metric-lbl">échange{{ u.nb_echanges_reussis > 1 ? 's' : '' }}</span>
                            </div>
                            <div class="metric-pill">
                                <span class="metric-num">{{ u.nb_dossiers }}</span>
                                <span class="metric-lbl">dossier{{ u.nb_dossiers > 1 ? 's' : '' }}</span>
                            </div>
                        </div>

                        <!-- ACTIONS ALIGNÉES & ESPACÉES -->
                        <div class="member-actions">
                            <template v-if="u.statut_demande_artiste === 'en_attente' && !u.est_artiste">
                                <button type="button" @click="gererArtiste(u, 'valider')" class="btn btn-green btn-sm">
                                    <UiIcon name="badge-check" :size="13" />
                                    <span>Valider Artiste</span>
                                </button>
                                <button type="button" @click="gererArtiste(u, 'refuser')" class="btn btn-danger-soft btn-sm">
                                    <span>Refuser</span>
                                </button>
                            </template>
                            <button v-else-if="u.est_artiste" type="button" @click="gererArtiste(u, 'retirer')" class="btn btn-ghost btn-sm">
                                <span>Retirer Artiste</span>
                            </button>
                            <button v-else type="button" @click="gererArtiste(u, 'valider')" class="btn btn-ghost btn-sm">
                                <UiIcon name="badge-check" :size="13" />
                                <span>Certifier Artiste</span>
                            </button>

                            <button
                                v-if="!u.est_admin && !u.est_artiste"
                                type="button"
                                @click="basculerPremium(u)"
                                class="btn btn-sm"
                                :class="u.est_premium ? 'btn-ghost' : 'btn-yellow'"
                            >
                                <span>{{ u.est_premium ? 'Retirer Premium' : 'Donner Premium' }}</span>
                            </button>

                            <button
                                v-if="!u.est_admin"
                                type="button"
                                @click="basculerQuarantaine(u)"
                                class="btn btn-sm"
                                :class="u.en_quarantaine ? 'btn-green' : 'btn-danger-soft'"
                            >
                                <span>{{ u.en_quarantaine ? 'Réhabiliter' : 'Quarantaine' }}</span>
                            </button>

                            <button
                                v-if="!u.est_admin"
                                type="button"
                                @click="supprimerCompteAdmin(u)"
                                class="btn btn-danger-soft btn-sm"
                                title="Supprimer définitivement le compte et ses fichiers associés"
                            >
                                <UiIcon name="trash" :size="13" />
                                <span>Supprimer</span>
                            </button>
                        </div>
                    </article>
                </div>

                <!-- PAGINATION MEMBRES -->
                <div v-if="totalPagesMembres > 1" class="admin-pager">
                    <button type="button" class="btn btn-ghost btn-sm" :disabled="pageMembres <= 1" @click="pageMembres--">
                        <UiIcon name="chevron-left" :size="14" />
                        <span>Précédent</span>
                    </button>
                    <span class="mono pager-label">Page {{ pageMembres }} / {{ totalPagesMembres }}</span>
                    <button type="button" class="btn btn-ghost btn-sm" :disabled="pageMembres >= totalPagesMembres" @click="pageMembres++">
                        <span>Suivant</span>
                        <UiIcon name="chevron-right" :size="14" />
                    </button>
                </div>
            </section>

            <!-- =========================================================
                 PÔLE 2 : MODÉRATION (SIGNALEMENTS + DEMANDES ARTISTE)
                 ========================================================= -->
            <section v-if="poleActif === 'moderation'" class="admin-section-stack">
                <div class="segmented-tabs">
                    <button type="button" class="seg-btn" :class="{ 'is-active': sousOngletModeration === 'signalements' }" @click="sousOngletModeration = 'signalements'">
                        <UiIcon name="flag" :size="14" />
                        <span>Signalements ({{ signalements.length }})</span>
                    </button>
                    <button type="button" class="seg-btn" :class="{ 'is-active': sousOngletModeration === 'artistes' }" @click="sousOngletModeration = 'artistes'">
                        <UiIcon name="badge-check" :size="14" />
                        <span>Demandes Artiste ({{ demandesArtistesEnAttente.length }})</span>
                    </button>
                </div>

                <!-- SOUS-ONGLET SIGNALEMENTS -->
                <div v-if="sousOngletModeration === 'signalements'" class="admin-section-card card card-yellow">
                    <div class="section-head-row">
                        <div>
                            <h2>Dossiers de signalements</h2>
                            <p>Ouvrez un dossier pour écouter les fichiers complets en mode fantôme et consulter l'archive du tchat.</p>
                        </div>
                    </div>

                    <div v-if="signalements.length === 0" class="empty-block">
                        Aucun signalement enregistré sur la plateforme.
                    </div>

                    <div v-else class="admin-table-wrap">
                        <table class="admin-table">
                            <thead>
                                <tr>
                                    <th>Origine</th>
                                    <th>Plaignant vs Mis en cause</th>
                                    <th>Motif</th>
                                    <th>Statut</th>
                                    <th class="col-right">Enquête</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="s in signalements" :key="s.id">
                                    <td data-label="Origine">
                                        <span class="mono" style="color: var(--accent-coral); font-weight: 700;">{{ s.reference }}</span>
                                        <span style="display: block; font-size: 0.74rem; color: var(--text-muted);">{{ s.date }}</span>
                                    </td>
                                    <td data-label="Participants" style="color: var(--text-primary);">
                                        <strong style="color: var(--accent-lagoon);">{{ s.plaignant }}</strong>
                                        <span style="color: var(--text-muted);"> signale </span>
                                        <strong style="color: var(--accent-danger);">{{ s.accuse }}</strong>
                                    </td>
                                    <td data-label="Motif" style="color: var(--text-secondary); font-size: 0.85rem;">{{ s.motif_libelle }}</td>
                                    <td data-label="Statut">
                                        <span v-if="s.statut === 'ouvert'" class="status-pill pill-danger">Ouvert</span>
                                        <span v-else-if="s.statut === 'sanctionne'" class="status-pill pill-green">Sanctionné</span>
                                        <span v-else class="status-pill pill-muted">Classé</span>
                                    </td>
                                    <td data-label="Enquête" class="col-right">
                                        <button type="button" @click="ouvrirDossierSignalement(s.id)" class="btn btn-yellow btn-sm">
                                            <UiIcon name="eye" :size="14" />
                                            <span>Inspecter</span>
                                        </button>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>

                <!-- SOUS-ONGLET DEMANDES ARTISTE -->
                <div v-else class="admin-section-card card card-yellow">
                    <div class="section-head-row">
                        <div>
                            <h2>Demandes de certification Artiste</h2>
                            <p>Vérifiez le lien réseau déclaré par le producteur ou chanteur avant de lui attribuer le badge officiel.</p>
                        </div>
                    </div>

                    <div v-if="demandesArtistesEnAttente.length === 0" class="empty-block">
                        Aucune demande de certification Artiste en attente.
                    </div>

                    <div v-else class="members-cards-list">
                        <article v-for="u in demandesArtistesEnAttente" :key="u.id" class="member-row-card">
                            <div class="member-identity">
                                <span class="member-avatar is-artist">{{ u.pseudo.slice(0, 1).toUpperCase() }}</span>
                                <div class="member-id-texts">
                                    <div class="member-name-line">
                                        <strong>{{ u.pseudo }}</strong>
                                        <span class="status-pill pill-gold">En attente</span>
                                    </div>
                                    <div class="member-email-line">
                                        <span>{{ u.email }}</span>
                                        <span class="dot-sep">·</span>
                                        <span>{{ u.nb_musiques }} son(s)</span>
                                    </div>
                                    <div v-if="sanitiserUrlExterne(u.lien_reseau_artiste, true)" class="member-network-link">
                                        <a
                                            :href="sanitiserUrlExterne(u.lien_reseau_artiste, true)"
                                            target="_blank"
                                            rel="noopener noreferrer"
                                        >
                                            Voir le profil réseau : {{ u.lien_reseau_artiste }}
                                        </a>
                                    </div>
                                </div>
                            </div>
                            <div class="member-actions">
                                <button type="button" @click="gererArtiste(u, 'valider')" class="btn btn-green btn-sm">
                                    <UiIcon name="badge-check" :size="14" />
                                    <span>Valider Artiste</span>
                                </button>
                                <button type="button" @click="gererArtiste(u, 'refuser')" class="btn btn-danger-soft btn-sm">
                                    <span>Refuser</span>
                                </button>
                            </div>
                        </article>
                    </div>
                </div>
            </section>

            <!-- =========================================================
                 PÔLE 3 : CATALOGUE & BOT SCANNER YOUTUBE
                 ========================================================= -->
            <section v-if="poleActif === 'catalogue'" class="admin-section-stack">
                <div class="segmented-tabs">
                    <button type="button" class="seg-btn" :class="{ 'is-active': sousOngletCatalogue === 'pistes' }" @click="sousOngletCatalogue = 'pistes'">
                        <UiIcon name="disc" :size="14" />
                        <span>Coffre-fort audio ({{ pistes.length }})</span>
                    </button>
                    <button type="button" class="seg-btn" :class="{ 'is-active': sousOngletCatalogue === 'youtube' }" @click="sousOngletCatalogue = 'youtube'">
                        <UiIcon name="youtube-play" :size="14" />
                        <span>Bot Scanner YouTube ({{ chainesYoutube.length }})</span>
                    </button>
                </div>

                <!-- SOUS-ONGLET COFFRE-FORT AUDIO -->
                <div v-if="sousOngletCatalogue === 'pistes'" class="admin-section-card card card-green">
                    <div class="section-head-row">
                        <div>
                            <h2>Coffre-fort audio ({{ pistesAdminFiltrees.length }})</h2>
                            <p>Chaque morceau unique est stocké une seule fois sur le serveur.</p>
                        </div>
                        <div class="search-field-box" style="max-width: 320px;">
                            <UiIcon name="search" :size="15" class="search-field-icon" />
                            <input
                                v-model="recherchePistesAdmin"
                                type="text"
                                placeholder="Rechercher un titre ou un DJ..."
                                class="search-field-input"
                            >
                        </div>
                    </div>

                    <div class="admin-table-wrap">
                        <table class="admin-table">
                            <thead>
                                <tr>
                                    <th>Fichier d'origine</th>
                                    <th>1er Uploadeur</th>
                                    <th>Possesseurs</th>
                                    <th class="col-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="p in pistesAdminPaginees" :key="p.id">
                                    <td data-label="Fichier" style="color: var(--text-primary); word-break: break-word; font-weight: 600;">
                                        <div style="display: flex; align-items: center; gap: 7px; flex-wrap: wrap;">
                                            <span>{{ p.nom_fichier }}</span>
                                            <CertifiedStamp :artiste="p.artiste_certifie_pseudo" compact />
                                            <span v-if="p.youtube_detecte" class="status-pill pill-danger">
                                                <UiIcon name="youtube-play" :size="11" />
                                                <span>Dispo YouTube</span>
                                            </span>
                                        </div>
                                        <div class="mono" style="color: var(--text-muted); font-size: 0.72rem; margin-top: 3px;">
                                            ID {{ p.hash_court }}... · {{ p.taille_mo }} Mo
                                        </div>
                                    </td>
                                    <td data-label="1er Uploadeur" style="color: var(--accent-lagoon); font-weight: 600;">{{ p.proprietaire }}</td>
                                    <td data-label="Possesseurs" style="color: var(--text-secondary); font-size: 0.83rem;">
                                        <strong style="color: var(--text-primary);">{{ p.nb_possesseurs }}</strong> DJ(s)
                                        <span style="display: block; font-size: 0.75rem; color: var(--text-muted);">{{ p.possesseurs }}</span>
                                    </td>
                                    <td data-label="Actions" class="col-right">
                                        <div class="admin-row-btns">
                                            <button type="button" @click="basculerStatutYoutubePiste(p.id, p.youtube_detecte)" class="btn btn-ghost btn-sm">
                                                <UiIcon name="youtube-play" :size="13" />
                                                <span>{{ p.youtube_detecte ? 'Retirer YT' : 'Signaler YT' }}</span>
                                            </button>
                                            <button type="button" @click="telechargerPisteAdmin(p)" class="btn btn-green btn-sm">
                                                <UiIcon name="download" :size="14" />
                                                <span>Télécharger</span>
                                            </button>
                                            <button type="button" @click="supprimerPiste(p)" class="btn btn-danger-soft btn-sm" title="Supprimer physiquement">
                                                <UiIcon name="trash" :size="14" />
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>

                    <div v-if="totalPagesPistesAdmin > 1" class="admin-pager">
                        <button type="button" class="btn btn-ghost btn-sm" :disabled="pagePistesAdmin <= 1" @click="pagePistesAdmin--">
                            <UiIcon name="chevron-left" :size="14" />
                            <span>Précédent</span>
                        </button>
                        <span class="mono pager-label">Page {{ pagePistesAdmin }} / {{ totalPagesPistesAdmin }}</span>
                        <button type="button" class="btn btn-ghost btn-sm" :disabled="pagePistesAdmin >= totalPagesPistesAdmin" @click="pagePistesAdmin++">
                            <span>Suivant</span>
                            <UiIcon name="chevron-right" :size="14" />
                        </button>
                    </div>
                </div>

                <!-- SOUS-ONGLET BOT SCANNER YOUTUBE -->
                <div v-else class="admin-section-stack">
                    <div class="admin-section-card card card-yellow">
                        <div class="section-head-row">
                            <div>
                                <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 6px;">
                                    <h2 style="margin: 0;">Bot Scanner YouTube</h2>
                                    <span class="status-pill pill-green">
                                        <UiIcon name="clock" :size="11" />
                                        <span>Veille auto toutes les {{ etatScannerYoutube.intervalle_minutes || 15 }} min</span>
                                    </span>
                                    <span v-if="etatScannerYoutube.dernier_scan" class="mono" style="font-size: 0.74rem; color: var(--text-muted);">
                                        Dernière vérif : {{ etatScannerYoutube.dernier_scan }}
                                    </span>
                                </div>
                                <p>
                                    Indexe les <strong>25 dernières vidéos</strong> de chaque chaîne surveillée pour détecter aussi les musiques ajoutées après coup, et vérifie les nouvelles sorties toutes les {{ etatScannerYoutube.intervalle_minutes || 15 }} minutes (exclusif Premium).
                                </p>
                            </div>
                            <button
                                type="button"
                                class="btn btn-primary btn-sm"
                                :disabled="isScanningYoutube || chainesYoutube.length === 0"
                                @click="lancerScanYoutubeMaintenant(false)"
                            >
                                <UiIcon name="refresh" :size="14" />
                                <span>{{ isScanningYoutube ? 'Analyse en cours...' : 'Scanner (25 vidéos + cache)' }}</span>
                            </button>
                        </div>

                        <form @submit.prevent="ajouterChaineSurveillee" class="yt-add-form">
                            <input
                                v-model="nomNouvelleChaine"
                                type="text"
                                placeholder="Nom (ex. Mooz Vibes, Polynesian Vibes)"
                                class="input-field"
                                required
                            >
                            <input
                                v-model="urlNouvelleChaine"
                                type="text"
                                placeholder="URL ou @handle (ex. https://www.youtube.com/@MoozVibes)"
                                class="input-field"
                                required
                            >
                            <button type="submit" class="btn btn-green" :disabled="isAddingChaine">
                                <UiIcon name="plus" :size="15" />
                                <span>Ajouter</span>
                            </button>
                        </form>

                        <div class="yt-test-row">
                            <input
                                v-model="urlVideoTest"
                                type="text"
                                placeholder="Tester directement une vidéo YouTube (youtube.com/watch?v=...)..."
                                class="input-field"
                                style="flex: 1; min-width: 220px;"
                            >
                            <button
                                type="button"
                                class="btn btn-ghost"
                                :disabled="isScanningYoutube || !urlVideoTest.trim()"
                                @click="lancerScanYoutubeMaintenant(true)"
                            >
                                <UiIcon name="radar" :size="15" />
                                <span>Analyser cette vidéo</span>
                            </button>
                        </div>
                    </div>

                    <!-- Chaînes surveillées -->
                    <div class="admin-section-card card card-green">
                        <h3 style="margin-bottom: 14px;">Chaînes sous surveillance ({{ chainesYoutube.length }})</h3>
                        <div v-if="chainesYoutube.length === 0" class="empty-block">
                            Aucune chaîne enregistrée. Ajoutez par exemple Mooz Vibes ou Polynesian Vibes ci-dessus.
                        </div>
                        <div v-else class="admin-table-wrap">
                            <table class="admin-table">
                                <thead>
                                    <tr>
                                        <th>Chaîne</th>
                                        <th>Bilan</th>
                                        <th>Statut</th>
                                        <th class="col-right">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr v-for="c in chainesYoutube" :key="c.id">
                                        <td data-label="Chaîne">
                                            <strong style="color: var(--text-primary); display: block;">{{ c.nom }}</strong>
                                            <a v-if="sanitiserUrlExterne(c.url_chaine)" :href="sanitiserUrlExterne(c.url_chaine)" target="_blank" rel="noopener noreferrer" class="mono" style="font-size: 0.74rem; color: var(--accent-lagoon); word-break: break-all;">
                                                {{ c.url_chaine }}
                                            </a>
                                        </td>
                                        <td data-label="Bilan" style="font-size: 0.82rem; color: var(--text-secondary);">
                                            <span>{{ c.nb_videos_scannees }} vidéo(s) · <strong style="color: var(--accent-coral);">{{ c.nb_exclus_detectees }}</strong> ex-exclu(s)</span>
                                            <span v-if="c.derniere_verification" class="mono" style="display: block; font-size: 0.72rem; color: var(--text-muted);">
                                                Dernier scan : {{ c.derniere_verification }}
                                            </span>
                                            <span v-if="c.derniere_erreur" style="display: block; font-size: 0.73rem; color: var(--accent-danger);">
                                                {{ c.derniere_erreur }}
                                            </span>
                                        </td>
                                        <td data-label="Statut">
                                            <span v-if="c.active" class="status-pill pill-green">Active</span>
                                            <span v-else class="status-pill pill-muted">En pause</span>
                                        </td>
                                        <td data-label="Actions" class="col-right">
                                            <div class="admin-row-btns">
                                                <button type="button" @click="basculerChaineActive(c)" class="btn btn-ghost btn-sm">
                                                    {{ c.active ? 'Mettre en pause' : 'Réactiver' }}
                                                </button>
                                                <button type="button" @click="supprimerChaineSurveillee(c)" class="btn btn-danger-soft btn-sm">
                                                    <UiIcon name="trash" :size="14" />
                                                </button>
                                            </div>
                                        </td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>
                    </div>

                    <!-- Ex-exclus détectées -->
                    <div class="admin-section-card card card-yellow">
                        <h3 style="margin-bottom: 14px;">Morceaux du coffre détectés sur YouTube ({{ exclusYoutubeDetectees.length }})</h3>
                        <div v-if="exclusYoutubeDetectees.length === 0" class="empty-block">
                            Aucune ex-exclu YouTube détectée dans le coffre actuellement.
                        </div>
                        <div v-else class="admin-table-wrap">
                            <table class="admin-table">
                                <thead>
                                    <tr>
                                        <th>Morceau sur TrackDeck</th>
                                        <th>Sortie YouTube correspondante</th>
                                        <th class="col-right">Action</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr v-for="ex in exclusYoutubeDetectees" :key="ex.fichier_id">
                                        <td data-label="Fichier coffre" style="color: var(--text-primary); font-weight: 600; word-break: break-word;">
                                            {{ ex.nom_fichier }}
                                        </td>
                                        <td data-label="Sortie YouTube" style="font-size: 0.83rem;">
                                            <a v-if="sanitiserUrlExterne(ex.youtube_url)" :href="sanitiserUrlExterne(ex.youtube_url)" target="_blank" rel="noopener noreferrer" style="color: var(--accent-coral); font-weight: 700;">
                                                {{ ex.youtube_titre }}
                                            </a>
                                            <span v-else style="color: var(--accent-coral); font-weight: 600;">{{ ex.youtube_titre }}</span>
                                            <span style="display: block; font-size: 0.74rem; color: var(--text-muted);">
                                                {{ ex.youtube_chaine_nom }} <template v-if="ex.date_detection">· {{ ex.date_detection }}</template>
                                            </span>
                                        </td>
                                        <td data-label="Action" class="col-right">
                                            <button type="button" @click="basculerStatutYoutubePiste(ex.fichier_id, true)" class="btn btn-ghost btn-sm">
                                                Retirer le marquage
                                            </button>
                                        </td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </section>

            <!-- =========================================================
                 PÔLE 4 : ACTIVITÉ (SALLES, RECHERCHES & TRANSFERTS)
                 ========================================================= -->
            <section v-if="poleActif === 'activite'" class="admin-section-stack">
                <div class="activity-top-bar">
                    <div class="segmented-tabs">
                        <button type="button" class="seg-btn" :class="{ 'is-active': sousOngletActivite === 'echanges' }" @click="sousOngletActivite = 'echanges'">
                            <UiIcon name="exchange" :size="14" />
                            <span>Salles ({{ echanges.length }})</span>
                        </button>
                        <button type="button" class="seg-btn" :class="{ 'is-active': sousOngletActivite === 'recherches' }" @click="sousOngletActivite = 'recherches'">
                            <UiIcon name="radar" :size="14" />
                            <span>Recherches ({{ recherches.length }})</span>
                        </button>
                        <button type="button" class="seg-btn" :class="{ 'is-active': sousOngletActivite === 'transferts' }" @click="sousOngletActivite = 'transferts'">
                            <UiIcon name="upload" :size="14" />
                            <span>Transferts ({{ transferts.length }})</span>
                        </button>
                    </div>

                    <div class="search-field-box" style="max-width: 290px;">
                        <UiIcon name="search" :size="15" class="search-field-icon" />
                        <input
                            v-model="rechercheActivite"
                            type="text"
                            placeholder="Filtrer par code, titre ou DJ..."
                            class="search-field-input"
                        >
                    </div>
                </div>

                <!-- SALLES D'ÉCHANGE -->
                <div v-if="sousOngletActivite === 'echanges'" class="admin-section-card card card-green">
                    <h3 style="margin-bottom: 16px;">Salles d'échange ({{ echangesFiltres.length }})</h3>
                    <div v-if="echangesFiltres.length === 0" class="empty-block">Aucune salle trouvée.</div>
                    <div v-else class="admin-table-wrap">
                        <table class="admin-table">
                            <thead>
                                <tr>
                                    <th>Salle / Code</th>
                                    <th>Participants</th>
                                    <th>Statut</th>
                                    <th class="col-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="e in echangesFiltres" :key="e.id">
                                    <td data-label="Salle / Code">
                                        <div v-if="e.nom" style="color: var(--text-primary); font-weight: 600; margin-bottom: 2px;">{{ e.nom }}</div>
                                        <span class="mono" style="color: var(--accent-coral); font-weight: 700;">{{ e.code }}</span>
                                    </td>
                                    <td data-label="Participants" style="color: var(--text-primary);">{{ e.createur }} <span style="color: var(--text-muted);">vs</span> {{ e.invite }}</td>
                                    <td data-label="Statut">
                                        <span v-if="e.statut === 'termine'" class="status-pill pill-green">Terminé</span>
                                        <span v-else-if="e.statut === 'annule'" class="status-pill pill-muted">Annulé</span>
                                        <span v-else class="status-pill pill-gold">En cours</span>
                                    </td>
                                    <td data-label="Actions" class="col-right">
                                        <div class="admin-row-btns">
                                            <button type="button" @click="router.push(`/e/${e.code}`)" class="btn btn-ghost btn-sm">Ouvrir</button>
                                            <button type="button" @click="supprimerEchange(e)" class="btn btn-danger-soft btn-sm">
                                                <UiIcon name="trash" :size="14" />
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>

                <!-- RECHERCHES MUSICALES -->
                <div v-else-if="sousOngletActivite === 'recherches'" class="admin-section-card card card-yellow">
                    <h3 style="margin-bottom: 16px;">Recherches musicales ({{ recherchesFiltrees.length }})</h3>
                    <div v-if="recherchesFiltrees.length === 0" class="empty-block">Aucune recherche trouvée.</div>
                    <div v-else class="admin-table-wrap">
                        <table class="admin-table">
                            <thead>
                                <tr>
                                    <th>Titre recherché</th>
                                    <th>Demandeur</th>
                                    <th>Mode</th>
                                    <th>Statut</th>
                                    <th class="col-right">Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="r in recherchesFiltrees" :key="r.id">
                                    <td data-label="Titre" style="color: var(--text-primary); font-weight: 600;">{{ r.titre_recherche }}</td>
                                    <td data-label="Demandeur" style="color: var(--accent-coral); font-weight: 600;">{{ r.createur }}</td>
                                    <td data-label="Mode">
                                        <span v-if="r.verification_auto" class="status-pill pill-green">Auto TikTok</span>
                                        <span v-else class="status-pill pill-muted">Manuel 20s</span>
                                    </td>
                                    <td data-label="Statut">
                                        <span v-if="r.statut === 'terminee'" class="status-pill pill-green">Terminée</span>
                                        <span v-else class="status-pill pill-gold">Active</span>
                                    </td>
                                    <td data-label="Action" class="col-right">
                                        <button type="button" @click="supprimerRechercheAdmin(r)" class="btn btn-danger-soft btn-sm">
                                            <UiIcon name="trash" :size="14" />
                                        </button>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>

                <!-- TRANSFERTS DIRECTS -->
                <div v-else class="admin-section-card card card-yellow">
                    <h3 style="margin-bottom: 16px;">Transferts directs ({{ transfertsFiltres.length }})</h3>
                    <div v-if="transfertsFiltres.length === 0" class="empty-block">Aucun lien de transfert trouvé.</div>
                    <div v-else class="admin-table-wrap">
                        <table class="admin-table">
                            <thead>
                                <tr>
                                    <th>Code</th>
                                    <th>Fichier</th>
                                    <th>Créateur</th>
                                    <th>Téléch.</th>
                                    <th class="col-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="t in transfertsFiltres" :key="t.id">
                                    <td data-label="Code">
                                        <span class="mono" style="color: var(--accent-lagoon); font-weight: 700;">{{ t.code }}</span>
                                        <span v-if="t.est_expire" class="status-pill pill-danger" style="margin-left: 6px;">Expiré</span>
                                    </td>
                                    <td data-label="Fichier" style="color: var(--text-primary); word-break: break-word;">{{ t.nom_fichier }}</td>
                                    <td data-label="Créateur" style="color: var(--text-secondary);">{{ t.createur }}</td>
                                    <td data-label="Téléchargements" style="color: var(--text-primary); font-weight: 700;">
                                        {{ t.telechargements }}<template v-if="t.max_telechargements"> / {{ t.max_telechargements }}</template>
                                    </td>
                                    <td data-label="Actions" class="col-right">
                                        <div class="admin-row-btns">
                                            <button type="button" @click="router.push(`/t/${t.code}`)" class="btn btn-ghost btn-sm">Ouvrir</button>
                                            <button type="button" @click="supprimerTransfert(t)" class="btn btn-danger-soft btn-sm">
                                                <UiIcon name="trash" :size="14" />
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </section>
        </main>

        <!-- MODALE D'ENQUÊTE SIGNALEMENT (ÉCOUTE 100 % FANTÔME + ARCHIVE TCHAT + SANCTION 1 CLIC) -->
        <div
            v-if="dossierActif || isLoadingDossier"
            @click="dossierActif = null; isLoadingDossier = false"
            class="modal-overlay"
            style="display: flex; align-items: center; justify-content: center;"
        >
            <div @click.stop class="card card-yellow" style="max-width: 780px; width: 100%; max-height: 90dvh; overflow-y: auto; padding: 28px;">
                <div v-if="isLoadingDossier" style="text-align: center; padding: 40px; color: var(--text-muted);">
                    Ouverture du dossier d'enquête...
                </div>

                <template v-else-if="dossierActif">
                    <div style="display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 18px;">
                        <div>
                            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 4px;">
                                <span class="status-pill pill-danger">Dossier #{{ dossierActif.id }}</span>
                                <span class="mono" style="font-size: 0.76rem; color: var(--text-muted);">{{ dossierActif.date }}</span>
                            </div>
                            <h2 style="font-size: 1.25rem; margin: 0;">{{ dossierActif.motif_libelle }}</h2>
                        </div>
                        <button type="button" class="btn btn-ghost btn-sm" @click="dossierActif = null">
                            <UiIcon name="x" :size="16" />
                        </button>
                    </div>

                    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 18px;">
                        <div style="background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); border-radius: 13px; padding: 14px;">
                            <span style="font-size: 0.74rem; color: var(--text-secondary); text-transform: uppercase; font-weight: 700;">Plaignant</span>
                            <div style="color: var(--accent-lagoon-ink); font-weight: 800; font-size: 1.05rem; margin-top: 4px;">{{ dossierActif.plaignant.pseudo }}</div>
                            <div style="color: var(--text-secondary); font-size: 0.78rem;">{{ dossierActif.plaignant.email }}</div>
                        </div>

                        <div style="background: var(--accent-danger-soft); border: 1px solid var(--accent-danger-border); border-radius: 13px; padding: 14px;">
                            <div style="display: flex; align-items: center; justify-content: space-between;">
                                <span style="font-size: 0.74rem; color: var(--accent-danger-ink); text-transform: uppercase; font-weight: 700;">Mis en cause</span>
                                <span v-if="dossierActif.accuse.en_quarantaine" class="status-pill pill-danger">Déjà banni</span>
                            </div>
                            <div style="color: var(--accent-danger-ink); font-weight: 800; font-size: 1.05rem; margin-top: 4px;">{{ dossierActif.accuse.pseudo }}</div>
                            <div style="color: var(--accent-danger-ink); font-size: 0.78rem;">{{ dossierActif.accuse.email }}</div>
                        </div>
                    </div>

                    <div v-if="dossierActif.details" style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 13px; padding: 14px 16px; margin-bottom: 18px;">
                        <div style="font-size: 0.76rem; color: var(--accent-coral); font-weight: 700; margin-bottom: 4px;">Déclaration du plaignant :</div>
                        <p style="color: var(--text-primary); font-size: 0.88rem; margin: 0; white-space: pre-line;">{{ dossierActif.details }}</p>
                    </div>

                    <!-- ÉCOUTE COMPLÈTE 100 % FANTÔME -->
                    <div style="margin-bottom: 20px;">
                        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 10px;">
                            <UiIcon name="waveform" :size="16" style="color: var(--accent-lagoon);" />
                            <strong style="color: var(--text-primary); font-size: 0.94rem;">Écoute intégrale Admin (100 % fantôme)</strong>
                        </div>

                        <div style="display: flex; flex-direction: column; gap: 12px;">
                            <div style="background: var(--bg-danger-tint); border: 1px solid var(--accent-danger-border); border-radius: 13px; padding: 14px 16px;">
                                <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-bottom: 8px;">
                                    <span style="font-size: 0.81rem; color: var(--accent-danger-ink); font-weight: 700;">
                                        1. Fichier suspect envoyé par {{ dossierActif.accuse.pseudo }} :
                                    </span>
                                    <CertifiedStamp v-if="dossierActif.piste_suspecte_recue?.artiste_certifie_pseudo" :artiste="dossierActif.piste_suspecte_recue.artiste_certifie_pseudo" compact />
                                </div>
                                <template v-if="dossierActif.piste_suspecte_recue && dossierActif.piste_suspecte_recue.disponible">
                                    <div style="color: var(--text-primary); font-weight: 600; font-size: 0.9rem; margin-bottom: 8px;">
                                        {{ dossierActif.piste_suspecte_recue.nom_fichier }} ({{ dossierActif.piste_suspecte_recue.taille_mo }} Mo)
                                    </div>
                                    <audio
                                        v-if="dossierActif.piste_suspecte_recue.media_token"
                                        controls
                                        controlslist="nodownload"
                                        :src="`/api/admin/pistes/${dossierActif.piste_suspecte_recue.id}/ecouter-complet?mt=${encodeURIComponent(dossierActif.piste_suspecte_recue.media_token)}`"
                                        @loadedmetadata="reglerVolumeAdmin"
                                        style="width: 100%; height: 38px;"
                                    ></audio>
                                </template>
                                <div v-else style="color: var(--text-muted); font-size: 0.84rem;">Aucune piste déposée ou fichier purgé.</div>
                            </div>

                            <div style="background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); border-radius: 13px; padding: 14px 16px;">
                                <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-bottom: 8px;">
                                    <span style="font-size: 0.81rem; color: var(--accent-lagoon-ink); font-weight: 700;">
                                        2. Fichier de {{ dossierActif.plaignant.pseudo }} récupéré par {{ dossierActif.accuse.pseudo }} :
                                    </span>
                                    <span v-if="dossierActif.piste_victime_obtenue?.encore_dans_biblio_accuse" class="status-pill pill-gold">
                                        Présent dans la biblio de {{ dossierActif.accuse.pseudo }}
                                    </span>
                                    <span v-else class="status-pill pill-muted">Retiré de sa bibliothèque</span>
                                </div>
                                <template v-if="dossierActif.piste_victime_obtenue && dossierActif.piste_victime_obtenue.disponible">
                                    <div style="color: var(--text-primary); font-weight: 600; font-size: 0.9rem; margin-bottom: 8px;">
                                        {{ dossierActif.piste_victime_obtenue.nom_fichier }} ({{ dossierActif.piste_victime_obtenue.taille_mo }} Mo)
                                    </div>
                                    <audio
                                        v-if="dossierActif.piste_victime_obtenue.media_token"
                                        controls
                                        controlslist="nodownload"
                                        :src="`/api/admin/pistes/${dossierActif.piste_victime_obtenue.id}/ecouter-complet?mt=${encodeURIComponent(dossierActif.piste_victime_obtenue.media_token)}`"
                                        @loadedmetadata="reglerVolumeAdmin"
                                        style="width: 100%; height: 38px;"
                                    ></audio>
                                </template>
                                <div v-else style="color: var(--text-muted); font-size: 0.84rem;">Aucun fichier transmis.</div>
                            </div>
                        </div>
                    </div>

                    <!-- ARCHIVE DU TCHAT DE LA SALLE -->
                    <div v-if="dossierActif.messages_archives && dossierActif.messages_archives.length > 0" style="margin-bottom: 20px;">
                        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 10px;">
                            <UiIcon name="message-square" :size="16" style="color: var(--accent-coral);" />
                            <strong style="color: var(--text-primary); font-size: 0.94rem;">Archive du tchat de la salle</strong>
                        </div>
                        <div style="max-height: 210px; overflow-y: auto; background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 13px; padding: 12px; display: flex; flex-direction: column; gap: 8px;">
                            <div v-for="m in dossierActif.messages_archives" :key="m.id" style="font-size: 0.82rem; line-height: 1.45;">
                                <span class="mono" style="font-size: 0.7rem; color: var(--text-muted); margin-right: 6px;">{{ m.horodatage }}</span>
                                <strong :style="{ color: m.est_accuse ? 'var(--accent-danger)' : (m.type_message === 'systeme' ? 'var(--text-secondary)' : 'var(--accent-lagoon)') }">
                                    {{ m.auteur_pseudo }} :
                                </strong>
                                <span style="color: var(--text-primary); margin-left: 4px;">{{ m.contenu }}</span>
                            </div>
                        </div>
                    </div>

                    <!-- DÉCISION ADMIN -->
                    <div style="border-top: 1px solid var(--border-subtle); padding-top: 16px;">
                        <input
                            v-model="noteAdminDossier"
                            type="text"
                            maxlength="400"
                            placeholder="Note interne d'administration (optionnel)"
                            class="input-field yellow-focus"
                            style="margin-bottom: 14px;"
                        >
                        <div style="display: flex; gap: 10px; justify-content: flex-end; flex-wrap: wrap;">
                            <button
                                v-if="dossierActif.statut !== 'classe'"
                                type="button"
                                @click="classerSansSuite"
                                class="btn btn-ghost"
                                :disabled="isProcessingDecision"
                            >
                                <span>Classer sans suite</span>
                            </button>
                            <button
                                type="button"
                                @click="appliquerSanctionArnaque"
                                class="btn btn-yellow"
                                style="background: var(--accent-danger) !important; color: #FFFFFF !important;"
                                :disabled="isProcessingDecision"
                            >
                                <UiIcon name="shield" :size="16" />
                                <span>Retirer la piste volée &amp; bannir {{ dossierActif.accuse.pseudo }}</span>
                            </button>
                        </div>
                    </div>
                </template>
            </div>
        </div>
    </div>
</template>

<style scoped>
.admin-cockpit {
    max-width: 1120px;
}

.admin-hero-head {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 24px;
}

.admin-hero-head h1 {
    font-size: clamp(1.7rem, 3.4vw, 2.3rem);
    margin: 0 0 6px 0;
    color: var(--text-primary);
}

.admin-hero-head p {
    margin: 0;
    color: var(--text-secondary);
    font-size: 0.92rem;
}

.admin-main-stack {
    display: flex;
    flex-direction: column;
    gap: 22px;
}

/* 4 CARTES KPI */
.kpi-grid-4 {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
}

.kpi-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 18px;
    padding: 18px 20px;
    text-align: left;
    font-family: inherit;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 6px;
    transition: border-color 0.16s ease, transform 0.14s ease;
}

.kpi-card:hover {
    border-color: var(--border-strong);
    transform: translateY(-1px);
}

.kpi-card.is-focus {
    border-color: var(--accent-coral);
    box-shadow: 0 4px 16px rgba(240, 78, 47, 0.1);
}

.kpi-card.has-alert {
    border-color: var(--accent-danger-border);
    background: var(--bg-danger-tint);
}

.kpi-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}

.admin-premium-switch-card {
    padding: 20px 24px;
}

.admin-premium-switch-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
    flex-wrap: wrap;
}

.kpi-label {
    font-size: 0.79rem;
    font-weight: 700;
    color: var(--text-secondary);
}

.kpi-icon {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.kpi-lagoon {
    background: var(--accent-lagoon-soft);
    color: var(--accent-lagoon);
}

.kpi-sun {
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.kpi-danger {
    background: var(--accent-danger-soft);
    color: var(--accent-danger);
}

.kpi-value {
    font-family: 'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif;
    font-size: 1.9rem;
    font-weight: 800;
    color: var(--text-primary);
    line-height: 1.1;
}

.kpi-sub {
    font-size: 0.76rem;
    color: var(--text-muted);
}

/* 4 PÔLES PRINCIPAUX */
.admin-pillars-nav {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
    background: var(--bg-surface-elevated);
    padding: 6px;
    border-radius: 16px;
    border: 1px solid var(--border-subtle);
}

.pillar-btn {
    border: 1px solid transparent;
    background: transparent;
    color: var(--text-secondary);
    font-family: inherit;
    font-size: 0.88rem;
    font-weight: 700;
    padding: 12px 14px;
    border-radius: 12px;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    transition: all 0.16s ease;
}

.pillar-btn:hover {
    color: var(--text-primary);
    background: rgba(255, 255, 255, 0.55);
}

.pillar-btn.is-active {
    background: var(--accent-coral);
    color: #FFFFFF;
}

.pillar-count {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.74rem;
    padding: 2px 7px;
    border-radius: 999px;
    background: rgba(23, 21, 18, 0.08);
}

.pillar-btn.is-active .pillar-count {
    background: rgba(255, 255, 255, 0.22);
}

.pillar-badge-alert {
    min-width: 20px;
    height: 20px;
    padding: 0 6px;
    border-radius: 999px;
    background: var(--accent-danger);
    color: #FFFFFF;
    font-size: 0.72rem;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.admin-section-stack {
    display: flex;
    flex-direction: column;
    gap: 18px;
}

.admin-section-card {
    padding: 26px;
}

.section-head-row {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 18px;
}

.section-head-row h2 {
    font-size: 1.22rem;
    margin: 0 0 4px 0;
    color: var(--text-primary);
}

.section-head-row p {
    margin: 0;
    font-size: 0.86rem;
    color: var(--text-secondary);
}

/* TOOLBAR RECHERCHE & TRI MEMBRES */
.members-toolbar {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 14px;
}

.search-field-box {
    flex: 1;
    min-width: 230px;
    display: flex;
    align-items: center;
    gap: 9px;
    background: var(--bg-input);
    border: 1px solid var(--border-subtle);
    border-radius: 13px;
    padding: 0 12px;
    min-height: 44px;
}

.search-field-box:focus-within {
    border-color: var(--accent-coral);
    background: var(--bg-surface);
}

.search-field-icon {
    color: var(--text-muted);
    flex-shrink: 0;
}

.search-field-input {
    flex: 1;
    min-width: 0;
    background: transparent;
    border: none;
    color: var(--text-primary);
    outline: none;
    padding: 10px 0;
}

.search-field-clear {
    background: none;
    border: none;
    color: var(--text-secondary);
    cursor: pointer;
    padding: 4px;
}

.sort-select-wrap {
    display: flex;
    align-items: center;
    gap: 8px;
}

.sort-label {
    font-size: 0.8rem;
    font-weight: 700;
    color: var(--text-secondary);
    white-space: nowrap;
}

.sort-select {
    width: auto;
    min-width: 225px;
    min-height: 44px;
    padding: 9px 34px 9px 12px;
    font-size: 0.84rem !important;
}

.filter-chips-row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 18px;
}

.chip-filter {
    padding: 7px 14px;
    border-radius: 999px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-secondary);
    font-family: inherit;
    font-size: 0.8rem;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.14s ease;
}

.chip-filter:hover {
    color: var(--text-primary);
    border-color: var(--border-strong);
}

.chip-filter.is-active {
    background: var(--accent-lagoon-soft);
    border-color: var(--accent-lagoon);
    color: var(--accent-lagoon-ink);
}

/* CARTES MEMBRES AÉRÉES */
.members-cards-list {
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.member-row-card {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    padding: 16px 18px;
    border-radius: 16px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    transition: border-color 0.15s ease;
}

.member-row-card:hover {
    border-color: var(--border-strong);
}

.member-row-card.is-banned {
    border-color: var(--accent-danger-border);
    background: var(--bg-danger-tint);
}

.member-identity {
    display: flex;
    align-items: center;
    gap: 13px;
    min-width: 240px;
    flex: 1.4;
}

.member-avatar {
    width: 42px;
    height: 42px;
    border-radius: 50%;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    font-weight: 800;
    font-size: 0.96rem;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.member-avatar.is-artist {
    background: var(--accent-coral);
    border-color: transparent;
    color: #FFFFFF;
}

.member-avatar.is-admin {
    background: var(--accent-lagoon);
    border-color: transparent;
    color: #FFFFFF;
}

.member-id-texts {
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 4px;
}

.member-name-line {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    color: var(--text-primary);
    font-size: 0.96rem;
}

.member-email-line {
    font-size: 0.78rem;
    color: var(--text-secondary);
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    word-break: break-all;
}

.dot-sep {
    color: var(--border-strong);
}

.member-network-link a {
    font-size: 0.78rem;
    color: var(--accent-coral);
    font-weight: 600;
    text-decoration: underline;
    word-break: break-all;
}

.member-metrics {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
}

.metric-pill {
    min-width: 68px;
    padding: 7px 10px;
    border-radius: 11px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    text-align: center;
    display: flex;
    flex-direction: column;
}

.metric-num {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.92rem;
    font-weight: 700;
    color: var(--text-primary);
}

.metric-lbl {
    font-size: 0.68rem;
    color: var(--text-muted);
}

.member-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    justify-content: flex-end;
}

.btn-sm {
    min-height: 36px !important;
    padding: 7px 12px !important;
    font-size: 0.79rem !important;
}

.empty-block {
    padding: 36px 16px;
    text-align: center;
    color: var(--text-muted);
    font-size: 0.89rem;
}

.admin-pager {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-top: 18px;
    padding-top: 14px;
    border-top: 1px solid var(--border-subtle);
}

.pager-label {
    font-size: 0.8rem;
    color: var(--text-secondary);
}

/* YOUTUBE FORMS */
.yt-add-form {
    display: grid;
    grid-template-columns: minmax(180px, 1fr) minmax(240px, 1.5fr) auto;
    gap: 10px;
    align-items: center;
    background: var(--bg-deep);
    padding: 14px;
    border-radius: 15px;
    border: 1px solid var(--border-subtle);
}

.yt-test-row {
    margin-top: 12px;
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
}

.activity-top-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
}

@media (max-width: 900px) {
    .kpi-grid-4 {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .admin-pillars-nav {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}

@media (max-width: 720px) {
    .admin-section-card {
        padding: 18px 15px;
    }

    .yt-add-form {
        grid-template-columns: 1fr;
    }

    .sort-select-wrap {
        width: 100%;
    }

    .sort-select {
        flex: 1;
        min-width: 0;
    }

    .member-row-card {
        flex-direction: column;
        align-items: stretch;
        gap: 12px;
    }

    .member-metrics {
        justify-content: space-between;
    }

    .metric-pill {
        flex: 1;
    }

    .member-actions {
        justify-content: flex-start;
    }
}
</style>
