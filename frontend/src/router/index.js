import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import BibliothequeView from '../views/BibliothequeView.vue'
import HistoriqueView from '../views/HistoriqueView.vue'
import SalleEchangeView from '../views/SalleEchangeView.vue'
import CreationCompteView from '../views/CreationCompteView.vue' // <-- NOUVEL IMPORT
import ConnexionView from '../views/ConnexionView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/e/:code', name: 'salle-echange', component: SalleEchangeView },
    { path: '/bibliotheque', name: 'bibliotheque', component: BibliothequeView },
    { path: '/mes-echanges', name: 'historique', component: HistoriqueView },
    { path: '/creation-compte', name: 'inscription', component: CreationCompteView },
    { path: '/connexion', name: 'connexion', component: ConnexionView }
  ]
})

export default router