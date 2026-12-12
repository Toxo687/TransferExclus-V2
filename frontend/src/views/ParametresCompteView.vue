<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, askConfirm } from '../utils/toast'
import { currentTheme, setTheme } from '../utils/theme'
import { premiumVisiblePourMoi } from '../utils/siteConfig'
import UiIcon from '../components/UiIcon.vue'

const choisirTheme = (mode) => {
    if (currentTheme.value === mode) return
    setTheme(mode)
    showToast(mode === 'dark' ? 'Thème sombre activé.' : 'Thème clair activé.', 'success', 2200)
}

const router = useRouter()
let token = localStorage.getItem('token')

const isLoading = ref(true)
const profil = ref({
    pseudo: '',
    email: '',
    date_creation: '',
    est_admin: false,
    est_artiste: false,
    statut_demande_artiste: 'aucune',
    lien_reseau_artiste: '',
    a_cle_secours: false,
    compte_google: false,
    mot_de_passe_defini: true,
    email_en_attente: null
})

const nouvelEmail = ref('')
const mdpPourEmail = ref('')
const isSavingEmail = ref(false)
const codeChangementEmail = ref('')
const isConfirmingEmail = ref(false)

const mdpActuel = ref('')
const nouveauMdp = ref('')
const confirmMdp = ref('')
const isSavingMdp = ref(false)

const cleSecoursGeneree = ref('')
const isGeneratingKey = ref(false)

const lienReseauDemande = ref('')
const isSendingDemandeArtiste = ref(false)

const mdpSuppression = ref('')
const confirmationSuppression = ref('')
const isDeletingAccount = ref(false)

const chargerProfil = async () => {
    if (!token) {
        router.push('/connexion')
        return
    }
    try {
        const res = await fetch('/api/utilisateurs/moi', {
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
    } catch {
        showToast("Impossible de charger vos paramètres.", 'error')
    } finally {
        isLoading.value = false
    }
}

const enregistrerEmail = async () => {
    if (!nouvelEmail.value || !mdpPourEmail.value) return
    isSavingEmail.value = true
    try {
        const res = await fetch('/api/utilisateurs/modifier-email', {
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
            showToast(data.detail || "Erreur lors de la demande de changement d'email.", 'error')
        } else {
            // L'email du compte ne change qu'après saisie du code reçu sur la nouvelle adresse
            profil.value.email_en_attente = data.email_en_attente
            mdpPourEmail.value = ''
            codeChangementEmail.value = ''
            showToast(data.message || 'Code envoyé à la nouvelle adresse.', 'success', 5000)
        }
    } catch {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSavingEmail.value = false
    }
}

const confirmerChangementEmail = async () => {
    const code = codeChangementEmail.value.replace(/\D/g, '')
    if (code.length !== 6) {
        showToast('Le code contient 6 chiffres.', 'warning')
        return
    }
    isConfirmingEmail.value = true
    try {
        const res = await fetch('/api/utilisateurs/modifier-email/confirmer', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ code })
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || 'Code invalide.', 'error')
            if (res.status === 400 && /expiré|invalidé|déjà utilisée/.test(data.detail || '')) {
                profil.value.email_en_attente = null
            }
            return
        }
        // Les autres sessions sont révoquées : on garde la nouvelle session émise par le serveur
        token = data.access_token
        localStorage.setItem('token', data.access_token)
        profil.value.email = data.email
        profil.value.email_en_attente = null
        nouvelEmail.value = data.email
        codeChangementEmail.value = ''
        showToast('Adresse email confirmée et mise à jour. Vos autres sessions ont été déconnectées.', 'success', 5000)
    } catch {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isConfirmingEmail.value = false
    }
}

const annulerChangementEmail = async () => {
    try {
        await fetch('/api/utilisateurs/modifier-email/annuler', {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` }
        })
    } catch {
        // Le changement expirera de lui-même
    }
    profil.value.email_en_attente = null
    codeChangementEmail.value = ''
    nouvelEmail.value = profil.value.email
}

const enregistrerMotDePasse = async () => {
    if (nouveauMdp.value !== confirmMdp.value) {
        showToast("Les nouveaux mots de passe ne correspondent pas.", 'warning')
        return
    }
    if (nouveauMdp.value.length < 8) {
        showToast("Le nouveau mot de passe doit contenir au moins 8 caractères.", 'warning')
        return
    }

    isSavingMdp.value = true
    try {
        const res = await fetch('/api/utilisateurs/modifier-mot-de-passe', {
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
            if (data.access_token) {
                localStorage.setItem('token', data.access_token)
                token = data.access_token
            }
            mdpActuel.value = ''
            nouveauMdp.value = ''
            confirmMdp.value = ''
            showToast(data.message || "Mot de passe modifié avec succès.", 'success')
        }
    } catch {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSavingMdp.value = false
    }
}

const genererCleSecours = async () => {
    isGeneratingKey.value = true
    try {
        const res = await fetch('/api/utilisateurs/cle-secours/generer', {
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
    } catch {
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
        const res = await fetch('/api/utilisateurs/demander-statut-artiste', {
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
    } catch {
        showToast("Impossible de joindre le serveur.", 'error')
    } finally {
        isSendingDemandeArtiste.value = false
    }
}

const supprimerMonCompte = async () => {
    if (profil.value.est_admin) return
    const requiertMotDePasse = profil.value.mot_de_passe_defini && !profil.value.compte_google
    if (requiertMotDePasse) {
        if (!mdpSuppression.value) return
    } else {
        if (confirmationSuppression.value.trim().toUpperCase() !== 'SUPPRIMER') {
            showToast("Tapez exactement SUPPRIMER pour confirmer la suppression.", 'warning')
            return
        }
    }

    const ok = await askConfirm({
        title: 'Supprimer définitivement votre compte ?',
        message: "Votre bibliothèque, vos dossiers, vos amis, vos liens actifs et vos données personnelles seront supprimés de façon irréversible.",
        confirmText: 'Supprimer mon compte',
        danger: true
    })
    if (!ok) return

    isDeletingAccount.value = true
    try {
        const payload = requiertMotDePasse
            ? { mot_de_passe: mdpSuppression.value }
            : { confirmation_texte: confirmationSuppression.value.trim() }

        const res = await fetch('/api/utilisateurs/supprimer-compte', {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(payload)
        })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) {
            showToast(data.detail || "Suppression impossible.", 'error')
            return
        }
        localStorage.removeItem('token')
        localStorage.removeItem('pseudo')
        sessionStorage.removeItem('guest_token')
        sessionStorage.removeItem('guest_pseudo')
        showToast(data.message || "Votre compte a été supprimé.", 'info', 4500)
        router.push('/')
    } catch {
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
            <h1>Paramètres du compte</h1>
            <p>Apparence, identifiants, certification artiste, clé de secours et gestion de vos données.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: var(--text-muted); padding: 52px;">
            Chargement de votre profil...
        </div>

        <template v-else>
            <!-- APPARENCE : THÈME CLAIR / THÈME SOMBRE -->
            <section class="card" style="max-width: 1060px; width: 100%; margin: 0 auto 24px auto;">
                <div class="card-title">
                    <div class="icon">
                        <UiIcon :name="currentTheme === 'dark' ? 'moon' : 'sun'" :size="20" />
                    </div>
                    <div>
                        <h2>Apparence</h2>
                        <p style="margin: 2px 0 0 0; font-size: 0.84rem; color: var(--text-secondary);">
                            Choisissez le thème enregistré sur cet appareil.
                        </p>
                    </div>
                </div>

                <div class="theme-picker-grid">
                    <button
                        type="button"
                        class="theme-option-card"
                        :class="{ 'is-selected': currentTheme === 'light' }"
                        :aria-pressed="currentTheme === 'light'"
                        @click="choisirTheme('light')"
                    >
                        <div class="theme-preview theme-preview-light" aria-hidden="true">
                            <div class="tp-bar">
                                <span class="tp-dot tp-coral"></span>
                                <span class="tp-dot tp-lagoon"></span>
                            </div>
                            <div class="tp-card">
                                <span class="tp-line tp-line-lg"></span>
                                <span class="tp-line tp-line-sm"></span>
                            </div>
                        </div>
                        <div class="theme-option-meta">
                            <div class="theme-option-head">
                                <span class="theme-option-label">
                                    <UiIcon name="sun" :size="15" />
                                    <span>Thème clair</span>
                                </span>
                                <span v-if="currentTheme === 'light'" class="theme-active-check">
                                    <UiIcon name="check" :size="13" />
                                </span>
                            </div>
                            <span class="theme-option-desc">Sable solaire · lumineux et naturel</span>
                        </div>
                    </button>

                    <button
                        type="button"
                        class="theme-option-card"
                        :class="{ 'is-selected': currentTheme === 'dark' }"
                        :aria-pressed="currentTheme === 'dark'"
                        @click="choisirTheme('dark')"
                    >
                        <div class="theme-preview theme-preview-dark" aria-hidden="true">
                            <div class="tp-bar">
                                <span class="tp-dot tp-coral"></span>
                                <span class="tp-dot tp-lagoon"></span>
                            </div>
                            <div class="tp-card">
                                <span class="tp-line tp-line-lg"></span>
                                <span class="tp-line tp-line-sm"></span>
                            </div>
                        </div>
                        <div class="theme-option-meta">
                            <div class="theme-option-head">
                                <span class="theme-option-label">
                                    <UiIcon name="moon" :size="15" />
                                    <span>Thème sombre</span>
                                </span>
                                <span v-if="currentTheme === 'dark'" class="theme-active-check">
                                    <UiIcon name="check" :size="13" />
                                </span>
                            </div>
                            <span class="theme-option-desc">Charbon chaud · reposant le soir</span>
                        </div>
                    </button>
                </div>
            </section>

            <main class="dashboard" style="margin-bottom: 28px;">
                <div class="card card-yellow">
                    <div class="card-title">
                        <div class="icon icon-yellow">
                            <UiIcon name="mail" :size="20" />
                        </div>
                        <h2>Adresse Email</h2>
                    </div>
                    <p style="margin-bottom: 22px;">
                        Email actuel : <strong style="color: var(--text-primary);">{{ profil.email }}</strong>
                    </p>

                    <form v-if="profil.email_en_attente" @submit.prevent="confirmerChangementEmail" style="display: flex; flex-direction: column; gap: 14px;">
                        <div style="background: var(--accent-mango-soft); border: 1px solid var(--accent-mango-border); color: var(--accent-mango-ink); padding: 12px 14px; border-radius: 12px; font-size: 0.85rem; line-height: 1.5;">
                            Un code a été envoyé à <strong>{{ profil.email_en_attente }}</strong> (valable 15 minutes).
                            Votre adresse actuelle reste active tant que vous ne l'avez pas saisi.
                        </div>
                        <input
                            v-model="codeChangementEmail"
                            type="text"
                            inputmode="numeric"
                            autocomplete="one-time-code"
                            maxlength="6"
                            placeholder="Code à 6 chiffres"
                            aria-label="Code reçu sur la nouvelle adresse"
                            class="input-field yellow-focus mono"
                            style="letter-spacing: 0.3em; text-align: center; font-weight: 700;"
                            required
                        >
                        <button type="submit" class="btn btn-yellow" :disabled="isConfirmingEmail">
                            <UiIcon name="check" :size="16" />
                            <span>{{ isConfirmingEmail ? 'Vérification...' : 'Confirmer la nouvelle adresse' }}</span>
                        </button>
                        <button type="button" @click="annulerChangementEmail" style="background: none; border: none; color: var(--text-secondary); cursor: pointer; font-size: 0.84rem; font-family: inherit;">
                            Annuler ou changer d'adresse
                        </button>
                    </form>

                    <form v-else @submit.prevent="enregistrerEmail" style="display: flex; flex-direction: column; gap: 14px;">
                        <input v-model="nouvelEmail" type="email" placeholder="Nouvelle adresse email" class="input-field yellow-focus" required>
                        <input v-model="mdpPourEmail" type="password" placeholder="Confirmez avec votre mot de passe actuel" class="input-field yellow-focus" required>
                        <button type="submit" class="btn btn-yellow" :disabled="isSavingEmail">
                            <UiIcon name="check" :size="16" />
                            <span>{{ isSavingEmail ? 'Envoi du code...' : 'Recevoir un code sur la nouvelle adresse' }}</span>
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
                    <template v-if="profil.mot_de_passe_defini">
                        <p style="margin-bottom: 22px;">
                            Choisissez un mot de passe robuste d'au moins 8 caractères (déconnecte automatiquement les autres sessions).
                        </p>

                        <form @submit.prevent="enregistrerMotDePasse" style="display: flex; flex-direction: column; gap: 14px;">
                            <input v-model="mdpActuel" type="password" placeholder="Mot de passe actuel" class="input-field green-focus" required>
                            <input v-model="nouveauMdp" type="password" placeholder="Nouveau mot de passe (8 caractères min.)" class="input-field green-focus" required>
                            <input v-model="confirmMdp" type="password" placeholder="Confirmez le nouveau mot de passe" class="input-field green-focus" required>
                            <button type="submit" class="btn btn-green" :disabled="isSavingMdp">
                                <UiIcon name="check" :size="16" />
                                <span>{{ isSavingMdp ? 'Enregistrement...' : 'Changer mon mot de passe' }}</span>
                            </button>
                        </form>
                    </template>
                    <p v-else style="margin-bottom: 0; color: var(--text-secondary); font-size: 0.9rem; line-height: 1.55;">
                        Votre connexion est gérée directement par <strong>Google</strong> (aucun mot de passe local stocké sur TrackDeck).
                    </p>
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
                        Votre compte est officiellement vérifié. Vous pouvez certifier vos propres morceaux depuis votre Studio Artiste avec le tampon
                        <strong style="color: var(--accent-mango-ink);">Officiel — {{ profil.pseudo }}</strong><template v-if="premiumVisiblePourMoi"> et votre accès Premium est inclus</template>.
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
                        Vous produisez vos propres morceaux ou dédicaces ? Demandez la certification Artiste Vérifié pour débloquer l'Espace Artiste, le tampon d'authenticité officiel, les livraisons privées en 1 clic et vos statistiques de propagation.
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
                    Générez une clé unique (format <code style="color: var(--accent-coral); font-weight: 700;">DJ-XXXX-XXXX</code>) à conserver en lieu sûr.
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

                <div v-if="cleSecoursGeneree" style="background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); border-radius: 14px; padding: 18px 20px; margin-bottom: 20px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 14px;">
                    <div>
                        <div style="font-size: 0.79rem; color: var(--text-secondary); margin-bottom: 4px;">Nouvelle Clé de Secours (affichée une seule fois) :</div>
                        <strong class="mono" style="font-size: 1.35rem; color: var(--accent-lagoon-ink); letter-spacing: 0.1em;">{{ cleSecoursGeneree }}</strong>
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
            <section class="card" style="max-width: 1060px; width: 100%; margin: 28px auto 0 auto; border-color: var(--accent-danger-border);">
                <div class="card-title">
                    <div class="icon icon-danger">
                        <UiIcon name="trash" :size="19" />
                    </div>
                    <h2>Supprimer mon compte et mes données</h2>
                </div>
                <p style="margin-bottom: 18px;">
                    Conformément à notre Politique de confidentialité, vous pouvez effacer votre compte, votre bibliothèque, vos dossiers et vos liens actifs à tout moment. Les fichiers audio dont vous étiez l'unique détenteur seront également supprimés du disque serveur.
                </p>

                <div v-if="profil.est_admin" style="padding: 13px 15px; border-radius: 12px; background: var(--accent-mango-soft); border: 1px solid var(--accent-mango-border); color: var(--accent-mango-ink); font-size: 0.86rem; font-weight: 600; display: flex; align-items: center; gap: 9px;">
                    <UiIcon name="shield" :size="16" />
                    <span>Protection administrateur active : un compte administrateur ne peut pas être supprimé depuis les paramètres afin d'éviter la perte d'accès à l'administration.</span>
                </div>

                <form v-else-if="profil.mot_de_passe_defini && !profil.compte_google" @submit.prevent="supprimerMonCompte" style="display: flex; gap: 12px; flex-wrap: wrap;">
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

                <form v-else @submit.prevent="supprimerMonCompte" style="display: flex; flex-direction: column; gap: 12px;">
                    <p style="margin: 0; font-size: 0.85rem; color: var(--text-secondary);">
                        Votre compte est connecté via Google (sans mot de passe local). Tapez <strong class="mono" style="color: var(--accent-danger-ink);">SUPPRIMER</strong> ci-dessous pour confirmer l'effacement définitif.
                    </p>
                    <div style="display: flex; gap: 12px; flex-wrap: wrap;">
                        <input
                            v-model="confirmationSuppression"
                            type="text"
                            placeholder="Tapez SUPPRIMER pour confirmer"
                            class="input-field"
                            style="flex: 1; min-width: 240px;"
                            required
                        >
                        <button
                            type="submit"
                            class="btn btn-danger-soft"
                            :disabled="isDeletingAccount || confirmationSuppression.trim().toUpperCase() !== 'SUPPRIMER'"
                        >
                            <UiIcon name="trash" :size="15" />
                            <span>{{ isDeletingAccount ? 'Suppression...' : 'Supprimer définitivement mon compte' }}</span>
                        </button>
                    </div>
                </form>
            </section>
        </template>
    </div>
</template>

<style scoped>
.theme-picker-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    margin-top: 16px;
}

.theme-option-card {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 12px;
    border-radius: 15px;
    border: 1.5px solid var(--border-subtle);
    background: var(--bg-subtle);
    color: var(--text-primary);
    text-align: left;
    cursor: pointer;
    font-family: inherit;
    transition: border-color 0.16s ease, background-color 0.16s ease, transform 0.12s ease;
}

.theme-option-card:hover {
    border-color: var(--border-strong);
}

.theme-option-card:active {
    transform: scale(0.985);
}

.theme-option-card.is-selected {
    border-color: var(--accent-coral);
    background: var(--accent-coral-soft);
}

.theme-preview {
    height: 76px;
    border-radius: 10px;
    padding: 9px 10px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    border: 1px solid rgba(0, 0, 0, 0.08);
}

.theme-preview-light {
    background: #FAF6EE;
    border-color: #EAE2D4;
}

.theme-preview-dark {
    background: #141210;
    border-color: #2F2A24;
}

.tp-bar {
    display: flex;
    align-items: center;
    gap: 5px;
}

.tp-dot {
    width: 8px;
    height: 8px;
    border-radius: 999px;
}

.tp-coral {
    background: #F04E2F;
}

.tp-lagoon {
    background: #0B9E8E;
}

.tp-card {
    flex: 1;
    border-radius: 7px;
    padding: 8px 9px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 6px;
}

.theme-preview-light .tp-card {
    background: #FFFFFF;
    border: 1px solid #EAE2D4;
}

.theme-preview-dark .tp-card {
    background: #1E1B18;
    border: 1px solid #2F2A24;
}

.tp-line {
    display: block;
    height: 6px;
    border-radius: 999px;
}

.tp-line-lg {
    width: 68%;
}

.tp-line-sm {
    width: 42%;
    opacity: 0.55;
}

.theme-preview-light .tp-line {
    background: #171512;
}

.theme-preview-dark .tp-line {
    background: #F4EFE6;
}

.theme-option-meta {
    display: flex;
    flex-direction: column;
    gap: 3px;
}

.theme-option-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}

.theme-option-label {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-weight: 800;
    font-size: 0.93rem;
    color: var(--text-primary);
}

.theme-active-check {
    width: 22px;
    height: 22px;
    border-radius: 999px;
    background: var(--accent-coral);
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.theme-option-desc {
    font-size: 0.78rem;
    color: var(--text-secondary);
}

@media (max-width: 520px) {
    .theme-picker-grid {
        grid-template-columns: 1fr;
    }
}
</style>
