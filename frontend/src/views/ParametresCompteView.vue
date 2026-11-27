<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const profil = ref({
    pseudo: '',
    email: '',
    date_creation: '',
    est_admin: false,
    est_artiste: false,
    statut_demande_artiste: 'aucune',
    lien_reseau_artiste: '',
    a_cle_secours: false
})

const nouvelEmail = ref('')
const mdpPourEmail = ref('')
const isSavingEmail = ref(false)

const mdpActuel = ref('')
const nouveauMdp = ref('')
const confirmMdp = ref('')
const isSavingMdp = ref(false)

const cleSecoursGeneree = ref('')
const isGeneratingKey = ref(false)

const lienReseauDemande = ref('')
const isSendingDemandeArtiste = ref(false)

const mdpSuppression = ref('')
const isDeletingAccount = ref(false)

const chargerProfil = async () => {
    if (!token) {
        router.push('/connexion')
        return
    }
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/moi', {
            headers: { 'Authorization': `Bearer ${token}` }
        })
        if (!res.ok) {
            router.push('/connexion')
            return
        }
        const data = await res.json()
        if (data.est_invite) {
            router.push('/connexion')
            return
        }
        profil.value = data
        nouvelEmail.value = data.email
        lienReseauDemande.value = data.lien_reseau_artiste || ''
    } catch (e) {
        showToast("Impossible de charger vos paramètres.", 'error')
    } finally {
        isLoading.value = false
    }
}

const enregistrerEmail = async () => {
    if (!nouvelEmail.value || !mdpPourEmail.value) return
    isSavingEmail.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/modifier-email', {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                nouvel_email: nouvelEmail.value,
                mot_de_passe_actuel: mdpPourEmail.value
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Erreur lors de la mise à jour de l'email.", 'error')
        } else {
            profil.value.email = data.email
            mdpPourEmail.value = ''
            showToast("Adresse email mise à jour.", 'success')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSavingEmail.value = false
    }
}

const enregistrerMotDePasse = async () => {
    if (nouveauMdp.value !== confirmMdp.value) {
        showToast("Les nouveaux mots de passe ne correspondent pas.", 'warning')
        return
    }
    if (nouveauMdp.value.length < 6) {
        showToast("Le nouveau mot de passe doit contenir au moins 6 caractères.", 'warning')
        return
    }

    isSavingMdp.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/modifier-mot-de-passe', {
            method: 'PUT',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                mot_de_passe_actuel: mdpActuel.value,
                nouveau_mot_de_passe: nouveauMdp.value
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Erreur lors du changement de mot de passe.", 'error')
        } else {
            mdpActuel.value = ''
            nouveauMdp.value = ''
            confirmMdp.value = ''
            showToast("Mot de passe modifié avec succès.", 'success')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSavingMdp.value = false
    }
}

const genererCleSecours = async () => {
    isGeneratingKey.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/cle-secours/generer', {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible de générer la clé.", 'error')
        } else {
            cleSecoursGeneree.value = data.cle_secours
            profil.value.a_cle_secours = true
            showToast("Nouvelle Clé de Secours générée. Conservez-la précieusement.", 'success', 5000)
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isGeneratingKey.value = false
    }
}

const copierCleSecours = () => {
    if (!cleSecoursGeneree.value) return
    navigator.clipboard.writeText(cleSecoursGeneree.value)
    showToast("Clé de Secours copiée.", 'success')
}

const envoyerDemandeArtiste = async () => {
    isSendingDemandeArtiste.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/demander-statut-artiste', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                lien_reseau_artiste: lienReseauDemande.value
            })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Impossible d'envoyer la demande.", 'error')
        } else {
            profil.value.statut_demande_artiste = data.statut_demande_artiste
            profil.value.lien_reseau_artiste = data.lien_reseau_artiste || ''
            showToast(data.message || "Demande transmise à l'administration.", 'success')
        }
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSendingDemandeArtiste.value = false
    }
}

const supprimerMonCompte = async () => {
    if (!mdpSuppression.value) return
    const ok = await askConfirm({
        title: 'Supprimer définitivement votre compte ?',
        message: "Votre bibliothèque, vos liens actifs et vos données personnelles seront supprimés de façon irréversible.",
        confirmText: 'Supprimer mon compte',
        danger: true
    })
    if (!ok) return

    isDeletingAccount.value = true
    try {
        const res = await fetch('http://localhost:8000/api/utilisateurs/supprimer-compte', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ mot_de_passe: mdpSuppression.value })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Suppression impossible.", 'error')
            return
        }
        localStorage.removeItem('token')
        localStorage.removeItem('pseudo')
        showToast(data.message || "Votre compte a été supprimé.", 'info', 4500)
        router.push('/')
    } catch (e) {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isDeletingAccount.value = false
    }
}

onMounted(() => {
    chargerProfil()
})
</script>

<template>
    <div class="page-shell">
        <header class="main-header">
            <div class="eyebrow-tag eyebrow-gold">
                <UiIcon name="settings" :size="14" />
                <span>Sécurité & Identifiants</span>
            </div>
            <h1>Paramètres de <span class="highlight">{{ profil.pseudo || 'mon compte' }}</span></h1>
            <p>Mettez à jour votre adresse email, votre mot de passe et votre clé personnelle de récupération.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: #98a09c; padding: 52px;">
            Chargement de votre profil...
        </div>

        <template v-else>
            <main class="dashboard" style="margin-bottom: 28px;">
                <div class="card card-yellow">
                    <div class="card-title">
                        <div class="icon icon-yellow">
                            <UiIcon name="mail" :size="20" />
                        </div>
                        <h2>Adresse Email</h2>
                    </div>
                    <p style="margin-bottom: 22px;">
                        Email actuel : <strong style="color: #f4f6f5;">{{ profil.email }}</strong>
                    </p>

                    <form @submit.prevent="enregistrerEmail" style="display: flex; flex-direction: column; gap: 14px;">
                        <input v-model="nouvelEmail" type="email" placeholder="Nouvelle adresse email" class="input-field yellow-focus" required>
                        <input v-model="mdpPourEmail" type="password" placeholder="Confirmez avec votre mot de passe actuel" class="input-field yellow-focus" required>
                        <button type="submit" class="btn btn-yellow" :disabled="isSavingEmail">
                            <UiIcon name="check" :size="16" />
                            <span>{{ isSavingEmail ? 'Mise à jour...' : 'Enregistrer le nouvel email' }}</span>
                        </button>
                    </form>
                </div>

                <div class="card card-green">
                    <div class="card-title">
                        <div class="icon icon-green">
                            <UiIcon name="lock" :size="20" />
                        </div>
                        <h2>Mot de passe</h2>
                    </div>
                    <p style="margin-bottom: 22px;">
                        Choisissez un mot de passe robuste d'au moins 6 caractères.
                    </p>

                    <form @submit.prevent="enregistrerMotDePasse" style="display: flex; flex-direction: column; gap: 14px;">
                        <input v-model="mdpActuel" type="password" placeholder="Mot de passe actuel" class="input-field green-focus" required>
                        <input v-model="nouveauMdp" type="password" placeholder="Nouveau mot de passe" class="input-field green-focus" required>
                        <input v-model="confirmMdp" type="password" placeholder="Confirmez le nouveau mot de passe" class="input-field green-focus" required>
                        <button type="submit" class="btn btn-green" :disabled="isSavingMdp">
                            <UiIcon name="check" :size="16" />
                            <span>{{ isSavingMdp ? 'Enregistrement...' : 'Changer mon mot de passe' }}</span>
                        </button>
                    </form>
                </div>
            </main>

            <!-- STATUT ARTISTE VÉRIFIÉ -->
            <section class="card card-green" style="max-width: 1060px; width: 100%; margin: 0 auto 28px auto;">
                <div class="card-title">
                    <div class="icon icon-green">
                        <UiIcon name="badge-check" :size="20" />
                    </div>
                    <h2>Statut Artiste Vérifié</h2>
                </div>

                <template v-if="profil.est_artiste">
                    <p style="margin-bottom: 18px;">
                        Votre compte est officiellement vérifié. Tous les morceaux que vous déposez reçoivent automatiquement le tampon
                        <strong style="color: #F4C457;">Officiel — {{ profil.pseudo }}</strong> et votre accès Premium est inclus.
                    </p>
                    <div style="display: flex; align-items: center; gap: 14px; flex-wrap: wrap;">
                        <span class="status-pill pill-green">
                            <UiIcon name="badge-check" :size="14" />
                            <span>Compte Artiste Vérifié actif</span>
                        </span>
                        <button type="button" @click="router.push('/espace-artiste')" class="btn btn-yellow" style="width: auto; padding: 11px 20px;">
                            <UiIcon name="badge-check" :size="16" />
                            <span>Ouvrir mon Espace Artiste</span>
                        </button>
                    </div>
                </template>

                <template v-else-if="profil.statut_demande_artiste === 'en_attente'">
                    <p style="margin-bottom: 16px;">
                        Votre demande de certification Artiste est en cours d'examen manuel par l'administration. Votre compte fonctionne normalement en attendant.
                    </p>
                    <div style="margin-bottom: 18px;">
                        <span class="status-pill pill-gold">
                            <UiIcon name="clock" :size="13" />
                            <span>Vérification manuelle en attente</span>
                        </span>
                    </div>
                    <form @submit.prevent="envoyerDemandeArtiste" style="display: flex; gap: 12px; flex-wrap: wrap;">
                        <input
                            v-model="lienReseauDemande"
                            type="text"
                            placeholder="Lien vers votre profil Instagram, TikTok ou YouTube"
                            class="input-field green-focus"
                            style="flex: 1; min-width: 240px;"
                        >
                        <button type="submit" class="btn btn-ghost" style="width: auto;" :disabled="isSendingDemandeArtiste">
                            <span>Mettre à jour mon lien</span>
                        </button>
                    </form>
                </template>

                <template v-else>
                    <p style="margin-bottom: 18px;">
                        Vous produisez vos propres morceaux ou dédicaces ? Demandez la certification Artiste Vérifié pour débloquer l'Espace Artiste, le tampon d'authenticité SHA-256, les livraisons privées en 1 clic et vos statistiques de propagation.
                    </p>
                    <div v-if="profil.statut_demande_artiste === 'refuse'" style="margin-bottom: 14px;">
                        <span class="status-pill pill-danger">Demande précédente non retenue — précisez votre profil officiel ci-dessous</span>
                    </div>
                    <form @submit.prevent="envoyerDemandeArtiste" style="display: flex; gap: 12px; flex-wrap: wrap;">
                        <input
                            v-model="lienReseauDemande"
                            type="text"
                            placeholder="Lien officiel Instagram, TikTok ou YouTube (recommandé)"
                            class="input-field green-focus"
                            style="flex: 1; min-width: 240px;"
                        >
                        <button type="submit" class="btn btn-green" style="width: auto;" :disabled="isSendingDemandeArtiste">
                            <UiIcon name="badge-check" :size="16" />
                            <span>{{ isSendingDemandeArtiste ? 'Envoi...' : 'Demander le statut Artiste' }}</span>
                        </button>
                    </form>
                </template>
            </section>

            <section class="card card-yellow" style="max-width: 1060px; width: 100%; margin: 0 auto;">
                <div class="card-title">
                    <div class="icon icon-yellow">
                        <UiIcon name="key" :size="20" />
                    </div>
                    <h2>Clé de Secours DJ</h2>
                </div>
                <p style="margin-bottom: 18px;">
                    Générez une clé unique (format <code style="color: #F4C457;">DJ-XXXX-XXXX</code>) à conserver en lieu sûr.
                    En cas d'oubli de votre mot de passe, elle vous permet de débloquer instantanément votre compte.
                </p>

                <div style="margin-bottom: 18px;">
                    <span v-if="profil.a_cle_secours" class="status-pill pill-green">
                        <UiIcon name="check" :size="13" />
                        <span>Clé de Secours active sur votre compte</span>
                    </span>
                    <span v-else class="status-pill pill-gold">
                        <UiIcon name="alert" :size="13" />
                        <span>Aucune Clé de Secours configurée</span>
                    </span>
                </div>

                <div v-if="cleSecoursGeneree" style="background: rgba(80, 227, 128, 0.08); border: 1px solid rgba(80, 227, 128, 0.3); border-radius: 12px; padding: 18px 20px; margin-bottom: 20px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 14px;">
                    <div>
                        <div style="font-size: 0.78rem; color: #98a09c; margin-bottom: 4px;">Nouvelle Clé de Secours (affichée une seule fois) :</div>
                        <strong class="mono" style="font-size: 1.35rem; color: #50E380; letter-spacing: 0.1em;">{{ cleSecoursGeneree }}</strong>
                    </div>
                    <button type="button" @click="copierCleSecours" class="btn btn-green" style="padding: 10px 16px !important;">
                        <UiIcon name="copy" :size="15" />
                        <span>Copier</span>
                    </button>
                </div>

                <button type="button" @click="genererCleSecours" class="btn btn-ghost" :disabled="isGeneratingKey">
                    <UiIcon name="refresh" :size="16" />
                    <span>{{ profil.a_cle_secours ? 'Régénérer une nouvelle clé' : 'Générer ma Clé de Secours' }}</span>
                </button>
            </section>

            <!-- SUPPRESSION DU COMPTE & DES DONNÉES (RGPD) -->
            <section v-if="!profil.est_admin" class="card" style="max-width: 1060px; width: 100%; margin: 28px auto 0 auto; border-color: rgba(227, 80, 80, 0.25);">
                <div class="card-title">
                    <div class="icon icon-yellow" style="color: #E35050; border-color: rgba(227,80,80,0.3); background: rgba(227,80,80,0.08);">
                        <UiIcon name="trash" :size="19" />
                    </div>
                    <h2>Supprimer mon compte et mes données</h2>
                </div>
                <p style="margin-bottom: 18px;">
                    Conformément à notre Politique de confidentialité, vous pouvez effacer votre compte, votre bibliothèque et vos liens actifs à tout moment. Les fichiers audio dont vous étiez l'unique détenteur seront également supprimés du disque serveur.
                </p>
                <form @submit.prevent="supprimerMonCompte" style="display: flex; gap: 12px; flex-wrap: wrap;">
                    <input
                        v-model="mdpSuppression"
                        type="password"
                        placeholder="Confirmez avec votre mot de passe actuel"
                        class="input-field"
                        style="flex: 1; min-width: 240px;"
                        required
                    >
                    <button type="submit" class="btn btn-danger-soft" :disabled="isDeletingAccount || !mdpSuppression">
                        <UiIcon name="trash" :size="15" />
                        <span>{{ isDeletingAccount ? 'Suppression...' : 'Supprimer définitivement mon compte' }}</span>
                    </button>
                </form>
            </section>
        </template>
    </div>
</template>
