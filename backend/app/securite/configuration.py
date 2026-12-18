"""Validation de la configuration de sécurité au démarrage du backend."""

from ..decision import authentification
from ..stockage.ancrage import (
    identifiant_cle_ancrage,
    valider_cles_publiques_ancrage,
)
from ..stockage.fichiers import master_key
from ..stockage.journal_db import charger_cles_publiques_journal
from .chiffrement import cle_alternative, cle_maitre_biometrique
from .etat_agent import duree_verrou, max_echecs
from .jetons import duree_jeton_secondes, valider_secret_jeton
from .signatures import (
    identifiant_cle_signature_journal,
    valider_configuration_signature_journal,
)


def valider_cles_chiffrement() -> None:
    """Vérifie les trois clés AES et interdit toute réutilisation entre usages."""
    cles: dict[str, bytes] = {}
    for nom, lecture in (
        ("PROOF_MASTER_KEY", master_key),
        ("BIOMETRIC_MASTER_KEY", cle_maitre_biometrique),
        ("ALTERNATIVE_MASTER_KEY", cle_alternative),
    ):
        try:
            cles[nom] = lecture()
        except Exception as exc:
            raise ValueError(f"{nom} invalide : {exc}") from exc
    if len(set(cles.values())) != len(cles):
        raise ValueError(
            "PROOF_MASTER_KEY, BIOMETRIC_MASTER_KEY et ALTERNATIVE_MASTER_KEY "
            "doivent être trois clés distinctes"
        )


def valider_parametres_authentification() -> None:
    """Refuse au démarrage des seuils, poids ou durées incohérents."""
    try:
        seuil = authentification.seuil()
        if not 0.0 <= seuil <= 1.0:
            raise ValueError("AUTH_SEUIL doit être compris entre 0 et 1")
        authentification.seuils_minimaux()
        authentification._poids()
        if max_echecs() < 1:
            raise ValueError("AUTH_MAX_ECHECS doit être au moins 1")
        if duree_verrou() < 1:
            raise ValueError("AUTH_DUREE_VERROU doit être au moins 1 seconde")
        if duree_jeton_secondes() < 1:
            raise ValueError("AUTH_DUREE_JETON doit être au moins 1 seconde")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Configuration d'authentification invalide : {exc}") from exc


def valider_cles_journal_et_ancrage() -> None:
    """Vérifie les clés publiques actives et la séparation journal/ancrage.

    Fonctionne aussi bien dans le backend (qui possède la clé privée du journal
    et seulement les clés publiques d'ancrage) que dans le worker d'ancrage
    (qui possède la clé privée d'ancrage et les clés publiques du journal).
    """
    identifiant_journal = identifiant_cle_signature_journal()
    cles_journal = charger_cles_publiques_journal()
    if identifiant_journal not in cles_journal:
        raise ValueError(
            "Configurez JOURNAL_VERIFYING_KEY (ou JOURNAL_VERIFYING_KEYS / "
            "JOURNAL_SIGNING_KEY) pour la clé active du journal"
        )

    identifiant_ancrage = identifiant_cle_ancrage()
    cles_ancrage = valider_cles_publiques_ancrage()
    if identifiant_ancrage not in cles_ancrage:
        raise ValueError(
            "Configurez JOURNAL_ANCHOR_VERIFYING_KEY (ou "
            "JOURNAL_ANCHOR_VERIFYING_KEYS) pour la clé active d'ancrage"
        )

    if set(cles_journal.values()) & set(cles_ancrage.values()):
        raise ValueError(
            "Les clés de signature du journal et d'ancrage doivent être distinctes "
            "(JOURNAL_SIGNING_KEY != JOURNAL_ANCHOR_SIGNING_KEY)"
        )


def valider_configuration() -> None:
    """Valide toute la configuration de sécurité requise par le backend."""
    valider_secret_jeton()
    valider_cles_chiffrement()
    valider_parametres_authentification()
    valider_configuration_signature_journal()
    valider_cles_journal_et_ancrage()
