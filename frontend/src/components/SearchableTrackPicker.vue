<script setup>
import { ref, computed, watch } from 'vue'
import UiIcon from './UiIcon.vue'
import CertifiedStamp from './CertifiedStamp.vue'

const props = defineProps({
    tracks: {
        type: Array,
        default: () => []
    },
    modelValue: {
        type: [Number, String],
        default: ''
    },
    placeholder: {
        type: String,
        default: 'Rechercher un titre dans ma bibliothèque...'
    },
    instantActionLabel: {
        type: String,
        default: ''
    },
    disabled: {
        type: Boolean,
        default: false
    },
    pageSize: {
        type: Number,
        default: 8
    }
})

const emit = defineEmits(['update:modelValue', 'select'])

const requete = ref('')
const page = ref(1)
const estOuvert = ref(false)

const normaliserTexte = (str) => {
    return String(str || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
}

const pistesFiltrees = computed(() => {
    const q = normaliserTexte(requete.value.trim())
    if (!q) return props.tracks
    return props.tracks.filter(p => {
        const nom = normaliserTexte(p.nom_fichier || p.nom || '')
        const art = normaliserTexte(p.artiste_certifie_pseudo || p.artisteCertifie || '')
        return nom.includes(q) || art.includes(q)
    })
})

const totalPages = computed(() => {
    return Math.max(1, Math.ceil(pistesFiltrees.value.length / props.pageSize))
})

const pistesPage = computed(() => {
    const start = (page.value - 1) * props.pageSize
    return pistesFiltrees.value.slice(start, start + props.pageSize)
})

const pisteSelectionneeObjet = computed(() => {
    if (!props.modelValue) return null
    return props.tracks.find(p => String(p.id) === String(props.modelValue)) || null
})

watch(requete, () => {
    page.value = 1
    if (!estOuvert.value) estOuvert.value = true
})

watch(() => props.tracks.length, () => {
    if (page.value > totalPages.value) {
        page.value = totalPages.value
    }
})

const choisirPiste = (piste) => {
    if (props.disabled) return
    emit('update:modelValue', piste.id)
    emit('select', piste.id, piste)
    if (props.instantActionLabel) {
        requete.value = ''
        estOuvert.value = false
    } else {
        estOuvert.value = false
    }
}

const effacerSelection = () => {
    emit('update:modelValue', '')
    requete.value = ''
    estOuvert.value = true
}
</script>

<template>
    <div class="stp-root" :class="{ 'is-disabled': disabled }">
        <!-- PISTE DÉJÀ CHOISIE (MODE V-MODEL COMME TRANSFERT SIMPLE) -->
        <div v-if="!instantActionLabel && pisteSelectionneeObjet && !estOuvert" class="stp-selected-box">
            <div style="display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1;">
                <span class="stp-music-badge">
                    <UiIcon name="check" :size="14" />
                </span>
                <div style="min-width: 0;">
                    <div class="stp-selected-title">{{ pisteSelectionneeObjet.nom_fichier || pisteSelectionneeObjet.nom }}</div>
                    <CertifiedStamp :artiste="pisteSelectionneeObjet.artiste_certifie_pseudo || pisteSelectionneeObjet.artisteCertifie" compact />
                </div>
            </div>
            <button type="button" class="stp-change-btn" @click="estOuvert = true" :disabled="disabled">
                Changer
            </button>
        </div>

        <!-- CHAMP DE RECHERCHE + LISTE PAGINÉE LÉGÈRE -->
        <div v-else class="stp-picker-panel">
            <div class="stp-search-bar">
                <UiIcon name="search" :size="15" class="stp-search-icon" />
                <input
                    v-model="requete"
                    type="text"
                    :placeholder="`${placeholder} (${tracks.length})`"
                    class="stp-search-input"
                    :disabled="disabled"
                    @focus="estOuvert = true"
                >
                <button
                    v-if="requete"
                    type="button"
                    class="stp-clear-btn"
                    @click="requete = ''"
                    aria-label="Effacer la recherche"
                >
                    <UiIcon name="x" :size="14" />
                </button>
                <button
                    v-else-if="estOuvert"
                    type="button"
                    class="stp-clear-btn"
                    @click="estOuvert = false"
                    aria-label="Replier la liste"
                >
                    <UiIcon name="chevron-down" :size="14" style="transform: rotate(180deg);" />
                </button>
                <button
                    v-else
                    type="button"
                    class="stp-clear-btn"
                    @click="estOuvert = true"
                    aria-label="Ouvrir la liste"
                >
                    <UiIcon name="chevron-down" :size="14" />
                </button>
            </div>

            <div v-if="estOuvert" class="stp-dropdown-body">
                <div v-if="pistesFiltrees.length === 0" class="stp-empty">
                    Aucun morceau trouvé pour « {{ requete }} ».
                </div>

                <ul v-else class="stp-list">
                    <li
                        v-for="p in pistesPage"
                        :key="p.id"
                        class="stp-row"
                        :class="{ 'is-selected': String(p.id) === String(modelValue) }"
                        @click="choisirPiste(p)"
                    >
                        <div class="stp-row-info">
                            <span class="stp-row-name">{{ p.nom_fichier || p.nom }}</span>
                            <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
                                <span v-if="p.taille_mo || p.tailleMo" class="mono stp-row-size">
                                    {{ p.taille_mo || p.tailleMo }} Mo
                                </span>
                                <CertifiedStamp :artiste="p.artiste_certifie_pseudo || p.artisteCertifie" compact />
                            </div>
                        </div>

                        <span class="stp-row-cta">
                            <template v-if="instantActionLabel">{{ instantActionLabel }}</template>
                            <UiIcon v-else name="arrow-right" :size="14" />
                        </span>
                    </li>
                </ul>

                <!-- MINI BARRE DE PAGINATION INTERNE AU SÉLECTEUR -->
                <div v-if="totalPages > 1" class="stp-pagination">
                    <button
                        type="button"
                        class="stp-page-btn"
                        :disabled="page <= 1"
                        @click.stop="page--"
                    >
                        <UiIcon name="chevron-left" :size="14" />
                        <span>Préc.</span>
                    </button>

                    <span class="mono stp-page-indicator">
                        Page {{ page }} / {{ totalPages }} · {{ pistesFiltrees.length }} sons
                    </span>

                    <button
                        type="button"
                        class="stp-page-btn"
                        :disabled="page >= totalPages"
                        @click.stop="page++"
                    >
                        <span>Suiv.</span>
                        <UiIcon name="chevron-right" :size="14" />
                    </button>
                </div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.stp-root {
    width: 100%;
}

.stp-root.is-disabled {
    opacity: 0.55;
    pointer-events: none;
}

.stp-selected-box {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 11px 14px;
    border-radius: 12px;
    background: rgba(21, 203, 184, 0.1);
    border: 1px solid rgba(21, 203, 184, 0.34);
}

.stp-music-badge {
    width: 28px;
    height: 28px;
    border-radius: 8px;
    background: rgba(21, 203, 184, 0.2);
    color: #15CBB8;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.stp-selected-title {
    color: #FAF6F0;
    font-size: 0.88rem;
    font-weight: 600;
    word-break: break-word;
}

.stp-change-btn {
    padding: 6px 11px;
    border-radius: 8px;
    border: 1px solid var(--border-strong);
    background: rgba(11, 18, 24, 0.8);
    color: #FAF6F0;
    font-family: inherit;
    font-size: 0.78rem;
    font-weight: 700;
    cursor: pointer;
    flex-shrink: 0;
}

.stp-picker-panel {
    border-radius: 12px;
    background: var(--bg-input);
    border: 1px solid var(--border-subtle);
    overflow: hidden;
}

.stp-search-bar {
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 0 10px 0 13px;
    min-height: 46px;
}

.stp-search-icon {
    color: #9FB2BF;
    flex-shrink: 0;
}

.stp-search-input {
    flex: 1;
    min-width: 0;
    border: none;
    background: transparent;
    color: #FAF6F0;
    font-size: 16px !important;
    padding: 10px 0;
    outline: none;
}

.stp-search-input::placeholder {
    color: #657B8A;
}

.stp-clear-btn {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    border: none;
    background: rgba(255, 255, 255, 0.04);
    color: #9FB2BF;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.stp-dropdown-body {
    border-top: 1px solid var(--border-subtle);
    background: #0B1218;
}

.stp-empty {
    padding: 18px 14px;
    text-align: center;
    color: #657B8A;
    font-size: 0.83rem;
}

.stp-list {
    list-style: none;
    padding: 5px;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 3px;
}

.stp-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 9px 11px;
    border-radius: 9px;
    cursor: pointer;
    transition: background-color 0.12s ease;
}

.stp-row:hover {
    background: rgba(255, 165, 59, 0.11);
}

.stp-row.is-selected {
    background: rgba(21, 203, 184, 0.13);
}

.stp-row-info {
    min-width: 0;
    flex: 1;
}

.stp-row-name {
    display: block;
    color: #FAF6F0;
    font-size: 0.85rem;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.stp-row-size {
    font-size: 0.7rem;
    color: #657B8A;
}

.stp-row-cta {
    font-size: 0.75rem;
    font-weight: 700;
    color: #FFC04D;
    background: rgba(255, 192, 77, 0.12);
    padding: 4px 9px;
    border-radius: 7px;
    flex-shrink: 0;
    display: inline-flex;
    align-items: center;
}

.stp-pagination {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 10px;
    border-top: 1px solid rgba(255, 244, 230, 0.06);
    background: rgba(18, 29, 38, 0.75);
}

.stp-page-btn {
    padding: 5px 10px;
    border-radius: 7px;
    border: 1px solid var(--border-subtle);
    background: rgba(255, 255, 255, 0.04);
    color: #FAF6F0;
    font-family: inherit;
    font-size: 0.75rem;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 4px;
}

.stp-page-btn:disabled {
    opacity: 0.35;
    cursor: not-allowed;
}

.stp-page-indicator {
    font-size: 0.72rem;
    color: #9FB2BF;
}
</style>
