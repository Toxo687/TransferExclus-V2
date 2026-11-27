<script setup>
import { RouterLink } from 'vue-router'
</script>

<template>
    <footer class="global-legal-footer">
        <div class="global-legal-inner">
            <span class="footer-copy">TransferExclus — Plateforme d'échange audio sécurisé</span>
            <nav class="footer-legal-links" aria-label="Informations légales">
                <RouterLink to="/mentions-legales">Mentions légales</RouterLink>
                <span class="footer-dot">•</span>
                <RouterLink to="/cgu">CGU</RouterLink>
                <span class="footer-dot">•</span>
                <RouterLink to="/confidentialite">Politique de confidentialité</RouterLink>
            </nav>
        </div>
    </footer>
</template>

<style scoped>
.global-legal-footer {
    width: 100%;
    padding: 24px 24px 34px 24px;
    margin-top: auto;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
}

.global-legal-inner {
    max-width: 1060px;
    margin: 0 auto;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
    font-size: 0.82rem;
    color: #626965;
}

.footer-legal-links {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
}

.footer-legal-links a {
    color: #98a09c;
    text-decoration: none;
    transition: color 0.16s ease;
}

.footer-legal-links a:hover {
    color: #F4C457;
}

.footer-dot {
    color: #3f4542;
}

@media (max-width: 640px) {
    .global-legal-inner {
        flex-direction: column;
        text-align: center;
        justify-content: center;
    }
}
</style>
