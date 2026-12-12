<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { uploadAudioWithProgress, validerFichierAudio, MAX_UPLOAD_MB } from '../utils/upload'
import { usePlayerStore, nettoyerTitrePiste } from '../stores/player'
import { sanitiserUrlExterne } from '../utils/safeUrl'
import { showToast, askConfirm } from '../utils/toast'
import { premiumVisiblePourMoi } from '../utils/siteConfig'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'
import PremiumGateCard from '../components/PremiumGateCard.vue'
import PlayerPanel from '../components/PlayerPanel.vue'

const route = useRoute()
const router = useRouter()
const player = usePlayerStore()
const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const token = localStorage.getItem('token')

const pistes = ref([])
const dossiers = ref([])
const dossierSelectionneId = ref(null)

const bibliothequePublique = ref(true)
const estPremium = ref(false)
const estArtiste = ref(false)
const showUploadDrawer = ref(false)
const showPremiumCatalogueModal = ref(false)

// Modales de gestion 100 % manuelle des dossiers
const showDossierEditorModal = ref(false)
const modeDossierEditor = ref('creer') // 'creer' | 'renommer'
const nomDossierForm = ref('')
const isSavingDossier = ref(false)

// Modale d'affectation multi-dossiers d'une piste
const pisteEnRangement = ref(null)
const dossiersCochesIds = ref([])
const nouveauDossierRapideNom = ref('')
const isSavingRangement = ref(false)

// Tiroir d'actions façon Spotify (···) sur une piste
const pisteMenuOuvert = ref(null)

const ouvrirMenuPiste = (piste) => {
    pisteMenuOuvert.value = piste
}

const fermerMenuPiste = () => {
    pisteMenuOuvert.value = null
}

const libelleVisibiliteCourt = (vis) => {
    if (vis === 'cachee') return 'Privée'
    if (vis === 'visible_non_echangeable') return 'Visible seule'
    return 'Publique'
}

// Nettoyage global ex-exclus YouTube (Premium) — bandeau fermable mémorisé dans localStorage
const isCleaningYoutube = ref(false)
const YT_BANNER_DISMISSED_KEY = 'td_yt_banner_dismissed_ids'
const ytDismissedSignature = ref(localStorage.getItem(YT_BANNER_DISMISSED_KEY) || '')

const ytSignatureCourante = computed(() => {
    if (!estPremium.value) return ''
    return pistes.value
        .filter(p => p.youtubeDetecte)
        .map(p => p.id)
        .sort((a, b) => a - b)
        .join(',')
})

const afficherBandeauYoutube = computed(() => {
    if (!estPremium.value || nbExExclusYoutube.value === 0) return false
    return ytDismissedSignature.value !== ytSignatureCourante.value
})

const fermerBandeauYoutube = () => {
    ytDismissedSignature.value = ytSignatureCourante.value
    try {
        localStorage.setItem(YT_BANNER_DISMISSED_KEY, ytSignatureCourante.value)
    } catch (e) {
        // Ignoré si stockage indisponible
    }
}

// Recherche instantanée, filtre de confidentialité et pagination fluide
const rechercheBiblio = ref('')
const filtreVisibilite = ref('toutes') // 'toutes' | 'publiques' | 'privees' | 'youtube'
const pageCourante = ref(1)
const pistesParPage = ref(15)
const listeTopRef = ref(null)

const normaliserTexte = (str) => {
    return String(str || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
}

const mapNomsDossiers = computed(() => {
    const m = new Map()
    for (const d of dossiers.value) {
        m.set(d.id, d.nom)
    }
    return m
})

const dossierActifObjet = computed(() => {
    if (dossierSelectionneId.value === null) return null
    return dossiers.value.find(d => d.id === dossierSelectionneId.value) || null
})

// Comptage live exact par dossier à partir des pistes de la bibliothèque
const compteurPistesParDossier = computed(() => {
    const counts = new Map()
    for (const d of dossiers.value) counts.set(d.id, 0)
    for (const p of pistes.value) {
        for (const did of (p.dossiersIds || [])) {
            if (counts.has(did)) {
                counts.set(did, counts.get(did) + 1)
            }
        }
    }
    return counts
})

const nbPubliques = computed(() => pistes.value.filter(p => p.visibilite !== 'cachee').length)
const nbPrivees = computed(() => pistes.value.filter(p => p.visibilite === 'cachee').length)
const nbExExclusYoutube = computed(() => {
    if (!estPremium.value || !premiumVisiblePourMoi.value) return 0
    return pistes.value.filter(p => p.youtubeDetecte).length
})

const pistesFiltrees = computed(() => {
    let liste = pistes.value

    if (dossierSelectionneId.value !== null) {
        liste = liste.filter(p => (p.dossiersIds || []).includes(dossierSelectionneId.value))
    }

    if (filtreVisibilite.value === 'publiques') {
        liste = liste.filter(p => p.visibilite !== 'cachee')
    } else if (filtreVisibilite.value === 'privees') {
        liste = liste.filter(p => p.visibilite === 'cachee')
    } else if (filtreVisibilite.value === 'youtube' && estPremium.value) {
        liste = liste.filter(p => p.youtubeDetecte)
    }

    const q = normaliserTexte(rechercheBiblio.value.trim())
    if (q) {
        liste = liste.filter(p =>
            normaliserTexte(p.nom).includes(q) ||
            normaliserTexte(p.artisteCertifie).includes(q)
        )
    }
    return liste
})

const totalPages = computed(() => {
    return Math.max(1, Math.ceil(pistesFiltrees.value.length / pistesParPage.value))
})

const pistesPaginees = computed(() => {
    const debut = (pageCourante.value - 1) * pistesParPage.value
    return pistesFiltrees.value.slice(debut, debut + pistesParPage.value)
})

const plageAffichage = computed(() => {
    const total = pistesFiltrees.value.length
    if (total === 0) return '0 titre'
    const debut = (pageCourante.value - 1) * pistesParPage.value + 1
    const fin = Math.min(total, debut + pistesParPage.value - 1)
    return `${debut}–${fin} sur ${total}`
})

const numerosPagesVisibles = computed(() => {
    const total = totalPages.value
    const cur = pageCourante.value
    if (total <= 7) {
        return Array.from({ length: total }, (_, i) => i + 1)
    }
    const pages = [1]
    if (cur > 3) pages.push('...')
    const start = Math.max(2, cur - 1)
    const end = Math.min(total - 1, cur + 1)
    for (let i = start; i <= end; i++) {
        pages.push(i)
    }
    if (cur < total - 2) pages.push('...')
    pages.push(total)
    return pages
})

const allerAPage = (num) => {
    if (num < 1 || num > totalPages.value || num === pageCourante.value) return
    pageCourante.value = num
    if (listeTopRef.value) {
        listeTopRef.value.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
}

watch([rechercheBiblio, filtreVisibilite, pistesParPage, dossierSelectionneId], () => {
    pageCourante.value = 1
})

watch(() => pistesFiltrees.value.length, () => {
    if (pageCourante.value > totalPages.value) {
        pageCourante.value = totalPages.value
    }
})

// File d'attente d'import multiple en lot (10, 20, 30+ musiques d'un coup)
const fileAttente = ref([])
const isBatchRunning = ref(false)
const nbImporteesCompteur = ref(0)
const totalEnvoiLot = ref(0)
const indexEnCours = ref(0)
const currentFilePercent = ref(0)
const currentFileDetail = ref('')
const bilanImport = ref(null)
const isDragging = ref(false)
let prochainUid = 1

const isLoading = ref(true)

const fichiersValidesEnAttente = computed(() => {
    return fileAttente.value.filter(item => !item.erreurValidation)
})

const tailleTotaleAttenteMo = computed(() => {
    const total = fileAttente.value.reduce((acc, item) => acc + (item.tailleMo || 0), 0)
    return total.toFixed(1)
})

const pourcentageGlobalLot = computed(() => {
    if (!totalEnvoiLot.value) return 0
    const avancement = ((indexEnCours.value + (currentFilePercent.value / 100)) / totalEnvoiLot.value) * 100
    return Math.min(100, Math.round(avancement))
})

const convertirVersObjetLecteur = (piste) => ({
    id: piste.id,
    fichier_id: piste.fichierId,
    nom_fichier: piste.nom,
    artiste_certifie_pseudo: piste.artisteCertifie || null,
    verrouille_par_artiste: !!piste.verrouilleParArtiste,
    youtube_detecte: !!piste.youtubeDetecte,
    youtube_url: piste.youtubeUrl || null,
    youtube_titre: piste.youtubeTitre || null,
})

const chargerDonnees = async () => {
    if (!token) {
        isLoading.value = false
        return
    }

    try {
        const [resMoi, resPistes, resDossiers] = await Promise.all([
            fetch('/api/utilisateurs/moi', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('/api/bibliotheque/mes-pistes', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('/api/dossiers', {
                headers: { 'Authorization': `Bearer ${token}` }
            })
        ])

        if (resMoi.ok) {
            const me = await resMoi.json()
            bibliothequePublique.value = !!me.bibliotheque_publique
            estPremium.value = !!me.est_premium
            estArtiste.value = !!me.est_artiste
            localStorage.setItem('est_premium', me.est_premium ? 'true' : 'false')
        }

        if (resDossiers.ok) {
            dossiers.value = await resDossiers.json()
        }

        if (resPistes.ok) {
            const data = await resPistes.json()
            pistes.value = data.map(p => ({
                id: p.id,
                fichierId: p.fichier_id,
                nom: p.nom_fichier,
                tailleMo: p.taille_mo || 0,
                visibilite: p.visibilite || 'publique_echangeable',
                artisteCertifie: p.artiste_certifie_pseudo || '',
                verrouilleParArtiste: !!p.verrouille_par_artiste,
                estProprietaireArtiste: !!p.est_proprietaire_artiste,
                dossiersIds: Array.isArray(p.dossiers_ids) ? p.dossiers_ids : [],
                youtubeDetecte: !!(estPremium.value && p.youtube_detecte),
                youtubeUrl: estPremium.value ? (p.youtube_url || '') : '',
                youtubeTitre: estPremium.value ? (p.youtube_titre || '') : '',
                youtubeChaineNom: estPremium.value ? (p.youtube_chaine_nom || '') : '',
                date: p.date_ajout.split('T')[0]
            }))
            player.syncUpdatedTracksMetadata(data)
        }
    } catch (error) {
        showToast("Erreur de chargement de votre bibliothèque.", 'error')
    } finally {
        isLoading.value = false
    }
}

onMounted(async () => {
    await chargerDonnees()
    if (route.query.lecteur === '1' && window.innerWidth < 1040 && player.hasActiveTrack) {
        player.openDrawer()
    }
})

// ==========================================
// GESTION 100 % MANUELLE DES DOSSIERS
// ==========================================

const ouvrirModaleCreerDossier = () => {
    modeDossierEditor.value = 'creer'
    nomDossierForm.value = ''
    showDossierEditorModal.value = true
}

const ouvrirModaleRenommerDossier = () => {
    if (!dossierActifObjet.value) return
    modeDossierEditor.value = 'renommer'
    nomDossierForm.value = dossierActifObjet.value.nom
    showDossierEditorModal.value = true
}

const validerEditionDossier = async () => {
    const nom = nomDossierForm.value.trim()
    if (!nom || isSavingDossier.value) return

    isSavingDossier.value = true
    try {
        if (modeDossierEditor.value === 'creer') {
            const res = await fetch('/api/dossiers', {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ nom })
            })
            const data = await res.json().catch(() => ({}))
            if (!res.ok) {
                showToast(data.detail || "Impossible de créer le dossier.", 'warning')
                return
            }
            dossiers.value.push(data)
            showDossierEditorModal.value = false
            showToast(`Dossier « ${data.nom} » créé.`, 'success')
        } else if (dossierActifObjet.value) {
            const cibleId = dossierActifObjet.value.id
            const res = await fetch(`/api/dossiers/${cibleId}`, {
                method: 'PUT',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ nom })
            })
            const data = await res.json().catch(() => ({}))
            if (!res.ok) {
                showToast(data.detail || "Impossible de renommer ce dossier.", 'warning')
                return
            }
            const idx = dossiers.value.findIndex(d => d.id === cibleId)
            if (idx !== -1) dossiers.value[idx].nom = data.nom
            showDossierEditorModal.value = false
            showToast(`Dossier renommé en « ${data.nom} ».`, 'success')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isSavingDossier.value = false
    }
}

const supprimerDossierActif = async () => {
    if (!dossierActifObjet.value) return
    const cible = dossierActifObjet.value
    const ok = await askConfirm({
        title: `Supprimer le dossier « ${cible.nom} » ?`,
        message: "Seul ce dossier sera supprimé. Aucune musique ne sera supprimée de votre bibliothèque globale.",
        confirmText: 'Supprimer le dossier',
        danger: true
    })
    if (!ok) return

    try {
        const res = await fetch(`/api/dossiers/${cible.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            dossiers.value = dossiers.value.filter(d => d.id !== cible.id)
            pistes.value.forEach(p => {
                p.dossiersIds = (p.dossiersIds || []).filter(did => did !== cible.id)
            })
            dossierSelectionneId.value = null
            showToast("Dossier supprimé. Vos musiques restent intactes.", 'info')
        } else {
            showToast("Impossible de supprimer le dossier.", 'error')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const ouvrirRangementMultiDossiers = (piste) => {
    pisteEnRangement.value = piste
    dossiersCochesIds.value = [...(piste.dossiersIds || [])]
    nouveauDossierRapideNom.value = ''
}

const basculerCaseDossier = (dossierId) => {
    const idx = dossiersCochesIds.value.indexOf(dossierId)
    if (idx === -1) {
        dossiersCochesIds.value.push(dossierId)
    } else {
        dossiersCochesIds.value.splice(idx, 1)
    }
}

const creerDossierDepuisRangement = async () => {
    const nom = nouveauDossierRapideNom.value.trim()
    if (!nom) return
    try {
        const res = await fetch('/api/dossiers', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ nom })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Création impossible.", 'warning')
            return
        }
        dossiers.value.push(data)
        if (!dossiersCochesIds.value.includes(data.id)) {
            dossiersCochesIds.value.push(data.id)
        }
        nouveauDossierRapideNom.value = ''
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const enregistrerRangementMultiDossiers = async () => {
    if (!pisteEnRangement.value || isSavingRangement.value) return
    isSavingRangement.value = true
    const cible = pisteEnRangement.value
    try {
        const res = await fetch(`/api/bibliotheque/pistes/${cible.id}/dossiers`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ dossiers_ids: dossiersCochesIds.value })
        })
        const data = await res.json().catch(() => ({}))
        if (res.ok) {
            cible.dossiersIds = data.dossiers_ids || []
            pisteEnRangement.value = null
            showToast("Dossiers mis à jour pour ce morceau.", 'success', 2200)
        } else {
            showToast(data.detail || "Impossible de mettre à jour les dossiers.", 'error')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isSavingRangement.value = false
    }
}

const retirerDuDossierCourantSeulement = async (piste) => {
    if (dossierSelectionneId.value === null) return
    const did = dossierSelectionneId.value
    try {
        const res = await fetch(`/api/dossiers/${did}/pistes/${piste.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (res.ok) {
            piste.dossiersIds = (piste.dossiersIds || []).filter(x => x !== did)
            showToast("Retirée de ce dossier (conservée dans votre bibliothèque).", 'info', 2500)
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

// ==========================================
// INTÉGRATION LECTEUR AUDIO & À LA SUITE
// ==========================================

const ecouterPisteMaintenant = (piste) => {
    const contexte = pistesFiltrees.value.map(convertirVersObjetLecteur)
    const libelle = dossierActifObjet.value ? dossierActifObjet.value.nom : 'Toutes mes musiques'
    const idCtx = dossierActifObjet.value ? dossierActifObjet.value.id : 'all'
    player.playTrackFromContext(convertirVersObjetLecteur(piste), contexte, idCtx, libelle)
}

const ecouterSelectionCourante = () => {
    const contexte = pistesFiltrees.value.map(convertirVersObjetLecteur)
    const libelle = dossierActifObjet.value ? dossierActifObjet.value.nom : 'Toutes mes musiques'
    const idCtx = dossierActifObjet.value ? dossierActifObjet.value.id : 'all'
    player.playEntireContext(contexte, idCtx, libelle, false)
}

const ajouterPisteALaSuite = (piste) => {
    player.addToUpNext(convertirVersObjetLecteur(piste))
}

// ==========================================
// NETTOYAGE EX-EXCLUS YOUTUBE (EXCLUSIF PREMIUM)
// ==========================================

const supprimerUneExExcluYoutube = async (piste) => {
    if (!estPremium.value || !piste.youtubeDetecte) return
    const confirme = await askConfirm({
        title: 'Supprimer cette ex-exclu ?',
        message: `« ${piste.nom} » est disponible sur YouTube. Elle sera supprimée proprement de votre bibliothèque et de tous vos dossiers.`,
        confirmText: 'Supprimer cette ex-exclu',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`/api/bibliotheque/pistes/${piste.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            pistes.value = pistes.value.filter(p => p.id !== piste.id)
            player.purgeDeletedTrackIds([piste.id])
            if (filtreVisibilite.value === 'youtube' && nbExExclusYoutube.value === 0) {
                filtreVisibilite.value = 'toutes'
            }
            showToast("Ex-exclu retirée de votre bibliothèque et de vos dossiers.", 'success')
        } else {
            showToast("Action impossible.", 'error')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const nettoyerToutesMesExExclusYoutube = async () => {
    if (!estPremium.value || nbExExclusYoutube.value === 0 || isCleaningYoutube.value) return
    const total = nbExExclusYoutube.value
    const confirme = await askConfirm({
        title: `Nettoyer vos ${total} ex-exclu${total > 1 ? 's' : ''} YouTube ?`,
        message: "Tous les morceaux détectés sur YouTube seront retirés en un clic de votre bibliothèque et de tous vos dossiers, sans laisser de piste vide.",
        confirmText: 'Tout nettoyer',
        danger: true
    })
    if (!confirme) return

    isCleaningYoutube.value = true
    try {
        const idsExclus = pistes.value.filter(p => p.youtubeDetecte).map(p => p.id)
        const res = await fetch('/api/bibliotheque/nettoyer-ex-exclus-youtube', {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (res.ok) {
            pistes.value = pistes.value.filter(p => !p.youtubeDetecte)
            player.purgeDeletedTrackIds(idsExclus)
            if (filtreVisibilite.value === 'youtube') {
                filtreVisibilite.value = 'toutes'
            }
            showToast(data.message || "Ex-exclus nettoyées avec succès.", 'success')
        } else {
            showToast(data.detail || "Impossible d'effectuer le nettoyage global.", 'error')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    } finally {
        isCleaningYoutube.value = false
    }
}

const basculerStatutGlobal = async () => {
    if (!estPremium.value) {
        showPremiumCatalogueModal.value = true
        return
    }

    const nouvelleValeur = !bibliothequePublique.value
    try {
        const res = await fetch('/api/bibliotheque/reglages-visibilite', {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ bibliotheque_publique: nouvelleValeur })
        })
        if (res.ok) {
            bibliothequePublique.value = nouvelleValeur
            showToast(
                nouvelleValeur
                    ? "Catalogue passé en Mode Public."
                    : "Catalogue passé en Mode Privé.",
                'info'
            )
        }
    } catch (e) {
        showToast("Impossible de modifier le statut.", 'error')
    }
}

const changerVisibilitePiste = async (piste, nouvelleVisibilite) => {
    try {
        const res = await fetch(`/api/bibliotheque/pistes/${piste.id}/visibilite`, {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ visibilite: nouvelleVisibilite })
        })
        if (res.ok) {
            piste.visibilite = nouvelleVisibilite
            const libelles = {
                publique_echangeable: "Publique et échangeable",
                visible_non_echangeable: "Visible (échange auto désactivé)",
                cachee: "Privée (cachée)"
            }
            showToast(libelles[nouvelleVisibilite] || "Visibilité mise à jour.", 'info', 2200)
        } else {
            const err = await res.json().catch(() => ({}))
            showToast(err.detail || "Action impossible sur cette piste.", 'warning', 4200)
        }
    } catch (e) {
        showToast("Erreur lors de la modification.", 'error')
    }
}

const ajouterFichiersDansFileAttente = (listeBrute) => {
    const fichiers = Array.from(listeBrute || [])
    if (!fichiers.length) return

    if (!token) {
        showToast("Connectez-vous pour importer des musiques.", 'error')
        return
    }

    bilanImport.value = null
    showUploadDrawer.value = true

    const clesExistantes = new Set(
        fileAttente.value.map(it => `${it.nom.toLowerCase()}__${it.file.size}`)
    )

    for (const f of fichiers) {
        const cle = `${f.name.toLowerCase()}__${f.size}`
        if (clesExistantes.has(cle)) continue
        clesExistantes.add(cle)

        const err = validerFichierAudio(f)
        fileAttente.value.push({
            uid: prochainUid++,
            file: f,
            nom: f.name,
            tailleMo: Number((f.size / (1024 * 1024)).toFixed(1)),
            estPublique: true,
            erreurValidation: err,
            statut: err ? 'invalide' : 'attente',
            detailStatut: err || ''
        })
    }
}

const surSelectionFichiersInput = (event) => {
    ajouterFichiersDansFileAttente(event.target.files)
    event.target.value = ''
}

const surDropFichiers = (event) => {
    isDragging.value = false
    if (isBatchRunning.value) return
    ajouterFichiersDansFileAttente(event.dataTransfer?.files)
}

const retirerDeLaFile = (uid) => {
    if (isBatchRunning.value) return
    fileAttente.value = fileAttente.value.filter(it => it.uid !== uid)
}

const viderFileAttente = () => {
    if (isBatchRunning.value) return
    fileAttente.value = []
}

const reglerVisibiliteTouteLaFile = (publique) => {
    if (isBatchRunning.value) return
    fileAttente.value.forEach(it => {
        if (!it.erreurValidation) {
            it.estPublique = publique
        }
    })
}

const lancerImportEnLot = async () => {
    if (isBatchRunning.value) return
    const candidats = fileAttente.value.filter(it => !it.erreurValidation)
    if (!candidats.length) {
        showToast("Aucun fichier audio valide dans la sélection.", 'warning')
        return
    }

    isBatchRunning.value = true
    nbImporteesCompteur.value = 0
    totalEnvoiLot.value = candidats.length
    indexEnCours.value = 0
    currentFilePercent.value = 0
    currentFileDetail.value = ''
    bilanImport.value = null

    let ajoutees = 0
    let doublons = 0
    let erreurs = 0
    const detailsErreurs = []

    for (const inv of fileAttente.value.filter(it => it.erreurValidation)) {
        erreurs++
        detailsErreurs.push({ nom: inv.nom, raison: inv.erreurValidation })
    }

    for (let i = 0; i < candidats.length; i++) {
        const item = candidats[i]
        indexEnCours.value = i
        currentFilePercent.value = 0
        currentFileDetail.value = '0%'
        item.statut = 'en_cours'

        try {
            const resUpload = await uploadAudioWithProgress(
                item.file,
                token,
                ({ percent, loadedMB, totalMB, processing }) => {
                    currentFilePercent.value = percent
                    currentFileDetail.value = processing
                        ? 'Finalisation et préparation de l\'aperçu...'
                        : `${percent}% (${loadedMB} / ${totalMB} Mo)`
                },
                {
                    est_publique: item.estPublique,
                    mode_lot: true
                }
            )

            if (resUpload.deja_possede || resUpload.statut === 'doublon') {
                item.statut = 'doublon'
                item.detailStatut = 'Déjà dans votre bibliothèque'
                doublons++
            } else {
                item.statut = 'succes'
                item.detailStatut = item.estPublique ? 'Ajoutée (Publique)' : 'Ajoutée (Privée)'
                ajoutees++
            }
            nbImporteesCompteur.value = i + 1
        } catch (err) {
            const msg = err?.message || "Erreur lors de l'envoi."
            if (msg.toLowerCase().includes('possédez déjà')) {
                item.statut = 'doublon'
                item.detailStatut = 'Déjà dans votre bibliothèque'
                doublons++
            } else {
                item.statut = 'erreur'
                item.detailStatut = msg
                erreurs++
                detailsErreurs.push({ nom: item.nom, raison: msg })
            }
            nbImporteesCompteur.value = i + 1
        }
    }

    currentFilePercent.value = 100
    isBatchRunning.value = false

    bilanImport.value = {
        totalSelection: fileAttente.value.length,
        ajoutees,
        doublons,
        erreurs,
        detailsErreurs
    }

    fileAttente.value = []
    await chargerDonnees()

    if (ajoutees > 0 && erreurs === 0) {
        showToast(
            ajoutees === 1
                ? "1 musique importée dans votre bibliothèque."
                : `${ajoutees} musiques importées dans votre bibliothèque.`,
            'success'
        )
    } else if (ajoutees > 0) {
        showToast(`Import terminé : ${ajoutees} ajoutée(s), ${erreurs} non importée(s).`, 'info')
    }
}

const telechargerFichier = async (piste) => {
    if (!token) return
    try {
        const response = await fetch(`/api/bibliotheque/telecharger/${piste.id}`, {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!response.ok) {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Fichier introuvable.", 'warning', 4200)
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
        showToast("Téléchargement lancé.", 'success')
    } catch (error) {
        showToast("Impossible de contacter le serveur.", 'error')
    }
}

const creerLienTransfert = async (piste) => {
    if (!token) return
    try {
        const response = await fetch('/api/transferts/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ piste_id: piste.id, duree_heures: 168 })
        })
        if (response.ok) {
            const data = await response.json()
            showToast("Lien créé (valable 7 jours).", 'success')
            router.push(`/t/${data.code}`)
        } else {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Impossible de créer le lien.", 'warning', 4200)
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

const supprimerPiste = async (piste) => {
    if (!token) return
    const confirme = await askConfirm({
        title: 'Supprimer définitivement cette piste ?',
        message: `« ${piste.nom} » sera retirée de votre bibliothèque globale et de tous les dossiers dans lesquels elle était rangée.`,
        confirmText: 'Supprimer',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`/api/bibliotheque/pistes/${piste.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            pistes.value = pistes.value.filter(p => p.id !== piste.id)
            player.purgeDeletedTrackIds([piste.id])
            showToast("Piste retirée de votre bibliothèque.", 'info')
        } else {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Action impossible.", 'error')
        }
    } catch (error) {
        showToast("Impossible de joindre le serveur.", 'error')
    }
}

const iconeVisibilite = (vis) => {
    if (vis === 'cachee') return 'eye-off'
    if (vis === 'visible_non_echangeable') return 'eye'
    return 'music'
}
</script>

<template>
    <div class="page-shell biblio-unified-shell">
        <!-- MODALE PRÉSENTATION PREMIUM POUR LE CATALOGUE PUBLIC -->
        <div v-if="showPremiumCatalogueModal" @click="showPremiumCatalogueModal = false" class="modal-overlay" style="display: flex;">
            <div @click.stop style="width: 100%; max-width: 560px;">
                <PremiumGateCard
                    compact
                    title="Catalogue visible dans l'Annuaire des DJs"
                    description="Exposez vos morceaux publics dans l'Annuaire communautaire afin que les autres DJs repèrent vos exclusivités et vous proposent des échanges."
                    :features="[
                        'Votre bibliothèque publique apparaît dans l’Annuaire des DJs & Artistes',
                        'Vous gardez le contrôle morceau par morceau (Public ou Privé caché)',
                        'Bot Scanner YouTube anti-fausses exclus et échanges multi-pistes inclus'
                    ]"
                    @close="showPremiumCatalogueModal = false"
                />
            </div>
        </div>

        <!-- MODALE CRÉER / RENOMMER UN DOSSIER MANUEL -->
        <div v-if="showDossierEditorModal" @click="showDossierEditorModal = false" class="modal-overlay" style="display: flex;">
            <div @click.stop class="modal-content">
                <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px;">
                    <h3 style="margin: 0; font-size: 1.15rem;">
                        {{ modeDossierEditor === 'creer' ? 'Nouveau dossier' : 'Renommer le dossier' }}
                    </h3>
                    <button type="button" class="batch-dismiss-btn" @click="showDossierEditorModal = false">
                        <UiIcon name="x" :size="15" />
                    </button>
                </div>
                <p style="font-size: 0.84rem; color: var(--text-secondary); margin: 0 0 14px 0;">
                    Organisez librement vos sons (ex. Spécial Pokessi, Voiture, Soirée). Supprimer ou renommer un dossier ne touche jamais à vos fichiers audio.
                </p>
                <form @submit.prevent="validerEditionDossier" style="display: flex; flex-direction: column; gap: 12px;">
                    <input
                        v-model="nomDossierForm"
                        type="text"
                        maxlength="60"
                        placeholder="Nom du dossier (ex. Spécial Pokessi)"
                        class="input-field"
                        required
                    >
                    <div style="display: flex; gap: 8px; justify-content: flex-end;">
                        <button type="button" class="btn btn-ghost" @click="showDossierEditorModal = false">
                            Annuler
                        </button>
                        <button type="submit" class="btn btn-primary" :disabled="!nomDossierForm.trim() || isSavingDossier">
                            {{ modeDossierEditor === 'creer' ? 'Créer le dossier' : 'Enregistrer' }}
                        </button>
                    </div>
                </form>
            </div>
        </div>

        <!-- MODALE AFFECTATION MULTI-DOSSIERS D'UNE PISTE -->
        <div v-if="pisteEnRangement" @click="pisteEnRangement = null" class="modal-overlay" style="display: flex;">
            <div @click.stop class="modal-content">
                <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px;">
                    <h3 style="margin: 0; font-size: 1.1rem;">Ranger dans mes dossiers</h3>
                    <button type="button" class="batch-dismiss-btn" @click="pisteEnRangement = null">
                        <UiIcon name="x" :size="15" />
                    </button>
                </div>
                <p style="font-size: 0.85rem; color: var(--accent-coral); font-weight: 700; margin: 0 0 4px 0; word-break: break-word;">
                    {{ nettoyerTitrePiste(pisteEnRangement.nom) }}
                </p>
                <p style="font-size: 0.78rem; color: var(--text-secondary); margin: 0 0 14px 0;">
                    Cochez un ou plusieurs dossiers simultanément (sans aucune duplication du fichier).
                </p>

                <div v-if="dossiers.length > 0" class="multi-folders-checklist">
                    <label
                        v-for="d in dossiers"
                        :key="d.id"
                        class="folder-check-row"
                        :class="{ 'is-checked': dossiersCochesIds.includes(d.id) }"
                    >
                        <input
                            type="checkbox"
                            :checked="dossiersCochesIds.includes(d.id)"
                            @change="basculerCaseDossier(d.id)"
                            class="folder-native-cb"
                        >
                        <span class="folder-check-box">
                            <UiIcon v-if="dossiersCochesIds.includes(d.id)" name="check" :size="13" :stroke-width="2.6" />
                        </span>
                        <span class="folder-check-name">{{ d.nom }}</span>
                        <span class="folder-check-count mono">{{ compteurPistesParDossier.get(d.id) || 0 }}</span>
                    </label>
                </div>
                <div v-else style="padding: 14px; border-radius: 12px; background: var(--bg-input); color: var(--text-muted); font-size: 0.82rem; margin-bottom: 12px; text-align: center;">
                    Vous n'avez pas encore créé de dossier. Créez-en un ci-dessous :
                </div>

                <!-- Création rapide à la volée -->
                <div style="display: flex; gap: 8px; margin-top: 12px;">
                    <input
                        v-model="nouveauDossierRapideNom"
                        type="text"
                        maxlength="60"
                        placeholder="Nouveau dossier (ex. Soirée)..."
                        class="input-field"
                        style="min-height: 42px; padding: 9px 12px !important;"
                        @keyup.enter="creerDossierDepuisRangement"
                    >
                    <button
                        type="button"
                        class="btn btn-ghost"
                        style="min-height: 42px; padding: 9px 13px !important; flex-shrink: 0;"
                        :disabled="!nouveauDossierRapideNom.trim()"
                        @click="creerDossierDepuisRangement"
                    >
                        <UiIcon name="plus" :size="15" />
                        <span>Créer</span>
                    </button>
                </div>

                <div style="display: flex; gap: 8px; justify-content: flex-end; margin-top: 18px;">
                    <button type="button" class="btn btn-ghost" @click="pisteEnRangement = null">
                        Annuler
                    </button>
                    <button type="button" class="btn btn-primary" :disabled="isSavingRangement" @click="enregistrerRangementMultiDossiers">
                        <UiIcon name="check" :size="15" />
                        <span>Valider</span>
                    </button>
                </div>
            </div>
        </div>

        <!-- TIROIR D'ACTIONS SUR UNE PISTE (··· FAÇON SPOTIFY) -->
        <div v-if="pisteMenuOuvert" @click="fermerMenuPiste" class="sheet-overlay">
            <div @click.stop class="track-action-sheet">
                <div class="sheet-drag-handle"></div>
                <div class="sheet-head">
                    <div style="min-width: 0; flex: 1;">
                        <h3 class="sheet-track-title">{{ nettoyerTitrePiste(pisteMenuOuvert.nom) }}</h3>
                        <span class="sheet-track-sub mono">
                            {{ pisteMenuOuvert.date }}<template v-if="pisteMenuOuvert.tailleMo"> · {{ pisteMenuOuvert.tailleMo }} Mo</template>
                        </span>
                    </div>
                    <button type="button" class="batch-dismiss-btn" @click="fermerMenuPiste" aria-label="Fermer">
                        <UiIcon name="x" :size="16" />
                    </button>
                </div>

                <!-- Bandeau Écoute seule (verrouillé par l'artiste) -->
                <div v-if="pisteMenuOuvert.verrouilleParArtiste" class="sheet-lock-banner">
                    <UiIcon name="lock" :size="15" />
                    <span>
                        <strong>Mode Écoute seule actif</strong> · L'artiste a temporairement verrouillé les échanges et le téléchargement sur ce titre.
                    </span>
                </div>

                <!-- Sélecteur tactile de visibilité -->
                <div class="sheet-vis-block">
                    <span class="sheet-section-label">Visibilité dans votre catalogue</span>
                    <div class="sheet-vis-pills">
                        <button
                            type="button"
                            class="sheet-vis-pill"
                            :class="{ 'is-active': pisteMenuOuvert.visibilite === 'publique_echangeable' }"
                            :disabled="pisteMenuOuvert.verrouilleParArtiste"
                            @click="changerVisibilitePiste(pisteMenuOuvert, 'publique_echangeable')"
                        >
                            Publique
                        </button>
                        <button
                            type="button"
                            class="sheet-vis-pill"
                            :class="{ 'is-active': pisteMenuOuvert.visibilite === 'visible_non_echangeable' }"
                            @click="changerVisibilitePiste(pisteMenuOuvert, 'visible_non_echangeable')"
                        >
                            Visible seule
                        </button>
                        <button
                            type="button"
                            class="sheet-vis-pill"
                            :class="{ 'is-active': pisteMenuOuvert.visibilite === 'cachee' }"
                            @click="changerVisibilitePiste(pisteMenuOuvert, 'cachee')"
                        >
                            Privée
                        </button>
                    </div>
                </div>

                <!-- Liste des actions -->
                <div class="sheet-actions-list">
                    <button
                        type="button"
                        class="sheet-action-btn"
                        @click="ajouterPisteALaSuite(pisteMenuOuvert); fermerMenuPiste()"
                    >
                        <span class="sheet-action-icon"><UiIcon name="list-plus" :size="17" /></span>
                        <span class="sheet-action-label">Ajouter à la suite</span>
                    </button>

                    <button
                        type="button"
                        class="sheet-action-btn"
                        @click="() => { const p = pisteMenuOuvert; fermerMenuPiste(); ouvrirRangementMultiDossiers(p) }"
                    >
                        <span class="sheet-action-icon"><UiIcon name="folder-plus" :size="17" /></span>
                        <span class="sheet-action-label">Ranger dans mes dossiers</span>
                        <span v-if="(pisteMenuOuvert.dossiersIds || []).length > 0" class="sheet-action-badge mono">
                            {{ pisteMenuOuvert.dossiersIds.length }}
                        </span>
                    </button>

                    <button
                        v-if="dossierSelectionneId !== null"
                        type="button"
                        class="sheet-action-btn"
                        @click="() => { const p = pisteMenuOuvert; fermerMenuPiste(); retirerDuDossierCourantSeulement(p) }"
                    >
                        <span class="sheet-action-icon"><UiIcon name="x" :size="17" /></span>
                        <span class="sheet-action-label">Retirer de « {{ dossierActifObjet?.nom }} »</span>
                    </button>

                    <button
                        type="button"
                        class="sheet-action-btn"
                        :class="{ 'is-locked': pisteMenuOuvert.verrouilleParArtiste }"
                        :disabled="pisteMenuOuvert.verrouilleParArtiste"
                        @click="() => { const p = pisteMenuOuvert; fermerMenuPiste(); creerLienTransfert(p) }"
                    >
                        <span class="sheet-action-icon"><UiIcon :name="pisteMenuOuvert.verrouilleParArtiste ? 'lock' : 'link'" :size="17" /></span>
                        <span class="sheet-action-label">
                            {{ pisteMenuOuvert.verrouilleParArtiste ? 'Transfert verrouillé par l’artiste' : 'Créer un lien direct (7 jours)' }}
                        </span>
                    </button>

                    <button
                        type="button"
                        class="sheet-action-btn"
                        :class="{ 'is-locked': pisteMenuOuvert.verrouilleParArtiste }"
                        :disabled="pisteMenuOuvert.verrouilleParArtiste"
                        @click="() => { const p = pisteMenuOuvert; fermerMenuPiste(); telechargerFichier(p) }"
                    >
                        <span class="sheet-action-icon"><UiIcon :name="pisteMenuOuvert.verrouilleParArtiste ? 'lock' : 'download'" :size="17" /></span>
                        <span class="sheet-action-label">
                            {{ pisteMenuOuvert.verrouilleParArtiste ? 'Téléchargement verrouillé par l’artiste' : 'Télécharger le fichier' }}
                        </span>
                    </button>

                    <button
                        v-if="estPremium && pisteMenuOuvert.youtubeDetecte"
                        type="button"
                        class="sheet-action-btn is-danger"
                        @click="() => { const p = pisteMenuOuvert; fermerMenuPiste(); supprimerUneExExcluYoutube(p) }"
                    >
                        <span class="sheet-action-icon"><UiIcon name="youtube-play" :size="17" /></span>
                        <span class="sheet-action-label">Supprimer cette ex-exclu YouTube</span>
                    </button>

                    <button
                        type="button"
                        class="sheet-action-btn is-danger"
                        @click="() => { const p = pisteMenuOuvert; fermerMenuPiste(); supprimerPiste(p) }"
                    >
                        <span class="sheet-action-icon"><UiIcon name="trash" :size="17" /></span>
                        <span class="sheet-action-label">Supprimer de ma bibliothèque</span>
                    </button>
                </div>
            </div>
        </div>

        <!-- GRILLE UNIFIÉE BIBLIOTHÈQUE + LECTEUR FAÇON SPOTIFY -->
        <div class="biblio-spotify-layout">
            <div class="biblio-main-col">
                <!-- EN-TÊTE COMPACT -->
                <header class="biblio-top-header">
                    <div>
                        <h1>Bibliothèque & Lecteur <span style="color: var(--text-muted); font-weight: 500;">({{ pistes.length }})</span></h1>
                        <p>Vos sons, vos dossiers et votre lecteur audio réunis au même endroit.</p>
                    </div>

                    <div class="biblio-header-controls">
                        <button
                            v-if="player.hasActiveTrack"
                            type="button"
                            @click="player.openDrawer()"
                            class="btn btn-ghost mobile-open-player-btn"
                            style="padding: 10px 14px !important; min-height: 42px;"
                        >
                            <UiIcon name="headphones" :size="15" />
                            <span>Lecteur</span>
                        </button>
                <button
                    v-if="premiumVisiblePourMoi"
                    type="button"
                    @click="basculerStatutGlobal"
                    class="btn btn-ghost"
                    style="padding: 10px 14px !important; min-height: 42px;"
                >
                    <span
                        style="width: 8px; height: 8px; border-radius: 50%;"
                        :style="{ background: (estPremium && bibliothequePublique) ? 'var(--accent-lagoon)' : 'var(--text-muted)' }"
                    ></span>
                    <span>{{ (estPremium && bibliothequePublique) ? 'Catalogue public' : 'Catalogue privé' }}</span>
                </button>

                <button
                    type="button"
                    @click="showUploadDrawer = !showUploadDrawer"
                    class="btn btn-primary"
                    style="padding: 10px 16px !important; min-height: 42px;"
                >
                    <UiIcon :name="showUploadDrawer ? 'x' : 'plus'" :size="16" />
                    <span>{{ showUploadDrawer ? 'Fermer' : 'Importer' }}</span>
                </button>
            </div>
        </header>

        <!-- BANDEAU ALERTE & NETTOYAGE GLOBAL YOUTUBE (100 % EXCLUSIF PREMIUM — FERMABLE) -->
        <section v-if="afficherBandeauYoutube" class="yt-cleanup-banner">
            <div class="yt-cleanup-info">
                <div class="icon icon-danger" style="width: 38px; height: 38px;">
                    <UiIcon name="youtube-play" :size="18" />
                </div>
                <div>
                    <strong style="color: var(--text-primary); font-size: 0.94rem; display: block;">
                        {{ nbExExclusYoutube }} titre{{ nbExExclusYoutube > 1 ? 's' : '' }} détecté{{ nbExExclusYoutube > 1 ? 's' : '' }} sur YouTube
                    </strong>
                    <span style="font-size: 0.81rem; color: var(--text-secondary);">
                        {{ nbExExclusYoutube > 1 ? 'Ces morceaux sont disponibles' : 'Ce morceau est disponible' }} sur YouTube. Vous pouvez les nettoyer ou les conserver dans votre bibliothèque.
                    </span>
                </div>
            </div>

            <div class="yt-cleanup-actions">
                <button
                    type="button"
                    class="btn btn-ghost"
                    style="min-height: 38px; padding: 8px 13px !important; font-size: 0.81rem !important;"
                    @click="filtreVisibilite = filtreVisibilite === 'youtube' ? 'toutes' : 'youtube'"
                >
                    <span>{{ filtreVisibilite === 'youtube' ? 'Afficher tout' : `Filtrer (${nbExExclusYoutube})` }}</span>
                </button>
                <button
                    type="button"
                    class="btn btn-danger-soft"
                    style="min-height: 38px; padding: 8px 14px !important; font-size: 0.81rem !important;"
                    :disabled="isCleaningYoutube"
                    @click="nettoyerToutesMesExExclusYoutube"
                >
                    <UiIcon name="trash" :size="14" />
                    <span>{{ isCleaningYoutube ? 'Nettoyage...' : 'Tout nettoyer' }}</span>
                </button>
                <button
                    type="button"
                    class="btn btn-ghost"
                    style="min-height: 38px; width: 38px; padding: 0 !important;"
                    title="Fermer cette alerte et conserver mes morceaux"
                    aria-label="Fermer l'alerte YouTube"
                    @click="fermerBandeauYoutube"
                >
                    <UiIcon name="x" :size="16" />
                </button>
            </div>
        </section>

        <!-- BILAN PROPRE APRÈS UN IMPORT EN LOT -->
        <section v-if="bilanImport && !isBatchRunning" class="batch-summary-card">
            <div class="batch-summary-top">
                <div style="display: flex; align-items: center; gap: 10px;">
                    <div class="icon icon-green" style="width: 36px; height: 36px;">
                        <UiIcon name="check" :size="18" />
                    </div>
                    <div>
                        <strong style="color: var(--text-primary); font-size: 0.96rem;">Bilan de l'import multiple</strong>
                        <p style="margin: 0; font-size: 0.81rem; color: var(--text-secondary);">
                            {{ bilanImport.totalSelection }} fichier{{ bilanImport.totalSelection > 1 ? 's' : '' }} traité{{ bilanImport.totalSelection > 1 ? 's' : '' }} sans interruption
                        </p>
                    </div>
                </div>
                <button type="button" class="batch-dismiss-btn" @click="bilanImport = null" aria-label="Fermer le bilan">
                    <UiIcon name="x" :size="16" />
                </button>
            </div>

            <div class="batch-summary-pills">
                <span class="status-pill pill-green">{{ bilanImport.ajoutees }} ajoutée{{ bilanImport.ajoutees > 1 ? 's' : '' }}</span>
                <span v-if="bilanImport.doublons > 0" class="status-pill pill-gold">
                    {{ bilanImport.doublons }} déjà présente{{ bilanImport.doublons > 1 ? 's' : '' }}
                </span>
                <span v-if="bilanImport.erreurs > 0" class="status-pill pill-danger">
                    {{ bilanImport.erreurs }} non importée{{ bilanImport.erreurs > 1 ? 's' : '' }}
                </span>
            </div>

            <ul v-if="bilanImport.detailsErreurs.length > 0" class="batch-error-list">
                <li v-for="(errItem, idx) in bilanImport.detailsErreurs" :key="idx">
                    <strong>{{ errItem.nom }}</strong> : {{ errItem.raison }}
                </li>
            </ul>
        </section>

        <!-- TIROIR D'IMPORT MULTIPLE EN LOT -->
        <section
            v-if="showUploadDrawer || isBatchRunning || fileAttente.length > 0 || pistes.length === 0"
            class="card card-yellow"
            style="margin-bottom: 20px; padding: 20px;"
            @dragover.prevent="isDragging = true"
            @dragleave.prevent="isDragging = false"
            @drop.prevent="surDropFichiers"
        >
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 12px;">
                <div>
                    <strong style="color: var(--text-primary); font-size: 0.96rem; display: block;">
                        Import multiple en lot (10, 20, 30+ musiques d'un coup)
                    </strong>
                    <span style="font-size: 0.8rem; color: var(--text-secondary);">
                        MP3, WAV, FLAC, M4A ou AAC · {{ MAX_UPLOAD_MB }} Mo max par piste
                    </span>
                </div>
            </div>

            <input
                type="file"
                multiple
                accept=".mp3,.wav,.flac,.m4a,.aac,audio/*"
                style="display: none;"
                id="upload-biblio-multiple"
                @change="surSelectionFichiersInput"
                :disabled="isBatchRunning"
            >

            <label
                v-if="!isBatchRunning && fileAttente.length === 0"
                for="upload-biblio-multiple"
                class="upload-area"
                :class="{ 'is-dragging': isDragging }"
                style="display: block; margin-top: 0; padding: 24px 16px;"
            >
                <div class="upload-icon-circle">
                    <UiIcon name="upload" :size="20" />
                </div>
                <p>Sélectionner un ou plusieurs fichiers audio</p>
                <span>Choisissez 10, 20 ou 30 titres d'un coup depuis Fichiers ou Téléchargements</span>
            </label>

            <div v-if="fileAttente.length > 0" class="batch-queue-panel">
                <div v-if="isBatchRunning" class="batch-live-progress">
                    <div class="batch-live-head">
                        <strong>{{ nbImporteesCompteur }} / {{ totalEnvoiLot }} musiques importées</strong>
                        <span class="mono" style="color: var(--accent-coral);">{{ pourcentageGlobalLot }}%</span>
                    </div>
                    <div class="progress-track" style="height: 9px; margin-bottom: 8px;">
                        <div class="progress-fill fill-yellow" :style="{ width: `${pourcentageGlobalLot}%` }"></div>
                    </div>
                    <div style="display: flex; justify-content: space-between; gap: 8px; font-size: 0.78rem; color: var(--text-secondary);">
                        <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                            En cours : {{ fileAttente.filter(i => !i.erreurValidation)[indexEnCours]?.nom || '' }}
                        </span>
                        <span class="mono" style="flex-shrink: 0;">{{ currentFileDetail }}</span>
                    </div>
                </div>

                <div v-else class="batch-toolbar">
                    <div class="batch-count-info">
                        <strong>{{ fichiersValidesEnAttente.length }} musique{{ fichiersValidesEnAttente.length > 1 ? 's' : '' }} prête{{ fichiersValidesEnAttente.length > 1 ? 's' : '' }}</strong>
                        <span class="mono">{{ tailleTotaleAttenteMo }} Mo au total</span>
                    </div>

                    <div class="batch-quick-btns">
                        <button type="button" class="mini-pill-btn" @click="reglerVisibiliteTouteLaFile(true)">
                            Tout public
                        </button>
                        <button type="button" class="mini-pill-btn" @click="reglerVisibiliteTouteLaFile(false)">
                            Tout garder privé
                        </button>
                        <label for="upload-biblio-multiple" class="mini-pill-btn" style="cursor: pointer;">
                            + Ajouter
                        </label>
                        <button type="button" class="mini-pill-btn is-danger" @click="viderFileAttente">
                            Vider
                        </button>
                    </div>
                </div>

                <p v-if="!isBatchRunning" class="batch-helper-note">
                    Décochez « Public » sur les exclusivités que vous préférez garder privées dès l'import, ou retirez un fichier choisi par erreur.
                </p>

                <ul class="batch-preview-list">
                    <li v-for="item in fileAttente" :key="item.uid" class="batch-preview-row" :class="{ 'is-invalid': item.erreurValidation }">
                        <div class="batch-row-main">
                            <span class="batch-row-name">{{ item.nom }}</span>
                            <span class="batch-row-meta mono">{{ item.tailleMo }} Mo</span>
                        </div>

                        <div class="batch-row-actions">
                            <template v-if="isBatchRunning">
                                <span v-if="item.statut === 'succes'" class="status-pill pill-green">Importée</span>
                                <span v-else-if="item.statut === 'doublon'" class="status-pill pill-gold">Doublon</span>
                                <span v-else-if="item.statut === 'en_cours'" class="status-pill pill-gold">Envoi...</span>
                                <span v-else-if="item.statut === 'erreur' || item.statut === 'invalide'" class="status-pill pill-danger">Ignorée</span>
                                <span v-else class="status-pill pill-muted">En attente</span>
                            </template>

                            <template v-else>
                                <span v-if="item.erreurValidation" class="status-pill pill-danger" :title="item.erreurValidation">
                                    {{ item.tailleMo > MAX_UPLOAD_MB ? `> ${MAX_UPLOAD_MB} Mo` : 'Format non supporté' }}
                                </span>

                                <label v-else class="vis-check-pill" :class="{ 'is-public': item.estPublique }">
                                    <input type="checkbox" v-model="item.estPublique" class="vis-native-cb">
                                    <UiIcon :name="item.estPublique ? 'eye' : 'eye-off'" :size="13" />
                                    <span>{{ item.estPublique ? 'Public' : 'Privé' }}</span>
                                </label>

                                <button
                                    type="button"
                                    class="batch-remove-btn"
                                    @click="retirerDeLaFile(item.uid)"
                                    title="Retirer de la liste"
                                >
                                    <UiIcon name="x" :size="14" />
                                </button>
                            </template>
                        </div>
                    </li>
                </ul>

                <div v-if="!isBatchRunning" style="margin-top: 14px;">
                    <button
                        type="button"
                        class="btn btn-primary"
                        style="width: 100%;"
                        :disabled="fichiersValidesEnAttente.length === 0"
                        @click="lancerImportEnLot"
                    >
                        <UiIcon name="upload" :size="16" />
                        <span>
                            Lancer l'envoi automatique ({{ fichiersValidesEnAttente.length }} musique{{ fichiersValidesEnAttente.length > 1 ? 's' : '' }})
                        </span>
                    </button>
                </div>
            </div>
        </section>

        <!-- SECTION DOSSIERS MANUELS (DESIGN FIXE ET HOMOGÈNE — 100 % GRATUIT) -->
        <section v-if="token" class="biblio-folders-section">
            <div class="biblio-folders-head">
                <div>
                    <h2>Mes dossiers</h2>
                    <span>Créez vos propres dossiers et rangez un même titre dans plusieurs dossiers sans le dupliquer.</span>
                </div>
                <button type="button" class="btn btn-ghost" style="min-height: 38px; padding: 8px 13px !important; font-size: 0.82rem !important;" @click="ouvrirModaleCreerDossier">
                    <UiIcon name="folder-plus" :size="15" />
                    <span>Nouveau dossier</span>
                </button>
            </div>

            <div class="biblio-folders-grid">
                <!-- Carte fixe : Toutes mes musiques -->
                <button
                    type="button"
                    class="fixed-folder-card"
                    :class="{ 'is-active': dossierSelectionneId === null }"
                    @click="dossierSelectionneId = null"
                >
                    <span class="fixed-folder-icon">
                        <UiIcon name="disc" :size="17" />
                    </span>
                    <span class="fixed-folder-meta">
                        <strong>Toutes mes musiques</strong>
                        <span>{{ pistes.length }} piste{{ pistes.length > 1 ? 's' : '' }}</span>
                    </span>
                </button>

                <!-- Cartes fixes et homogènes pour chaque dossier manuel -->
                <button
                    v-for="dossier in dossiers"
                    :key="dossier.id"
                    type="button"
                    class="fixed-folder-card"
                    :class="{ 'is-active': dossierSelectionneId === dossier.id }"
                    @click="dossierSelectionneId = dossier.id"
                >
                    <span class="fixed-folder-icon">
                        <UiIcon name="folder" :size="17" />
                    </span>
                    <span class="fixed-folder-meta">
                        <strong>{{ dossier.nom }}</strong>
                        <span>{{ compteurPistesParDossier.get(dossier.id) || 0 }} piste{{ (compteurPistesParDossier.get(dossier.id) || 0) > 1 ? 's' : '' }}</span>
                    </span>
                </button>
            </div>

            <!-- Barre de gestion du dossier actif (Renommer / Supprimer sans toucher aux fichiers) -->
            <div v-if="dossierActifObjet" class="active-folder-bar">
                <div style="display: flex; align-items: center; gap: 9px; min-width: 0;">
                    <UiIcon name="folder" :size="17" style="color: var(--accent-coral); flex-shrink: 0;" />
                    <div style="min-width: 0;">
                        <strong style="color: var(--text-primary); font-size: 0.92rem;">{{ dossierActifObjet.nom }}</strong>
                        <span style="display: block; font-size: 0.76rem; color: var(--text-secondary);">
                            Retirer un titre ou supprimer ce dossier ne supprime jamais le fichier de votre bibliothèque.
                        </span>
                    </div>
                </div>
                <div style="display: flex; gap: 6px; flex-wrap: wrap;">
                    <button
                        v-if="pistesFiltrees.length > 0"
                        type="button"
                        class="mini-pill-btn"
                        @click="ecouterSelectionCourante"
                    >
                        <UiIcon name="play" :size="12" />
                        <span>Écouter ce dossier</span>
                    </button>
                    <button type="button" class="mini-pill-btn" @click="ouvrirModaleRenommerDossier">
                        <UiIcon name="edit" :size="12" />
                        <span>Renommer</span>
                    </button>
                    <button type="button" class="mini-pill-btn is-danger" @click="supprimerDossierActif">
                        <UiIcon name="trash" :size="12" />
                        <span>Supprimer le dossier</span>
                    </button>
                </div>
            </div>
        </section>

        <!-- RECHERCHE INSTANTANÉE + FILTRES + LISTE PAGINÉE LÉGÈRE -->
        <div ref="listeTopRef"></div>

        <section v-if="pistes.length > 0" class="biblio-search-toolbar">
            <div class="biblio-search-input-wrap">
                <UiIcon name="search" :size="16" class="biblio-search-icon" />
                <input
                    v-model="rechercheBiblio"
                    type="text"
                    :placeholder="dossierActifObjet ? `Rechercher dans « ${dossierActifObjet.nom} »...` : `Rechercher un morceau parmi vos ${pistes.length} titres...`"
                    class="biblio-search-input"
                >
                <button
                    v-if="rechercheBiblio"
                    type="button"
                    class="biblio-clear-search"
                    @click="rechercheBiblio = ''"
                    aria-label="Effacer la recherche"
                >
                    <UiIcon name="x" :size="14" />
                </button>
            </div>

            <div class="biblio-filter-row">
                <div class="segmented-tabs">
                    <button
                        type="button"
                        class="seg-btn"
                        :class="{ 'is-active': filtreVisibilite === 'toutes' }"
                        @click="filtreVisibilite = 'toutes'"
                    >
                        Toutes ({{ pistes.length }})
                    </button>
                    <button
                        type="button"
                        class="seg-btn"
                        :class="{ 'is-active': filtreVisibilite === 'publiques' }"
                        @click="filtreVisibilite = 'publiques'"
                    >
                        Publiques ({{ nbPubliques }})
                    </button>
                    <button
                        type="button"
                        class="seg-btn"
                        :class="{ 'is-active': filtreVisibilite === 'privees' }"
                        @click="filtreVisibilite = 'privees'"
                    >
                        Privées ({{ nbPrivees }})
                    </button>
                    <button
                        v-if="estPremium && nbExExclusYoutube > 0"
                        type="button"
                        class="seg-btn"
                        :class="{ 'is-active': filtreVisibilite === 'youtube' }"
                        @click="filtreVisibilite = 'youtube'"
                    >
                        YouTube ({{ nbExExclusYoutube }})
                    </button>
                </div>

                <div class="biblio-per-page">
                    <span class="mono">{{ plageAffichage }}</span>
                    <select v-model.number="pistesParPage" class="custom-select per-page-select" aria-label="Nombre de pistes par page">
                        <option :value="15">15 / page</option>
                        <option :value="30">30 / page</option>
                        <option :value="50">50 / page</option>
                    </select>
                </div>
            </div>
        </section>

        <!-- LISTE DES PISTES DE LA PAGE COURANTE (ZÉRO SURCHARGE DOM) -->
        <main class="card" style="padding: 8px 16px;">
            <div v-if="isLoading" style="text-align: center; color: var(--text-secondary); padding: 36px 16px;">
                Chargement de vos morceaux...
            </div>

            <ul v-else-if="pistesPaginees.length > 0" style="list-style: none; padding: 0; margin: 0;">
                <li v-for="piste in pistesPaginees" :key="piste.id" class="track-item">
                    <div class="track-item-main">
                        <button
                            type="button"
                            class="track-item-icon track-play-btn"
                            :class="{ 'is-playing': player.currentTrack?.id === piste.id && player.isPlaying }"
                            @click="ecouterPisteMaintenant(piste)"
                            :title="player.currentTrack?.id === piste.id && player.isPlaying ? 'Mettre en pause' : 'Écouter ce morceau'"
                        >
                            <UiIcon
                                :name="player.currentTrack?.id === piste.id && player.isPlaying ? 'pause' : 'play'"
                                :size="14"
                            />
                        </button>
                        <div style="min-width: 0; flex: 1;">
                            <div class="track-title-line">
                                <span class="track-title-text">{{ nettoyerTitrePiste(piste.nom) }}</span>
                                <CertifiedStamp :artiste="piste.artisteCertifie" compact />
                                <span
                                    v-if="piste.verrouilleParArtiste"
                                    class="artist-lock-pill"
                                    title="Mode Écoute seule activé par l'artiste : lecture autorisée, échanges et téléchargement bloqués"
                                >
                                    <UiIcon name="lock" :size="10" />
                                    <span>Écoute seule</span>
                                </span>
                                <!-- Pastille Dispo sur YouTube strictement réservée aux membres Premium -->
                                <a
                                    v-if="estPremium && piste.youtubeDetecte && sanitiserUrlExterne(piste.youtubeUrl)"
                                    :href="sanitiserUrlExterne(piste.youtubeUrl)"
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    class="yt-track-pill"
                                    :title="piste.youtubeTitre ? `Sortie YouTube : ${piste.youtubeTitre}` : 'Voir sur YouTube'"
                                >
                                    <UiIcon name="youtube-play" :size="11" />
                                    <span>Dispo sur YouTube</span>
                                    <UiIcon name="external-link" :size="10" />
                                </a>
                                <span v-else-if="estPremium && piste.youtubeDetecte" class="yt-track-pill">
                                    <UiIcon name="youtube-play" :size="11" />
                                    <span>Dispo sur YouTube</span>
                                </span>
                            </div>

                            <div class="track-sub-meta">
                                <span class="track-vis-dot" :class="`vis-${piste.visibilite}`">{{ libelleVisibiliteCourt(piste.visibilite) }}</span>
                                <span class="mono">· {{ piste.date }}<template v-if="piste.tailleMo"> · {{ piste.tailleMo }} Mo</template></span>
                                <span
                                    v-for="did in (piste.dossiersIds || [])"
                                    :key="did"
                                    class="track-folder-chip"
                                >
                                    <UiIcon name="folder" :size="10" />
                                    <span>{{ mapNomsDossiers.get(did) }}</span>
                                </span>
                            </div>
                        </div>
                    </div>

                    <button
                        type="button"
                        class="track-more-btn"
                        @click.stop="ouvrirMenuPiste(piste)"
                        aria-label="Options du morceau"
                        title="Options du morceau"
                    >
                        <UiIcon name="more-horizontal" :size="19" />
                    </button>
                </li>
            </ul>

            <div v-else-if="pistes.length > 0" style="text-align: center; color: var(--text-muted); padding: 36px 16px; font-size: 0.9rem;">
                <template v-if="dossierActifObjet && !rechercheBiblio && filtreVisibilite === 'toutes'">
                    Ce dossier ne contient encore aucun morceau. Utilisez le bouton de dossier sur n'importe quelle musique pour l'y ranger.
                </template>
                <template v-else>
                    Aucun morceau ne correspond aux filtres sélectionnés.
                </template>
                <div style="margin-top: 12px;">
                    <button type="button" class="btn btn-ghost" @click="rechercheBiblio = ''; filtreVisibilite = 'toutes'; dossierSelectionneId = null">
                        Afficher toutes mes musiques
                    </button>
                </div>
            </div>

            <div v-else style="text-align: center; color: var(--text-muted); padding: 36px 16px; font-size: 0.9rem;">
                Aucun fichier dans votre bibliothèque pour le moment.
            </div>

            <!-- BARRE DE NAVIGATION ENTRE LES PAGES DE MUSIQUES -->
            <nav v-if="totalPages > 1" class="biblio-pagination-bar" aria-label="Pagination de la bibliothèque">
                <button
                    type="button"
                    class="page-nav-btn"
                    :disabled="pageCourante <= 1"
                    @click="allerAPage(pageCourante - 1)"
                >
                    <UiIcon name="chevron-left" :size="15" />
                    <span>Précédent</span>
                </button>

                <div class="page-numbers-group">
                    <template v-for="(item, idx) in numerosPagesVisibles" :key="idx">
                        <span v-if="item === '...'" class="page-ellipsis">…</span>
                        <button
                            v-else
                            type="button"
                            class="page-num-btn"
                            :class="{ 'is-current': item === pageCourante }"
                            @click="allerAPage(item)"
                        >
                            {{ item }}
                        </button>
                    </template>
                </div>

                <button
                    type="button"
                    class="page-nav-btn"
                    :disabled="pageCourante >= totalPages"
                    @click="allerAPage(pageCourante + 1)"
                >
                    <span>Suivant</span>
                    <UiIcon name="chevron-right" :size="15" />
                </button>
            </nav>
        </main>
            </div>

            <!-- PANNEAU LECTEUR + FILE D'ATTENTE FIXÉ À DROITE SUR PC -->
            <aside class="biblio-player-sidebar" aria-label="Lecteur audio intégré">
                <PlayerPanel mode="panel" />
            </aside>
        </div>
    </div>
</template>

<style scoped>
.biblio-unified-shell {
    max-width: 1220px;
}

.biblio-spotify-layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 340px;
    gap: 22px;
    align-items: start;
}

.biblio-main-col {
    min-width: 0;
}

.biblio-player-sidebar {
    position: sticky;
    top: 82px;
}

.mobile-open-player-btn {
    display: none;
}

.artist-lock-pill {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--accent-mango-soft);
    border: 1px solid var(--accent-mango-border);
    color: var(--accent-mango-ink);
    font-size: 0.69rem;
    font-weight: 700;
    flex-shrink: 0;
}

.sheet-lock-banner {
    display: flex;
    align-items: flex-start;
    gap: 9px;
    padding: 11px 13px;
    margin-bottom: 14px;
    border-radius: 12px;
    background: var(--accent-mango-soft);
    border: 1px solid var(--accent-mango-border);
    color: var(--accent-mango-ink);
    font-size: 0.8rem;
    line-height: 1.45;
}

.sheet-action-btn.is-locked,
.sheet-vis-pill:disabled {
    opacity: 0.48;
    cursor: not-allowed;
}

@media (max-width: 1039px) {
    .biblio-unified-shell {
        max-width: 980px;
    }

    .biblio-spotify-layout {
        grid-template-columns: minmax(0, 1fr);
    }

    .biblio-player-sidebar {
        display: none;
    }

    .mobile-open-player-btn {
        display: inline-flex;
    }
}

.biblio-top-header {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 22px;
}

.biblio-top-header h1 {
    font-size: clamp(1.65rem, 3.5vw, 2.2rem);
    margin-bottom: 4px;
    color: var(--text-primary);
}

.biblio-top-header p {
    font-size: 0.9rem;
    color: var(--text-secondary);
}

.biblio-header-controls {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

/* BANDEAU PREMIUM SCANNER YOUTUBE */
.yt-cleanup-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
    padding: 16px 18px;
    margin-bottom: 18px;
    border-radius: 18px;
    background: var(--bg-danger-tint);
    border: 1px solid var(--accent-danger-border);
}

.yt-cleanup-info {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
    flex: 1;
}

.yt-cleanup-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.yt-track-pill {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--accent-danger-soft);
    border: 1px solid var(--accent-danger-border);
    color: var(--accent-danger-ink);
    font-size: 0.69rem;
    font-weight: 700;
    text-decoration: none;
}

/* SECTION DOSSIERS FIXES ET HOMOGÈNES */
.biblio-folders-section {
    margin-bottom: 20px;
}

.biblio-folders-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 10px;
}

.biblio-folders-head h2 {
    font-size: 1.04rem;
    margin: 0;
    color: var(--text-primary);
}

.biblio-folders-head span {
    font-size: 0.79rem;
    color: var(--text-secondary);
}

.biblio-folders-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(195px, 1fr));
    gap: 10px;
}

.fixed-folder-card {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: 13px 14px;
    border-radius: 15px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    font-family: inherit;
    text-align: left;
    cursor: pointer;
    min-width: 0;
    transition: border-color 0.15s ease, background-color 0.15s ease;
}

.fixed-folder-card:hover {
    border-color: var(--border-strong);
}

.fixed-folder-card.is-active {
    background: var(--accent-coral-soft);
    border-color: var(--accent-coral);
}

.fixed-folder-icon {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    color: var(--accent-coral);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.fixed-folder-card.is-active .fixed-folder-icon {
    background: var(--accent-coral);
    border-color: transparent;
    color: #FFFFFF;
}

.fixed-folder-meta {
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
}

.fixed-folder-meta strong {
    font-size: 0.88rem;
    font-weight: 700;
    color: var(--text-primary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.fixed-folder-meta span {
    font-size: 0.74rem;
    color: var(--text-muted);
}

.active-folder-bar {
    margin-top: 10px;
    padding: 12px 15px;
    border-radius: 14px;
    background: var(--accent-coral-soft);
    border: 1px solid var(--accent-coral-border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
}

/* MODALE MULTI-DOSSIERS */
.multi-folders-checklist {
    display: flex;
    flex-direction: column;
    gap: 7px;
    max-height: 240px;
    overflow-y: auto;
}

.folder-check-row {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 11px 13px;
    border-radius: 12px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    cursor: pointer;
    user-select: none;
    transition: border-color 0.15s ease, background-color 0.15s ease;
}

.folder-check-row.is-checked {
    border-color: var(--accent-lagoon);
    background: var(--accent-lagoon-soft);
}

.folder-native-cb {
    display: none;
}

.folder-check-box {
    width: 20px;
    height: 20px;
    border-radius: 6px;
    border: 1.5px solid var(--border-strong);
    background: var(--bg-surface);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: #FFFFFF;
    flex-shrink: 0;
}

.folder-check-row.is-checked .folder-check-box {
    background: var(--accent-lagoon);
    border-color: transparent;
}

.folder-check-name {
    flex: 1;
    min-width: 0;
    color: var(--text-primary);
    font-size: 0.88rem;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.folder-check-count {
    font-size: 0.74rem;
    color: var(--text-muted);
}

.upload-area.is-dragging {
    border-color: var(--accent-coral);
    background: var(--accent-coral-soft);
}

/* FILE D'ATTENTE & APERÇU EN LOT */
.batch-queue-panel {
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    border-radius: 16px;
    padding: 16px;
}

.batch-live-progress {
    margin-bottom: 14px;
    padding: 12px 14px;
    border-radius: 12px;
    background: var(--accent-coral-soft);
    border: 1px solid var(--accent-coral-border);
}

.batch-live-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    color: var(--text-primary);
    font-size: 0.9rem;
    margin-bottom: 8px;
}

.batch-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 8px;
}

.batch-count-info {
    display: flex;
    align-items: baseline;
    gap: 8px;
    color: var(--text-primary);
    font-size: 0.9rem;
}

.batch-count-info span {
    font-size: 0.77rem;
    color: var(--text-secondary);
}

.batch-quick-btns {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
}

.mini-pill-btn {
    padding: 6px 11px;
    border-radius: 9px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-surface);
    color: var(--text-primary);
    font-family: inherit;
    font-size: 0.76rem;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    transition: all 0.14s ease;
}

.mini-pill-btn:hover {
    border-color: var(--border-strong);
    background: var(--bg-subtle);
}

.mini-pill-btn.is-danger {
    color: var(--accent-danger);
    border-color: var(--accent-danger-border);
    background: var(--bg-danger-tint);
}

.batch-helper-note {
    font-size: 0.79rem;
    color: var(--text-secondary);
    margin: 0 0 10px 0;
    line-height: 1.45;
}

.batch-preview-list {
    list-style: none;
    padding: 0;
    margin: 0;
    max-height: 290px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 6px;
}

.batch-preview-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 9px 11px;
    border-radius: 11px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    content-visibility: auto;
    contain-intrinsic-size: 46px;
}

/* BARRE DE RECHERCHE & PAGINATION BIBLIOTHÈQUE */
.biblio-search-toolbar {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-bottom: 14px;
}

.biblio-search-input-wrap {
    position: relative;
    display: flex;
    align-items: center;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 15px;
    padding: 0 12px 0 15px;
    min-height: 48px;
    transition: border-color 0.16s ease, box-shadow 0.16s ease;
}

.biblio-search-input-wrap:focus-within {
    border-color: var(--accent-coral);
    box-shadow: 0 0 0 3px rgba(240, 78, 47, 0.1);
}

.biblio-search-icon {
    color: var(--text-muted);
    flex-shrink: 0;
    margin-right: 10px;
}

.biblio-search-input {
    flex: 1;
    min-width: 0;
    border: none;
    background: transparent;
    color: var(--text-primary);
    font-size: 16px !important;
    padding: 12px 0;
    outline: none;
}

.biblio-search-input::placeholder {
    color: var(--text-muted);
}

.biblio-clear-search {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    border: none;
    background: var(--bg-surface-elevated);
    color: var(--text-secondary);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.biblio-filter-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
}

.biblio-per-page {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 0.78rem;
    color: var(--text-secondary);
}

.per-page-select {
    width: auto;
    min-height: 36px;
    padding: 6px 30px 6px 10px;
    font-size: 0.78rem !important;
}

.biblio-pagination-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    padding: 16px 4px 10px 4px;
    margin-top: 6px;
    border-top: 1px solid var(--border-subtle);
}

.page-nav-btn {
    min-height: 38px;
    padding: 7px 13px;
    border-radius: 10px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-primary);
    font-family: inherit;
    font-size: 0.82rem;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    transition: border-color 0.15s ease, background-color 0.15s ease;
}

.page-nav-btn:hover:not(:disabled) {
    border-color: var(--border-strong);
    background: var(--bg-surface-elevated);
}

.page-nav-btn:disabled {
    opacity: 0.38;
    cursor: not-allowed;
}

.page-numbers-group {
    display: flex;
    align-items: center;
    gap: 5px;
    flex-wrap: wrap;
    justify-content: center;
}

.page-num-btn {
    min-width: 36px;
    height: 36px;
    padding: 0 8px;
    border-radius: 9px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-surface);
    color: var(--text-secondary);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.8rem;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.15s ease;
}

.page-num-btn:hover {
    color: var(--text-primary);
    border-color: var(--border-strong);
}

.page-num-btn.is-current {
    background: var(--accent-coral);
    border-color: transparent;
    color: #FFFFFF;
}

.page-ellipsis {
    color: var(--text-muted);
    padding: 0 4px;
    font-weight: 700;
}

.batch-preview-row.is-invalid {
    border-color: var(--accent-danger-border);
    background: var(--bg-danger-tint);
}

.batch-row-main {
    display: flex;
    flex-direction: column;
    min-width: 0;
    flex: 1;
}

.batch-row-name {
    color: var(--text-primary);
    font-size: 0.85rem;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.batch-row-meta {
    font-size: 0.72rem;
    color: var(--text-muted);
}

.batch-row-actions {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-shrink: 0;
}

.vis-check-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 5px 10px;
    border-radius: 999px;
    font-size: 0.74rem;
    font-weight: 700;
    cursor: pointer;
    user-select: none;
    background: var(--bg-surface-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    transition: all 0.15s ease;
}

.vis-check-pill.is-public {
    background: var(--accent-lagoon-soft);
    border-color: var(--accent-lagoon-border);
    color: var(--accent-lagoon-ink);
}

.vis-native-cb {
    display: none;
}

.batch-remove-btn {
    width: 28px;
    height: 28px;
    border-radius: 8px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-secondary);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.batch-remove-btn:hover {
    color: var(--accent-danger);
    border-color: var(--accent-danger-border);
    background: var(--accent-danger-soft);
}

/* BILAN D'IMPORT */
.batch-summary-card {
    margin-bottom: 18px;
    padding: 16px 18px;
    border-radius: 18px;
    background: var(--accent-lagoon-soft);
    border: 1px solid var(--accent-lagoon-border);
}

.batch-summary-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 12px;
}

.batch-dismiss-btn {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-deep);
    color: var(--text-secondary);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.batch-summary-pills {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.batch-error-list {
    margin: 12px 0 0 0;
    padding-left: 18px;
    color: var(--accent-danger-ink);
    font-size: 0.8rem;
    line-height: 1.5;
}

/* LISTE DES PISTES ULTRA-ÉPURÉE FAÇON SPOTIFY */
.track-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 13px 2px;
    border-bottom: 1px solid var(--bg-surface-elevated);
}

.track-item:last-child {
    border-bottom: none;
}

.track-item-main {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
    flex: 1;
}

.track-item-icon {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.track-play-btn {
    cursor: pointer;
    transition: all 0.15s ease;
}

.track-play-btn:hover {
    border-color: var(--accent-coral-border);
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
}

.track-play-btn.is-playing {
    background: var(--accent-lagoon);
    border-color: transparent;
    color: #FFFFFF;
}

.track-title-line {
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
}

.track-title-text {
    color: var(--text-primary);
    font-weight: 600;
    font-size: 0.93rem;
    word-break: break-word;
}

.track-sub-meta {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    margin-top: 3px;
    color: var(--text-muted);
    font-size: 0.74rem;
}

.track-vis-dot {
    font-weight: 700;
}

.track-vis-dot.vis-publique_echangeable {
    color: var(--accent-lagoon);
}

.track-vis-dot.vis-visible_non_echangeable {
    color: var(--accent-mango-ink);
}

.track-vis-dot.vis-cachee {
    color: var(--text-muted);
}

.track-folder-chip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 1px 7px;
    border-radius: 999px;
    background: var(--accent-coral-soft);
    border: 1px solid var(--accent-coral-border);
    color: var(--accent-coral-ink);
    font-size: 0.69rem;
    font-weight: 600;
}

.track-more-btn {
    width: 40px;
    height: 40px;
    border-radius: 12px;
    border: 1px solid transparent;
    background: transparent;
    color: var(--text-secondary);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
    transition: background-color 0.15s ease, color 0.15s ease;
}

.track-more-btn:hover {
    background: var(--bg-deep);
    border-color: var(--border-subtle);
    color: var(--text-primary);
}

/* TIROIR BOTTOM-SHEET D'ACTIONS (···) */
.sheet-overlay {
    position: fixed;
    inset: 0;
    z-index: 10040;
    background: var(--bg-overlay);
    backdrop-filter: blur(4px);
    -webkit-backdrop-filter: blur(4px);
    display: flex;
    align-items: flex-end;
    justify-content: center;
    padding: 16px;
}

.track-action-sheet {
    width: 100%;
    max-width: 460px;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 24px;
    padding: 12px 18px 18px 18px;
    box-shadow: 0 24px 64px rgba(23, 21, 18, 0.22);
    max-height: 86dvh;
    overflow-y: auto;
}

.sheet-drag-handle {
    width: 40px;
    height: 4px;
    border-radius: 999px;
    background: var(--border-strong);
    margin: 0 auto 14px auto;
}

.sheet-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--bg-surface-elevated);
}

.sheet-track-title {
    margin: 0 0 2px 0;
    font-size: 1.02rem;
    color: var(--text-primary);
    word-break: break-word;
}

.sheet-track-sub {
    font-size: 0.75rem;
    color: var(--text-muted);
}

.sheet-vis-block {
    padding: 14px 0;
    border-bottom: 1px solid var(--bg-surface-elevated);
}

.sheet-section-label {
    display: block;
    font-size: 0.75rem;
    font-weight: 700;
    color: var(--text-muted);
    margin-bottom: 8px;
}

.sheet-vis-pills {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    background: var(--bg-deep);
    padding: 4px;
    border-radius: 12px;
    border: 1px solid var(--border-subtle);
}

.sheet-vis-pill {
    min-height: 36px;
    border: none;
    border-radius: 9px;
    background: transparent;
    color: var(--text-secondary);
    font-family: inherit;
    font-size: 0.78rem;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.14s ease;
}

.sheet-vis-pill.is-active {
    background: var(--bg-surface);
    color: var(--accent-coral);
    box-shadow: 0 1px 4px rgba(23, 21, 18, 0.08);
}

.sheet-actions-list {
    display: flex;
    flex-direction: column;
    gap: 3px;
    padding-top: 10px;
}

.sheet-action-btn {
    width: 100%;
    min-height: 46px;
    padding: 10px 12px;
    border-radius: 13px;
    border: none;
    background: transparent;
    color: var(--text-primary);
    font-family: inherit;
    font-size: 0.9rem;
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 12px;
    text-align: left;
    cursor: pointer;
    transition: background-color 0.14s ease;
}

.sheet-action-btn:hover {
    background: var(--bg-deep);
}

.sheet-action-icon {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    background: var(--bg-deep);
    color: var(--text-secondary);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.sheet-action-label {
    flex: 1;
}

.sheet-action-badge {
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--accent-coral-soft);
    color: var(--accent-coral);
    font-size: 0.74rem;
    font-weight: 700;
}

.sheet-action-btn.is-danger {
    color: var(--accent-danger);
}

.sheet-action-btn.is-danger .sheet-action-icon {
    background: var(--accent-danger-soft);
    color: var(--accent-danger);
}

@media (max-width: 720px) {
    .biblio-header-controls {
        width: 100%;
    }

    .biblio-header-controls .btn {
        flex: 1;
    }

    .biblio-folders-grid {
        display: flex;
        overflow-x: auto;
        padding-bottom: 4px;
        scrollbar-width: none;
    }

    .biblio-folders-grid::-webkit-scrollbar {
        display: none;
    }

    .fixed-folder-card {
        flex: 0 0 185px;
    }

    .batch-toolbar {
        flex-direction: column;
        align-items: stretch;
    }

    .sheet-overlay {
        padding: 0;
    }

    .track-action-sheet {
        max-width: 100%;
        border-radius: 24px 24px 0 0;
        border-bottom: none;
        padding-bottom: calc(20px + env(safe-area-inset-bottom, 0px));
    }
}
</style>
