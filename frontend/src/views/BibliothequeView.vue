<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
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
                    ? "Votre bibliothèque est désormais en Mode Public."
                    : "Votre bibliothèque est passée en Mode Privé.",
                'success'
            )
        }
    } catch (e) {
        showToast("Impossible de modifier le statut de la bibliothèque.", 'error')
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
                publique_echangeable: "Piste publique et échangeable",
                visible_non_echangeable: "Piste visible (échange auto désactivé)",
                cachee: "Piste cachée (privée)"
            }
            showToast(libelles[nouvelleVisibilite] || "Visibilité mise à jour.", 'info', 2400)
        }
    } catch (e) {
        showToast("Erreur lors de la modification de visibilité.", 'error')
    }
}

const uploaderFichier = async (event) => {
    const fichier = event.target.files[0]
    if (!fichier) return

    if (!token) {
        showToast("Vous devez être connecté pour importer une musique.", 'error')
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
                    ? "Calcul SHA-256 et aperçu 20s..."
                    : `${percent}% (${loadedMB} / ${totalMB} Mo)`
            },
            { est_publique: rendPubliqueUpload.value }
        )

        if (resUpload.deduplique) {
            showToast(resUpload.message || `Piste reconnue et liée instantanément (« ${resUpload.nom_fichier} »).`, 'success', 4500)
        } else {
            showToast(
                rendPubliqueUpload.value
                    ? "Piste ajoutée en mode Public et échangeable."
                    : "Piste ajoutée en mode Caché (privé).",
                'success'
            )
        }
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
            showToast("Lien de partage créé (valable 7 jours).", 'success')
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
        message: `Voulez-vous supprimer définitivement « ${piste.nom} » de votre bibliothèque ?`,
        confirmText: 'Supprimer',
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
            showToast("Piste supprimée.", 'success')
        } else {
            const err = await response.json().catch(() => ({}))
            showToast(err.detail || "Impossible de supprimer cette piste.", 'error')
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
        <header class="main-header">
            <div class="eyebrow-tag eyebrow-green">
                <UiIcon name="disc" :size="14" />
                <span>Coffre-fort personnel</span>
            </div>
            <h1>Bibliothèque de <span class="highlight">{{ pseudo }}</span></h1>
            <p>Gérez vos masters audio, contrôlez la visibilité de chaque titre et partagez vos exclusivités en un clic.</p>
        </header>

        <!-- STATUT GLOBAL : PUBLIC OU PRIVÉ -->
        <section class="card" style="max-width: 1060px; width: 100%; margin: 0 auto 28px auto; padding: 26px 32px;">
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap;">
                <div style="display: flex; align-items: flex-start; gap: 16px; flex: 1; min-width: 250px;">
                    <div :class="bibliothequePublique ? 'icon icon-green' : 'icon icon-yellow'">
                        <UiIcon :name="bibliothequePublique ? 'globe' : 'lock'" :size="20" />
                    </div>
                    <div>
                        <h3 style="color: #f4f6f5; font-size: 1.08rem; margin-bottom: 5px;">
                            Statut global :
                            <span :style="{ color: bibliothequePublique ? '#50E380' : '#F4C457' }">
                                {{ bibliothequePublique ? 'Mode Public' : 'Mode Privé' }}
                            </span>
                        </h3>
                        <p style="font-size: 0.88rem; color: #98a09c; margin: 0;">
                            {{ bibliothequePublique
                                ? "Vos titres publics apparaissent dans l'Annuaire (sans écoute possible) et peuvent servir d'échange sur vos recherches. Les pistes marquées « Cachée » restent invisibles."
                                : "Personne ne peut consulter votre collection. Votre bibliothèque est intégralement masquée."
                            }}
                        </p>
                    </div>
                </div>

                <button
                    type="button"
                    @click="basculerStatutGlobal"
                    class="btn"
                    :class="bibliothequePublique ? 'btn-ghost' : 'btn-green'"
                >
                    <UiIcon :name="bibliothequePublique ? 'lock' : 'globe'" :size="16" />
                    <span>{{ bibliothequePublique ? 'Passer en Mode Privé' : 'Activer le Mode Public' }}</span>
                </button>
            </div>
        </section>

        <main class="dashboard">
            <div class="card card-green" style="width: 100%;">
                <div class="card-title" style="justify-content: space-between; flex-wrap: wrap; margin-bottom: 22px;">
                    <div style="display: flex; align-items: center; gap: 14px;">
                        <div class="icon icon-green">
                            <UiIcon name="folder" :size="20" />
                        </div>
                        <h2>Mes Pistes ({{ pistes.length }})</h2>
                    </div>
                    <RouterLink to="/recherches" class="btn btn-ghost" style="padding: 10px 16px !important; font-size: 0.85rem !important;">
                        <UiIcon name="radar" :size="15" />
                        <span>Voir les recherches</span>
                    </RouterLink>
                </div>

                <!-- ZONE D'IMPORT -->
                <div style="margin-bottom: 28px; padding: 30px 24px; background: rgba(11,13,12,0.5); border: 1.5px dashed rgba(255,255,255,0.14); border-radius: 16px; text-align: center;">
                    <p style="color: #98a09c; margin-bottom: 16px;">
                        Ajouter un fichier audio depuis votre ordinateur (MP3, WAV, FLAC • Max {{ MAX_UPLOAD_MB }} Mo)
                    </p>

                    <label style="display: inline-flex; align-items: center; gap: 10px; background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.1); padding: 9px 16px; border-radius: 999px; cursor: pointer; margin-bottom: 20px; color: #f4f6f5; font-size: 0.88rem; user-select: none;">
                        <input
                            type="checkbox"
                            v-model="rendPubliqueUpload"
                            style="width: 17px; height: 17px; accent-color: #50E380; cursor: pointer;"
                        >
                        <span>Rendre cette musique publique <span style="color: #626965;">(décochez pour la garder privée)</span></span>
                    </label>

                    <div>
                        <input type="file" accept=".mp3,.wav,.flac" style="display: none;" id="upload-biblio" @change="uploaderFichier" :disabled="isUploading">
                        <label for="upload-biblio" class="btn btn-green" :style="isUploading ? 'cursor: not-allowed; opacity: 0.65;' : 'cursor: pointer;'">
                            <UiIcon name="upload" :size="17" />
                            <span>{{ isUploading ? `Import en cours (${uploadPercent}%)...` : 'Sélectionner un fichier audio' }}</span>
                        </label>
                    </div>

                    <div v-if="isUploading" style="max-width: 520px; margin: 20px auto 0 auto; text-align: left;">
                        <div style="display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 8px; color: #f4f6f5; gap: 8px; flex-wrap: wrap;">
                            <span style="word-break: break-all;">{{ currentUploadName }}</span>
                            <span style="color: #50E380; font-weight: 700;">{{ uploadDetail }}</span>
                        </div>
                        <div class="progress-track">
                            <div class="progress-fill fill-green" :style="{ width: `${uploadPercent}%` }"></div>
                        </div>
                    </div>
                </div>

                <!-- LISTE DES MORCEAUX -->
                <div style="background: rgba(11,13,12,0.45); border: 1px solid rgba(255,255,255,0.05); border-radius: 14px; padding: 8px 14px;">
                    <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 32px;">Chargement de votre collection...</div>

                    <ul style="list-style: none; padding: 0; margin: 0;" v-else-if="pistes.length > 0">
                        <li v-for="piste in pistes" :key="piste.id" class="biblio-row">
                            <div style="display: flex; align-items: center; gap: 14px; flex: 1; min-width: 220px;">
                                <div :class="piste.visibilite === 'cachee' ? 'icon icon-yellow' : 'icon icon-green'" style="width: 38px; height: 38px;">
                                    <UiIcon :name="iconeVisibilite(piste.visibilite)" :size="17" />
                                </div>
                                <div>
                                    <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                        <span style="color: #f4f6f5; font-weight: 600; line-height: 1.4; word-break: break-word;">{{ piste.nom }}</span>
                                        <CertifiedStamp :artiste="piste.artisteCertifie" compact />
                                    </div>
                                    <div class="mono" style="color: #626965; font-size: 0.75rem; margin-top: 3px;">
                                        Ajouté le {{ piste.date }}<template v-if="piste.tailleMo"> • {{ piste.tailleMo }} Mo</template>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <select
                                    :value="piste.visibilite"
                                    @change="(e) => changerVisibilitePiste(piste, e.target.value)"
                                    class="custom-select"
                                    style="width: auto; min-width: 220px; padding: 9px 34px 9px 13px; font-size: 0.84rem !important;"
                                >
                                    <option value="publique_echangeable">Publique et échangeable</option>
                                    <option value="visible_non_echangeable">Visible (non échangeable)</option>
                                    <option value="cachee">Cachée (privée)</option>
                                </select>

                                <button @click="creerLienTransfert(piste)" class="btn btn-yellow" style="padding: 9px 14px !important; font-size: 0.83rem !important;" title="Créer un lien de téléchargement direct">
                                    <UiIcon name="link" :size="15" />
                                    <span>Partager</span>
                                </button>

                                <button @click="telechargerFichier(piste)" class="btn btn-ghost" style="padding: 9px 12px !important;" title="Télécharger sur mon ordinateur">
                                    <UiIcon name="download" :size="16" />
                                </button>

                                <button @click="supprimerPiste(piste)" class="btn btn-danger-soft" style="padding: 9px 12px !important;" title="Supprimer de ma bibliothèque">
                                    <UiIcon name="trash" :size="16" />
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: #626965; padding: 36px 20px;">Votre bibliothèque est vide pour le moment.</p>
                </div>
            </div>
        </main>
    </div>
</template>
