<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter, useRoute, RouterLink } from 'vue-router'
import { showToast } from '../utils/toast'
import UiIcon from '../components/UiIcon.vue'
import GoogleAuthButton from '../components/GoogleAuthButton.vue'

const router = useRouter()
const route = useRoute()

const pseudo = ref('')
const email = ref('')
const motDePasse = ref('')
const confirmation = ref('')
const demandeArtiste = ref(false)
const lienReseauArtiste = ref('')
const accepteCgu = ref(false)
const codeParrainageActif = ref('')
const parrainPseudo = ref('')

const errorMessage = ref('')
const isSubmitting = ref(false)

const codeLivraison = computed(() => (route.query.livraison ? String(route.query.livraison) : ''))
const codeTransfert = computed(() => (route.query.transfert ? String(route.query.transfert) : ''))

onMounted(async () => {
    const brut = route.query.ref ? String(route.query.ref) : (localStorage.getItem('parrain_code') || '')
    const codeNettoye = brut.trim().toUpperCase()
    if (!codeNettoye) return

    localStorage.setItem('parrain_code', codeNettoye)
    codeParrainageActif.value = codeNettoye
    try {
        const res = await fetch(`/api/parrainage/verifier/${encodeURIComponent(codeNettoye)}`)
        if (res.ok) {
            const data = await res.json()
            parrainPseudo.value = data.parrain_pseudo || ''
        }
    } catch (e) {
        // Silencieux
    }
})

const inscrireUtilisateur = async () => {
    errorMessage.value = ''

    if (motDePasse.value !== confirmation.value) {
        errorMessage.value = "Les mots de passe ne correspondent pas."
        showToast(errorMessage.value, 'warning')
        return
    }

    if (motDePasse.value.length < 8) {
        errorMessage.value = "Le mot de passe doit contenir au moins 8 caractères."
        showToast(errorMessage.value, 'warning')
        return
    }

    if (!accepteCgu.value) {
        errorMessage.value = "Vous devez accepter les CGU et la Politique de confidentialité."
        showToast(errorMessage.value, 'warning')
        return
    }

    isSubmitting.value = true

    try {
        const response = await fetch('/api/utilisateurs/inscription', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                pseudo: pseudo.value,
                email: email.value,
                mot_de_passe: motDePasse.value,
                accepte_cgu: accepteCgu.value,
                demande_artiste: demandeArtiste.value,
                lien_reseau_artiste: demandeArtiste.value ? lienReseauArtiste.value : null,
                code_parrainage: codeParrainageActif.value || null
            })
        })

        const data = await response.json().catch(() => ({}))

        if (!response.ok) {
            errorMessage.value = data.detail || "Une erreur est survenue lors de l'inscription."
            showToast(errorMessage.value, 'error')
        } else {
            localStorage.removeItem('parrain_code')
            if (demandeArtiste.value) {
                showToast("Compte créé. Votre demande Artiste sera vérifiée par l'administration.", 'success', 5000)
            } else {
                showToast("Compte créé avec succès. Connectez-vous maintenant.", 'success')
            }

            if (codeLivraison.value) {
                router.push(`/connexion?livraison=${encodeURIComponent(codeLivraison.value)}`)
            } else if (codeTransfert.value) {
                router.push(`/connexion?transfert=${encodeURIComponent(codeTransfert.value)}`)
            } else {
                router.push('/connexion')
            }
        }
    } catch (error) {
        errorMessage.value = "Impossible de contacter le serveur."
        showToast(errorMessage.value, 'error')
    } finally {
        isSubmitting.value = false
    }
}
</script>

<template>
    <div class="page-shell" style="display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: calc(100dvh - 80px);">
        <div style="width: 100%; max-width: 430px;">
            <RouterLink to="/" style="display: inline-flex; align-items: center; gap: 10px; text-decoration: none; margin-bottom: 24px;">
                <span style="width: 32px; height: 32px; border-radius: 10px; background: var(--accent-coral); color: #FFFFFF; display: inline-flex; align-items: center; justify-content: center;">
                    <UiIcon name="logo" :size="16" />
                </span>
                <span style="color: var(--text-primary); font-weight: 800; font-size: 1.04rem; font-family: 'Bricolage Grotesque', sans-serif;">TrackDeck</span>
            </RouterLink>

            <div class="card">
                <h1 style="font-size: 1.45rem; margin-bottom: 6px;">Créer un compte</h1>
                <p style="margin-bottom: 20px; font-size: 0.88rem;">Gratuit, sans publicité et pensé pour l'échange sécurisé.</p>

            <div
                v-if="parrainPseudo || codeParrainageActif"
                style="background: var(--accent-mango-soft); border: 1px solid var(--accent-mango-border); color: var(--accent-mango-ink); border-radius: 12px; padding: 11px 14px; margin-bottom: 16px; font-size: 0.84rem; display: flex; align-items: center; gap: 9px;"
            >
                <UiIcon name="gift" :size="16" style="color: var(--accent-mango-ink); flex-shrink: 0;" />
                <span v-if="parrainPseudo">Invitation de <strong>{{ parrainPseudo }}</strong> prise en compte.</span>
                <span v-else>Code d'invitation <strong class="mono">{{ codeParrainageActif }}</strong> pris en compte.</span>
            </div>

            <div
                v-if="codeLivraison || codeTransfert"
                style="background: var(--accent-lagoon-soft); border: 1px solid var(--accent-lagoon-border); color: var(--accent-lagoon-ink); border-radius: 12px; padding: 12px 14px; margin-bottom: 18px; font-size: 0.85rem; line-height: 1.5;"
            >
                Après votre inscription et connexion, ce morceau sera automatiquement ajouté en mode <strong>Privé</strong> dans votre bibliothèque.
            </div>

            <div v-if="errorMessage" style="color: var(--accent-danger-ink); background: var(--accent-danger-soft); padding: 12px 14px; border: 1px solid var(--accent-danger-border); border-radius: 12px; margin-bottom: 20px; text-align: center; font-weight: 600; font-size: 0.88rem;">
                {{ errorMessage }}
            </div>

            <GoogleAuthButton
                mode="inscription"
                :code-livraison="codeLivraison"
                :code-transfert="codeTransfert"
                :code-parrainage="codeParrainageActif"
            />

            <form @submit.prevent="inscrireUtilisateur" style="display: flex; flex-direction: column; gap: 15px;">
                <input v-model="pseudo" type="text" placeholder="Pseudo DJ ou Nom d'artiste" class="input-field yellow-focus" required>
                <input v-model="email" type="email" placeholder="Adresse email" class="input-field yellow-focus" required>
                <input v-model="motDePasse" type="password" placeholder="Mot de passe (min. 8 caractères)" class="input-field yellow-focus" required>
                <input v-model="confirmation" type="password" placeholder="Confirmez le mot de passe" class="input-field yellow-focus" required>

                <!-- CASE « JE SUIS ARTISTE » -->
                <div class="artist-signup-box" :class="{ 'is-checked': demandeArtiste }">
                    <label class="artist-checkbox-row">
                        <input v-model="demandeArtiste" type="checkbox" class="artist-native-check">
                        <span class="artist-check-visual">
                            <UiIcon v-if="demandeArtiste" name="check" :size="13" :stroke-width="2.6" />
                        </span>
                        <span style="display: flex; align-items: center; gap: 7px; font-weight: 700; color: var(--text-primary); font-size: 0.92rem;">
                            <UiIcon name="badge-check" :size="16" style="color: var(--accent-mango-ink);" />
                            <span>Je suis artiste</span>
                        </span>
                    </label>

                    <div v-if="demandeArtiste" style="margin-top: 12px; display: flex; flex-direction: column; gap: 10px;">
                        <input
                            v-model="lienReseauArtiste"
                            type="text"
                            placeholder="Lien Instagram, TikTok ou YouTube (facultatif)"
                            class="input-field yellow-focus"
                            style="font-size: 16px;"
                        >
                        <p style="font-size: 0.79rem; color: var(--text-secondary); margin: 0; line-height: 1.45;">
                            Votre compte fonctionnera normalement dès maintenant. L'Espace Artiste et le Tampon Certifié s'activeront dès validation manuelle par l'administration.
                        </p>
                    </div>
                </div>

                <!-- CASE OBLIGATOIRE : ACCEPTATION CGU & CONFIDENTIALITÉ -->
                <label class="cgu-check-row">
                    <input
                        v-model="accepteCgu"
                        type="checkbox"
                        style="width: 18px; height: 18px; accent-color: var(--accent-lagoon); cursor: pointer; flex-shrink: 0; margin-top: 2px;"
                        required
                    >
                    <span style="font-size: 0.84rem; color: var(--text-secondary); line-height: 1.45;">
                        J'accepte les
                        <RouterLink to="/cgu" target="_blank" style="color: var(--accent-coral); font-weight: 700; text-decoration: underline;">CGU</RouterLink>
                        et la
                        <RouterLink to="/confidentialite" target="_blank" style="color: var(--accent-lagoon); font-weight: 700; text-decoration: underline;">Politique de confidentialité</RouterLink>
                    </span>
                </label>

                <button type="submit" class="btn btn-yellow" :disabled="isSubmitting || !accepteCgu">
                    <span>{{ isSubmitting ? 'Création en cours...' : 'Rejoindre TrackDeck' }}</span>
                    <UiIcon name="arrow-right" :size="16" />
                </button>
            </form>

                <div style="text-align: center; margin-top: 22px;">
                    <RouterLink :to="codeLivraison ? `/connexion?livraison=${encodeURIComponent(codeLivraison)}` : (codeTransfert ? `/connexion?transfert=${encodeURIComponent(codeTransfert)}` : '/connexion')" style="color: var(--text-secondary); text-decoration: none; font-size: 0.86rem;">
                        Déjà inscrit ? <span style="color: var(--text-primary); font-weight: 600;">Se connecter</span>
                    </RouterLink>
                </div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.artist-signup-box {
    padding: 13px 15px;
    border-radius: 14px;
    background: var(--bg-deep);
    border: 1px solid var(--border-subtle);
    transition: all 0.2s ease;
}

.artist-signup-box.is-checked {
    background: var(--accent-mango-soft);
    border-color: var(--accent-mango-border);
}

.artist-checkbox-row {
    display: flex;
    align-items: center;
    gap: 11px;
    cursor: pointer;
    user-select: none;
}

.artist-native-check {
    position: absolute;
    opacity: 0;
    pointer-events: none;
}

.artist-check-visual {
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
    transition: all 0.16s ease;
}

.artist-signup-box.is-checked .artist-check-visual {
    background: var(--accent-coral);
    border-color: var(--accent-coral);
}

.cgu-check-row {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 4px 2px;
    cursor: pointer;
    user-select: none;
}
</style>
