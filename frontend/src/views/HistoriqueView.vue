<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const pseudo = ref(localStorage.getItem('pseudo') || 'Invité')
const historique = ref([])
const echangesRecherches = ref([])
const mesTransferts = ref([])
const isLoading = ref(true)
const filtreActif = ref('tous')
const codeCopie = ref(null)
const router = useRouter()

// Modale de signalement (strictement réservée aux échanges, jamais aux transferts directs)
const cibleSignalement = ref(null)
const motifSignalement = ref('fichier_coupe_piege')
const detailsSignalement = ref('')
const isSendingReport = ref(false)

const MOTIFS_OPTIONS = [
    {
        value: 'fichier_coupe_piege',
        label: 'Fichier coupé, incomplet ou piégé (silence, dégradation volontaire)'
    },
    {
        value: 'enregistrement_ecran',
        label: "Enregistrement d'écran ou rip basse qualité au lieu du master"
    },
    {
        value: 'mauvais_morceau',
        label: 'Mauvais morceau (ne correspond pas au titre convenu)'
    },
    {
        value: 'comportement_abusif',
        label: "Comportement abusif ou tentative d'arnaque dans le tchat"
    }
]

const chargerHistorique = async () => {
    const token = localStorage.getItem('token')
    if (!token) {
        isLoading.value = false
        return
    }

    try {
        const [resEchanges, resRecherches, resTransferts] = await Promise.all([
            fetch('/api/echanges/historique/mes-salles', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('/api/quetes/historique/mes-echanges-auto', {
                headers: { 'Authorization': `Bearer ${token}` }
            }),
            fetch('/api/transferts/historique/mes-transferts', {
                headers: { 'Authorization': `Bearer ${token}` }
            })
        ])

        if (resEchanges.ok) {
            historique.value = await resEchanges.json()
        }
        if (resRecherches.ok) {
            echangesRecherches.value = await resRecherches.json()
        }
        if (resTransferts.ok) {
            mesTransferts.value = await resTransferts.json()
        }
    } catch (error) {
        showToast("Erreur lors du chargement de l'historique.", 'error')
    } finally {
        isLoading.value = false
    }
}

const retournerSalle = (code) => {
    router.push(`/e/${code}`)
}

const ajouterAmiDepuisHistorique = async (item) => {
    const token = localStorage.getItem('token')
    if (!token || !item.autre_dj_id) return
    try {
        const res = await fetch('/api/amis/demander', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ cible_utilisateur_id: item.autre_dj_id })
        })
        const data = await res.json().catch(() => ({}))
        if (res.ok) {
            item.statut_amitie = data.statut === 'acceptee' ? 'ami' : 'demande_envoyee'
            showToast(data.message || "Demande d'ami envoyée.", 'success')
        } else {
            showToast(data.detail || "Action impossible.", 'warning')
        }
    } catch (e) {
        showToast("Erreur réseau.", 'error')
    }
}

const ouvrirTransfert = (code) => {
    router.push(`/t/${code}`)
}

const copierLienTransfert = (code) => {
    const url = `${window.location.origin}/t/${code}`
    navigator.clipboard.writeText(url)
    codeCopie.value = code
    showToast("Lien de transfert copié.", 'success', 2400)
    setTimeout(() => {
        if (codeCopie.value === code) codeCopie.value = null
    }, 2500)
}

const supprimerTransfert = async (transfert) => {
    const token = localStorage.getItem('token')
    if (!token) return

    const confirme = await askConfirm({
        title: 'Désactiver ce lien de transfert ?',
        message: `Le lien ${transfert.code} (${transfert.nom_fichier}) ne sera plus accessible.\nVotre piste restera conservée dans votre bibliothèque.`,
        confirmText: 'Désactiver',
        danger: true
    })
    if (!confirme) return

    try {
        const response = await fetch(`/api/transferts/${transfert.id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (response.ok) {
            mesTransferts.value = mesTransferts.value.filter(t => t.id !== transfert.id)
            showToast("Lien de transfert désactivé.", 'success')
        }
    } catch (error) {
        showToast("Erreur lors de la suppression du lien.", 'error')
    }
}

const ouvrirModaleSignalement = (typeSource, item) => {
    cibleSignalement.value = {
        type_source: typeSource,
        source_id: typeSource === 'echange_direct' ? item.id : item.proposition_id,
        autre_dj: item.autre_dj,
        label_contexte: typeSource === 'echange_direct'
            ? `Salle #${item.code}${item.piste_recue_nom ? ` — ${item.piste_recue_nom}` : ''}`
            : `Recherche « ${item.quete_titre} » — ${item.piste_recue_nom}`
    }
    motifSignalement.value = 'fichier_coupe_piege'
    detailsSignalement.value = ''
}

const envoyerSignalement = async () => {
    const token = localStorage.getItem('token')
    if (!token || !cibleSignalement.value) return

    isSendingReport.value = true
    try {
        const res = await fetch('/api/signalements/creer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                type_source: cibleSignalement.value.type_source,
                source_id: cibleSignalement.value.source_id,
                motif: motifSignalement.value,
                details: detailsSignalement.value || null
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible d'envoyer le signalement.", 'error')
            return
        }

        showToast(data.message || "Signalement transmis à l'administration.", 'success', 4500)
        cibleSignalement.value = null
        await chargerHistorique()
    } catch (e) {
        showToast("Impossible de contacter le serveur.", 'error')
    } finally {
        isSendingReport.value = false
    }
}

const libelleStatutSignalement = (st) => {
    if (st === 'sanctionne') return 'Sanction appliquée'
    if (st === 'classe') return 'Dossier classé'
    return 'Signalé (en examen)'
}

const formaterNomPiste = (nom) => {
    if (!nom) return ''
    let txt = String(nom)
    try {
        if (/%[0-9A-Fa-f]{2}/.test(txt)) {
            txt = decodeURIComponent(txt)
        }
    } catch (e) {
        // Ignoré si séquence % invalide
    }
    return txt.replace(/\uFFFD20/g, ' ').replace(/\uFFFD/g, ' ').replace(/\s{2,}/g, ' ').trim()
}

onMounted(() => {
    chargerHistorique()
})
</script>

<template>
    <div class="page-shell">
        <header class="main-header">
            <h1>Activité & Historique</h1>
            <p>Retrouvez vos échanges sécurisés et le suivi de vos liens de transfert.</p>

            <div class="segmented-tabs" style="margin-top: 18px;">
                <button
                    type="button"
                    class="seg-btn"
                    :class="{ 'is-active': filtreActif === 'tous' }"
                    @click="filtreActif = 'tous'"
                >
                    Tout ({{ historique.length + echangesRecherches.length + mesTransferts.length }})
                </button>
                <button
                    type="button"
                    class="seg-btn"
                    :class="{ 'is-active': filtreActif === 'echanges' }"
                    @click="filtreActif = 'echanges'"
                >
                    Salles ({{ historique.length }})
                </button>
                <button
                    type="button"
                    class="seg-btn"
                    :class="{ 'is-active': filtreActif === 'recherches' }"
                    @click="filtreActif = 'recherches'"
                >
                    Recherches ({{ echangesRecherches.length }})
                </button>
                <button
                    type="button"
                    class="seg-btn"
                    :class="{ 'is-active': filtreActif === 'transferts' }"
                    @click="filtreActif = 'transferts'"
                >
                    Transferts ({{ mesTransferts.length }})
                </button>
            </div>
        </header>

        <main class="dashboard" style="flex-direction: column; gap: 32px;">
            <!-- SECTION 1 : SALLES D'ÉCHANGE EN DIRECT -->
            <div v-if="filtreActif === 'tous' || filtreActif === 'echanges'" class="card card-yellow" style="width: 100%;">
                <div class="card-title" style="margin-bottom: 20px;">
                    <div class="icon icon-yellow">
                        <UiIcon name="exchange" :size="20" />
                    </div>
                    <h2>Mes Salles d'Échange ({{ historique.length }})</h2>
                </div>

                <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 28px;">
                    Chargement de vos salles...
                </div>

                <div v-else style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 15px; padding: 8px 14px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="historique.length > 0">
                        <li v-for="salle in historique" :key="salle.id" class="biblio-row">
                            <div class="activity-row-info">
                                <div :class="salle.statut === 'termine' ? 'icon icon-green' : 'icon icon-yellow'" style="width: 40px; height: 40px; flex-shrink: 0;">
                                    <UiIcon :name="salle.statut === 'termine' ? 'check' : (salle.statut === 'annule' ? 'x' : 'clock')" :size="18" />
                                </div>
                                <div class="activity-row-text">
                                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                                        <span v-if="salle.nom" style="color: var(--text-primary); font-weight: 700; font-size: 1rem;">{{ salle.nom }}</span>
                                        <span class="mono" style="color: var(--accent-coral-ink); font-weight: 700; font-size: 0.88rem; letter-spacing: 0.08em; background: var(--accent-coral-soft); border: 1px solid var(--accent-coral-border); padding: 2px 9px; border-radius: 7px;">
                                            {{ salle.code }}
                                        </span>
                                        <span v-if="salle.statut === 'annule'" class="status-pill pill-muted">Annulée</span>
                                        <span v-if="(salle.nb_pistes_envoyees > 1 || salle.nb_pistes_recues > 1)" class="status-pill pill-gold">
                                            {{ salle.nb_pistes_envoyees }} contre {{ salle.nb_pistes_recues }}
                                        </span>
                                        <CertifiedStamp v-if="salle.piste_recue_artiste_certifie" :artiste="salle.piste_recue_artiste_certifie" compact />
                                    </div>
                                    <div style="color: var(--text-secondary); font-size: 0.85rem; margin-top: 4px; overflow-wrap: anywhere;">
                                        Avec <span style="color: var(--text-primary); font-weight: 700;">{{ salle.autre_dj }}</span>
                                        <span style="margin-left: 8px; color: var(--text-muted);">• {{ salle.mon_role }}</span>
                                        <span v-if="salle.piste_recue_nom" style="margin-left: 8px; color: var(--accent-lagoon); font-weight: 600;">• Reçu : {{ formaterNomPiste(salle.piste_recue_nom) }}</span>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <span class="mono" style="color: var(--text-muted); font-size: 0.8rem;">{{ salle.date }}</span>

                                <button
                                    v-if="salle.statut === 'termine' && salle.autre_dj_id && (salle.statut_amitie === 'aucune' || salle.statut_amitie === 'demande_recue')"
                                    type="button"
                                    @click="ajouterAmiDepuisHistorique(salle)"
                                    class="btn btn-ghost"
                                    style="padding: 8px 12px !important; font-size: 0.8rem !important;"
                                >
                                    <UiIcon name="user-plus" :size="14" />
                                    <span>+ Ami</span>
                                </button>
                                <span v-else-if="salle.statut_amitie === 'demande_envoyee'" class="status-pill pill-muted">
                                    Invitation envoyée
                                </span>

                                <span v-if="salle.deja_signale" class="status-pill pill-gold">
                                    <UiIcon name="flag" :size="12" />
                                    <span>{{ libelleStatutSignalement(salle.statut_signalement) }}</span>
                                </span>
                                <button
                                    v-else-if="salle.peut_signaler"
                                    type="button"
                                    @click="ouvrirModaleSignalement('echange_direct', salle)"
                                    class="btn btn-danger-soft"
                                    style="padding: 8px 13px !important; font-size: 0.8rem !important;"
                                >
                                    <UiIcon name="flag" :size="14" />
                                    <span>Signaler un problème</span>
                                </button>

                                <button @click="retournerSalle(salle.code)" class="btn btn-yellow" style="padding: 9px 16px !important; font-size: 0.85rem !important;">
                                    <span>Ouvrir</span>
                                    <UiIcon name="arrow-right" :size="15" />
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: var(--text-muted); padding: 34px 20px;">Vous n'avez participé à aucune salle d'échange pour le moment.</p>
                </div>
            </div>

            <!-- SECTION 2 : ÉCHANGES ISSUS DES RECHERCHES MUSICALES -->
            <div v-if="filtreActif === 'tous' || filtreActif === 'recherches'" class="card card-yellow" style="width: 100%;">
                <div class="card-title" style="margin-bottom: 20px;">
                    <div class="icon icon-yellow">
                        <UiIcon name="radar" :size="20" />
                    </div>
                    <h2>Mes Échanges via Recherches ({{ echangesRecherches.length }})</h2>
                </div>

                <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 28px;">
                    Chargement...
                </div>

                <div v-else style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 15px; padding: 8px 14px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="echangesRecherches.length > 0">
                        <li v-for="er in echangesRecherches" :key="er.proposition_id" class="biblio-row">
                            <div class="activity-row-info">
                                <div class="icon icon-green" style="width: 40px; height: 40px; flex-shrink: 0;">
                                    <UiIcon name="check" :size="18" />
                                </div>
                                <div class="activity-row-text">
                                    <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                                        <span style="color: var(--text-primary); font-weight: 700; overflow-wrap: anywhere;">{{ formaterNomPiste(er.piste_recue_nom) }}</span>
                                        <CertifiedStamp :artiste="er.piste_recue_artiste_certifie" compact />
                                        <span v-if="er.verification_auto" class="status-pill pill-green">Auto TikTok</span>
                                    </div>
                                    <div style="color: var(--text-secondary); font-size: 0.84rem; margin-top: 4px; overflow-wrap: anywhere; line-height: 1.45;">
                                        Recherche « {{ er.quete_titre }} » • Avec <strong style="color: var(--text-primary);">{{ er.autre_dj }}</strong>
                                        <span style="color: var(--text-muted);"> • Envoyé : {{ formaterNomPiste(er.piste_envoyee_nom) }}</span>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <span class="mono" style="color: var(--text-muted); font-size: 0.8rem;">{{ er.date }}</span>

                                <button
                                    v-if="er.autre_dj_id && (er.statut_amitie === 'aucune' || er.statut_amitie === 'demande_recue')"
                                    type="button"
                                    @click="ajouterAmiDepuisHistorique(er)"
                                    class="btn btn-ghost"
                                    style="padding: 8px 12px !important; font-size: 0.8rem !important;"
                                >
                                    <UiIcon name="user-plus" :size="14" />
                                    <span>+ Ami</span>
                                </button>
                                <span v-else-if="er.statut_amitie === 'demande_envoyee'" class="status-pill pill-muted">
                                    Invitation envoyée
                                </span>

                                <span v-if="er.deja_signale" class="status-pill pill-gold">
                                    <UiIcon name="flag" :size="12" />
                                    <span>{{ libelleStatutSignalement(er.statut_signalement) }}</span>
                                </span>
                                <button
                                    v-else-if="er.peut_signaler"
                                    type="button"
                                    @click="ouvrirModaleSignalement('recherche_auto', er)"
                                    class="btn btn-danger-soft"
                                    style="padding: 8px 13px !important; font-size: 0.8rem !important;"
                                >
                                    <UiIcon name="flag" :size="14" />
                                    <span>Signaler un problème</span>
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: var(--text-muted); padding: 34px 20px;">Aucun échange automatisé enregistré pour le moment.</p>
                </div>
            </div>

            <!-- SECTION 3 : TRANSFERTS DIRECTS (AUCUN SIGNALEMENT POSSIBLE PAR RÈGLE D'OR) -->
            <div v-if="filtreActif === 'tous' || filtreActif === 'transferts'" class="card card-green" style="width: 100%;">
                <div class="card-title" style="justify-content: space-between; flex-wrap: wrap; margin-bottom: 20px;">
                    <div style="display: flex; align-items: center; gap: 14px;">
                        <div class="icon icon-green">
                            <UiIcon name="upload" :size="20" />
                        </div>
                        <h2>Mes Transferts Directs ({{ mesTransferts.length }})</h2>
                    </div>
                    <RouterLink to="/transfert-simple" class="btn btn-green" style="padding: 9px 15px !important; font-size: 0.84rem !important;">
                        <UiIcon name="plus" :size="15" />
                        <span>Nouveau lien</span>
                    </RouterLink>
                </div>

                <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 28px;">
                    Chargement de vos liens...
                </div>

                <div v-else style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 15px; padding: 8px 14px;">
                    <ul style="list-style: none; padding: 0; margin: 0;" v-if="mesTransferts.length > 0">
                        <li v-for="t in mesTransferts" :key="t.id" class="biblio-row">
                            <div class="activity-row-info">
                                <div class="icon icon-green" style="width: 40px; height: 40px; flex-shrink: 0;">
                                    <UiIcon name="music" :size="18" />
                                </div>
                                <div class="activity-row-text">
                                    <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px;">
                                        <span style="color: var(--text-primary); font-weight: 600; overflow-wrap: anywhere;">{{ formaterNomPiste(t.nom_fichier) }}</span>
                                        <CertifiedStamp :artiste="t.artiste_certifie_pseudo" compact />
                                    </div>
                                    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                                        <span class="mono" style="color: var(--accent-lagoon-ink); font-weight: 700; letter-spacing: 0.08em; background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); padding: 2px 9px; border-radius: 7px; font-size: 0.85rem;">
                                            {{ t.code }}
                                        </span>
                                        <span v-if="t.est_expire" class="status-pill pill-danger">Expiré</span>
                                        <span v-else class="status-pill pill-green">Actif</span>
                                        <span style="color: var(--text-secondary); font-size: 0.82rem;">
                                            <strong style="color: var(--text-primary);">{{ t.telechargements }}</strong><template v-if="t.max_telechargements"> / {{ t.max_telechargements }}</template> téléch.
                                        </span>
                                        <span v-if="t.date_expiration" style="color: var(--text-muted); font-size: 0.78rem;">
                                            • Expire le {{ t.date_expiration }}
                                        </span>
                                    </div>
                                </div>
                            </div>

                            <div class="biblio-actions">
                                <span class="mono" style="color: var(--text-muted); font-size: 0.8rem;">{{ t.date }}</span>

                                <button v-if="!t.est_expire" @click="copierLienTransfert(t.code)" class="btn btn-ghost" style="padding: 8px 13px !important; font-size: 0.83rem !important;">
                                    <UiIcon :name="codeCopie === t.code ? 'check' : 'copy'" :size="14" />
                                    <span>{{ codeCopie === t.code ? 'Copié' : 'Copier' }}</span>
                                </button>

                                <button v-if="!t.est_expire" @click="ouvrirTransfert(t.code)" class="btn btn-green" style="padding: 8px 14px !important; font-size: 0.83rem !important;">
                                    <span>Ouvrir</span>
                                </button>

                                <button @click="supprimerTransfert(t)" class="btn btn-danger-soft" style="padding: 8px 11px !important;" title="Supprimer ce lien">
                                    <UiIcon name="trash" :size="15" />
                                </button>
                            </div>
                        </li>
                    </ul>
                    <p v-else style="text-align: center; color: var(--text-muted); padding: 34px 20px;">Vous n'avez encore créé aucun lien de transfert direct.</p>
                </div>
            </div>
        </main>

        <!-- MODALE SIGNALER UN PROBLÈME SUR UN ÉCHANGE -->
        <div v-if="cibleSignalement" class="modal-overlay" style="display: flex;" @click="cibleSignalement = null">
            <div class="card card-yellow" style="max-width: 540px; width: 100%; max-height: 92vh; overflow-y: auto;" @click.stop>
                <div class="card-title" style="justify-content: space-between; margin-bottom: 14px;">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <div class="icon icon-yellow">
                            <UiIcon name="flag" :size="19" />
                        </div>
                        <h2>Signaler un problème</h2>
                    </div>
                    <button type="button" @click="cibleSignalement = null" style="background: none; border: none; color: var(--text-secondary); cursor: pointer;">
                        <UiIcon name="x" :size="18" />
                    </button>
                </div>

                <p style="font-size: 0.9rem; color: var(--text-secondary); margin-bottom: 18px;">
                    Échange avec <strong style="color: var(--text-primary);">{{ cibleSignalement.autre_dj }}</strong>
                    <span style="display: block; font-size: 0.82rem; color: var(--accent-coral); font-weight: 600; margin-top: 3px;">{{ cibleSignalement.label_contexte }}</span>
                </p>

                <form @submit.prevent="envoyerSignalement" style="display: flex; flex-direction: column; gap: 16px;">
                    <div>
                        <label style="display: block; color: var(--text-primary); font-size: 0.86rem; font-weight: 700; margin-bottom: 8px;">
                            Motif du signalement
                        </label>
                        <div style="display: flex; flex-direction: column; gap: 8px;">
                            <label
                                v-for="opt in MOTIFS_OPTIONS"
                                :key="opt.value"
                                style="display: flex; align-items: flex-start; gap: 10px; padding: 11px 13px; border-radius: 12px; cursor: pointer; font-size: 0.85rem; color: var(--text-primary);"
                                :style="motifSignalement === opt.value
                                    ? 'background: var(--accent-coral-soft); border: 1px solid var(--accent-coral-border);'
                                    : 'background: var(--bg-deep); border: 1px solid var(--border-subtle);'"
                            >
                                <input
                                    type="radio"
                                    name="motif-signalement"
                                    :value="opt.value"
                                    v-model="motifSignalement"
                                    style="accent-color: var(--accent-coral); margin-top: 3px;"
                                >
                                <span>{{ opt.label }}</span>
                            </label>
                        </div>
                    </div>

                    <div>
                        <label style="display: block; color: var(--text-primary); font-size: 0.86rem; font-weight: 700; margin-bottom: 8px;">
                            Précisions utiles (optionnel)
                        </label>
                        <textarea
                            v-model="detailsSignalement"
                            rows="3"
                            maxlength="1200"
                            placeholder="Ex : le fichier coupe net à 0:52 ou l'audio est un enregistrement micro..."
                            class="input-field yellow-focus"
                            style="resize: vertical;"
                        ></textarea>
                    </div>

                    <div style="background: var(--bg-deep); border: 1px solid var(--border-subtle); border-radius: 12px; padding: 12px 14px; font-size: 0.8rem; color: var(--text-secondary); line-height: 1.5;">
                        L'administrateur pourra vérifier l'archive confidentielle de la salle ainsi que l'intégralité des deux pistes audio. En cas d'arnaque confirmée, la piste échangée est retirée de la bibliothèque du fraudeur et son compte est banni.
                    </div>

                    <div style="display: flex; gap: 10px; justify-content: flex-end;">
                        <button type="button" @click="cibleSignalement = null" class="btn btn-ghost">Annuler</button>
                        <button type="submit" class="btn btn-yellow" :disabled="isSendingReport">
                            <UiIcon name="flag" :size="15" />
                            <span>{{ isSendingReport ? 'Transmission...' : 'Envoyer le signalement' }}</span>
                        </button>
                    </div>
                </form>
            </div>
        </div>
    </div>
</template>

<style scoped>
.activity-row-info {
    display: flex;
    align-items: flex-start;
    gap: 14px;
    flex: 1 1 280px;
    min-width: 0;
}

.activity-row-text {
    min-width: 0;
    flex: 1;
    overflow-wrap: anywhere;
    word-break: break-word;
}
</style>
