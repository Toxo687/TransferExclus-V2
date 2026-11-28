<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { uploadAudioWithProgress, MAX_UPLOAD_MB } from '../utils/upload'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const router = useRouter()
const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const token = localStorage.getItem('token')

const pistes = ref([])
const bibliothequePublique = ref(true)
const estPremium = ref(true)
const estArtiste = ref(false)
const rendPubliqueUpload = ref(true)
const showUploadDrawer = ref(false)

const isUploading = ref(false)
const uploadPercent = ref(0)
const uploadDetail = ref('')
const currentUploadName = ref('')
const isLoading = ref(true)

const chargerDonnees = async () => {
    if (!token) {
        isLoading.value = false
        return
    }

    try {
        const [resMoi, resPistes] = await Promise.all([
            fetch('http://localhost:8000/api/utilisateurs/moi', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('http://localhost:8000/api/bibliotheque/mes-pistes', {
                headers: { 'Authorization': `Bearer ${token}` }
            })
        ])

        if (resMoi.ok) {
            const me = await resMoi.json()
            bibliothequePublique.value = !!me.bibliotheque_publique
            estPremium.value = !!me.est_premium
            estArtiste.value = !!me.est_artiste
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
        showToast("La Bibliothèque Publique fait partie de l'abonnement Premium.", 'warning')
        return
    }

    const nouvelleValeur = !bibliothequePublique.value
    try {
        const res = await fetch('http://localhost:8000/api/bibliotheque/reglages-visibilite', {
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
        const res = await fetch(`http://localhost:8000/api/bibliotheque/pistes/${piste.id}/visibilite`, {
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

const uploaderFichier = async (event) => {
    const fichier = event.target.files[0]
    if (!fichier) return

    if (!token) {
        showToast("Connectez-vous pour importer une musique.", 'error')
        return
    }

    isUploading.value = true
    uploadPercent.value = 0
    currentUploadName.value = fichier.name
    uploadDetail.value = '0%'

    try {
        const resUpload = await uploadAudioWithProgress(
            fichier,
            token,
            ({ percent, loadedMB, totalMB, processing }) => {
                uploadPercent.value = percent
                uploadDetail.value = processing
                    ? "Empreinte SHA-256 et aperçu 20s..."
                    : `${percent}% (${loadedMB} / ${totalMB} Mo)`
            },
            { est_publique: rendPubliqueUpload.value }
        )

        showToast(
            resUpload.deduplique
                ? `Morceau lié instantanément (« ${resUpload.nom_fichier} »).`
                : "Piste ajoutée à votre bibliothèque.",
            'success'
        )
        showUploadDrawer.value = false
        await chargerDonnees()
    } catch (error) {
        showToast(error.message || "Erreur lors de l'import.", 'error')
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
        const response = await fetch('http://localhost:8000/api/transferts/creer', {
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
        const response = await fetch(`http://localhost:8000/api/bibliotheque/pistes/${piste.id}`, {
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
        <!-- EN-TÊTE COMPACT : TITRE + BOUTONS D'ACTION IMMÉDIATS -->
        <header class="biblio-top-header">
            <div>
                <h1>Bibliothèque <span style="color: var(--text-muted); font-weight: 500;">({{ pistes.length }})</span></h1>
                <p>Gérez la confidentialité de vos titres et partagez-les en un geste.</p>
            </div>

            <div class="biblio-header-controls">
                <button
                    type="button"
                    @click="basculerStatutGlobal"
                    class="btn btn-ghost"
                    style="padding: 10px 14px !important; min-height: 42px;"
                    :title="bibliothequePublique ? 'Passer tout mon catalogue en privé' : 'Rendre mes pistes publiques visibles dans l’Annuaire'"
                >
                    <span
                        style="width: 7px; height: 7px; border-radius: 50%;"
                        :style="{ background: bibliothequePublique ? '#15CBB8' : '#9FB2BF' }"
                    ></span>
                    <span>{{ bibliothequePublique ? 'Catalogue public' : 'Catalogue privé' }}</span>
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

        <!-- TIROIR D'IMPORT REPLIABLE (NE REPOUSSE PAS LES MORCEAUX SUR MOBILE) -->
        <section v-if="showUploadDrawer || isUploading || pistes.length === 0" class="card" style="margin-bottom: 18px; padding: 20px;">
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 14px;">
                <strong style="color: var(--text-primary); font-size: 0.94rem;">Ajouter un fichier (MP3, WAV, FLAC · {{ MAX_UPLOAD_MB }} Mo max)</strong>

                <label style="display: inline-flex; align-items: center; gap: 8px; font-size: 0.82rem; color: var(--text-secondary); cursor: pointer; user-select: none;">
                    <input
                        type="checkbox"
                        v-model="rendPubliqueUpload"
                        style="width: 16px; height: 16px; accent-color: #FAF6F0; cursor: pointer;"
                    >
                    <span>Rendre visible dans l'Annuaire</span>
                </label>
            </div>

            <input type="file" accept=".mp3,.wav,.flac" style="display: none;" id="upload-biblio" @change="uploaderFichier" :disabled="isUploading">
            <label for="upload-biblio" class="upload-area" style="display: block; margin-top: 0; padding: 22px 16px;">
                <UiIcon name="upload" :size="20" style="color: var(--text-primary); margin-bottom: 8px;" />
                <p>{{ isUploading ? `Import en cours (${uploadPercent}%)...` : 'Choisir un fichier audio sur cet appareil' }}</p>
            </label>

            <div v-if="isUploading" style="margin-top: 14px;">
                <div style="display: flex; justify-content: space-between; font-size: 0.8rem; margin-bottom: 6px; color: var(--text-primary); gap: 8px;">
                    <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ currentUploadName }}</span>
                    <span class="mono">{{ uploadDetail }}</span>
                </div>
                <div class="progress-track">
                    <div class="progress-fill" :style="{ width: `${uploadPercent}%` }"></div>
                </div>
            </div>
        </section>

        <!-- LISTE DES PISTES -->
        <main class="card" style="padding: 8px 16px;">
            <div v-if="isLoading" style="text-align: center; color: var(--text-secondary); padding: 36px 16px;">
                Chargement de vos morceaux...
            </div>

            <ul v-else-if="pistes.length > 0" style="list-style: none; padding: 0; margin: 0;">
                <li v-for="piste in pistes" :key="piste.id" class="track-item">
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

            <div v-else style="text-align: center; color: var(--text-muted); padding: 36px 16px; font-size: 0.9rem;">
                Aucun fichier dans votre bibliothèque pour le moment.
            </div>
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
