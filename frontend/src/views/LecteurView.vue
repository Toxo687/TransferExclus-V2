<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  usePlayerStore,
  nettoyerTitrePiste,
  formaterDureeAudio,
} from '../stores/player'
import { showToast, askConfirm } from '../utils/toast'
import { sanitiserUrlExterne } from '../utils/safeUrl'
import UiIcon from '../components/UiIcon.vue'
import CertifiedStamp from '../components/CertifiedStamp.vue'

const router = useRouter()
const player = usePlayerStore()

const token = localStorage.getItem('token')
const estPremium = ref(false)
const isLoading = ref(true)

const toutesLesPistes = ref([])
const dossiers = ref([])
// 'all' ou id numérique d'un dossier
const sourceSelectionnee = ref('all')
const pistesDossierActif = ref([])
const chargementDossier = ref(false)

const recherche = ref('')
const showUpNextList = ref(false)
const pageCourante = ref(1)
const parPage = 25

const normaliserTexte = (str) =>
  String(str || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()

const libelleSourceConsultee = computed(() => {
  if (sourceSelectionnee.value === 'all') return 'Toutes mes musiques'
  const d = dossiers.value.find((x) => x.id === sourceSelectionnee.value)
  return d ? d.nom : 'Dossier'
})

const pistesSourceBrutes = computed(() => {
  return sourceSelectionnee.value === 'all' ? toutesLesPistes.value : pistesDossierActif.value
})

const pistesAffichees = computed(() => {
  const q = normaliserTexte(recherche.value.trim())
  if (!q) return pistesSourceBrutes.value
  return pistesSourceBrutes.value.filter(
    (p) =>
      normaliserTexte(p.nom_fichier).includes(q) ||
      normaliserTexte(p.artiste_certifie_pseudo).includes(q)
  )
})

const totalPages = computed(() => Math.max(1, Math.ceil(pistesAffichees.value.length / parPage)))

const pistesPaginees = computed(() => {
  const debut = (pageCourante.value - 1) * parPage
  return pistesAffichees.value.slice(debut, debut + parPage)
})

watch([recherche, sourceSelectionnee], () => {
  pageCourante.value = 1
})

watch(
  () => pistesAffichees.value.length,
  () => {
    if (pageCourante.value > totalPages.value) {
      pageCourante.value = totalPages.value
    }
  }
)

const libelleModeRepetition = computed(() => {
  if (player.repeatMode === 'all') return 'Répéter tout'
  if (player.repeatMode === 'one') return 'Boucler 1 titre'
  return 'Répétition off'
})

const chargerDonneesInitiales = async () => {
  if (!token) {
    isLoading.value = false
    return
  }

  try {
    const [resMoi, resPistes, resDossiers] = await Promise.all([
      fetch('/api/utilisateurs/moi', { headers: { Authorization: `Bearer ${token}` } }),
      fetch('/api/bibliotheque/mes-pistes', { headers: { Authorization: `Bearer ${token}` } }),
      fetch('/api/dossiers', { headers: { Authorization: `Bearer ${token}` } }),
    ])

    if (resMoi.ok) {
      const me = await resMoi.json()
      estPremium.value = !!me.est_premium
    }
    if (resPistes.ok) {
      toutesLesPistes.value = await resPistes.json()
      player.syncUpdatedTracksMetadata(toutesLesPistes.value)
    }
    if (resDossiers.ok) {
      dossiers.value = await resDossiers.json()
    }
  } catch (e) {
    showToast('Impossible de charger votre lecteur.', 'error')
  } finally {
    isLoading.value = false
  }
}

const choisirSource = async (idSource) => {
  sourceSelectionnee.value = idSource
  if (idSource === 'all') return

  chargementDossier.value = true
  try {
    const res = await fetch(`/api/dossiers/${idSource}/pistes`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    if (res.ok) {
      pistesDossierActif.value = await res.json()
    } else {
      sourceSelectionnee.value = 'all'
    }
  } catch (e) {
    showToast('Impossible de charger ce dossier.', 'error')
  } finally {
    chargementDossier.value = false
  }
}

const lancerPiste = (piste) => {
  player.playTrackFromContext(
    piste,
    pistesSourceBrutes.value,
    sourceSelectionnee.value,
    libelleSourceConsultee.value
  )
}

const toutEcouterSource = (enAleatoire = false) => {
  player.playEntireContext(
    pistesSourceBrutes.value,
    sourceSelectionnee.value,
    libelleSourceConsultee.value,
    enAleatoire
  )
}

const surChangementCurseur = (event) => {
  player.seekTo(Number(event.target.value || 0))
}

const supprimerExExclu = async (piste) => {
  if (!estPremium.value || !piste?.youtube_detecte) return
  const ok = await askConfirm({
    title: 'Supprimer cette ex-exclu ?',
    message: `« ${nettoyerTitrePiste(piste.nom_fichier)} » est disponible sur YouTube. Elle sera retirée de votre bibliothèque et de tous vos dossiers.`,
    confirmText: 'Supprimer cette ex-exclu',
    danger: true,
  })
  if (!ok) return

  try {
    const res = await fetch(`/api/bibliotheque/pistes/${piste.id}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    })
    if (res.ok) {
      toutesLesPistes.value = toutesLesPistes.value.filter((p) => p.id !== piste.id)
      pistesDossierActif.value = pistesDossierActif.value.filter((p) => p.id !== piste.id)
      player.purgeDeletedTrackIds([piste.id])

      const resDossiers = await fetch('/api/dossiers', {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (resDossiers.ok) {
        dossiers.value = await resDossiers.json()
      }
      showToast('Ex-exclu retirée de votre bibliothèque et de tous vos dossiers.', 'success')
    } else {
      showToast('Impossible de supprimer ce morceau.', 'error')
    }
  } catch (e) {
    showToast('Erreur réseau.', 'error')
  }
}

onMounted(() => {
  if (!token) {
    router.push('/connexion')
    return
  }
  chargerDonneesInitiales()
})
</script>

<template>
  <div class="page-shell lecteur-shell">
    <!-- CONSOLE DE LECTURE PRINCIPALE -->
    <section class="player-deck-card">
      <div class="deck-top-meta">
        <span class="deck-context-pill">
          <UiIcon name="headphones" :size="13" />
          <span>
            {{
              player.hasActiveTrack
                ? player.isCurrentFromUpNext
                  ? `À la suite · reprise sur ${player.contextLabel}`
                  : player.contextLabel
                : 'Prêt à écouter'
            }}
          </span>
        </span>

        <button
          v-if="player.upNextQueue.length > 0"
          type="button"
          class="upnext-counter-btn"
          @click="showUpNextList = !showUpNextList"
        >
          <UiIcon name="list-plus" :size="14" />
          <span>À la suite ({{ player.upNextQueue.length }})</span>
        </button>
      </div>

      <div class="deck-now-playing">
        <div class="deck-artwork" :class="{ 'is-playing': player.isPlaying }">
          <UiIcon :name="player.isPlaying ? 'waveform' : 'disc'" :size="28" />
        </div>

        <div class="deck-title-block">
          <h1 class="deck-track-title">
            {{
              player.currentTrack
                ? nettoyerTitrePiste(player.currentTrack.nom_fichier)
                : toutesLesPistes.length > 0
                  ? 'Sélectionnez un titre ou un dossier'
                  : 'Votre bibliothèque est vide'
            }}
          </h1>

          <div class="deck-sub-badges">
            <CertifiedStamp
              v-if="player.currentTrack?.artiste_certifie_pseudo"
              :artiste="player.currentTrack.artiste_certifie_pseudo"
              compact
            />
            <span v-else-if="player.currentTrack" class="deck-artist-fallback">
              Bibliothèque personnelle · Écoute continue écran verrouillé & Bluetooth
            </span>
            <span v-else class="deck-artist-fallback">
              Écoute fluide en arrière-plan, voiture et écouteurs sans coupure
            </span>

            <!-- Pastille YouTube strictement réservée aux membres Premium -->
            <a
              v-if="estPremium && player.currentTrack?.youtube_detecte && sanitiserUrlExterne(player.currentTrack?.youtube_url)"
              :href="sanitiserUrlExterne(player.currentTrack.youtube_url)"
              target="_blank"
              rel="noopener noreferrer"
              class="yt-alert-pill"
            >
              <UiIcon name="youtube-play" :size="13" />
              <span>Dispo sur YouTube</span>
              <UiIcon name="external-link" :size="11" />
            </a>
            <span
              v-else-if="estPremium && player.currentTrack?.youtube_detecte"
              class="yt-alert-pill"
            >
              <UiIcon name="youtube-play" :size="13" />
              <span>Dispo sur YouTube</span>
            </span>
          </div>
        </div>
      </div>

      <!-- Barre de progression cherchable -->
      <div class="deck-progress-zone">
        <input
          type="range"
          min="0"
          :max="player.duration || 0"
          step="0.2"
          :value="player.currentTime"
          :disabled="!player.hasActiveTrack || !player.duration"
          @input="surChangementCurseur"
          class="deck-range-slider"
          aria-label="Position dans le morceau"
        />
        <div class="deck-time-row mono">
          <span>{{ formaterDureeAudio(player.currentTime) }}</span>
          <span>{{ formaterDureeAudio(player.duration) }}</span>
        </div>
      </div>

      <!-- Commandes complètes : Shuffle, Précédent, Lecture/Pause, Suivant, Répétition -->
      <div class="deck-controls-row">
        <button
          type="button"
          class="deck-mode-btn"
          :class="{ 'is-active': player.shuffle }"
          @click="player.toggleShuffle()"
          :title="player.shuffle ? 'Mode aléatoire activé' : 'Activer le mode aléatoire'"
          aria-label="Mode aléatoire"
        >
          <UiIcon name="shuffle" :size="17" />
        </button>

        <button
          type="button"
          class="deck-step-btn"
          :disabled="!player.hasActiveTrack && toutesLesPistes.length === 0"
          @click="player.hasActiveTrack ? player.playPrevious() : toutEcouterSource(false)"
          aria-label="Piste précédente"
        >
          <UiIcon name="skip-back" :size="20" />
        </button>

        <button
          type="button"
          class="deck-main-play-btn"
          :disabled="!player.hasActiveTrack && pistesSourceBrutes.length === 0"
          @click="player.hasActiveTrack ? player.togglePlay() : toutEcouterSource(false)"
          :aria-label="player.isPlaying ? 'Pause' : 'Lecture'"
        >
          <UiIcon :name="player.isPlaying ? 'pause' : 'play'" :size="24" />
        </button>

        <button
          type="button"
          class="deck-step-btn"
          :disabled="!player.hasActiveTrack && toutesLesPistes.length === 0"
          @click="player.hasActiveTrack ? player.playNext(true) : toutEcouterSource(false)"
          aria-label="Piste suivante"
        >
          <UiIcon name="skip-forward" :size="20" />
        </button>

        <button
          type="button"
          class="deck-mode-btn"
          :class="{ 'is-active': player.repeatMode !== 'off' }"
          @click="player.cycleRepeatMode()"
          :title="libelleModeRepetition"
          :aria-label="libelleModeRepetition"
        >
          <UiIcon :name="player.repeatMode === 'one' ? 'repeat-one' : 'repeat'" :size="17" />
        </button>
      </div>

      <div class="deck-modes-caption">
        <span v-if="player.shuffle" class="caption-chip">Aléatoire actif</span>
        <span v-if="player.repeatMode === 'all'" class="caption-chip">Répéter tout le dossier</span>
        <span v-else-if="player.repeatMode === 'one'" class="caption-chip">Boucle sur ce morceau</span>
      </div>

      <!-- APERÇU DE LA FILE « À LA SUITE » SI OUVERTE -->
      <div v-if="showUpNextList && player.upNextQueue.length > 0" class="upnext-drawer">
        <div class="upnext-drawer-head">
          <strong>File d'attente prioritaire ({{ player.upNextQueue.length }})</strong>
          <button type="button" class="upnext-clear-btn" @click="player.clearUpNext()">
            Tout vider
          </button>
        </div>
        <ul class="upnext-list">
          <li v-for="(item, idx) in player.upNextQueue" :key="`${item.id}-${idx}`" class="upnext-row">
            <span class="upnext-pos mono">{{ idx + 1 }}</span>
            <span class="upnext-name">{{ nettoyerTitrePiste(item.nom_fichier) }}</span>
            <button
              type="button"
              class="upnext-remove-btn"
              @click="player.removeFromUpNext(idx)"
              aria-label="Retirer de la file"
            >
              <UiIcon name="x" :size="13" />
            </button>
          </li>
        </ul>
      </div>
    </section>

    <!-- SÉLECTEUR HOMOGÈNE : TOUTES MES MUSIQUES + MES DOSSIERS -->
    <section class="sources-section">
      <div class="sources-header">
        <h2>Vos espaces d'écoute</h2>
        <span class="sources-count">{{ dossiers.length }} dossier{{ dossiers.length > 1 ? 's' : '' }}</span>
      </div>

      <div class="homogeneous-folders-strip">
        <!-- Carte fixe « Toutes mes musiques » -->
        <button
          type="button"
          class="uniform-folder-card"
          :class="{ 'is-selected': sourceSelectionnee === 'all' }"
          @click="choisirSource('all')"
        >
          <span class="uniform-folder-icon">
            <UiIcon name="disc" :size="17" />
          </span>
          <span class="uniform-folder-body">
            <strong class="uniform-folder-name">Toutes mes musiques</strong>
            <span class="uniform-folder-count">{{ toutesLesPistes.length }} piste{{ toutesLesPistes.length > 1 ? 's' : '' }}</span>
          </span>
        </button>

        <!-- Cartes fixes et homogènes pour chaque dossier créé par l'utilisateur -->
        <button
          v-for="dossier in dossiers"
          :key="dossier.id"
          type="button"
          class="uniform-folder-card"
          :class="{ 'is-selected': sourceSelectionnee === dossier.id }"
          @click="choisirSource(dossier.id)"
        >
          <span class="uniform-folder-icon">
            <UiIcon name="folder" :size="17" />
          </span>
          <span class="uniform-folder-body">
            <strong class="uniform-folder-name">{{ dossier.nom }}</strong>
            <span class="uniform-folder-count">{{ dossier.nb_pistes }} piste{{ dossier.nb_pistes > 1 ? 's' : '' }}</span>
          </span>
        </button>
      </div>
    </section>

    <!-- LISTE DE LECTURE ÉPURÉE (SANS BOUTON DE GESTION ENCOMBRANT) -->
    <section class="playlist-card card">
      <div class="playlist-head">
        <div>
          <h3 class="playlist-title">{{ libelleSourceConsultee }}</h3>
          <span class="playlist-sub">
            {{ pistesSourceBrutes.length }} morceau{{ pistesSourceBrutes.length > 1 ? 'x' : '' }}
          </span>
        </div>

        <div v-if="pistesSourceBrutes.length > 0" class="playlist-quick-actions">
          <button type="button" class="btn btn-primary btn-compact" @click="toutEcouterSource(false)">
            <UiIcon name="play" :size="13" />
            <span>Écouter</span>
          </button>
          <button type="button" class="btn btn-ghost btn-compact" @click="toutEcouterSource(true)">
            <UiIcon name="shuffle" :size="14" />
            <span>Aléatoire</span>
          </button>
        </div>
      </div>

      <!-- Barre de recherche rapide si plus de 5 morceaux -->
      <div v-if="pistesSourceBrutes.length > 5" class="lecteur-search-box">
        <UiIcon name="search" :size="15" class="lecteur-search-icon" />
        <input
          v-model="recherche"
          type="text"
          :placeholder="`Rechercher dans « ${libelleSourceConsultee} »...`"
          class="lecteur-search-input"
        />
        <button v-if="recherche" type="button" class="lecteur-search-clear" @click="recherche = ''">
          <UiIcon name="x" :size="13" />
        </button>
      </div>

      <div v-if="isLoading || chargementDossier" class="lecteur-empty">
        Chargement des pistes...
      </div>

      <ul v-else-if="pistesPaginees.length > 0" class="clean-tracks-list">
        <li
          v-for="piste in pistesPaginees"
          :key="piste.id"
          class="clean-track-row"
          :class="{ 'is-current': player.currentTrack?.id === piste.id }"
        >
          <button type="button" class="clean-track-play-zone" @click="lancerPiste(piste)">
            <span class="clean-track-indicator">
              <UiIcon
                v-if="player.currentTrack?.id === piste.id"
                :name="player.isPlaying ? 'pause' : 'play'"
                :size="14"
              />
              <UiIcon v-else name="play" :size="13" />
            </span>

            <span class="clean-track-texts">
              <span class="clean-track-name">{{ nettoyerTitrePiste(piste.nom_fichier) }}</span>
              <span
                v-if="piste.artiste_certifie_pseudo || (estPremium && piste.youtube_detecte)"
                class="clean-track-tags"
              >
                <CertifiedStamp
                  v-if="piste.artiste_certifie_pseudo"
                  :artiste="piste.artiste_certifie_pseudo"
                  compact
                />
                <span v-if="estPremium && piste.youtube_detecte" class="yt-alert-pill is-inline">
                  <UiIcon name="youtube-play" :size="11" />
                  <span>Dispo sur YouTube</span>
                </span>
              </span>
            </span>
          </button>

          <div class="clean-track-right">
            <!-- Action exclusive Premium uniquement si ex-exclu détectée sur YouTube -->
            <button
              v-if="estPremium && piste.youtube_detecte"
              type="button"
              class="ex-exclu-clean-btn"
              @click.stop="supprimerExExclu(piste)"
              title="Supprimer cette ex-exclu de la bibliothèque et de tous les dossiers"
            >
              <UiIcon name="trash" :size="13" />
              <span class="hide-mobile-label">Supprimer cette ex-exclu</span>
            </button>

            <!-- Bouton « Ajouter à la suite » -->
            <button
              type="button"
              class="upnext-add-btn"
              @click.stop="player.addToUpNext(piste)"
              title="Ajouter à la suite (joue juste après le titre en cours)"
            >
              <UiIcon name="list-plus" :size="15" />
              <span class="upnext-btn-label">À la suite</span>
            </button>
          </div>
        </li>
      </ul>

      <div v-else-if="toutesLesPistes.length === 0" class="lecteur-empty">
        <p>Vous n'avez pas encore importé de musiques dans votre bibliothèque.</p>
        <RouterLink to="/bibliotheque" class="btn btn-primary" style="margin-top: 12px;">
          <UiIcon name="upload" :size="15" />
          <span>Importer mes sons</span>
        </RouterLink>
      </div>

      <div v-else class="lecteur-empty">
        Aucun titre dans cette sélection.
      </div>

      <!-- Pagination légère si gros catalogue -->
      <div v-if="totalPages > 1" class="lecteur-pagination">
        <button
          type="button"
          class="btn btn-ghost btn-compact"
          :disabled="pageCourante <= 1"
          @click="pageCourante--"
        >
          <UiIcon name="chevron-left" :size="14" />
          <span>Précédent</span>
        </button>
        <span class="mono" style="font-size: 0.78rem; color: var(--text-secondary);">
          Page {{ pageCourante }} / {{ totalPages }}
        </span>
        <button
          type="button"
          class="btn btn-ghost btn-compact"
          :disabled="pageCourante >= totalPages"
          @click="pageCourante++"
        >
          <span>Suivant</span>
          <UiIcon name="chevron-right" :size="14" />
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.lecteur-shell {
  max-width: 880px;
}

.player-deck-card {
  background:
    radial-gradient(circle at 15% 0%, rgba(255, 107, 71, 0.2), transparent 55%),
    radial-gradient(circle at 90% 100%, rgba(21, 203, 184, 0.16), transparent 55%),
    linear-gradient(180deg, #16232E 0%, #0F1922 100%);
  border: 1px solid rgba(255, 192, 77, 0.22);
  border-radius: 22px;
  padding: 22px 22px 20px 22px;
  box-shadow: 0 20px 48px rgba(0, 0, 0, 0.42);
  margin-bottom: 24px;
}

.deck-top-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.deck-context-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 11px;
  border-radius: 999px;
  background: rgba(255, 152, 63, 0.13);
  border: 1px solid rgba(255, 192, 77, 0.28);
  color: #FFC04D;
  font-size: 0.75rem;
  font-weight: 700;
}

.upnext-counter-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 11px;
  border-radius: 999px;
  background: rgba(21, 203, 184, 0.14);
  border: 1px solid rgba(21, 203, 184, 0.34);
  color: #15CBB8;
  font-family: inherit;
  font-size: 0.75rem;
  font-weight: 700;
  cursor: pointer;
}

.deck-now-playing {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 18px;
}

.deck-artwork {
  width: 62px;
  height: 62px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 244, 230, 0.12);
  color: #FFC04D;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.deck-artwork.is-playing {
  background: linear-gradient(135deg, rgba(255, 107, 71, 0.24), rgba(21, 203, 184, 0.22));
  border-color: rgba(21, 203, 184, 0.45);
  color: #15CBB8;
}

.deck-title-block {
  min-width: 0;
  flex: 1;
}

.deck-track-title {
  font-size: clamp(1.12rem, 2.6vw, 1.42rem);
  font-weight: 700;
  color: #FAF6F0;
  margin: 0 0 6px 0;
  line-height: 1.25;
  word-break: break-word;
}

.deck-sub-badges {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.deck-artist-fallback {
  font-size: 0.8rem;
  color: #9FB2BF;
}

.yt-alert-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(255, 90, 95, 0.15);
  border: 1px solid rgba(255, 90, 95, 0.38);
  color: #FF8589;
  font-size: 0.71rem;
  font-weight: 700;
  text-decoration: none;
}

.yt-alert-pill.is-inline {
  padding: 2px 8px;
  font-size: 0.68rem;
}

.deck-progress-zone {
  margin-bottom: 14px;
}

.deck-range-slider {
  width: 100%;
  height: 6px;
  cursor: pointer;
  accent-color: #FF8243;
}

.deck-time-row {
  display: flex;
  justify-content: space-between;
  font-size: 0.74rem;
  color: #9FB2BF;
  margin-top: 4px;
}

.deck-controls-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
}

.deck-mode-btn,
.deck-step-btn {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(255, 255, 255, 0.04);
  color: #9FB2BF;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.15s ease;
}

.deck-step-btn {
  color: #FAF6F0;
}

.deck-mode-btn:hover,
.deck-step-btn:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.09);
  color: #FAF6F0;
}

.deck-mode-btn.is-active {
  background: rgba(255, 152, 63, 0.18);
  border-color: rgba(255, 192, 77, 0.45);
  color: #FFC04D;
}

.deck-main-play-btn {
  width: 58px;
  height: 58px;
  border-radius: 50%;
  border: none;
  background: linear-gradient(135deg, #FF6B47 0%, #FFA53B 100%);
  color: #FFFFFF;
  box-shadow: 0 8px 24px rgba(255, 107, 71, 0.36);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: transform 0.12s ease;
}

.deck-main-play-btn:active:not(:disabled) {
  transform: scale(0.95);
}

.deck-main-play-btn:disabled,
.deck-step-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.deck-modes-caption {
  display: flex;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 10px;
}

.caption-chip {
  font-size: 0.72rem;
  font-weight: 600;
  color: #FFC04D;
}

.upnext-drawer {
  margin-top: 16px;
  padding: 12px 14px;
  border-radius: 14px;
  background: rgba(11, 18, 24, 0.78);
  border: 1px solid var(--border-subtle);
}

.upnext-drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 0.8rem;
  color: #FAF6F0;
  margin-bottom: 8px;
}

.upnext-clear-btn {
  background: none;
  border: none;
  color: #FF7A7E;
  font-family: inherit;
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}

.upnext-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 180px;
  overflow-y: auto;
}

.upnext-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.03);
}

.upnext-pos {
  font-size: 0.72rem;
  color: #15CBB8;
  width: 18px;
}

.upnext-name {
  flex: 1;
  min-width: 0;
  font-size: 0.82rem;
  color: #FAF6F0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.upnext-remove-btn {
  background: none;
  border: none;
  color: #9FB2BF;
  cursor: pointer;
  padding: 4px;
}

/* DOSSIERS FIXES & HOMOGÈNES */
.sources-section {
  margin-bottom: 20px;
}

.sources-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 10px;
}

.sources-header h2 {
  font-size: 1rem;
  margin: 0;
}

.sources-count {
  font-size: 0.78rem;
  color: var(--text-muted);
}

.homogeneous-folders-strip {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(195px, 1fr));
  gap: 10px;
}

.uniform-folder-card {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 13px 14px;
  border-radius: 14px;
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  min-width: 0;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.uniform-folder-card:hover {
  border-color: var(--border-strong);
}

.uniform-folder-card.is-selected {
  background: linear-gradient(135deg, rgba(255, 107, 71, 0.14), rgba(255, 165, 59, 0.08));
  border-color: rgba(255, 176, 77, 0.48);
}

.uniform-folder-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: rgba(255, 152, 63, 0.12);
  border: 1px solid rgba(255, 152, 63, 0.24);
  color: #FFC04D;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.uniform-folder-card.is-selected .uniform-folder-icon {
  background: var(--accent-sunset-grad);
  border-color: transparent;
  color: #FFFFFF;
}

.uniform-folder-body {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.uniform-folder-name {
  font-size: 0.88rem;
  font-weight: 700;
  color: #FAF6F0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.uniform-folder-count {
  font-size: 0.74rem;
  color: #9FB2BF;
}

/* LISTE D'ÉCOUTE ÉPURÉE */
.playlist-card {
  padding: 18px;
}

.playlist-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.playlist-title {
  font-size: 1.08rem;
  margin: 0;
}

.playlist-sub {
  font-size: 0.78rem;
  color: var(--text-muted);
}

.playlist-quick-actions {
  display: flex;
  gap: 8px;
}

.btn-compact {
  min-height: 36px !important;
  padding: 7px 13px !important;
  font-size: 0.81rem !important;
}

.lecteur-search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  padding: 0 12px;
  min-height: 44px;
  margin-bottom: 12px;
}

.lecteur-search-icon {
  color: #657B8A;
}

.lecteur-search-input {
  flex: 1;
  min-width: 0;
  background: transparent;
  border: none;
  color: #FAF6F0;
  outline: none;
  padding: 10px 0;
}

.lecteur-search-clear {
  background: none;
  border: none;
  color: #9FB2BF;
  cursor: pointer;
}

.clean-tracks-list {
  list-style: none;
  padding: 0;
  margin: 0;
}

.clean-track-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 6px;
  border-bottom: 1px solid rgba(255, 244, 230, 0.055);
  border-radius: 10px;
}

.clean-track-row:last-child {
  border-bottom: none;
}

.clean-track-row.is-current {
  background: rgba(21, 203, 184, 0.08);
}

.clean-track-play-zone {
  flex: 1;
  min-width: 0;
  background: none;
  border: none;
  padding: 2px 0;
  display: flex;
  align-items: center;
  gap: 11px;
  text-align: left;
  color: inherit;
  font-family: inherit;
  cursor: pointer;
}

.clean-track-indicator {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.09);
  color: #FAF6F0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.clean-track-row.is-current .clean-track-indicator {
  background: var(--accent-lagoon-grad);
  border-color: transparent;
  color: #04221F;
}

.clean-track-texts {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.clean-track-name {
  font-size: 0.9rem;
  font-weight: 600;
  color: #FAF6F0;
  word-break: break-word;
}

.clean-track-row.is-current .clean-track-name {
  color: #15CBB8;
}

.clean-track-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.clean-track-right {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.upnext-add-btn {
  min-height: 34px;
  padding: 6px 10px;
  border-radius: 9px;
  border: 1px solid var(--border-subtle);
  background: rgba(255, 255, 255, 0.04);
  color: #9FB2BF;
  font-family: inherit;
  font-size: 0.76rem;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.upnext-add-btn:hover {
  color: #FAF6F0;
  border-color: var(--border-strong);
  background: rgba(255, 255, 255, 0.08);
}

.ex-exclu-clean-btn {
  min-height: 34px;
  padding: 6px 10px;
  border-radius: 9px;
  border: 1px solid rgba(255, 90, 95, 0.32);
  background: rgba(255, 90, 95, 0.12);
  color: #FF8589;
  font-family: inherit;
  font-size: 0.74rem;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  cursor: pointer;
}

.lecteur-empty {
  text-align: center;
  padding: 32px 14px;
  color: var(--text-muted);
  font-size: 0.88rem;
}

.lecteur-pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 14px;
  margin-top: 8px;
  border-top: 1px solid rgba(255, 244, 230, 0.06);
}

@media (max-width: 640px) {
  .player-deck-card {
    padding: 18px 15px;
  }

  .homogeneous-folders-strip {
    display: flex;
    overflow-x: auto;
    padding-bottom: 4px;
    scrollbar-width: none;
  }

  .homogeneous-folders-strip::-webkit-scrollbar {
    display: none;
  }

  .uniform-folder-card {
    flex: 0 0 185px;
  }

  .playlist-card {
    padding: 15px 12px;
  }

  .hide-mobile-label,
  .upnext-btn-label {
    display: none;
  }
}
</style>
