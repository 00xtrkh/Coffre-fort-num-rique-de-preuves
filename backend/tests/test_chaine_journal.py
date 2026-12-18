from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.stockage.journal import EvenementJournal
from app.stockage.chaine_journal import (
    GENESIS_HASH,
    calculer_hash_entree,
    creer_entree_chainee,
    serialiser_entree,
    verifier_chaine,
)


def creer_evenement(action: str = "DEPOT_PREUVE", **modifications) -> EvenementJournal:
    champs = {
        "agent_id": uuid4(),
        "action": action,
        "ressource_id": "preuve-1",
        "horodatage": datetime(2026, 12, 4, 12, 30, 45, 123456, tzinfo=UTC),
    }
    champs.update(modifications)
    return EvenementJournal(**champs)


def creer_chaine(nombre: int = 3):
    entrees = []
    precedent = GENESIS_HASH
    for position in range(1, nombre + 1):
        entree = creer_entree_chainee(
            creer_evenement(f"EVENEMENT_{position}", ressource_id=f"preuve-{position}"),
            precedent,
        )
        entrees.append(entree)
        precedent = entree.hash_entree
    return entrees


def test_hash_deterministe_et_date_normalisee_en_utc() -> None:
    date_utc = datetime(2026, 12, 4, 12, 0, 0, 42, tzinfo=UTC)
    date_decalee = date_utc.astimezone(timezone(timedelta(hours=3)))
    evenement_utc = creer_evenement(agent_id=None, ressource_id=None, horodatage=date_utc)
    evenement_decale = replace(evenement_utc, horodatage=date_decalee)

    assert serialiser_entree(evenement_utc, GENESIS_HASH) == serialiser_entree(
        evenement_decale, GENESIS_HASH
    )
    assert calculer_hash_entree(evenement_utc, GENESIS_HASH) == calculer_hash_entree(
        evenement_decale, GENESIS_HASH
    )
    assert b'"agent_id":null' in serialiser_entree(evenement_utc, GENESIS_HASH)
    assert b'"ressource_id":null' in serialiser_entree(evenement_utc, GENESIS_HASH)
    assert b'"version":1' in serialiser_entree(evenement_utc, GENESIS_HASH)


def test_refuse_horodatage_sans_fuseau() -> None:
    with pytest.raises(ValueError, match="fuseau"):
        serialiser_entree(creer_evenement(horodatage=datetime(2026, 12, 4)), GENESIS_HASH)


def test_premiere_entree_utilise_genesis_hash() -> None:
    entree = creer_entree_chainee(creer_evenement())

    assert entree.hash_precedent == GENESIS_HASH
    assert entree.hash_entree == calculer_hash_entree(entree.evenement, GENESIS_HASH)
    assert len(entree.hash_entree) == 64


def test_construit_et_verifie_plusieurs_entrees() -> None:
    entrees = creer_chaine()
    resultat = verifier_chaine(entrees)

    assert resultat.valide
    assert resultat.entrees_verifiees == 3
    assert resultat.position_erreur is None
    assert resultat.erreur is None
    assert resultat.dernier_hash_valide == entrees[-1].hash_entree
    assert all(entrees[i].hash_precedent == entrees[i - 1].hash_entree
               for i in range(1, len(entrees)))


@pytest.mark.parametrize(
    "modification",
    [
        pytest.param(lambda e: replace(e, action="EXPORT"), id="action"),
        pytest.param(lambda e: replace(e, agent_id=uuid4()), id="agent"),
        pytest.param(lambda e: replace(e, ressource_id="preuve-modifiee"), id="ressource"),
        pytest.param(lambda e: replace(e, horodatage=e.horodatage + timedelta(seconds=1)),
                     id="horodatage"),
    ],
)
def test_detecte_modification_evenement(modification) -> None:
    entrees = creer_chaine()
    entrees[1] = replace(entrees[1], evenement=modification(entrees[1].evenement))
    resultat = verifier_chaine(entrees)

    assert not resultat.valide
    assert resultat.entrees_verifiees == 1
    assert resultat.position_erreur == 2
    assert "recalculé" in resultat.erreur


@pytest.mark.parametrize("hash_entree", ["g" * 64, "a" * 63])
def test_refuse_hash_entree_mal_forme(hash_entree: str) -> None:
    entrees = creer_chaine(1)
    resultat = verifier_chaine([replace(entrees[0], hash_entree=hash_entree)])

    assert not resultat.valide
    assert resultat.position_erreur == 1
    assert "hexadécimal" in resultat.erreur


def test_detecte_hash_enregistre_modifie() -> None:
    entrees = creer_chaine()
    entrees[1] = replace(entrees[1], hash_entree="a" * 64)
    assert verifier_chaine(entrees).position_erreur == 2


def test_detecte_suppression_intermediaire() -> None:
    entrees = creer_chaine()
    resultat = verifier_chaine([entrees[0], entrees[2]])

    assert not resultat.valide
    assert resultat.entrees_verifiees == 1
    assert resultat.position_erreur == 2


def test_detecte_inversion_ordre() -> None:
    resultat = verifier_chaine(list(reversed(creer_chaine())))

    assert not resultat.valide
    assert resultat.position_erreur == 1


def test_refuse_hash_precedent_mal_forme() -> None:
    entree = creer_entree_chainee(creer_evenement())
    resultat = verifier_chaine([replace(entree, hash_precedent="invalide")])

    assert not resultat.valide
    assert resultat.position_erreur == 1


def test_refuse_hash_precedent_valide_mais_incoherent() -> None:
    entree = creer_entree_chainee(creer_evenement(), "a" * 64)
    resultat = verifier_chaine([entree])

    assert not resultat.valide
    assert resultat.position_erreur == 1
    assert "précédent" in resultat.erreur


def test_chaine_vide_structurellement_valide() -> None:
    resultat = verifier_chaine([])

    assert resultat.valide
    assert resultat.entrees_verifiees == 0
    assert resultat.dernier_hash_valide == GENESIS_HASH


def test_suppression_dernier_evenement_non_detectable_sans_ancrage() -> None:
    entrees = creer_chaine()
    resultat = verifier_chaine(entrees[:-1])

    assert resultat.valide
    assert resultat.entrees_verifiees == 2
    assert resultat.dernier_hash_valide == entrees[-2].hash_entree


def test_recalcul_complet_permet_une_nouvelle_chaine_coherente() -> None:
    originale = creer_chaine()
    evenements = [entree.evenement for entree in originale]
    evenements[1] = replace(evenements[1], action="EXPORT")

    recalcul = []
    precedent = GENESIS_HASH
    for evenement in evenements:
        entree = creer_entree_chainee(evenement, precedent)
        recalcul.append(entree)
        precedent = entree.hash_entree

    assert verifier_chaine(recalcul).valide
