import logging
import os
import re

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from src.bibliotheque import storage
from src.bibliotheque.models import FichierAudio
from src.communaute.models import PropositionQuete
from src.config import DOSSIER_UPLOADS
from src.echanges.models import Echange
from src.transferts.models import Transfert

logger = logging.getLogger(__name__)


_RE_AJOUT_COLONNE = re.compile(r"^ALTER TABLE (\w+) ADD COLUMN (\w+) ", re.IGNORECASE)


def _colonne_existe(conn: Connection, table: str, colonne: str) -> bool:
    insp = inspect(conn)
    if not insp.has_table(table):
        return True  # table absente : rien à ajouter
    return colonne in {c["name"] for c in insp.get_columns(table)}


def _executer_ddl(conn: Connection, sql: str) -> bool:
    """Exécute une ALTER uniquement si nécessaire (aucune erreur volontaire dans la transaction Alembic)."""
    m = _RE_AJOUT_COLONNE.match(sql)
    if m and _colonne_existe(conn, m.group(1), m.group(2)):
        return False
    conn.execute(text(sql))
    return True


def migrer_colonnes_et_deduplication_bdd(conn: Connection) -> None:
    """
    Rattrapage des bases créées avant Alembic (ancien `create_all` + ALTER au démarrage).
    S'exécute sur la connexion de la migration Alembic : une seconde connexion se bloquerait
    sur les verrous de métadonnées MySQL détenus par la transaction de migration.
    """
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
        "ALTER TABLE fichiers_audio ADD COLUMN verrouille_par_artiste BOOLEAN DEFAULT FALSE",
        "ALTER TABLE videos_youtube_scannees ADD COLUMN chemin_empreinte VARCHAR(500) NULL",
    ]
    premiere_bascule_offre_gratuite = _executer_ddl(
        conn, "ALTER TABLE utilisateurs ADD COLUMN premium_permanent BOOLEAN DEFAULT FALSE"
    )
    for sql in migrations:
        _executer_ddl(conn, sql)
    _executer_ddl(conn, "ALTER TABLE utilisateurs MODIFY COLUMN est_premium BOOLEAN DEFAULT FALSE")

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
            text("UPDATE utilisateurs SET est_premium = FALSE, premium_permanent = FALSE WHERE est_invite = TRUE")
        )
        conn.execute(text("UPDATE utilisateurs SET bibliotheque_publique = TRUE WHERE bibliotheque_publique IS NULL"))
        conn.execute(text("UPDATE utilisateurs SET est_artiste = FALSE WHERE est_artiste IS NULL"))
        conn.execute(
            text("UPDATE utilisateurs SET statut_demande_artiste = 'aucune' WHERE statut_demande_artiste IS NULL")
        )
        conn.execute(text("UPDATE utilisateurs SET dedicaces_ouvertes = FALSE WHERE dedicaces_ouvertes IS NULL"))
        conn.execute(
            text(
                "UPDATE utilisateurs SET est_premium = TRUE, premium_permanent = TRUE WHERE est_artiste = TRUE OR est_admin = TRUE"
            )
        )
        conn.execute(text("UPDATE utilisateurs SET parrainage_valide = FALSE WHERE parrainage_valide IS NULL"))
        conn.execute(
            text(
                "UPDATE utilisateurs SET paliers_parrainage_recompenses = 0 WHERE paliers_parrainage_recompenses IS NULL"
            )
        )
        conn.execute(text("UPDATE fichiers_audio SET nb_echanges_generes = 0 WHERE nb_echanges_generes IS NULL"))
        conn.execute(
            text("UPDATE fichiers_audio SET nb_livraisons_initiales = 0 WHERE nb_livraisons_initiales IS NULL")
        )
        conn.execute(text("UPDATE fichiers_audio SET youtube_detecte = FALSE WHERE youtube_detecte IS NULL"))
        conn.execute(text("UPDATE utilisateurs SET token_version = 1 WHERE token_version IS NULL"))
        conn.execute(
            text("UPDATE utilisateurs SET reset_tentatives_echouees = 0 WHERE reset_tentatives_echouees IS NULL")
        )
        conn.execute(
            text(
                "UPDATE utilisateurs SET mot_de_passe_defini = FALSE WHERE google_sub IS NOT NULL AND mot_de_passe_defini IS NULL"
            )
        )
        conn.execute(text("UPDATE utilisateurs SET mot_de_passe_defini = TRUE WHERE mot_de_passe_defini IS NULL"))
        conn.execute(
            text(
                "UPDATE utilisateurs SET email_verifie = TRUE WHERE google_sub IS NOT NULL AND (email_verifie IS NULL OR email_verifie = FALSE)"
            )
        )
        conn.execute(text("UPDATE utilisateurs SET email_verifie = FALSE WHERE email_verifie IS NULL"))
        conn.execute(
            text("UPDATE fichiers_audio SET verrouille_par_artiste = FALSE WHERE verrouille_par_artiste IS NULL")
        )
    except Exception:
        logger.exception("Échec des mises à jour de données historiques")
        raise

    # Les anciennes ALTER créaient ces colonnes NULLables : alignement sur les modèles (NOT NULL)
    # une fois les valeurs NULL comblées ci-dessus.
    for sql in (
        "ALTER TABLE utilisateurs MODIFY COLUMN token_version INT NOT NULL DEFAULT 1",
        "ALTER TABLE utilisateurs MODIFY COLUMN reset_tentatives_echouees INT NOT NULL DEFAULT 0",
        "ALTER TABLE utilisateurs MODIFY COLUMN mot_de_passe_defini BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE utilisateurs MODIFY COLUMN email_verifie BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE fichiers_audio MODIFY COLUMN verrouille_par_artiste BOOLEAN NOT NULL DEFAULT FALSE",
    ):
        conn.execute(text(sql))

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
                conn.execute(text(f"ALTER TABLE `{tbl_name}` DROP FOREIGN KEY `{constraint_name}`"))
            except Exception:
                pass
    except Exception:
        pass

    db = Session(bind=conn)
    try:
        try:
            anciennes_pistes = db.execute(
                text("SELECT id, nom_fichier, chemin_fichier, utilisateur_id, visibilite FROM pistes ORDER BY id ASC")
            ).fetchall()
        except Exception:
            anciennes_pistes = [
                (*row, "publique_echangeable")
                for row in db.execute(
                    text("SELECT id, nom_fichier, chemin_fichier, utilisateur_id FROM pistes ORDER BY id ASC")
                ).fetchall()
            ]

        correspondance_ids = {}
        for old_id, nom_brut, chemin_ancien, uid, vis in anciennes_pistes:
            if not chemin_ancien or not os.path.exists(chemin_ancien):
                continue
            sha = storage.calculer_sha256_disque(chemin_ancien)
            taille = os.path.getsize(chemin_ancien)
            nom_pur = storage.nettoyer_nom_premier_upload(nom_brut, retirer_prefixes_anciens=True)

            fich = db.query(FichierAudio).filter(FichierAudio.hash_sha256 == sha).first()
            if not fich:
                ext = os.path.splitext(nom_pur)[1].lower() or ".mp3"
                chemin_vault = os.path.join(DOSSIER_UPLOADS, f"{sha}{ext}")
                if os.path.abspath(chemin_ancien) != os.path.abspath(chemin_vault):
                    if not os.path.exists(chemin_vault):
                        os.replace(chemin_ancien, chemin_vault)
                    else:
                        try:
                            os.remove(chemin_ancien)
                        except Exception:
                            pass
                fich = FichierAudio(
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
                storage.lier_fichier_a_bibliotheque_dj(db, uid, fich, vis or "publique_echangeable")

        db.flush()

        for ech in db.query(Echange).all():
            if ech.piste_createur_id is not None:
                ech.piste_createur_id = correspondance_ids.get(ech.piste_createur_id)
            if ech.piste_invite_id is not None:
                ech.piste_invite_id = correspondance_ids.get(ech.piste_invite_id)

        for tr in db.query(Transfert).all():
            nouveau_fid = correspondance_ids.get(tr.piste_id)
            if nouveau_fid is None:
                db.delete(tr)
            else:
                tr.piste_id = nouveau_fid

        for pr in db.query(PropositionQuete).all():
            if pr.piste_recompense_id is not None:
                pr.piste_recompense_id = correspondance_ids.get(pr.piste_recompense_id)

        db.flush()
        db.execute(text("RENAME TABLE pistes TO pistes_archive_v2"))
        db.flush()
    except Exception as err:
        logger.warning("[Migration SHA-256 Info] %s", err)
    finally:
        db.close()
