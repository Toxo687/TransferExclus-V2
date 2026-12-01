<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { uploadAudioWithProgress, validerFichierAudio, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'
import PremiumGateCard from '../components/PremiumGateCard.vue'

const router = useRouter()
const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const token = localStorage.getItem('token')

const pistes = ref([])
const bibliothequePublique = ref(true)
const estPremium = ref(false)
const estArtiste = ref(false)
const showUploadDrawer = ref(false)
const showPremiumCatalogueModal = ref(false)

// Recherche instantanée, filtre de confidentialité et pagination fluide
const rechercheBiblio = ref('')
const filtreVisibilite = ref('toutes') // 'toutes' | 'publiques' | 'privees'
const pageCourante = ref(1)
const pistesParPage = ref(15)
const listeTopRef = ref(null)

const normaliserTexte = (str) => {
    return String(str || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
}

const nbPubliques = computed(() => pistes.value.filter(p => p.visibilite !== 'cachee').length)
const nbPrivees = computed(() => pistes.value.filter(p => p.visibilite === 'cachee').length)

const pistesFiltrees = computed(() => {
    let liste = pistes.value
    if (filtreVisibilite.value === 'publiques') {
        liste = liste.filter(p => p.visibilite !== 'cachee')
    } else if (filtreVisibilite.value === 'privees') {
        liste = liste.filter(p => p.visibilite === 'cachee')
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

watch([rechercheBiblio, filtreVisibilite, pistesParPage], () => {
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

const chargerDonnees = async () => {
    if (!token) {
        isLoading.value = false
        return
    }

    try {
        const [resMoi, resPistes] = await Promise.all([
            fetch('/api/utilisateurs/moi', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('/api/bibliotheque/mes-pistes', {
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

        if (resPistes.ok) {
            const data = await resPistes.json()
            pistes.value = data.map(p => ({
                id: p.id,
                fichierId: p.fichier_id,
                nom: p.nom_fichier,
                tailleMo: p.taille_mo || 0,
                visibilite: p.visibilite || 'publique_echangeable',
                artisteCertifie: p.artiste_certifie_pseudo || '',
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
    chargerDonnees()
})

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

    // Comptabiliser d'emblée les éventuels fichiers refusés au pré-contrôle (format/taille)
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
                        ? 'Empreinte SHA-256 & aperçu 20s...'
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
            showToast("Fichier introuvable.", 'error')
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
            showToast("Impossible de créer le lien.", 'error')
        }
    } catch (error) {
        showToast("Erreur réseau.", 'error')
    }
}

const supprimerPiste = async (piste) => {
    if (!token) return
    const confirme = await askConfirm({
        title: 'Retirer cette piste ?',
        message: `« ${piste.nom} » sera retirée de votre bibliothèque personnelle.`,
        confirmText: 'Retirer',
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
            showToast("Piste retirée.", 'info')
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
    <div class="page-shell">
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
                        'Échanges multi-pistes jusqu’à 5 morceaux et Recherches 24h/24 inclus'
                    ]"
                    @close="showPremiumCatalogueModal = false"
                />
            </div>
        </div>

        <!-- EN-TÊTE COMPACT -->
        <header class="biblio-top-header">
            <div>
                <h1>Bibliothèque <span style="color: var(--text-muted); font-weight: 500;">({{ pistes.length }})</span></h1>
                <p>Importez vos sons par lot depuis votre téléphone et choisissez leur confidentialité.</p>
            </div>

            <div class="biblio-header-controls">
                <button
                    type="button"
                    @click="basculerStatutGlobal"
                    class="btn btn-ghost"
                    style="padding: 10px 14px !important; min-height: 42px;"
                >
                    <span
                        style="width: 7px; height: 7px; border-radius: 50%;"
                        :style="{ background: (estPremium && bibliothequePublique) ? '#15CBB8' : '#9FB2BF' }"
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
                    <span>{{ showUploadDrawer ? 'Fermer' : 'Importer des sons' }}</span>
                </button>
            </div>
        </header>

        <!-- BILAN PROPRE APRÈS UN IMPORT EN LOT -->
        <section v-if="bilanImport && !isBatchRunning" class="batch-summary-card">
            <div class="batch-summary-top">
                <div style="display: flex; align-items: center; gap: 10px;">
                    <div class="icon icon-green" style="width: 36px; height: 36px;">
                        <UiIcon name="check" :size="18" />
                    </div>
                    <div>
                        <strong style="color: #FAF6F0; font-size: 0.96rem;">Bilan de l'import multiple</strong>
                        <p style="margin: 0; font-size: 0.8rem; color: #9FB2BF;">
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

        <!-- TIROIR D'IMPORT MULTIPLE EN LOT (PENSÉ TÉLÉPHONE & DOSSIER FICHIERS) -->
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

            <!-- INPUT NATIF MULTI-FICHIERS COMPATIBLE FICHIERS / TÉLÉCHARGEMENTS MOBILE -->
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

            <!-- APERÇU AVANT ENVOI : RETRAIT D'ERREURS & CASE PUBLIC / PRIVÉ PAR MORCEAU -->
            <div v-if="fileAttente.length > 0" class="batch-queue-panel">
                <!-- BARRE D'AVANCEMENT PENDANT L'ENVOI À LA CHAÎNE -->
                <div v-if="isBatchRunning" class="batch-live-progress">
                    <div class="batch-live-head">
                        <strong>{{ nbImporteesCompteur }} / {{ totalEnvoiLot }} musiques importées</strong>
                        <span class="mono" style="color: #FFC04D;">{{ pourcentageGlobalLot }}%</span>
                    </div>
                    <div class="progress-track" style="height: 9px; margin-bottom: 8px;">
                        <div class="progress-fill fill-yellow" :style="{ width: `${pourcentageGlobalLot}%` }"></div>
                    </div>
                    <div style="display: flex; justify-content: space-between; gap: 8px; font-size: 0.77rem; color: #9FB2BF;">
                        <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                            En cours : {{ fileAttente.filter(i => !i.erreurValidation)[indexEnCours]?.nom || '' }}
                        </span>
                        <span class="mono" style="flex-shrink: 0;">{{ currentFileDetail }}</span>
                    </div>
                </div>

                <!-- CONTRÔLES RAPIDES AVANT LE DÉPART -->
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

                <!-- LISTE D'APERÇU DES FICHIERS SÉLECTIONNÉS -->
                <ul class="batch-preview-list">
                    <li v-for="item in fileAttente" :key="item.uid" class="batch-preview-row" :class="{ 'is-invalid': item.erreurValidation }">
                        <div class="batch-row-main">
                            <span class="batch-row-name">{{ item.nom }}</span>
                            <span class="batch-row-meta mono">{{ item.tailleMo }} Mo</span>
                        </div>

                        <div class="batch-row-actions">
                            <!-- Statut pendant l'envoi -->
                            <template v-if="isBatchRunning">
                                <span v-if="item.statut === 'succes'" class="status-pill pill-green">Importée</span>
                                <span v-else-if="item.statut === 'doublon'" class="status-pill pill-gold">Doublon</span>
                                <span v-else-if="item.statut === 'en_cours'" class="status-pill pill-gold">Envoi...</span>
                                <span v-else-if="item.statut === 'erreur' || item.statut === 'invalide'" class="status-pill pill-danger">Ignorée</span>
                                <span v-else class="status-pill pill-muted">En attente</span>
                            </template>

                            <!-- Réglage avant le départ -->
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

        <!-- RECHERCHE INSTANTANÉE + FILTRES + LISTE PAGINÉE LÉGÈRE -->
        <div ref="listeTopRef"></div>

        <section v-if="pistes.length > 0" class="biblio-search-toolbar">
            <div class="biblio-search-input-wrap">
                <UiIcon name="search" :size="16" class="biblio-search-icon" />
                <input
                    v-model="rechercheBiblio"
                    type="text"
                    :placeholder="`Rechercher un morceau parmi vos ${pistes.length} titres...`"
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
                        <div class="track-item-icon">
                            <UiIcon :name="iconeVisibilite(piste.visibilite)" :size="16" />
                        </div>
                        <div style="min-width: 0; flex: 1;">
                            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                <span class="track-title-text">{{ piste.nom }}</span>
                                <CertifiedStamp :artiste="piste.artisteCertifie" compact />
                            </div>
                            <div class="mono" style="color: var(--text-muted); font-size: 0.73rem; margin-top: 3px;">
                                {{ piste.date }}<template v-if="piste.tailleMo"> · {{ piste.tailleMo }} Mo</template>
                            </div>
                        </div>
                    </div>

                    <div class="track-item-controls">
                        <select
                            :value="piste.visibilite"
                            @change="(e) => changerVisibilitePiste(piste, e.target.value)"
                            class="custom-select track-vis-select"
                        >
                            <option value="publique_echangeable">Publique · échangeable</option>
                            <option value="visible_non_echangeable">Visible · non échangeable</option>
                            <option value="cachee">Privée (cachée)</option>
                        </select>

                        <div style="display: flex; gap: 6px;">
                            <button @click="creerLienTransfert(piste)" class="btn btn-ghost" style="min-height: 38px; padding: 8px 12px !important; font-size: 0.82rem !important;" title="Créer un lien direct">
                                <UiIcon name="link" :size="14" />
                                <span>Lien</span>
                            </button>

                            <button @click="telechargerFichier(piste)" class="btn btn-ghost" style="min-height: 38px; padding: 8px 11px !important;" title="Télécharger">
                                <UiIcon name="download" :size="15" />
                            </button>

                            <button @click="supprimerPiste(piste)" class="btn btn-danger-soft" style="min-height: 38px; padding: 8px 11px !important;" title="Supprimer">
                                <UiIcon name="trash" :size="15" />
                            </button>
                        </div>
                    </div>
                </li>
            </ul>

            <div v-else-if="pistes.length > 0" style="text-align: center; color: var(--text-muted); padding: 36px 16px; font-size: 0.9rem;">
                Aucun morceau ne correspond à votre recherche « {{ rechercheBiblio }} ».
                <div style="margin-top: 12px;">
                    <button type="button" class="btn btn-ghost" @click="rechercheBiblio = ''; filtreVisibilite = 'toutes'">
                        Réinitialiser les filtres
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
</template>

<style scoped>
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

.upload-area.is-dragging {
    border-color: #FFC04D;
    background: rgba(255, 192, 77, 0.08);
}

/* FILE D'ATTENTE & APERÇU EN LOT */
.batch-queue-panel {
    background: rgba(11, 18, 24, 0.78);
    border: 1px solid var(--border-subtle);
    border-radius: 15px;
    padding: 15px;
}

.batch-live-progress {
    margin-bottom: 14px;
    padding: 12px 14px;
    border-radius: 12px;
    background: rgba(255, 152, 63, 0.08);
    border: 1px solid rgba(255, 192, 77, 0.24);
}

.batch-live-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    color: #FAF6F0;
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
    color: #FAF6F0;
    font-size: 0.9rem;
}

.batch-count-info span {
    font-size: 0.76rem;
    color: #9FB2BF;
}

.batch-quick-btns {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
}

.mini-pill-btn {
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid var(--border-subtle);
    background: rgba(255, 255, 255, 0.04);
    color: #FAF6F0;
    font-family: inherit;
    font-size: 0.75rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.14s ease;
}

.mini-pill-btn:hover {
    border-color: var(--border-strong);
    background: rgba(255, 255, 255, 0.08);
}

.mini-pill-btn.is-danger {
    color: #FF7A7E;
    border-color: rgba(255, 90, 95, 0.25);
}

.batch-helper-note {
    font-size: 0.78rem;
    color: #9FB2BF;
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
    border-radius: 10px;
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 244, 230, 0.06);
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
    border-radius: 14px;
    padding: 0 12px 0 15px;
    min-height: 48px;
    transition: border-color 0.16s ease, box-shadow 0.16s ease;
}

.biblio-search-input-wrap:focus-within {
    border-color: rgba(255, 154, 72, 0.6);
    box-shadow: 0 0 0 3px rgba(255, 138, 71, 0.12);
}

.biblio-search-icon {
    color: #9FB2BF;
    flex-shrink: 0;
    margin-right: 10px;
}

.biblio-search-input {
    flex: 1;
    min-width: 0;
    border: none;
    background: transparent;
    color: #FAF6F0;
    font-size: 16px !important;
    padding: 12px 0;
    outline: none;
}

.biblio-search-input::placeholder {
    color: #657B8A;
}

.biblio-clear-search {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    border: none;
    background: rgba(255, 255, 255, 0.05);
    color: #9FB2BF;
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
    color: #9FB2BF;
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
    border-top: 1px solid rgba(255, 244, 230, 0.08);
}

.page-nav-btn {
    min-height: 38px;
    padding: 7px 13px;
    border-radius: 10px;
    border: 1px solid var(--border-subtle);
    background: var(--bg-surface-elevated);
    color: #FAF6F0;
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
    background: #203140;
}

.page-nav-btn:disabled {
    opacity: 0.35;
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
    background: transparent;
    color: #9FB2BF;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.8rem;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.15s ease;
}

.page-num-btn:hover {
    color: #FAF6F0;
    border-color: var(--border-strong);
}

.page-num-btn.is-current {
    background: var(--accent-sunset-grad);
    border-color: transparent;
    color: #FFFFFF;
    box-shadow: 0 4px 12px rgba(255, 107, 71, 0.28);
}

.page-ellipsis {
    color: #657B8A;
    padding: 0 4px;
    font-weight: 700;
}

.batch-preview-row.is-invalid {
    border-color: rgba(255, 90, 95, 0.28);
    background: rgba(255, 90, 95, 0.05);
}

.batch-row-main {
    display: flex;
    flex-direction: column;
    min-width: 0;
    flex: 1;
}

.batch-row-name {
    color: #FAF6F0;
    font-size: 0.84rem;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.batch-row-meta {
    font-size: 0.71rem;
    color: #657B8A;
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
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid var(--border-subtle);
    color: #9FB2BF;
    transition: all 0.15s ease;
}

.vis-check-pill.is-public {
    background: rgba(21, 203, 184, 0.14);
    border-color: rgba(21, 203, 184, 0.34);
    color: #15CBB8;
}

.vis-native-cb {
    display: none;
}

.batch-remove-btn {
    width: 28px;
    height: 28px;
    border-radius: 7px;
    border: 1px solid rgba(255, 255, 255, 0.08);
    background: rgba(255, 255, 255, 0.03);
    color: #9FB2BF;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.batch-remove-btn:hover {
    color: #FF7A7E;
    border-color: rgba(255, 90, 95, 0.35);
}

/* BILAN D'IMPORT */
.batch-summary-card {
    margin-bottom: 18px;
    padding: 16px 18px;
    border-radius: 16px;
    background:
        radial-gradient(circle at 0% 0%, rgba(21, 203, 184, 0.13), transparent 58%),
        var(--bg-surface);
    border: 1px solid rgba(21, 203, 184, 0.28);
}

.batch-summary-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 12px;
}

.batch-dismiss-btn {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    border: 1px solid var(--border-subtle);
    background: rgba(255, 255, 255, 0.04);
    color: #9FB2BF;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.batch-summary-pills {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}

.batch-error-list {
    margin: 12px 0 0 0;
    padding-left: 18px;
    color: #FF8E91;
    font-size: 0.79rem;
    line-height: 1.5;
}

/* LISTE DES PISTES EXISTANTES */
.track-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 14px 4px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.055);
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
    width: 36px;
    height: 36px;
    border-radius: 9px;
    background: var(--bg-surface-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.track-title-text {
    color: var(--text-primary);
    font-weight: 500;
    font-size: 0.92rem;
    word-break: break-word;
}

.track-item-controls {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}

.track-vis-select {
    width: auto;
    min-width: 195px;
    min-height: 38px;
    padding: 7px 32px 7px 11px;
    font-size: 0.82rem !important;
}

@media (max-width: 720px) {
    .biblio-header-controls {
        width: 100%;
    }

    .biblio-header-controls .btn {
        flex: 1;
    }

    .batch-toolbar {
        flex-direction: column;
        align-items: stretch;
    }

    .track-item {
        flex-direction: column;
        align-items: stretch;
        gap: 10px;
    }

    .track-item-controls {
        width: 100%;
        justify-content: space-between;
    }

    .track-vis-select {
        flex: 1;
        min-width: 0;
    }
}
</style>
