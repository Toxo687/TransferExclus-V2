/**
 * Défense XSS en profondeur sur tous les liens externes (`:href`) :
 * n'autorise strictement que les protocoles http:// et https://.
 * Bloque `javascript:`, `data:`, `vbscript:`, etc.
 */
export function sanitiserUrlExterne(urlBrute, ajouterHttpsSiAbsent = false) {
  const brut = String(urlBrute || '').trim()
  if (!brut) return ''

  const lower = brut.toLowerCase()
  if (
    lower.startsWith('javascript:') ||
    lower.startsWith('data:') ||
    lower.startsWith('vbscript:') ||
    lower.startsWith('file:')
  ) {
    return ''
  }

  let candidat = brut
  if (!/^https?:\/\//i.test(candidat)) {
    if (!ajouterHttpsSiAbsent) return ''
    candidat = `https://${candidat}`
  }

  try {
    const parsed = new URL(candidat)
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return ''
    }
    return parsed.href
  } catch (e) {
    return ''
  }
}
