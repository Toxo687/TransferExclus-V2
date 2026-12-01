<script setup>
import { RouterLink } from 'vue-router'
</script>

<template>
    <footer class="global-legal-footer">
        <div class="global-legal-inner">
            <span class="footer-copy">TransferExclus</span>
            <nav class="footer-legal-links" aria-label="Informations légales">
                <RouterLink to="/premium">Gratuit & Premium</RouterLink>
                <RouterLink to="/mentions-legales">Mentions légales</RouterLink>
                <RouterLink to="/cgu">CGU</RouterLink>
                <RouterLink to="/confidentialite">Confidentialité</RouterLink>
            </nav>
        </div>
    </footer>
</template>

<style scoped>
.global-legal-footer {
    width: 100%;
    padding: 22px 24px 32px 24px;
    margin-top: auto;
    border-top: 1px solid rgba(255, 255, 255, 0.055);
}

.global-legal-inner {
    max-width: 972px;
    margin: 0 auto;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    font-size: 0.78rem;
    color: #657B8A;
}

.footer-copy {
    font-weight: 600;
    color: #6E6E7A;
}

.footer-legal-links {
    display: flex;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
}

.footer-legal-links a {
    color: #7E7E8A;
    text-decoration: none;
    transition: color 0.15s ease;
}

.footer-legal-links a:hover {
    color: #FAF6F0;
}

@media (max-width: 820px) {
    .global-legal-footer {
        padding: 18px 16px 24px 16px;
    }
}
</style>
