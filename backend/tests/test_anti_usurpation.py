"""Tests P3 : format MiniFASNet et interprétation des trois classes de sortie."""

import numpy as np
import pytest

from app.biometrie import anti_usurpation


class SessionFactice:
    def __init__(self, logits):
        self.logits = np.asarray([logits], dtype=np.float32)
        self.entree = None

    def run(self, noms_sortie, entrees):
        assert noms_sortie == ["output"]
        self.entree = entrees["input"]
        return [self.logits]


@pytest.mark.parametrize(
    ("logits", "accepte", "classe_attendue"),
    [
        ([0.0, 4.0, 0.0], True, "vivant"),
        ([4.0, 0.0, 0.0], False, "attaque_0"),
        ([0.0, 0.0, 4.0], False, "attaque_2"),
    ],
)
def test_mini_fasnet_interprete_classe_1_comme_visage_reel(
    monkeypatch, logits, accepte, classe_attendue
):
    session = SessionFactice(logits)
    monkeypatch.setattr(anti_usurpation, "_session", session)
    monkeypatch.setattr(anti_usurpation, "_nom_entree", "input")
    monkeypatch.setattr(anti_usurpation, "_nom_sortie", "output")
    monkeypatch.setenv("FACE_LIVENESS_MIN_SCORE", "0.5")

    image = np.full((120, 160, 3), 127, dtype=np.uint8)
    resultat = anti_usurpation.evaluer(
        image, np.asarray([45, 20, 110, 100], dtype=np.float32)
    )

    assert resultat.accepte is accepte
    assert session.entree.shape == (1, 3, 80, 80)
    assert session.entree.dtype == np.float32
    assert 0.0 <= float(session.entree.min()) <= float(session.entree.max()) <= 1.0
    assert sum((resultat.score_attaque_0, resultat.score_vivant, resultat.score_attaque_2)) == pytest.approx(1.0)
    if classe_attendue == "vivant":
        assert resultat.score_vivant > resultat.score_attaque_0
    elif classe_attendue == "attaque_0":
        assert resultat.score_attaque_0 > resultat.score_vivant
    else:
        assert resultat.score_attaque_2 > resultat.score_vivant
