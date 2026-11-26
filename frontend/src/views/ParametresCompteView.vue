<script setup>
import { ref, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { showToast } from '../utils/toast'

const router = useRouter()
const token = localStorage.getItem('token')

const isLoading = ref(true)
const profil = ref({ pseudo: '', email: '', date_creation: '', est_admin: false, a_cle_secours: false })

// Formulaire Email
const nouvelEmail = ref('')
const mdpPourEmail = ref('')
const isSavingEmail = ref(false)

// Formulaire Mot de passe
const mdpActuel = ref('')
const nouveauMdp = ref('')
const confirmMdp = ref('')
const isSavingMdp = ref(false)

// Clé de secours DJ
const cleSecoursGeneree = ref('')
const isGeneratingKey = ref(false)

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
            showToast("Adresse email mise à jour avec succès !", 'success')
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
            showToast("Mot de passe modifié avec succès !", 'success')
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
            showToast("Nouvelle Clé de Secours DJ générée ! Notez-la précieusement.", 'success', 5000)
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
    showToast("Clé de Secours copiée dans le presse-papiers !", 'success')
}

onMounted(() => {
    chargerProfil()
})
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row">
            <RouterLink to="/" class="back-link">⬅️ Retour à l'accueil</RouterLink>
            <RouterLink to="/bibliotheque" class="back-link">🎧 Ma Bibliothèque</RouterLink>
        </div>

        <header class="main-header" style="margin-bottom: 35px;">
            <h1>Paramètres de <span class="highlight">{{ profil.pseudo || 'mon compte' }}</span></h1>
            <p>Gérez vos identifiants de connexion et votre clé de récupération de secours.</p>
        </header>

        <div v-if="isLoading" style="text-align: center; color: #a3a8a5; padding: 40px;">
            Chargement de votre profil... ⏳
        </div>

        <template v-else>
            <main class="dashboard" style="margin-bottom: 24px;">
                <!-- CARTE 1 : MODIFIER EMAIL -->
                <div class="card card-yellow">
                    <div class="card-title">
                        <div class="icon icon-yellow">✉️</div>
                        <h2>Adresse Email</h2>
                    </div>
                    <p style="margin-bottom: 20px; font-size: 0.9rem;">
                        Email actuel : <strong style="color: white;">{{ profil.email }}</strong>
                    </p>

                    <form @submit.prevent="enregistrerEmail" style="display: flex; flex-direction: column; gap: 14px;">
                        <input v-model="nouvelEmail" type="email" placeholder="Nouvelle adresse email" class="input-field yellow-focus" required>
                        <input v-model="mdpPourEmail" type="password" placeholder="Confirmez avec votre mot de passe actuel" class="input-field yellow-focus" required>
                        <button type="submit" class="btn btn-yellow" :disabled="isSavingEmail">
                            {{ isSavingEmail ? 'Mise à jour...' : 'Mettre à jour mon email' }}
                        </button>
                    </form>
                </div>

                <!-- CARTE 2 : CHANGER MOT DE PASSE -->
                <div class="card card-green">
                    <div class="card-title">
                        <div class="icon icon-green">🔐</div>
                        <h2>Mot de passe</h2>
                    </div>
                    <p style="margin-bottom: 20px; font-size: 0.9rem;">
                        Choisissez un mot de passe robuste d'au moins 6 caractères.
                    </p>

                    <form @submit.prevent="enregistrerMotDePasse" style="display: flex; flex-direction: column; gap: 14px;">
                        <input v-model="mdpActuel" type="password" placeholder="Mot de passe actuel" class="input-field green-focus" required>
                        <input v-model="nouveauMdp" type="password" placeholder="Nouveau mot de passe" class="input-field green-focus" required>
                        <input v-model="confirmMdp" type="password" placeholder="Confirmez le nouveau mot de passe" class="input-field green-focus" required>
                        <button type="submit" class="btn btn-green" :disabled="isSavingMdp">
                            {{ isSavingMdp ? 'Enregistrement...' : 'Changer mon mot de passe' }}
                        </button>
                    </form>
                </div>
            </main>

            <!-- CARTE 3 : CLÉ DE SECOURS DJ (POUR MOT DE PASSE OUBLIÉ AUTONOME) -->
            <section class="card card-yellow" style="max-width: 950px; width: 100%; margin: 0 auto;">
                <div class="card-title">
                    <div class="icon icon-yellow">🛡️</div>
                    <h2>Clé de Secours DJ (Mot de passe oublié)</h2>
                </div>
                <p style="line-height: 1.6; margin-bottom: 18px;">
                    Générez une clé personnelle unique (format <code style="color: #F4C457;">DJ-XXXX-XXXX</code>) à conserver en lieu sûr.
                    En cas d'oubli de votre mot de passe, elle vous permet de débloquer instantanément votre compte sur la page « Mot de passe oublié ».
                </p>

                <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 15px;">
                    <span v-if="profil.a_cle_secours" style="color: #50E380; font-size: 0.9rem; font-weight: 600;">
                        ✅ Une Clé de Secours est active sur votre compte
                    </span>
                    <span v-else style="color: #F4C457; font-size: 0.9rem;">
                        ⚠️ Aucune Clé de Secours configurée pour le moment
                    </span>
                </div>

                <div v-if="cleSecoursGeneree" style="background: rgba(80, 227, 128, 0.1); border: 1px dashed #50E380; border-radius: 10px; padding: 18px; margin-bottom: 18px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px;">
                    <div>
                        <div style="font-size: 0.8rem; color: #a3a8a5; margin-bottom: 4px;">Votre nouvelle Clé de Secours (affichée une seule fois) :</div>
                        <strong style="font-family: monospace; font-size: 1.4rem; color: #50E380; letter-spacing: 2px;">{{ cleSecoursGeneree }}</strong>
                    </div>
                    <button type="button" @click="copierCleSecours" class="btn btn-green" style="padding: 10px 16px !important;">
                        🔗 Copier la clé
                    </button>
                </div>

                <button type="button" @click="genererCleSecours" class="btn btn-yellow" :disabled="isGeneratingKey">
                    {{ profil.a_cle_secours ? '🔄 Régénérer une nouvelle Clé de Secours' : '🔑 Générer ma Clé de Secours DJ' }}
                </button>
            </section>
        </template>
    </div>
</template>
