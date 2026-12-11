import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

import core
import database
import models
import storage


def migrer_colonnes_et_deduplication_bdd():
    migrations = [
        "ALTER TABLE utilisateurs ADD COLUMN est_admin BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN en_quarantaine BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN est_invite BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN est_premium BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN bibliotheque_publique BOOLEAN DEFAULT TRUE",
        "ALTER TABLE utilisateurs ADD COLUMN code_reset_hash VARCHAR(255) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN expiration_reset DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN cle_secours_hash VARCHAR(255) NULL",
        "ALTER TABLE echanges ADD COLUMN nom VARCHAR(150) NULL",
        "ALTER TABLE transferts ADD COLUMN date_expiration DATETIME NULL",
        "ALTER TABLE transferts ADD COLUMN max_telechargements INT NULL",
        "ALTER TABLE propositions_quetes ADD COLUMN fichier_propose_id INT NULL",
        "ALTER TABLE propositions_quetes MODIFY COLUMN chemin_fichier_propose VARCHAR(500) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN est_artiste BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN statut_demande_artiste VARCHAR(30) DEFAULT 'aucune'",
        "ALTER TABLE utilisateurs ADD COLUMN lien_reseau_artiste VARCHAR(300) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN dedicaces_ouvertes BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN message_dedicaces VARCHAR(180) NULL",
        "ALTER TABLE fichiers_audio ADD COLUMN artiste_certifie_id INT NULL",
        "ALTER TABLE fichiers_audio ADD COLUMN nb_echanges_generes INT DEFAULT 0",
        "ALTER TABLE fichiers_audio ADD COLUMN nb_livraisons_initiales INT DEFAULT 0",
        "ALTER TABLE utilisateurs ADD COLUMN date_acceptation_cgu DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN premium_jusqu_au DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN code_parrainage VARCHAR(20) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN parrain_id INT NULL",
        "ALTER TABLE utilisateurs ADD COLUMN parrainage_valide BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN paliers_parrainage_recompenses INT DEFAULT 0",
        "ALTER TABLE fichiers_audio ADD COLUMN youtube_detecte BOOLEAN DEFAULT FALSE",
        "ALTER TABLE fichiers_audio ADD COLUMN youtube_url VARCHAR(400) NULL",
        "ALTER TABLE fichiers_audio ADD COLUMN youtube_titre VARCHAR(300) NULL",
        "ALTER TABLE fichiers_audio ADD COLUMN youtube_chaine_nom VARCHAR(150) NULL",
        "ALTER TABLE fichiers_audio ADD COLUMN youtube_date_detection DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN google_sub VARCHAR(64) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN token_version INT DEFAULT 1",
        "ALTER TABLE utilisateurs ADD COLUMN reset_tentatives_echouees INT DEFAULT 0",
        "ALTER TABLE utilisateurs ADD COLUMN mot_de_passe_defini BOOLEAN DEFAULT TRUE",
        "ALTER TABLE utilisateurs ADD COLUMN email_verifie BOOLEAN DEFAULT FALSE",
    ]
    premiere_bascule_offre_gratuite = False
    with database.engine.connect() as conn:
        try:
            conn.execute(
                text(
                    "ALTER TABLE utilisateurs ADD COLUMN premium_permanent BOOLEAN DEFAULT FALSE"
                )
            )
            conn.commit()
            premiere_bascule_offre_gratuite = True
        except Exception:
            pass

        for sql in migrations:
            try:
                conn.execute(text(sql))
                conn.commit()
            except Exception:
                pass

        try:
            conn.execute(
                text("ALTER TABLE utilisateurs MODIFY COLUMN est_premium BOOLEAN DEFAULT FALSE")
            )
            conn.commit()
        except Exception:
            pass

        try:
            if premiere_bascule_offre_gratuite:
                conn.execute(
                    text(
                        "UPDATE utilisateurs SET premium_permanent = TRUE, est_premium = TRUE WHERE est_admin = TRUE OR est_artiste = TRUE"
                    )
                )
                conn.execute(
                    text(
                        "UPDATE utilisateurs SET premium_permanent = FALSE, est_premium = FALSE WHERE (est_admin = FALSE OR est_admin IS NULL) AND (est_artiste = FALSE OR est_artiste IS NULL)"
                    )
                )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET est_premium = FALSE, premium_permanent = FALSE WHERE est_invite = TRUE"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET bibliotheque_publique = TRUE WHERE bibliotheque_publique IS NULL"
                )
            )
            conn.execute(
                text("UPDATE utilisateurs SET est_artiste = FALSE WHERE est_artiste IS NULL")
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET statut_demande_artiste = 'aucune' WHERE statut_demande_artiste IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET dedicaces_ouvertes = FALSE WHERE dedicaces_ouvertes IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET est_premium = TRUE, premium_permanent = TRUE WHERE est_artiste = TRUE OR est_admin = TRUE"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET parrainage_valide = FALSE WHERE parrainage_valide IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET paliers_parrainage_recompenses = 0 WHERE paliers_parrainage_recompenses IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE fichiers_audio SET nb_echanges_generes = 0 WHERE nb_echanges_generes IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE fichiers_audio SET nb_livraisons_initiales = 0 WHERE nb_livraisons_initiales IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE fichiers_audio SET youtube_detecte = FALSE WHERE youtube_detecte IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET token_version = 1 WHERE token_version IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET reset_tentatives_echouees = 0 WHERE reset_tentatives_echouees IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET mot_de_passe_defini = TRUE WHERE mot_de_passe_defini IS NULL"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET email_verifie = TRUE WHERE google_sub IS NOT NULL AND (email_verifie IS NULL OR email_verifie = FALSE)"
                )
            )
            conn.execute(
                text(
                    "UPDATE utilisateurs SET email_verifie = FALSE WHERE email_verifie IS NULL"
                )
            )
            conn.commit()
        except Exception:
            pass

        table_pistes_existe = False
        try:
            res = conn.execute(text("SHOW TABLES LIKE 'pistes'")).fetchone()
            table_pistes_existe = res is not None
        except Exception:
            table_pistes_existe = False

        if not table_pistes_existe:
            return

        try:
            fks = conn.execute(
                text(
                    "SELECT TABLE_NAME, CONSTRAINT_NAME "
                    "FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE "
                    "WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME = 'pistes'"
                )
            ).fetchall()
            for tbl_name, constraint_name in fks:
                try:
                    conn.execute(
                        text(f"ALTER TABLE `{tbl_name}` DROP FOREIGN KEY `{constraint_name}`")
                    )
                    conn.commit()
                except Exception:
                    pass
        except Exception:
            pass

    db = database.SessionLocal()
    try:
        try:
            anciennes_pistes = db.execute(
                text(
                    "SELECT id, nom_fichier, chemin_fichier, utilisateur_id, visibilite FROM pistes ORDER BY id ASC"
                )
            ).fetchall()
        except Exception:
            anciennes_pistes = [
                (*row, "publique_echangeable")
                for row in db.execute(
                    text(
                        "SELECT id, nom_fichier, chemin_fichier, utilisateur_id FROM pistes ORDER BY id ASC"
                    )
                ).fetchall()
            ]

        correspondance_ids = {}
        for old_id, nom_brut, chemin_ancien, uid, vis in anciennes_pistes:
            if not chemin_ancien or not os.path.exists(chemin_ancien):
                continue
            sha = storage.calculer_sha256_disque(chemin_ancien)
            taille = os.path.getsize(chemin_ancien)
            nom_pur = storage.nettoyer_nom_premier_upload(
                nom_brut, retirer_prefixes_anciens=True
            )

            fich = (
                db.query(models.FichierAudio)
                .filter(models.FichierAudio.hash_sha256 == sha)
                .first()
            )
            if not fich:
                ext = os.path.splitext(nom_pur)[1].lower() or ".mp3"
                chemin_vault = os.path.join(core.DOSSIER_UPLOADS, f"{sha}{ext}")
                if os.path.abspath(chemin_ancien) != os.path.abspath(chemin_vault):
                    if not os.path.exists(chemin_vault):
                        os.replace(chemin_ancien, chemin_vault)
                    else:
                        try:
                            os.remove(chemin_ancien)
                        except Exception:
                            pass
                fich = models.FichierAudio(
                    hash_sha256=sha,
                    nom_original=nom_pur,
                    chemin_disque=chemin_vault,
                    taille_octets=taille,
                    premier_uploadeur_id=uid,
                )
                db.add(fich)
                db.flush()
            else:
                if os.path.abspath(chemin_ancien) != os.path.abspath(fich.chemin_disque):
                    try:
                        os.remove(chemin_ancien)
                    except Exception:
                        pass

            correspondance_ids[old_id] = fich.id
            if uid:
                storage.lier_fichier_a_bibliotheque_dj(
                    db, uid, fich, vis or "publique_echangeable"
                )

        db.commit()

        for ech in db.query(models.Echange).all():
            if ech.piste_createur_id is not None:
                ech.piste_createur_id = correspondance_ids.get(ech.piste_createur_id)
            if ech.piste_invite_id is not None:
                ech.piste_invite_id = correspondance_ids.get(ech.piste_invite_id)

        for tr in db.query(models.Transfert).all():
            nouveau_fid = correspondance_ids.get(tr.piste_id)
            if nouveau_fid is None:
                db.delete(tr)
            else:
                tr.piste_id = nouveau_fid

        for pr in db.query(models.PropositionQuete).all():
            if pr.piste_recompense_id is not None:
                pr.piste_recompense_id = correspondance_ids.get(pr.piste_recompense_id)

        db.commit()
        db.execute(text("RENAME TABLE pistes TO pistes_archive_v2"))
        db.commit()
    except Exception as err:
        db.rollback()
        print(f"[Migration SHA-256 Info] {err}")
    finally:
        db.close()


def purger_tchats_expires_sans_signalement(db: Session, delai_jours: int = 30) -> int:
    seuil = datetime.now(timezone.utc) - timedelta(days=delai_jours)
    echanges_signales_ids = {
        row[0]
        for row in db.query(models.Signalement.echange_id)
        .filter(models.Signalement.echange_id.isnot(None))
        .all()
    }

    anciens_messages = db.query(models.MessageEchange).all()
    nb_supprimes = 0
    for msg in anciens_messages:
        if msg.echange_id in echanges_signales_ids:
            continue
        dt_msg = core.normaliser_utc(msg.date_creation)
        if dt_msg and dt_msg < seuil:
            db.delete(msg)
            nb_supprimes += 1

    if nb_supprimes > 0:
        db.commit()
    return nb_supprimes


def purger_invites_ephemeres_inactifs(db: Session, delai_heures: int = 24) -> int:
    """
    Nettoie les sessions Invité temporaires expirées (> 24h) qui n'ont aucun échange ni signalement
    et purge leurs fichiers audio orphelins du disque (anti-saturation disque et pool Invité).
    """
    seuil = datetime.now(timezone.utc) - timedelta(hours=delai_heures)
    invites = (
        db.query(models.Utilisateur)
        .filter(
            models.Utilisateur.est_invite == True,
            models.Utilisateur.est_admin == False,
        )
        .all()
    )
    nb_purges = 0
    for inv in invites:
        dt_crea = core.normaliser_utc(inv.date_creation)
        if not dt_crea or dt_crea > seuil:
            continue
        if (inv.pseudo or "").startswith("CompteSupprimé_"):
            continue
        a_refs = (
            db.query(models.Echange)
            .filter(
                (models.Echange.createur_id == inv.id)
                | (models.Echange.invite_id == inv.id)
            )
            .count()
            > 0
            or db.query(models.Signalement)
            .filter(
                (models.Signalement.plaignant_id == inv.id)
                | (models.Signalement.accuse_id == inv.id)
            )
            .count()
            > 0
        )
        if a_refs:
            continue

        fids = set()
        for ent in (
            db.query(models.EntreeBibliotheque)
            .filter(models.EntreeBibliotheque.utilisateur_id == inv.id)
            .all()
        ):
            fids.add(ent.fichier_id)
            db.delete(ent)
        for tr in (
            db.query(models.Transfert)
            .filter(models.Transfert.createur_id == inv.id)
            .all()
        ):
            fids.add(tr.piste_id)
            db.delete(tr)
        db.query(models.Notification).filter(
            models.Notification.utilisateur_id == inv.id
        ).delete()
        db.query(models.FichierAudio).filter(
            models.FichierAudio.premier_uploadeur_id == inv.id
        ).update({"premier_uploadeur_id": None})
        db.flush()
        for fid in fids:
            storage.compter_references_et_purger_si_orphelin(db, fid)
        db.delete(inv)
        nb_purges += 1

    if nb_purges > 0:
        db.commit()
    return nb_purges


def purger_messages_amis_lus_48h(db: Session, delai_heures: int = 48) -> int:
    """
    Messagerie éphémère intelligente (48h après lecture) :
    - Ne touche JAMAIS aux messages non lus (`lu_par_destinataire_le IS NULL`).
    - Supprime automatiquement et définitivement les messages lus depuis >= 48 heures.
    """
    seuil = datetime.now(timezone.utc) - timedelta(hours=delai_heures)
    messages_lus = (
        db.query(models.MessageAmi)
        .filter(models.MessageAmi.lu_par_destinataire_le.isnot(None))
        .all()
    )
    nb_supprimes = 0
    for msg in messages_lus:
        dt_lu = core.normaliser_utc(msg.lu_par_destinataire_le)
        if dt_lu and dt_lu <= seuil:
            db.delete(msg)
            nb_supprimes += 1

    if nb_supprimes > 0:
        db.commit()
    return nb_supprimes


def purger_invites_ephemeres_inactifs(db: Session, delai_heures: int = 24) -> int:
    """
    Nettoie les sessions Invité temporaires expirées (> 24h) qui n'ont aucun échange ni signalement
    et purge leurs fichiers audio orphelins du disque (anti-saturation disque et pool Invité).
    """
    seuil = datetime.now(timezone.utc) - timedelta(hours=delai_heures)
    invites = (
        db.query(models.Utilisateur)
        .filter(
            models.Utilisateur.est_invite == True,
            models.Utilisateur.est_admin == False,
        )
        .all()
    )
    nb_purges = 0
    for inv in invites:
        dt_crea = core.normaliser_utc(inv.date_creation)
        if not dt_crea or dt_crea > seuil:
            continue
        if (inv.pseudo or "").startswith("CompteSupprimé_"):
            continue
        a_refs = (
            db.query(models.Echange)
            .filter(
                (models.Echange.createur_id == inv.id)
                | (models.Echange.invite_id == inv.id)
            )
            .count()
            > 0
            or db.query(models.Signalement)
            .filter(
                (models.Signalement.plaignant_id == inv.id)
                | (models.Signalement.accuse_id == inv.id)
            )
            .count()
            > 0
        )
        if a_refs:
            continue

        fids = set()
        for ent in (
            db.query(models.EntreeBibliotheque)
            .filter(models.EntreeBibliotheque.utilisateur_id == inv.id)
            .all()
        ):
            fids.add(ent.fichier_id)
            db.delete(ent)
        for tr in (
            db.query(models.Transfert)
            .filter(models.Transfert.createur_id == inv.id)
            .all()
        ):
            fids.add(tr.piste_id)
            db.delete(tr)
        db.query(models.Notification).filter(
            models.Notification.utilisateur_id == inv.id
        ).delete()
        db.query(models.FichierAudio).filter(
            models.FichierAudio.premier_uploadeur_id == inv.id
        ).update({"premier_uploadeur_id": None})
        db.flush()
        for fid in fids:
            storage.compter_references_et_purger_si_orphelin(db, fid)
        db.delete(inv)
        nb_purges += 1

    if nb_purges > 0:
        db.commit()
    return nb_purges
