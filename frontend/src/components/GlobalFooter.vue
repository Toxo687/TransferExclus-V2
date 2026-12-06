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
    border-top: 1px solid var(--border-subtle);
}

.global-legal-inner {
    max-width: 972px;
    margin: 0 auto;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    font-size: 0.79rem;
    color: var(--text-muted);
}

.footer-copy {
    font-family: 'Bricolage Grotesque', 'Plus Jakarta Sans', sans-serif;
    font-weight: 700;
    color: var(--text-secondary);
}

.footer-legal-links {
    display: flex;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
}

.footer-legal-links a {
    color: var(--text-muted);
    text-decoration: none;
    transition: color 0.15s ease;
}

.footer-legal-links a:hover {
    color: var(--text-primary);
}

@media (max-width: 820px) {
    .global-legal-footer {
        padding: 18px 16px 24px 16px;
    }
}
</style>
