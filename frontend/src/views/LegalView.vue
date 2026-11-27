<script setup>
import { computed } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import UiIcon from '../components/UiIcon.vue'

const route = useRoute()
const router = useRouter()

// Constantes facilement personnalisables lors de la mise en ligne
const EMAIL_CONTACT = 'contact@transferexclus.fr'
const HEBERGEUR_NOM = 'OVH SAS (OVHcloud)'
const HEBERGEUR_ADRESSE = '2 rue Kellermann — 59100 Roubaix, France'
const HEBERGEUR_SITE = 'https://www.ovhcloud.com'

const sectionActive = computed(() => {
    if (route.path === '/cgu') return 'cgu'
    if (route.path === '/confidentialite') return 'confidentialite'
    return 'mentions'
})

const allerVers = (chemin) => {
    router.push(chemin)
}
</script>

<template>
    <div class="page-shell">
        <div class="top-nav-row" style="max-width: 880px;">
            <RouterLink to="/" class="back-link">
                <UiIcon name="arrow-left" :size="16" />
                <span>Retour à l'accueil</span>
            </RouterLink>
        </div>

        <header class="main-header" style="max-width: 880px;">
            <div class="eyebrow-tag eyebrow-gold">
                <UiIcon name="file-text" :size="14" />
                <span>Informations Légales & Transparence</span>
            </div>
            <h1>Cadre légal <span class="highlight">TransferExclus</span></h1>
            <p>Projet personnel gratuit édité à titre non professionnel — transparence sur le fonctionnement, la modération et vos données.</p>

            <div style="display: flex; justify-content: center; gap: 10px; margin-top: 26px; flex-wrap: wrap;">
                <button
                    type="button"
                    @click="allerVers('/mentions-legales')"
                    class="btn"
                    :class="sectionActive === 'mentions' ? 'btn-yellow' : 'btn-ghost'"
                >
                    <span>Mentions légales</span>
                </button>
                <button
                    type="button"
                    @click="allerVers('/cgu')"
                    class="btn"
                    :class="sectionActive === 'cgu' ? 'btn-yellow' : 'btn-ghost'"
                >
                    <span>Conditions d'Utilisation (CGU)</span>
                </button>
                <button
                    type="button"
                    @click="allerVers('/confidentialite')"
                    class="btn"
                    :class="sectionActive === 'confidentialite' ? 'btn-green' : 'btn-ghost'"
                >
                    <span>Politique de confidentialité</span>
                </button>
            </div>
        </header>

        <main style="max-width: 880px; width: 100%; margin: 0 auto;">
            <!-- 1. MENTIONS LÉGALES (STATUT PARTICULIER — LCEN ART. 6 III 2°) -->
            <article v-if="sectionActive === 'mentions'" class="card card-yellow legal-article">
                <h2>Mentions légales</h2>

                <section class="legal-block">
                    <h3>1. Éditeur du site (Statut particulier non professionnel)</h3>
                    <p>
                        Le site <strong>TransferExclus</strong> est un projet personnel et gratuit édité par une personne physique agissant à titre strictement non professionnel et sans activité commerciale.
                    </p>
                    <p>
                        Conformément aux dispositions de l'article 6, III, 2° de la loi n° 2004-575 du 21 juin 2004 pour la confiance dans l'économie numérique (LCEN), l'éditeur a choisi de conserver l'anonymat sur le site public : ses éléments d'identification personnelle complets ont été préalablement transmis en toute conformité à l'hébergeur du site, tenu au secret professionnel.
                    </p>
                </section>

                <section class="legal-block">
                    <h3>2. Contact & Signalement d'ayants droit</h3>
                    <p>
                        Pour toute question relative au fonctionnement du site, demande d'assistance ou notification concernant un contenu hébergé :
                    </p>
                    <p>
                        Adresse email dédiée :
                        <a :href="`mailto:${EMAIL_CONTACT}`" class="legal-link">{{ EMAIL_CONTACT }}</a>
                    </p>
                </section>

                <section class="legal-block">
                    <h3>3. Hébergement</h3>
                    <p>
                        L'hébergement technique de la plateforme et la conservation légale des données d'identification de l'éditeur sont assurés par :
                    </p>
                    <div class="legal-highlight-box">
                        <div><strong style="color: #f4f6f5;">{{ HEBERGEUR_NOM }}</strong></div>
                        <div>{{ HEBERGEUR_ADRESSE }}</div>
                        <div>
                            Site web :
                            <a :href="HEBERGEUR_SITE" target="_blank" rel="noopener noreferrer" class="legal-link">{{ HEBERGEUR_SITE }}</a>
                        </div>
                    </div>
                </section>
            </article>

            <!-- 2. CONDITIONS GÉNÉRALES D'UTILISATION (CGU) -->
            <article v-else-if="sectionActive === 'cgu'" class="card card-yellow legal-article">
                <h2>Conditions Générales d'Utilisation (CGU)</h2>

                <section class="legal-block">
                    <h3>1. Rôle de simple intermédiaire technique</h3>
                    <p>
                        TransferExclus met gratuitement à la disposition des DJs, producteurs et artistes un outil technique permettant l'échange sécurisé par double validation, le partage direct et la livraison privée de fichiers audio. L'éditeur agit exclusivement en qualité d'intermédiaire et d'hébergeur technique au sens de la LCEN et n'exerce aucun contrôle a priori sur les fichiers importés par les utilisateurs.
                    </p>
                </section>

                <section class="legal-block">
                    <h3>2. Responsabilité sur les fichiers déposés & Retrait sur demande</h3>
                    <p>
                        Chaque utilisateur demeure seul et entièrement responsable des fichiers audio qu'il importe, stocke ou transmet via son compte. Il garantit disposer des droits ou autorisations nécessaires à cet échange privé.
                    </p>
                    <p>
                        <strong>Procédure simple de retrait (Artistes & Ayants droit) :</strong> tout artiste, producteur ou titulaire de droits constatant la présence non autorisée d'un morceau lui appartenant peut demander son retrait immédiat du serveur par simple courrier électronique adressé à
                        <a :href="`mailto:${EMAIL_CONTACT}`" class="legal-link">{{ EMAIL_CONTACT }}</a>
                        en précisant le nom du fichier ou le lien concerné.
                    </p>
                </section>

                <section class="legal-block">
                    <h3>3. Absence de paiement sur le site & Accords externes</h3>
                    <p>
                        TransferExclus ne propose ni boutique, ni système d'encaissement. Toute transaction financière conclue en dehors du site (notamment la commande d'une dédicace ou d'une production auprès d'un artiste) relève exclusivement des personnes concernées. L'éditeur de TransferExclus ne perçoit aucune commission et décline toute responsabilité en cas de litige commercial ou financier survenu hors plateforme.
                    </p>
                </section>

                <section class="legal-block">
                    <h3>4. Interdiction des arnaques & Règles de bonne conduite</h3>
                    <p>Afin de préserver la confiance entre utilisateurs, sont formellement interdits :</p>
                    <ul class="legal-list">
                        <li>L'envoi de fichiers volontairement coupés, incomplets, silencieux ou piégés pour tromper l'aperçu de 20 secondes ;</li>
                        <li>L'envoi d'enregistrements d'écran ou de captures dégradées présentés comme des masters originaux ;</li>
                        <li>L'usurpation du nom ou de l'identité d'un artiste lors d'une demande de certification ;</li>
                        <li>La diffusion de liens externes, d'adresses email ou de tentatives de contournement dans le tchat éphémère des salles d'échange ;</li>
                        <li>Tout propos injurieux, menaçant ou comportement abusif envers un autre membre.</li>
                    </ul>
                </section>

                <section class="legal-block">
                    <h3>5. Modération, retrait de piste et bannissement sans préavis</h3>
                    <p>
                        En cas de signalement confirmé sur un échange ou de violation des présentes CGU, l'administrateur se réserve le droit, à tout moment et sans préavis, de retirer le fichier obtenu frauduleusement de la bibliothèque du contrevenant et de placer son compte en quarantaine ou de le bannir définitivement de la plateforme.
                    </p>
                </section>
            </article>

            <!-- 3. POLITIQUE DE CONFIDENTIALITÉ -->
            <article v-else class="card card-green legal-article">
                <h2>Politique de confidentialité</h2>

                <section class="legal-block">
                    <h3>1. Données enregistrées</h3>
                    <p>
                        TransferExclus collecte uniquement les informations techniques strictement nécessaires au fonctionnement de votre espace : votre pseudo, votre adresse email, votre mot de passe chiffré de manière irréversible (hachage <code>bcrypt</code>), la liste des pistes liées à votre bibliothèque personnelle et l'historique de vos échanges.
                    </p>
                </section>

                <section class="legal-block">
                    <h3>2. Tchat éphémère & Archive réservée aux signalements</h3>
                    <p>
                        Le tchat intégré aux salles d'échange en direct disparaît immédiatement de l'écran et de l'historique des deux participants dès que l'échange est validé ou annulé.
                    </p>
                    <p>
                        Par mesure de protection contre les arnaques, la conversation reste temporairement stockée en base technique sécurisée et n'est consultable par l'administrateur <strong>que si l'un des deux participants ouvre un signalement officiel</strong> sur cet échange. S'il n'y a aucun signalement, les messages sont <strong>automatiquement et définitivement purgés au bout de 30 jours</strong>.
                    </p>
                </section>

                <section class="legal-block">
                    <h3>3. Zéro revente de données</h3>
                    <p>
                        Aucune donnée personnelle ni aucun fichier audio ne sont vendus, loués ou partagés à des régies publicitaires ou à des tiers commerciaux.
                    </p>
                </section>

                <section class="legal-block">
                    <h3>4. Suppression de vos fichiers et de votre compte</h3>
                    <p>
                        Vous gardez à tout moment le contrôle complet sur vos données :
                    </p>
                    <ul class="legal-list">
                        <li>Depuis votre <strong>Bibliothèque</strong>, vous pouvez retirer n'importe quelle piste en un clic (lorsque plus aucun utilisateur ne détient de référence vers un fichier audio, celui-ci est physiquement effacé du disque dur du serveur).</li>
                        <li>Depuis la page <RouterLink to="/parametres" class="legal-link">Paramètres du compte</RouterLink>, vous pouvez supprimer définitivement votre compte et l'ensemble de vos informations personnelles à tout moment, ou en faire la demande par email à <a :href="`mailto:${EMAIL_CONTACT}`" class="legal-link">{{ EMAIL_CONTACT }}</a>.</li>
                    </ul>
                </section>
            </article>
        </main>
    </div>
</template>

<style scoped>
.legal-article {
    padding: 38px 40px;
}

.legal-article h2 {
    color: #f4f6f5;
    font-size: 1.5rem;
    margin: 0 0 24px 0;
    padding-bottom: 16px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.legal-block {
    margin-bottom: 24px;
}

.legal-block:last-child {
    margin-bottom: 0;
}

.legal-block h3 {
    color: #F4C457;
    font-size: 1.02rem;
    margin: 0 0 8px 0;
}

.legal-block p {
    color: #c2c8c5;
    font-size: 0.93rem;
    line-height: 1.7;
    margin: 0 0 10px 0;
}

.legal-list {
    margin: 8px 0 0 0;
    padding-left: 20px;
    color: #c2c8c5;
    font-size: 0.92rem;
    line-height: 1.7;
}

.legal-list li {
    margin-bottom: 6px;
}

.legal-link {
    color: #50E380;
    font-weight: 600;
    text-decoration: underline;
}

.legal-highlight-box {
    margin-top: 10px;
    padding: 16px 20px;
    background: rgba(11, 13, 12, 0.55);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    color: #c2c8c5;
    font-size: 0.9rem;
    line-height: 1.65;
}

@media (max-width: 640px) {
    .legal-article {
        padding: 26px 22px;
    }
}
</style>
