from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List


class UtilisateurCreate(BaseModel):
    pseudo: str
    email: str
    mot_de_passe: str
    accepte_cgu: bool = False
    demande_artiste: bool = False
    lien_reseau_artiste: Optional[str] = None
    code_parrainage: Optional[str] = None


class UtilisateurResponse(BaseModel):
    id: int
    pseudo: str
    email: str
    date_creation: datetime

    class Config:
        from_attributes = True


class UtilisateurLogin(BaseModel):
    email: str
    mot_de_passe: str


class GoogleAuthRequest(BaseModel):
    credential: str
    pseudo_choisi: Optional[str] = None
    accepte_cgu: bool = False
    demande_artiste: bool = False
    lien_reseau_artiste: Optional[str] = None
    code_parrainage: Optional[str] = None


class DemandeStatutArtisteRequest(BaseModel):
    lien_reseau_artiste: Optional[str] = None


class StatutDedicacesRequest(BaseModel):
    dedicaces_ouvertes: bool
    message_dedicaces: Optional[str] = None


class AjouterCercleProcheRequest(BaseModel):
    pseudo: str


class LivrerDepuisCoffreArtisteRequest(BaseModel):
    fichier_id: int
    pseudos_destinataires: List[str] = []
    creer_lien_externe: bool = False
    nom_destinataire_lien: Optional[str] = None
    lien_usage_unique: bool = True
    autoriser_depot_seul: bool = False
    verrouiller_ecoute_seule: bool = False


class VerrouillageArtisteRequest(BaseModel):
    verrouille: bool


class ModifierEmailRequest(BaseModel):
    nouvel_email: str
    mot_de_passe_actuel: str


class ModifierMotDePasseRequest(BaseModel):
    mot_de_passe_actuel: str
    nouveau_mot_de_passe: str


class DemandeResetMotDePasse(BaseModel):
    email: str


class ConfirmerResetCode(BaseModel):
    email: str
    code: str
    nouveau_mot_de_passe: str


class ConfirmerResetCleSecours(BaseModel):
    email: str
    cle_secours: str
    nouveau_mot_de_passe: str


class ReglagesBibliothequeRequest(BaseModel):
    bibliotheque_publique: bool


class VisibilitePisteRequest(BaseModel):
    visibilite: str


class PisteResponse(BaseModel):
    id: int
    fichier_id: int
    nom_fichier: str
    taille_mo: float = 0.0
    visibilite: str = "publique_echangeable"
    est_public: bool = True
    echange_autorise: bool = True
    artiste_certifie_pseudo: Optional[str] = None
    verrouille_par_artiste: bool = False
    est_proprietaire_artiste: bool = False
    dossiers_ids: List[int] = []
    youtube_detecte: bool = False
    youtube_url: Optional[str] = None
    youtube_titre: Optional[str] = None
    youtube_chaine_nom: Optional[str] = None
    date_ajout: datetime

    class Config:
        from_attributes = True


class EchangeCreate(BaseModel):
    nom: Optional[str] = None


class EchangeResponse(BaseModel):
    id: int
    code: str
    nom: Optional[str] = None
    statut: str

    class Config:
        from_attributes = True


class ChoixPiste(BaseModel):
    piste_id: int


class TransfertCreate(BaseModel):
    piste_id: int
    duree_heures: Optional[int] = None
    max_telechargements: Optional[int] = None


class TransfertResponse(BaseModel):
    id: int
    code: str
    piste_id: int
    telechargements: int
    date_expiration: Optional[datetime] = None
    max_telechargements: Optional[int] = None
    date_creation: datetime

    class Config:
        from_attributes = True


class QueteCreate(BaseModel):
    titre_recherche: str
    lien_tiktok: Optional[str] = None
    description: Optional[str] = None


class FinaliserQueteAutoRequest(BaseModel):
    proposition_id: int
    jeton_validation: str
    piste_recompense_id: int


class MessageEchangeCreate(BaseModel):
    contenu: str


class SignalementCreate(BaseModel):
    type_source: str  # 'echange_direct' | 'recherche_auto'
    source_id: int
    motif: str
    details: Optional[str] = None


class DecisionSignalementAdmin(BaseModel):
    note_admin: Optional[str] = None


class SuppressionCompteRequest(BaseModel):
    mot_de_passe: Optional[str] = None
    confirmation_texte: Optional[str] = None


class MediaTokenRequest(BaseModel):
    scope: str  # 'biblio' | 'echange' | 'proposition' | 'admin_piste'
    resource_id: str


class DemandeAmiRequest(BaseModel):
    cible_utilisateur_id: Optional[int] = None
    cible_pseudo: Optional[str] = None
    code_invitation: Optional[str] = None
    message_accroche: Optional[str] = None


class MessageAmiCreate(BaseModel):
    contenu: str


class ActionSalleAmiRequest(BaseModel):
    nom: Optional[str] = None
    texte: Optional[str] = None


class ActionTransfertAmiRequest(BaseModel):
    piste_id: int
    usage_unique: bool = False
    texte: Optional[str] = None


class InteretPisteAmiRequest(BaseModel):
    cible_utilisateur_id: int
    fichier_id: int
    message_accroche: Optional[str] = None


class ConfigPremiumRequest(BaseModel):
    actif: bool


class DossierCreateUpdate(BaseModel):
    nom: str


class DossierPistesAssignRequest(BaseModel):
    entrees_ids: List[int] = []


class SynchroniserDossiersPisteRequest(BaseModel):
    dossiers_ids: List[int] = []


class ChaineYoutubeCreateRequest(BaseModel):
    nom: str
    url_chaine: str


class ChaineYoutubeToggleRequest(BaseModel):
    active: bool


class LancerScanYoutubeRequest(BaseModel):
    url_video_test: Optional[str] = None
    nom_chaine_test: Optional[str] = None
    limite_par_chaine: int = 25
    forcer_comparaison_cache: bool = True
