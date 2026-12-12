// Applique le thème clair/sombre avant le premier rendu (évite le flash de thème).
// Script classique synchrone, servi tel quel depuis public/.
;(function () {
  try {
    var t = localStorage.getItem('te_theme')
    if (t === 'dark') {
      document.documentElement.setAttribute('data-theme', 'dark')
      var m = document.querySelector('meta[name="theme-color"]')
      if (m) m.setAttribute('content', '#141210')
    } else {
      document.documentElement.setAttribute('data-theme', 'light')
    }
  } catch {
    // stockage indisponible (navigation privée stricte) : thème par défaut
  }
})()
