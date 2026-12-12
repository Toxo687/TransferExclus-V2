import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
const CreationCompteView = () => import('../views/CreationCompteView.vue')
const ConnexionView = () => import('../views/ConnexionView.vue')
const BibliothequeView = () => import('../views/BibliothequeView.vue')
const HistoriqueView = () => import('../views/HistoriqueView.vue')
const SalleEchangeView = () => import('../views/SalleEchangeView.vue')
const TransfertView = () => import('../views/TransfertView.vue')
const TransfertSimpleView = () => import('../views/TransfertSimpleView.vue')
const AdminView = () => import('../views/AdminView.vue')
const ParametresCompteView = () => import('../views/ParametresCompteView.vue')
const MotDePasseOublieView = () => import('../views/MotDePasseOublieView.vue')
const VerificationEmailView = () => import('../views/VerificationEmailView.vue')
const ExplorerView = () => import('../views/ExplorerView.vue')
const EspaceArtisteView = () => import('../views/EspaceArtisteView.vue')
const LivraisonArtisteView = () => import('../views/LivraisonArtisteView.vue')
const LegalView = () => import('../views/LegalView.vue')
const PremiumView = () => import('../views/PremiumView.vue')
const AmisView = () => import('../views/AmisView.vue')
const ProfilHubView = () => import('../views/ProfilHubView.vue')

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/explorer',
      name: 'explorer',
      component: ExplorerView,
    },
    {
      path: '/recherches',
      name: 'recherches',
      component: ExplorerView,
    },
    {
      path: '/quetes',
      redirect: '/recherches',
    },
    {
      path: '/annuaire',
      name: 'annuaire',
      component: ExplorerView,
    },
    {
      path: '/amis',
      name: 'amis',
      component: AmisView,
    },
    {
      path: '/ami/:code',
      name: 'ami-invitation',
      component: AmisView,
    },
    {
      path: '/profil',
      name: 'profil',
      component: ProfilHubView,
    },
    {
      path: '/premium',
      name: 'premium',
      component: PremiumView,
    },
    {
      path: '/creation-compte',
      name: 'creation-compte',
      component: CreationCompteView,
    },
    {
      path: '/connexion',
      name: 'connexion',
      component: ConnexionView,
    },
    {
      path: '/mot-de-passe-oublie',
      name: 'mot-de-passe-oublie',
      component: MotDePasseOublieView,
    },
    {
      path: '/verifier-email',
      name: 'verifier-email',
      component: VerificationEmailView,
    },
    {
      path: '/parametres',
      name: 'parametres',
      component: ParametresCompteView,
    },
    {
      path: '/bibliotheque',
      name: 'bibliotheque',
      component: BibliothequeView,
    },
    {
      path: '/lecteur',
      redirect: '/bibliotheque?lecteur=1',
    },
    {
      path: '/mes-echanges',
      name: 'mes-echanges',
      component: HistoriqueView,
    },
    {
      path: '/e/:code',
      name: 'salle-echange',
      component: SalleEchangeView,
    },
    {
      path: '/transfert-simple',
      name: 'transfert-simple',
      component: TransfertSimpleView,
    },
    {
      path: '/t/:code',
      name: 'transfert',
      component: TransfertView,
    },
    {
      path: '/espace-artiste',
      name: 'espace-artiste',
      component: EspaceArtisteView,
    },
    {
      path: '/livraison/:code',
      name: 'livraison-artiste',
      component: LivraisonArtisteView,
    },
    {
      path: '/admin',
      name: 'admin',
      component: AdminView,
    },
    {
      path: '/mentions-legales',
      name: 'mentions-legales',
      component: LegalView,
    },
    {
      path: '/cgu',
      name: 'cgu',
      component: LegalView,
    },
    {
      path: '/confidentialite',
      name: 'confidentialite',
      component: LegalView,
    },
  ],
})

// Après un déploiement, les anciens fichiers JS découpés n'existent plus : un onglet resté ouvert
// échouerait à charger une page. On recharge alors une seule fois vers la page demandée.
const CLE_RECHARGEMENT = 'td_chunk_reload'
router.onError((erreur, destination) => {
  const message = String(erreur?.message || '')
  const chunkIntrouvable = /dynamically imported module|Importing a module script failed|error loading dynamically/i.test(message)
  if (chunkIntrouvable && !sessionStorage.getItem(CLE_RECHARGEMENT)) {
    sessionStorage.setItem(CLE_RECHARGEMENT, '1')
    window.location.assign(destination?.fullPath || window.location.href)
  }
})
router.afterEach(() => sessionStorage.removeItem(CLE_RECHARGEMENT))

export default router
