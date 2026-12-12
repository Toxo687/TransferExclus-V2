"""Schéma initial (baseline).

Idempotent : sur une base vierge, crée toutes les tables ; sur une base existante créée avant
l'adoption d'Alembic (ancien `create_all` + ALTER au démarrage), ne crée que les tables manquantes
puis applique les anciennes migrations de colonnes.

Revision ID: 0001
Revises: 
Create Date: 2026-12-12 17:28:36.968182

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None



_TABLES_CREEES: set[str] = set()


def _create_table(nom: str, *args, **kwargs) -> None:
    if sa.inspect(op.get_bind()).has_table(nom):
        return
    op.create_table(nom, *args, **kwargs)
    _TABLES_CREEES.add(nom)


def _create_index(nom: str, table: str, *args, **kwargs) -> None:
    if table in _TABLES_CREEES:
        op.create_index(nom, table, *args, **kwargs)


def upgrade() -> None:
    base_existante = sa.inspect(op.get_bind()).has_table("utilisateurs")
    _create_table('audit_logs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.Column('categorie', sa.String(length=40), nullable=False),
    sa.Column('action', sa.String(length=80), nullable=False),
    sa.Column('utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('utilisateur_pseudo', sa.String(length=60), nullable=True),
    sa.Column('cible_utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('cible_pseudo', sa.String(length=60), nullable=True),
    sa.Column('ip_client', sa.String(length=64), nullable=True),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('ressource_type', sa.String(length=40), nullable=True),
    sa.Column('ressource_id', sa.String(length=80), nullable=True),
    sa.Column('contenu', sa.Text(), nullable=True),
    sa.Column('metadonnees', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs'))
    )
    _create_index(op.f('ix_audit_logs_action'), 'audit_logs', ['action'], unique=False)
    _create_index(op.f('ix_audit_logs_categorie'), 'audit_logs', ['categorie'], unique=False)
    _create_index(op.f('ix_audit_logs_cible_utilisateur_id'), 'audit_logs', ['cible_utilisateur_id'], unique=False)
    _create_index(op.f('ix_audit_logs_date_creation'), 'audit_logs', ['date_creation'], unique=False)
    _create_index(op.f('ix_audit_logs_id'), 'audit_logs', ['id'], unique=False)
    _create_index(op.f('ix_audit_logs_ip_client'), 'audit_logs', ['ip_client'], unique=False)
    _create_index(op.f('ix_audit_logs_utilisateur_id'), 'audit_logs', ['utilisateur_id'], unique=False)
    _create_index(op.f('ix_audit_logs_utilisateur_pseudo'), 'audit_logs', ['utilisateur_pseudo'], unique=False)
    _create_table('chaines_youtube',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('url_chaine', sa.String(length=400), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('derniere_verification', sa.DateTime(timezone=True), nullable=True),
    sa.Column('nb_videos_scannees', sa.Integer(), nullable=False),
    sa.Column('nb_exclus_detectees', sa.Integer(), nullable=False),
    sa.Column('derniere_erreur', sa.String(length=300), nullable=True),
    sa.Column('date_ajout', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chaines_youtube'))
    )
    _create_index(op.f('ix_chaines_youtube_id'), 'chaines_youtube', ['id'], unique=False)
    _create_table('parametres_site',
    sa.Column('cle', sa.String(length=80), nullable=False),
    sa.Column('valeur', sa.String(length=255), nullable=False),
    sa.Column('date_maj', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.PrimaryKeyConstraint('cle', name=op.f('pk_parametres_site'))
    )
    _create_table('utilisateurs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pseudo', sa.String(length=50), nullable=False),
    sa.Column('email', sa.String(length=100), nullable=False),
    sa.Column('mot_de_passe', sa.String(length=255), nullable=False),
    sa.Column('est_admin', sa.Boolean(), nullable=True),
    sa.Column('est_invite', sa.Boolean(), nullable=True),
    sa.Column('est_premium', sa.Boolean(), nullable=True),
    sa.Column('premium_permanent', sa.Boolean(), nullable=True),
    sa.Column('premium_jusqu_au', sa.DateTime(timezone=True), nullable=True),
    sa.Column('bibliotheque_publique', sa.Boolean(), nullable=True),
    sa.Column('en_quarantaine', sa.Boolean(), nullable=True),
    sa.Column('code_parrainage', sa.String(length=20), nullable=True),
    sa.Column('parrain_id', sa.Integer(), nullable=True),
    sa.Column('parrainage_valide', sa.Boolean(), nullable=True),
    sa.Column('paliers_parrainage_recompenses', sa.Integer(), nullable=True),
    sa.Column('est_artiste', sa.Boolean(), nullable=True),
    sa.Column('statut_demande_artiste', sa.String(length=30), nullable=True),
    sa.Column('lien_reseau_artiste', sa.String(length=300), nullable=True),
    sa.Column('dedicaces_ouvertes', sa.Boolean(), nullable=True),
    sa.Column('message_dedicaces', sa.String(length=180), nullable=True),
    sa.Column('code_reset_hash', sa.String(length=255), nullable=True),
    sa.Column('expiration_reset', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reset_tentatives_echouees', sa.Integer(), nullable=False),
    sa.Column('cle_secours_hash', sa.String(length=255), nullable=True),
    sa.Column('google_sub', sa.String(length=64), nullable=True),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.Column('mot_de_passe_defini', sa.Boolean(), nullable=False),
    sa.Column('email_verifie', sa.Boolean(), nullable=False),
    sa.Column('date_acceptation_cgu', sa.DateTime(timezone=True), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['parrain_id'], ['utilisateurs.id'], name=op.f('fk_utilisateurs_parrain_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_utilisateurs'))
    )
    _create_index(op.f('ix_utilisateurs_code_parrainage'), 'utilisateurs', ['code_parrainage'], unique=True)
    _create_index(op.f('ix_utilisateurs_email'), 'utilisateurs', ['email'], unique=True)
    _create_index(op.f('ix_utilisateurs_google_sub'), 'utilisateurs', ['google_sub'], unique=True)
    _create_index(op.f('ix_utilisateurs_id'), 'utilisateurs', ['id'], unique=False)
    _create_index(op.f('ix_utilisateurs_parrain_id'), 'utilisateurs', ['parrain_id'], unique=False)
    _create_index(op.f('ix_utilisateurs_pseudo'), 'utilisateurs', ['pseudo'], unique=True)
    _create_table('amities',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('demandeur_id', sa.Integer(), nullable=False),
    sa.Column('destinataire_id', sa.Integer(), nullable=False),
    sa.Column('statut', sa.String(length=20), nullable=False),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.Column('date_acceptation', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['demandeur_id'], ['utilisateurs.id'], name=op.f('fk_amities_demandeur_id_utilisateurs')),
    sa.ForeignKeyConstraint(['destinataire_id'], ['utilisateurs.id'], name=op.f('fk_amities_destinataire_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_amities')),
    sa.UniqueConstraint('demandeur_id', 'destinataire_id', name='uq_couple_amitie_sens')
    )
    _create_index(op.f('ix_amities_demandeur_id'), 'amities', ['demandeur_id'], unique=False)
    _create_index(op.f('ix_amities_destinataire_id'), 'amities', ['destinataire_id'], unique=False)
    _create_index(op.f('ix_amities_id'), 'amities', ['id'], unique=False)
    _create_index(op.f('ix_amities_statut'), 'amities', ['statut'], unique=False)
    _create_table('blocages_utilisateurs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('bloqueur_id', sa.Integer(), nullable=False),
    sa.Column('bloque_id', sa.Integer(), nullable=False),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['bloque_id'], ['utilisateurs.id'], name=op.f('fk_blocages_utilisateurs_bloque_id_utilisateurs')),
    sa.ForeignKeyConstraint(['bloqueur_id'], ['utilisateurs.id'], name=op.f('fk_blocages_utilisateurs_bloqueur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_blocages_utilisateurs')),
    sa.UniqueConstraint('bloqueur_id', 'bloque_id', name='uq_blocage_utilisateur')
    )
    _create_index(op.f('ix_blocages_utilisateurs_bloque_id'), 'blocages_utilisateurs', ['bloque_id'], unique=False)
    _create_index(op.f('ix_blocages_utilisateurs_bloqueur_id'), 'blocages_utilisateurs', ['bloqueur_id'], unique=False)
    _create_index(op.f('ix_blocages_utilisateurs_id'), 'blocages_utilisateurs', ['id'], unique=False)
    _create_table('cercle_proche',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('artiste_id', sa.Integer(), nullable=False),
    sa.Column('membre_id', sa.Integer(), nullable=False),
    sa.Column('date_ajout', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['artiste_id'], ['utilisateurs.id'], name=op.f('fk_cercle_proche_artiste_id_utilisateurs')),
    sa.ForeignKeyConstraint(['membre_id'], ['utilisateurs.id'], name=op.f('fk_cercle_proche_membre_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cercle_proche')),
    sa.UniqueConstraint('artiste_id', 'membre_id', name='uq_artiste_membre_cercle')
    )
    _create_index(op.f('ix_cercle_proche_artiste_id'), 'cercle_proche', ['artiste_id'], unique=False)
    _create_index(op.f('ix_cercle_proche_id'), 'cercle_proche', ['id'], unique=False)
    _create_table('dossiers_bibliotheque',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('utilisateur_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=80), nullable=False),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], name=op.f('fk_dossiers_bibliotheque_utilisateur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_dossiers_bibliotheque'))
    )
    _create_index(op.f('ix_dossiers_bibliotheque_id'), 'dossiers_bibliotheque', ['id'], unique=False)
    _create_index(op.f('ix_dossiers_bibliotheque_utilisateur_id'), 'dossiers_bibliotheque', ['utilisateur_id'], unique=False)
    _create_table('fichiers_audio',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('hash_sha256', sa.String(length=64), nullable=False),
    sa.Column('nom_original', sa.String(length=255), nullable=False),
    sa.Column('chemin_disque', sa.String(length=500), nullable=False),
    sa.Column('chemin_extrait_20s', sa.String(length=500), nullable=True),
    sa.Column('taille_octets', sa.BigInteger(), nullable=True),
    sa.Column('premier_uploadeur_id', sa.Integer(), nullable=True),
    sa.Column('artiste_certifie_id', sa.Integer(), nullable=True),
    sa.Column('verrouille_par_artiste', sa.Boolean(), nullable=False),
    sa.Column('nb_echanges_generes', sa.Integer(), nullable=True),
    sa.Column('nb_livraisons_initiales', sa.Integer(), nullable=True),
    sa.Column('youtube_detecte', sa.Boolean(), nullable=True),
    sa.Column('youtube_url', sa.String(length=400), nullable=True),
    sa.Column('youtube_titre', sa.String(length=300), nullable=True),
    sa.Column('youtube_chaine_nom', sa.String(length=150), nullable=True),
    sa.Column('youtube_date_detection', sa.DateTime(timezone=True), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['artiste_certifie_id'], ['utilisateurs.id'], name=op.f('fk_fichiers_audio_artiste_certifie_id_utilisateurs')),
    sa.ForeignKeyConstraint(['premier_uploadeur_id'], ['utilisateurs.id'], name=op.f('fk_fichiers_audio_premier_uploadeur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_fichiers_audio'))
    )
    _create_index(op.f('ix_fichiers_audio_artiste_certifie_id'), 'fichiers_audio', ['artiste_certifie_id'], unique=False)
    _create_index(op.f('ix_fichiers_audio_hash_sha256'), 'fichiers_audio', ['hash_sha256'], unique=True)
    _create_index(op.f('ix_fichiers_audio_id'), 'fichiers_audio', ['id'], unique=False)
    _create_table('notifications',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('utilisateur_id', sa.Integer(), nullable=False),
    sa.Column('titre', sa.String(length=180), nullable=False),
    sa.Column('message', sa.String(length=600), nullable=False),
    sa.Column('lien', sa.String(length=200), nullable=True),
    sa.Column('est_lue', sa.Boolean(), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], name=op.f('fk_notifications_utilisateur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notifications'))
    )
    _create_index(op.f('ix_notifications_id'), 'notifications', ['id'], unique=False)
    _create_index(op.f('ix_notifications_utilisateur_id'), 'notifications', ['utilisateur_id'], unique=False)
    _create_table('quetes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('createur_id', sa.Integer(), nullable=False),
    sa.Column('titre_recherche', sa.String(length=255), nullable=False),
    sa.Column('lien_tiktok', sa.String(length=500), nullable=True),
    sa.Column('tiktok_video_id', sa.String(length=64), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('chemin_signature', sa.String(length=500), nullable=True),
    sa.Column('verification_auto', sa.Boolean(), nullable=True),
    sa.Column('statut', sa.String(length=30), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['createur_id'], ['utilisateurs.id'], name=op.f('fk_quetes_createur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_quetes'))
    )
    _create_index(op.f('ix_quetes_createur_id'), 'quetes', ['createur_id'], unique=False)
    _create_index(op.f('ix_quetes_id'), 'quetes', ['id'], unique=False)
    _create_index(op.f('ix_quetes_statut'), 'quetes', ['statut'], unique=False)
    _create_table('bibliotheque',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('utilisateur_id', sa.Integer(), nullable=False),
    sa.Column('fichier_id', sa.Integer(), nullable=False),
    sa.Column('nom_affiche', sa.String(length=255), nullable=False),
    sa.Column('est_public', sa.Boolean(), nullable=False),
    sa.Column('echange_autorise', sa.Boolean(), nullable=False),
    sa.Column('visibilite', sa.String(length=40), nullable=False),
    sa.Column('date_ajout', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['fichier_id'], ['fichiers_audio.id'], name=op.f('fk_bibliotheque_fichier_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], name=op.f('fk_bibliotheque_utilisateur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bibliotheque')),
    sa.UniqueConstraint('utilisateur_id', 'fichier_id', name='uq_utilisateur_fichier')
    )
    _create_index(op.f('ix_bibliotheque_fichier_id'), 'bibliotheque', ['fichier_id'], unique=False)
    _create_index(op.f('ix_bibliotheque_id'), 'bibliotheque', ['id'], unique=False)
    _create_index(op.f('ix_bibliotheque_utilisateur_id'), 'bibliotheque', ['utilisateur_id'], unique=False)
    _create_table('echanges',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=10), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=True),
    sa.Column('createur_id', sa.Integer(), nullable=False),
    sa.Column('invite_id', sa.Integer(), nullable=True),
    sa.Column('piste_createur_id', sa.Integer(), nullable=True),
    sa.Column('piste_invite_id', sa.Integer(), nullable=True),
    sa.Column('validation_createur', sa.Boolean(), nullable=True),
    sa.Column('validation_invite', sa.Boolean(), nullable=True),
    sa.Column('statut', sa.String(length=50), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['createur_id'], ['utilisateurs.id'], name=op.f('fk_echanges_createur_id_utilisateurs')),
    sa.ForeignKeyConstraint(['invite_id'], ['utilisateurs.id'], name=op.f('fk_echanges_invite_id_utilisateurs')),
    sa.ForeignKeyConstraint(['piste_createur_id'], ['fichiers_audio.id'], name=op.f('fk_echanges_piste_createur_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['piste_invite_id'], ['fichiers_audio.id'], name=op.f('fk_echanges_piste_invite_id_fichiers_audio')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_echanges'))
    )
    _create_index(op.f('ix_echanges_code'), 'echanges', ['code'], unique=True)
    _create_index(op.f('ix_echanges_id'), 'echanges', ['id'], unique=False)
    _create_table('livraisons_artiste',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=12), nullable=False),
    sa.Column('artiste_id', sa.Integer(), nullable=False),
    sa.Column('fichier_id', sa.Integer(), nullable=False),
    sa.Column('nom_destinataire', sa.String(length=100), nullable=True),
    sa.Column('usage_unique', sa.Boolean(), nullable=False),
    sa.Column('telechargements', sa.Integer(), nullable=False),
    sa.Column('reclame_par_utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('est_consomme', sa.Boolean(), nullable=False),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['artiste_id'], ['utilisateurs.id'], name=op.f('fk_livraisons_artiste_artiste_id_utilisateurs')),
    sa.ForeignKeyConstraint(['fichier_id'], ['fichiers_audio.id'], name=op.f('fk_livraisons_artiste_fichier_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['reclame_par_utilisateur_id'], ['utilisateurs.id'], name=op.f('fk_livraisons_artiste_reclame_par_utilisateur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_livraisons_artiste'))
    )
    _create_index(op.f('ix_livraisons_artiste_artiste_id'), 'livraisons_artiste', ['artiste_id'], unique=False)
    _create_index(op.f('ix_livraisons_artiste_code'), 'livraisons_artiste', ['code'], unique=True)
    _create_index(op.f('ix_livraisons_artiste_fichier_id'), 'livraisons_artiste', ['fichier_id'], unique=False)
    _create_index(op.f('ix_livraisons_artiste_id'), 'livraisons_artiste', ['id'], unique=False)
    _create_table('messages_amis',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('amitie_id', sa.Integer(), nullable=False),
    sa.Column('expediteur_id', sa.Integer(), nullable=False),
    sa.Column('destinataire_id', sa.Integer(), nullable=False),
    sa.Column('contenu', sa.String(length=600), nullable=True),
    sa.Column('est_message_accroche', sa.Boolean(), nullable=False),
    sa.Column('carte_type', sa.String(length=25), nullable=True),
    sa.Column('carte_code', sa.String(length=20), nullable=True),
    sa.Column('lu_par_destinataire_le', sa.DateTime(timezone=True), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['amitie_id'], ['amities.id'], name=op.f('fk_messages_amis_amitie_id_amities')),
    sa.ForeignKeyConstraint(['destinataire_id'], ['utilisateurs.id'], name=op.f('fk_messages_amis_destinataire_id_utilisateurs')),
    sa.ForeignKeyConstraint(['expediteur_id'], ['utilisateurs.id'], name=op.f('fk_messages_amis_expediteur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_messages_amis'))
    )
    _create_index(op.f('ix_messages_amis_amitie_id'), 'messages_amis', ['amitie_id'], unique=False)
    _create_index(op.f('ix_messages_amis_carte_code'), 'messages_amis', ['carte_code'], unique=False)
    _create_index(op.f('ix_messages_amis_destinataire_id'), 'messages_amis', ['destinataire_id'], unique=False)
    _create_index(op.f('ix_messages_amis_expediteur_id'), 'messages_amis', ['expediteur_id'], unique=False)
    _create_index(op.f('ix_messages_amis_id'), 'messages_amis', ['id'], unique=False)
    _create_index(op.f('ix_messages_amis_lu_par_destinataire_le'), 'messages_amis', ['lu_par_destinataire_le'], unique=False)
    _create_table('propositions_quetes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('quete_id', sa.Integer(), nullable=False),
    sa.Column('repondant_id', sa.Integer(), nullable=False),
    sa.Column('fichier_propose_id', sa.Integer(), nullable=True),
    sa.Column('nom_fichier_propose', sa.String(length=255), nullable=False),
    sa.Column('chemin_fichier_propose', sa.String(length=500), nullable=True),
    sa.Column('piste_recompense_id', sa.Integer(), nullable=True),
    sa.Column('score_confiance', sa.Float(), nullable=True),
    sa.Column('jeton_validation', sa.String(length=100), nullable=True),
    sa.Column('statut', sa.String(length=40), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['fichier_propose_id'], ['fichiers_audio.id'], name=op.f('fk_propositions_quetes_fichier_propose_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['piste_recompense_id'], ['fichiers_audio.id'], name=op.f('fk_propositions_quetes_piste_recompense_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['quete_id'], ['quetes.id'], name=op.f('fk_propositions_quetes_quete_id_quetes')),
    sa.ForeignKeyConstraint(['repondant_id'], ['utilisateurs.id'], name=op.f('fk_propositions_quetes_repondant_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_propositions_quetes'))
    )
    _create_index(op.f('ix_propositions_quetes_id'), 'propositions_quetes', ['id'], unique=False)
    _create_index(op.f('ix_propositions_quetes_quete_id'), 'propositions_quetes', ['quete_id'], unique=False)
    _create_table('transferts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=10), nullable=False),
    sa.Column('createur_id', sa.Integer(), nullable=False),
    sa.Column('piste_id', sa.Integer(), nullable=False),
    sa.Column('telechargements', sa.Integer(), nullable=True),
    sa.Column('date_expiration', sa.DateTime(timezone=True), nullable=True),
    sa.Column('max_telechargements', sa.Integer(), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['createur_id'], ['utilisateurs.id'], name=op.f('fk_transferts_createur_id_utilisateurs')),
    sa.ForeignKeyConstraint(['piste_id'], ['fichiers_audio.id'], name=op.f('fk_transferts_piste_id_fichiers_audio')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_transferts'))
    )
    _create_index(op.f('ix_transferts_code'), 'transferts', ['code'], unique=True)
    _create_index(op.f('ix_transferts_id'), 'transferts', ['id'], unique=False)
    _create_table('videos_youtube_scannees',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('video_id', sa.String(length=32), nullable=False),
    sa.Column('chaine_id', sa.Integer(), nullable=True),
    sa.Column('titre_youtube', sa.String(length=300), nullable=False),
    sa.Column('url_youtube', sa.String(length=400), nullable=False),
    sa.Column('fichier_correspondant_id', sa.Integer(), nullable=True),
    sa.Column('score_confiance', sa.Float(), nullable=True),
    sa.Column('chemin_empreinte', sa.String(length=500), nullable=True),
    sa.Column('date_scan', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['chaine_id'], ['chaines_youtube.id'], name=op.f('fk_videos_youtube_scannees_chaine_id_chaines_youtube')),
    sa.ForeignKeyConstraint(['fichier_correspondant_id'], ['fichiers_audio.id'], name=op.f('fk_videos_youtube_scannees_fichier_correspondant_id_fichiers_audio')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_videos_youtube_scannees'))
    )
    _create_index(op.f('ix_videos_youtube_scannees_chaine_id'), 'videos_youtube_scannees', ['chaine_id'], unique=False)
    _create_index(op.f('ix_videos_youtube_scannees_fichier_correspondant_id'), 'videos_youtube_scannees', ['fichier_correspondant_id'], unique=False)
    _create_index(op.f('ix_videos_youtube_scannees_id'), 'videos_youtube_scannees', ['id'], unique=False)
    _create_index(op.f('ix_videos_youtube_scannees_video_id'), 'videos_youtube_scannees', ['video_id'], unique=True)
    _create_table('dossiers_pistes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('dossier_id', sa.Integer(), nullable=False),
    sa.Column('entree_bibliotheque_id', sa.Integer(), nullable=False),
    sa.Column('date_ajout', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['dossier_id'], ['dossiers_bibliotheque.id'], name=op.f('fk_dossiers_pistes_dossier_id_dossiers_bibliotheque')),
    sa.ForeignKeyConstraint(['entree_bibliotheque_id'], ['bibliotheque.id'], name=op.f('fk_dossiers_pistes_entree_bibliotheque_id_bibliotheque')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_dossiers_pistes')),
    sa.UniqueConstraint('dossier_id', 'entree_bibliotheque_id', name='uq_dossier_entree_biblio')
    )
    _create_index(op.f('ix_dossiers_pistes_dossier_id'), 'dossiers_pistes', ['dossier_id'], unique=False)
    _create_index(op.f('ix_dossiers_pistes_entree_bibliotheque_id'), 'dossiers_pistes', ['entree_bibliotheque_id'], unique=False)
    _create_index(op.f('ix_dossiers_pistes_id'), 'dossiers_pistes', ['id'], unique=False)
    _create_table('echanges_pistes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('echange_id', sa.Integer(), nullable=False),
    sa.Column('role', sa.String(length=20), nullable=False),
    sa.Column('utilisateur_id', sa.Integer(), nullable=False),
    sa.Column('fichier_id', sa.Integer(), nullable=False),
    sa.Column('ordre', sa.Integer(), nullable=False),
    sa.Column('date_ajout', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['echange_id'], ['echanges.id'], name=op.f('fk_echanges_pistes_echange_id_echanges')),
    sa.ForeignKeyConstraint(['fichier_id'], ['fichiers_audio.id'], name=op.f('fk_echanges_pistes_fichier_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], name=op.f('fk_echanges_pistes_utilisateur_id_utilisateurs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_echanges_pistes'))
    )
    _create_index(op.f('ix_echanges_pistes_echange_id'), 'echanges_pistes', ['echange_id'], unique=False)
    _create_index(op.f('ix_echanges_pistes_fichier_id'), 'echanges_pistes', ['fichier_id'], unique=False)
    _create_index(op.f('ix_echanges_pistes_id'), 'echanges_pistes', ['id'], unique=False)
    _create_index(op.f('ix_echanges_pistes_role'), 'echanges_pistes', ['role'], unique=False)
    _create_table('messages_echange',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('echange_id', sa.Integer(), nullable=False),
    sa.Column('auteur_id', sa.Integer(), nullable=True),
    sa.Column('auteur_pseudo', sa.String(length=60), nullable=False),
    sa.Column('type_message', sa.String(length=20), nullable=False),
    sa.Column('contenu', sa.String(length=600), nullable=False),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.ForeignKeyConstraint(['auteur_id'], ['utilisateurs.id'], name=op.f('fk_messages_echange_auteur_id_utilisateurs')),
    sa.ForeignKeyConstraint(['echange_id'], ['echanges.id'], name=op.f('fk_messages_echange_echange_id_echanges')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_messages_echange'))
    )
    _create_index(op.f('ix_messages_echange_echange_id'), 'messages_echange', ['echange_id'], unique=False)
    _create_index(op.f('ix_messages_echange_id'), 'messages_echange', ['id'], unique=False)
    _create_table('signalements',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('type_source', sa.String(length=25), nullable=False),
    sa.Column('echange_id', sa.Integer(), nullable=True),
    sa.Column('proposition_quete_id', sa.Integer(), nullable=True),
    sa.Column('plaignant_id', sa.Integer(), nullable=False),
    sa.Column('accuse_id', sa.Integer(), nullable=False),
    sa.Column('fichier_recu_par_plaignant_id', sa.Integer(), nullable=True),
    sa.Column('fichier_obtenu_par_accuse_id', sa.Integer(), nullable=True),
    sa.Column('motif', sa.String(length=50), nullable=False),
    sa.Column('details', sa.Text(), nullable=True),
    sa.Column('statut', sa.String(length=30), nullable=False),
    sa.Column('note_admin', sa.String(length=400), nullable=True),
    sa.Column('date_creation', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.Column('date_traitement', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['accuse_id'], ['utilisateurs.id'], name=op.f('fk_signalements_accuse_id_utilisateurs')),
    sa.ForeignKeyConstraint(['echange_id'], ['echanges.id'], name=op.f('fk_signalements_echange_id_echanges')),
    sa.ForeignKeyConstraint(['fichier_obtenu_par_accuse_id'], ['fichiers_audio.id'], name=op.f('fk_signalements_fichier_obtenu_par_accuse_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['fichier_recu_par_plaignant_id'], ['fichiers_audio.id'], name=op.f('fk_signalements_fichier_recu_par_plaignant_id_fichiers_audio')),
    sa.ForeignKeyConstraint(['plaignant_id'], ['utilisateurs.id'], name=op.f('fk_signalements_plaignant_id_utilisateurs')),
    sa.ForeignKeyConstraint(['proposition_quete_id'], ['propositions_quetes.id'], name=op.f('fk_signalements_proposition_quete_id_propositions_quetes')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_signalements'))
    )
    _create_index(op.f('ix_signalements_accuse_id'), 'signalements', ['accuse_id'], unique=False)
    _create_index(op.f('ix_signalements_echange_id'), 'signalements', ['echange_id'], unique=False)
    _create_index(op.f('ix_signalements_id'), 'signalements', ['id'], unique=False)
    _create_index(op.f('ix_signalements_plaignant_id'), 'signalements', ['plaignant_id'], unique=False)
    _create_index(op.f('ix_signalements_proposition_quete_id'), 'signalements', ['proposition_quete_id'], unique=False)
    _create_index(op.f('ix_signalements_statut'), 'signalements', ['statut'], unique=False)
    _create_index(op.f('ix_signalements_type_source'), 'signalements', ['type_source'], unique=False)

    if base_existante:
        # Base créée avant l'adoption d'Alembic : rattrapage idempotent des colonnes historiques
        from src.legacy_migrations import migrer_colonnes_et_deduplication_bdd

        migrer_colonnes_et_deduplication_bdd(op.get_bind())


def downgrade() -> None:
    op.drop_index(op.f('ix_signalements_type_source'), table_name='signalements')
    op.drop_index(op.f('ix_signalements_statut'), table_name='signalements')
    op.drop_index(op.f('ix_signalements_proposition_quete_id'), table_name='signalements')
    op.drop_index(op.f('ix_signalements_plaignant_id'), table_name='signalements')
    op.drop_index(op.f('ix_signalements_id'), table_name='signalements')
    op.drop_index(op.f('ix_signalements_echange_id'), table_name='signalements')
    op.drop_index(op.f('ix_signalements_accuse_id'), table_name='signalements')
    op.drop_table('signalements')
    op.drop_index(op.f('ix_messages_echange_id'), table_name='messages_echange')
    op.drop_index(op.f('ix_messages_echange_echange_id'), table_name='messages_echange')
    op.drop_table('messages_echange')
    op.drop_index(op.f('ix_echanges_pistes_role'), table_name='echanges_pistes')
    op.drop_index(op.f('ix_echanges_pistes_id'), table_name='echanges_pistes')
    op.drop_index(op.f('ix_echanges_pistes_fichier_id'), table_name='echanges_pistes')
    op.drop_index(op.f('ix_echanges_pistes_echange_id'), table_name='echanges_pistes')
    op.drop_table('echanges_pistes')
    op.drop_index(op.f('ix_dossiers_pistes_id'), table_name='dossiers_pistes')
    op.drop_index(op.f('ix_dossiers_pistes_entree_bibliotheque_id'), table_name='dossiers_pistes')
    op.drop_index(op.f('ix_dossiers_pistes_dossier_id'), table_name='dossiers_pistes')
    op.drop_table('dossiers_pistes')
    op.drop_index(op.f('ix_videos_youtube_scannees_video_id'), table_name='videos_youtube_scannees')
    op.drop_index(op.f('ix_videos_youtube_scannees_id'), table_name='videos_youtube_scannees')
    op.drop_index(op.f('ix_videos_youtube_scannees_fichier_correspondant_id'), table_name='videos_youtube_scannees')
    op.drop_index(op.f('ix_videos_youtube_scannees_chaine_id'), table_name='videos_youtube_scannees')
    op.drop_table('videos_youtube_scannees')
    op.drop_index(op.f('ix_transferts_id'), table_name='transferts')
    op.drop_index(op.f('ix_transferts_code'), table_name='transferts')
    op.drop_table('transferts')
    op.drop_index(op.f('ix_propositions_quetes_quete_id'), table_name='propositions_quetes')
    op.drop_index(op.f('ix_propositions_quetes_id'), table_name='propositions_quetes')
    op.drop_table('propositions_quetes')
    op.drop_index(op.f('ix_messages_amis_lu_par_destinataire_le'), table_name='messages_amis')
    op.drop_index(op.f('ix_messages_amis_id'), table_name='messages_amis')
    op.drop_index(op.f('ix_messages_amis_expediteur_id'), table_name='messages_amis')
    op.drop_index(op.f('ix_messages_amis_destinataire_id'), table_name='messages_amis')
    op.drop_index(op.f('ix_messages_amis_carte_code'), table_name='messages_amis')
    op.drop_index(op.f('ix_messages_amis_amitie_id'), table_name='messages_amis')
    op.drop_table('messages_amis')
    op.drop_index(op.f('ix_livraisons_artiste_id'), table_name='livraisons_artiste')
    op.drop_index(op.f('ix_livraisons_artiste_fichier_id'), table_name='livraisons_artiste')
    op.drop_index(op.f('ix_livraisons_artiste_code'), table_name='livraisons_artiste')
    op.drop_index(op.f('ix_livraisons_artiste_artiste_id'), table_name='livraisons_artiste')
    op.drop_table('livraisons_artiste')
    op.drop_index(op.f('ix_echanges_id'), table_name='echanges')
    op.drop_index(op.f('ix_echanges_code'), table_name='echanges')
    op.drop_table('echanges')
    op.drop_index(op.f('ix_bibliotheque_utilisateur_id'), table_name='bibliotheque')
    op.drop_index(op.f('ix_bibliotheque_id'), table_name='bibliotheque')
    op.drop_index(op.f('ix_bibliotheque_fichier_id'), table_name='bibliotheque')
    op.drop_table('bibliotheque')
    op.drop_index(op.f('ix_quetes_statut'), table_name='quetes')
    op.drop_index(op.f('ix_quetes_id'), table_name='quetes')
    op.drop_index(op.f('ix_quetes_createur_id'), table_name='quetes')
    op.drop_table('quetes')
    op.drop_index(op.f('ix_notifications_utilisateur_id'), table_name='notifications')
    op.drop_index(op.f('ix_notifications_id'), table_name='notifications')
    op.drop_table('notifications')
    op.drop_index(op.f('ix_fichiers_audio_id'), table_name='fichiers_audio')
    op.drop_index(op.f('ix_fichiers_audio_hash_sha256'), table_name='fichiers_audio')
    op.drop_index(op.f('ix_fichiers_audio_artiste_certifie_id'), table_name='fichiers_audio')
    op.drop_table('fichiers_audio')
    op.drop_index(op.f('ix_dossiers_bibliotheque_utilisateur_id'), table_name='dossiers_bibliotheque')
    op.drop_index(op.f('ix_dossiers_bibliotheque_id'), table_name='dossiers_bibliotheque')
    op.drop_table('dossiers_bibliotheque')
    op.drop_index(op.f('ix_cercle_proche_id'), table_name='cercle_proche')
    op.drop_index(op.f('ix_cercle_proche_artiste_id'), table_name='cercle_proche')
    op.drop_table('cercle_proche')
    op.drop_index(op.f('ix_blocages_utilisateurs_id'), table_name='blocages_utilisateurs')
    op.drop_index(op.f('ix_blocages_utilisateurs_bloqueur_id'), table_name='blocages_utilisateurs')
    op.drop_index(op.f('ix_blocages_utilisateurs_bloque_id'), table_name='blocages_utilisateurs')
    op.drop_table('blocages_utilisateurs')
    op.drop_index(op.f('ix_amities_statut'), table_name='amities')
    op.drop_index(op.f('ix_amities_id'), table_name='amities')
    op.drop_index(op.f('ix_amities_destinataire_id'), table_name='amities')
    op.drop_index(op.f('ix_amities_demandeur_id'), table_name='amities')
    op.drop_table('amities')
    op.drop_index(op.f('ix_utilisateurs_pseudo'), table_name='utilisateurs')
    op.drop_index(op.f('ix_utilisateurs_parrain_id'), table_name='utilisateurs')
    op.drop_index(op.f('ix_utilisateurs_id'), table_name='utilisateurs')
    op.drop_index(op.f('ix_utilisateurs_google_sub'), table_name='utilisateurs')
    op.drop_index(op.f('ix_utilisateurs_email'), table_name='utilisateurs')
    op.drop_index(op.f('ix_utilisateurs_code_parrainage'), table_name='utilisateurs')
    op.drop_table('utilisateurs')
    op.drop_table('parametres_site')
    op.drop_index(op.f('ix_chaines_youtube_id'), table_name='chaines_youtube')
    op.drop_table('chaines_youtube')
    op.drop_index(op.f('ix_audit_logs_utilisateur_pseudo'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_utilisateur_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_ip_client'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_date_creation'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_cible_utilisateur_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_categorie'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_action'), table_name='audit_logs')
    op.drop_table('audit_logs')
