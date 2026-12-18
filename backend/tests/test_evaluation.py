"""Tests F9 : métriques d'évaluation et cohérence du seuil (Nissrin)."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from evaluation import metriques as m
from evaluation.donnees import charger_fvc

RACINE = Path(__file__).resolve().parents[2]
RESULTATS = Path(__file__).resolve().parents[1] / "evaluation" / "resultats" / "metriques.json"


def test_far_frr_avec_seuil():
    authentiques = [0.9, 0.8, 0.7, 0.4]
    imposteurs = [0.1, 0.2, 0.6, 0.75]
    far, frr = m.taux(authentiques, imposteurs, 0.7)
    assert far == pytest.approx(0.25)  # 0.75 accepté à tort
    assert frr == pytest.approx(0.25)  # 0.4 refusé à tort


def test_eer_separation_parfaite():
    valeur, seuil = m.eer([0.8, 0.9, 0.95], [0.1, 0.2, 0.3])
    assert valeur == 0.0
    far, frr = m.taux([0.8, 0.9, 0.95], [0.1, 0.2, 0.3], seuil)
    assert far == 0.0 and frr == 0.0


def test_eer_classes_melangees():
    rng = np.random.default_rng(0)
    authentiques = rng.normal(0.7, 0.1, 2000)
    imposteurs = rng.normal(0.5, 0.1, 2000)
    valeur, _ = m.eer(authentiques, imposteurs)
    # Deux gaussiennes d'écart 2 sigma : EER théorique ≈ 15,9 %
    assert valeur == pytest.approx(0.159, abs=0.02)


def test_seuil_pour_far_respecte_la_cible():
    rng = np.random.default_rng(1)
    authentiques = rng.normal(0.7, 0.1, 1000)
    imposteurs = rng.normal(0.4, 0.1, 1000)
    seuil = m.seuil_pour_far(authentiques, imposteurs, 0.01)
    far, _ = m.taux(authentiques, imposteurs, seuil)
    assert far <= 0.01
    # Seuil le plus bas possible : un peu en dessous, le FAR dépasse la cible.
    scores = np.sort(np.concatenate([authentiques, imposteurs]))
    juste_dessous = scores[scores < seuil].max()
    assert m.taux(authentiques, imposteurs, juste_dessous)[0] > 0.01


def test_seuil_garde_une_marge_entre_les_classes():
    seuil = m.seuil_pour_far([0.95, 0.97, 0.99], [0.3, 0.35, 0.4], 0.01)
    assert 0.4 < seuil < 0.95
    assert seuil == pytest.approx(0.675)


def test_meilleur_poids_favorise_la_meilleure_modalite_sans_l_exclure():
    rng = np.random.default_rng(2)
    n = 500
    # Visage très discriminant, empreinte presque aléatoire.
    auth_v, imp_v = rng.normal(0.8, 0.05, n), rng.normal(0.5, 0.05, n)
    auth_e, imp_e = rng.normal(0.52, 0.1, n), rng.normal(0.48, 0.1, n)
    poids, valeur = m.meilleur_poids(auth_v, auth_e, imp_v, imp_e)
    assert 0.5 < poids <= 0.9
    assert valeur < 0.05


def test_fusion_identique_a_l_application(monkeypatch):
    """La fusion évaluée doit être exactement celle de decision/authentification.py."""
    from app.decision import authentification

    monkeypatch.setenv("AUTH_POIDS_VISAGE", "0.7")
    monkeypatch.setenv("AUTH_POIDS_EMPREINTE", "0.3")
    poids = authentification._poids()
    attendu = poids["VISAGE"] * 0.9 + poids["EMPREINTE"] * 0.4
    assert m.fusion([0.9], [0.4], 0.7)[0] == pytest.approx(attendu)


def test_chargement_fvc(tmp_path):
    for base in ("DB1_B", "DB3_B"):
        (tmp_path / base).mkdir()
        for doigt in (101, 102):
            for impression in (1, 2, 3):
                cv2.imwrite(
                    str(tmp_path / base / f"{doigt}_{impression}.tif"),
                    np.full((40, 40), impression * 50, np.uint8),
                )
    (tmp_path / "DB1_B" / "lisezmoi.txt").write_text("ignoré")
    doigts = charger_fvc(tmp_path)
    assert len(doigts) == 4  # même numéro dans deux bases = deux doigts différents
    assert all(len(images) == 3 for images in doigts.values())
    assert doigts["DB1_B/101"][0][0, 0] == 50  # impressions triées


def test_seuil_mesure_est_le_seuil_utilise():
    """E2E F9 : la configuration livrée (.env.example) reprend les valeurs mesurées."""
    if not RESULTATS.exists():
        pytest.skip("Évaluation pas encore lancée (evaluation/resultats/metriques.json absent)")
    env_exemple = next(
        (
            base / ".env.example"
            for base in (Path(__file__).resolve().parents[2], Path(__file__).resolve().parents[1])
            if (base / ".env.example").exists()
        ),
        None,
    )
    if env_exemple is None:
        pytest.skip(".env.example absent de l'image Docker (vérifié sur l'hôte et en CI)")
    configuration = json.loads(RESULTATS.read_text(encoding="utf-8"))["configuration"]
    env = {}
    for ligne in env_exemple.read_text(encoding="utf-8").splitlines():
        if "=" in ligne and not ligne.lstrip().startswith("#"):
            cle, valeur = ligne.split("=", 1)
            env[cle.strip()] = valeur.strip()
    for cle, valeur in configuration.items():
        assert float(env[cle]) == pytest.approx(float(valeur)), cle


def test_borne_superieure_regle_de_trois():
    # 0 erreur sur 300 essais : le vrai taux peut encore aller jusqu'à 1 % (3 / 300).
    assert m.borne_superieure_95(0, 300) == pytest.approx(0.01)
    # Avec des erreurs observées, la borne dépasse le taux observé.
    assert m.borne_superieure_95(10, 100) > 0.10
    assert m.borne_superieure_95(100, 100) == pytest.approx(1.0)


def test_seuil_pour_frr_respecte_la_cible():
    authentiques = [0.1, 0.3, 0.5, 0.7, 0.9, 0.95, 0.97, 0.98, 0.99, 1.0]
    imposteurs = [0.0, 0.05, 0.2]
    seuil = m.seuil_pour_frr(authentiques, imposteurs, 0.10)
    _, frr = m.taux(authentiques, imposteurs, seuil)
    assert frr <= 0.10
    assert 0.1 < seuil < 0.3  # le plus haut possible : 0.1 est le seul authentique rejeté


def test_regle_et_bloque_le_vrai_visage_avec_mauvaise_empreinte():
    visage = [0.95, 0.95]
    empreinte = [0.02, 0.60]  # 1er essai : empreinte d'un autre doigt
    # Sans minima, les deux passent grâce au visage ; avec minima, seul le 2e passe.
    assert m.taux_acceptation_et(visage, empreinte, 0.55, 0.40, 0.0, 0.0) == pytest.approx(1.0)
    assert m.taux_acceptation_et(visage, empreinte, 0.55, 0.40, 0.70, 0.20) == pytest.approx(0.5)


def test_rapport_f9_et_generateur_signalent_le_controle_du_vivant_p3():
    """Les artefacts F9 ne doivent plus affirmer l'absence de contrôle du vivant."""
    rapport = RESULTATS.parent / "rapport.md"
    generateur = Path(__file__).resolve().parents[1] / "evaluation" / "evaluer.py"
    if not rapport.exists():
        pytest.skip("Rapport F9 absent")
    for texte in (
        rapport.read_text(encoding="utf-8"),
        generateur.read_text(encoding="utf-8"),
    ):
        assert "Aucune détection du vivant" not in texte
        assert "MiniFASNet" in texte
        assert "docs/detection_vivant.md" in texte
