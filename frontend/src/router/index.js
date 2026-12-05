import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import CreationCompteView from '../views/CreationCompteView.vue'
import ConnexionView from '../views/ConnexionView.vue'
import BibliothequeView from '../views/BibliothequeView.vue'
import HistoriqueView from '../views/HistoriqueView.vue'
import SalleEchangeView from '../views/SalleEchangeView.vue'
import TransfertView from '../views/TransfertView.vue'
import TransfertSimpleView from '../views/TransfertSimpleView.vue'
import AdminView from '../views/AdminView.vue'
import ParametresCompteView from '../views/ParametresCompteView.vue'
import MotDePasseOublieView from '../views/MotDePasseOublieView.vue'
import ExplorerView from '../views/ExplorerView.vue'
import EspaceArtisteView from '../views/EspaceArtisteView.vue'
import LivraisonArtisteView from '../views/LivraisonArtisteView.vue'
import LegalView from '../views/LegalView.vue'
import PremiumView from '../views/PremiumView.vue'
import AmisView from '../views/AmisView.vue'
import ProfilHubView from '../views/ProfilHubView.vue'
import LecteurView from '../views/LecteurView.vue'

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
      name: 'lecteur',
      component: LecteurView,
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

export default router
