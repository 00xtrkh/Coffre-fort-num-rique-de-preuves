from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.stockage.journal import EvenementJournal, ecrire_journal


class DepotJournalMemoire:
    def __init__(self) -> None:
        self.evenements: list[EvenementJournal] = []

    def ajouter(self, evenement: EvenementJournal, /) -> EvenementJournal:
        evenement_enregistre = replace(evenement)
        self.evenements.append(evenement_enregistre)
        return evenement_enregistre


@pytest.fixture
def repository() -> DepotJournalMemoire:
    return DepotJournalMemoire()


def test_enregistre_evenement_valide(repository: DepotJournalMemoire) -> None:
    agent_id = uuid4()
    avant = datetime.now(UTC)

    evenement = ecrire_journal(agent_id, "DEPOT_PREUVE", "preuve-42", repository=repository)

    assert repository.evenements == [evenement]
    assert evenement is repository.evenements[0]
    assert evenement.agent_id == agent_id
    assert evenement.action == "DEPOT_PREUVE"
    assert evenement.ressource_id == "preuve-42"
    assert evenement.horodatage.tzinfo is UTC
    assert avant <= evenement.horodatage <= datetime.now(UTC)


def test_enregistre_sans_ressource(repository: DepotJournalMemoire) -> None:
    evenement = ecrire_journal(uuid4(), "AUDIT_VERIFICATION", repository=repository)

    assert evenement.ressource_id is None
    assert repository.evenements == [evenement]


def test_enregistre_refus_authentification_sans_agent(repository: DepotJournalMemoire) -> None:
    evenement = ecrire_journal(None, "AUTH_REFUS", repository=repository)

    assert evenement.agent_id is None
    assert evenement.action == "AUTH_REFUS"
    assert repository.evenements == [evenement]


def test_accepte_une_action_future_et_les_longueurs_maximales(
    repository: DepotJournalMemoire,
) -> None:
    action = "NOUVELLE_ACTION_" + "A" * 34
    ressource_id = "r" * 64

    evenement = ecrire_journal(uuid4(), action, ressource_id, repository=repository)

    assert evenement.action == action
    assert evenement.ressource_id == ressource_id
    assert repository.evenements == [evenement]


@pytest.mark.parametrize(
    ("action", "erreur_attendue"),
    [
        pytest.param("", ValueError, id="vide"),
        pytest.param("A" * 51, ValueError, id="trop-longue"),
        pytest.param(" \t", ValueError, id="espaces"),
        pytest.param("Depot", ValueError, id="minuscules"),
        pytest.param("AUTH__OK", ValueError, id="double-underscore"),
        pytest.param(None, TypeError, id="type-invalide"),
    ],
)
def test_refuse_une_action_invalide(
    repository: DepotJournalMemoire,
    action: Any,
    erreur_attendue: type[Exception],
) -> None:
    with pytest.raises(erreur_attendue, match="action"):
        ecrire_journal(uuid4(), action, repository=repository)

    assert repository.evenements == []


@pytest.mark.parametrize(
    ("ressource_id", "erreur_attendue"),
    [
        pytest.param("r" * 65, ValueError, id="trop-long"),
        pytest.param(42, TypeError, id="type-invalide"),
    ],
)
def test_refuse_une_ressource_invalide(
    repository: DepotJournalMemoire,
    ressource_id: Any,
    erreur_attendue: type[Exception],
) -> None:
    with pytest.raises(erreur_attendue, match="ressource_id"):
        ecrire_journal(uuid4(), "CONSULTATION", ressource_id, repository=repository)

    assert repository.evenements == []


def test_refuse_un_agent_invalide(repository: DepotJournalMemoire) -> None:
    with pytest.raises(TypeError, match="agent_id"):
        ecrire_journal(str(uuid4()), "AUTH_OK", repository=repository)  # type: ignore[arg-type]

    assert repository.evenements == []


def test_propage_erreur_du_depot() -> None:
    erreur = RuntimeError("Stockage indisponible")

    class DepotIndisponible:
        def ajouter(self, evenement: EvenementJournal, /) -> EvenementJournal:
            raise erreur

    with pytest.raises(RuntimeError, match="Stockage indisponible") as exc_info:
        ecrire_journal(uuid4(), "EXPORT", "preuve-42", repository=DepotIndisponible())

    assert exc_info.value is erreur


def test_enregistre_plusieurs_evenements_independants(repository: DepotJournalMemoire) -> None:
    deposant_id = uuid4()
    consultant_id = uuid4()

    depot = ecrire_journal(deposant_id, "DEPOT_PREUVE", "preuve-1", repository=repository)
    consultation = ecrire_journal(consultant_id, "CONSULTATION", "preuve-2", repository=repository)

    assert repository.evenements == [depot, consultation]
    assert depot is not consultation
    assert (depot.agent_id, consultation.agent_id) == (deposant_id, consultant_id)
    assert (depot.action, consultation.action) == ("DEPOT_PREUVE", "CONSULTATION")
    assert (depot.ressource_id, consultation.ressource_id) == ("preuve-1", "preuve-2")
