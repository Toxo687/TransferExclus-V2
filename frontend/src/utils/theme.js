import { ref } from 'vue'

const STORAGE_KEY = 'te_theme'

const detectInitialTheme = () => {
    try {
        const saved = localStorage.getItem(STORAGE_KEY)
        if (saved === 'dark' || saved === 'light') return saved
    } catch (e) {
        // Mode privé restrictif
    }
    return 'light'
}

export const currentTheme = ref(detectInitialTheme())

const applyThemeToDom = (mode) => {
    if (typeof document === 'undefined') return
    document.documentElement.setAttribute('data-theme', mode)
    const metaTheme = document.querySelector('meta[name="theme-color"]')
    if (metaTheme) {
        metaTheme.setAttribute('content', mode === 'dark' ? '#141210' : '#FAF6EE')
    }
}

export const initTheme = () => {
    const mode = detectInitialTheme()
    currentTheme.value = mode
    applyThemeToDom(mode)
    return mode
}

export const setTheme = (mode) => {
    const cleanMode = mode === 'dark' ? 'dark' : 'light'
    currentTheme.value = cleanMode
    try {
        localStorage.setItem(STORAGE_KEY, cleanMode)
    } catch (e) {
        // Ignorer
    }
    applyThemeToDom(cleanMode)
}

export const toggleTheme = () => {
    setTheme(currentTheme.value === 'dark' ? 'light' : 'dark')
}
