import { showToast } from './toast'

/** Préfixe renvoyé par l'API quand un compte doit d'abord confirmer son adresse email. */
export const ERREUR_EMAIL_NON_VERIFIE = 'EMAIL_NON_VERIFIE'

/** Construit l'URL de la page de confirmation en conservant le contexte (livraison / transfert à récupérer). */
export function urlVerificationEmail(email, { codeLivraison = '', codeTransfert = '' } = {}) {
  const params = new URLSearchParams({ email })
  if (codeLivraison) params.set('livraison', codeLivraison)
  if (codeTransfert) params.set('transfert', codeTransfert)
  return `/verifier-email?${params.toString()}`
}

async function reclamer(url, token, messageParDefaut) {
  try {
    const res = await fetch(url, { method: 'POST', headers: { Authorization: `Bearer ${token}` } })
    const data = await res.json().catch(() => ({}))
    if (res.ok) {
      showToast(data.message || messageParDefaut, 'success', 5000)
    } else if (data.detail) {
      showToast(data.detail, 'warning')
    }
  } catch {
    // La redirection vers la bibliothèque a lieu dans tous les cas
  }
}

/**
 * Enregistre la session renvoyée par l'API (connexion ou confirmation d'email) puis redirige :
 * récupération d'une livraison / d'un transfert en attente, lien d'ami, ou espace par défaut.
 */
export async function ouvrirSession(data, router, { codeLivraison = '', codeTransfert = '' } = {}) {
  localStorage.setItem('token', data.access_token)
  localStorage.setItem('pseudo', data.pseudo)
  sessionStorage.removeItem('guest_token')
  sessionStorage.removeItem('guest_pseudo')

  if (codeLivraison) {
    await reclamer(
      `/api/livraisons/${encodeURIComponent(codeLivraison)}/reclamer`,
      data.access_token,
      'Livraison rangée en mode Privé dans votre bibliothèque.',
    )
    router.push('/bibliotheque')
    return
  }

  if (codeTransfert) {
    await reclamer(
      `/api/transferts/${encodeURIComponent(codeTransfert)}/reclamer`,
      data.access_token,
      'Morceau ajouté à votre bibliothèque.',
    )
    router.push('/bibliotheque')
    return
  }

  const codeAmiEnAttente = localStorage.getItem('parrain_code')
  if (codeAmiEnAttente) {
    localStorage.removeItem('parrain_code')
    showToast(`Bienvenue, ${data.pseudo}.`, 'success')
    router.push(`/ami/${encodeURIComponent(codeAmiEnAttente)}`)
    return
  }

  showToast(`Bienvenue, ${data.pseudo}.`, 'success')
  router.push(data.est_artiste ? '/espace-artiste' : '/bibliotheque')
}
