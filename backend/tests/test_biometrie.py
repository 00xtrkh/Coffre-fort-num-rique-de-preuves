"""Tests du socle biométrique (Nissrin).

Empreinte : images synthétiques générées dans le test, aucune donnée nécessaire.
Visage : utilise les images de tests/fixtures/ si elles existent
(visage_a1.jpg et visage_a2.jpg = même personne, visage_b1.jpg = autre personne).
Le premier lancement télécharge le modèle InsightFace (~300 Mo).
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.biometrie import QualiteInsuffisante, charger_image, empreinte

FIXTURES = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------- outils
def empreinte_synthetique(graine: int, taille: int = 380) -> np.ndarray:
    """Motif de crêtes courbes pseudo-aléatoire qui imite une empreinte."""
    rng = np.random.default_rng(graine)
    y, x = np.mgrid[0:taille, 0:taille].astype(np.float32)
    cx, cy = taille / 2 + rng.uniform(-40, 40), taille / 2 + rng.uniform(-40, 40)
    angle = np.arctan2(y - cy, x - cx)
    rayon = np.hypot(x - cx, y - cy)
    deformation = sum(rng.uniform(2, 6) * np.sin(k * angle + rng.uniform(0, 6)) for k in range(1, 4))
    bruit = cv2.GaussianBlur(rng.normal(0, 1, (taille, taille)).astype(np.float32), (0, 0), 12) * 40
    image = (np.sin((rayon + deformation + bruit) / 1.6) > 0).astype(np.uint8) * 255
    image = cv2.GaussianBlur(image, (0, 0), 0.8)
    for _ in range(60):  # petites ruptures de crêtes
        px, py = rng.integers(30, taille - 30, size=2)
        cv2.circle(image, (int(px), int(py)), int(rng.integers(2, 5)), int(rng.choice([0, 255])), -1)
    return image


def nouvelle_capture(image: np.ndarray, graine: int) -> np.ndarray:
    """Simule une autre pose du même doigt : rotation, décalage et bruit."""
    rng = np.random.default_rng(graine)
    h, w = image.shape
    matrice = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-12, 12), 1.0)
    matrice[:, 2] += rng.uniform(-15, 15, 2)
    sortie = cv2.warpAffine(image, matrice, (w, h), borderValue=255)
    return np.clip(sortie + rng.normal(0, 12, sortie.shape), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- images
def test_image_illisible_refusee():
    with pytest.raises(QualiteInsuffisante):
        charger_image(b"pas une image")


def test_image_png_chargee():
    ok, png = cv2.imencode(".png", empreinte_synthetique(1))
    assert ok
    assert charger_image(png.tobytes()).ndim == 3


# ---------------------------------------------------------------- empreinte
def empreinte_reelle_grise() -> np.ndarray:
    reelle = charger_image((FIXTURES / "empreinte_reelle.png").read_bytes())
    return cv2.cvtColor(reelle, cv2.COLOR_BGR2GRAY)


def test_empreinte_meme_doigt_score_eleve_autre_doigt_score_faible():
    doigt = empreinte_reelle_grise()
    gabarit = empreinte.creer_gabarit([doigt, nouvelle_capture(doigt, 10)])
    score_meme = empreinte.comparer_gabarit(gabarit, empreinte.extraire(nouvelle_capture(doigt, 20)))
    autre = nouvelle_capture(empreinte_synthetique(99), 30)
    score_autre = empreinte.comparer_gabarit(gabarit, empreinte.extraire(autre))
    assert 0.0 <= score_autre < score_meme <= 1.0
    assert score_meme - score_autre > 0.3


def test_empreinte_reelle_reconnue_et_autre_refusee():
    reelle = charger_image((FIXTURES / "empreinte_reelle.png").read_bytes())
    gabarit = empreinte.creer_gabarit([reelle])
    assert empreinte.comparer_gabarit(gabarit, empreinte.extraire(reelle)) == 1.0
    autre = empreinte.extraire(nouvelle_capture(empreinte_synthetique(8), 1))
    assert empreinte.comparer_gabarit(gabarit, autre) < 0.5


def test_empreinte_sans_contraste_refusee():
    with pytest.raises(QualiteInsuffisante):
        empreinte.extraire(np.full((380, 380), 255, np.uint8))


def test_empreinte_floue_refusee():
    with pytest.raises(QualiteInsuffisante):
        empreinte.extraire(cv2.GaussianBlur(empreinte_synthetique(2), (0, 0), 8))


def test_empreinte_serialisation_aller_retour():
    doigt = empreinte_reelle_grise()
    gabarit = empreinte.creer_gabarit([doigt, nouvelle_capture(doigt, 5)])
    assert empreinte.depuis_octets(empreinte.vers_octets(gabarit)) == gabarit


def test_gabarit_d_un_format_inconnu_refuse():
    with pytest.raises(ValueError):
        empreinte.depuis_octets(b"PK-ancien-format")


# ---------------------------------------------------------------- visage
def _fixture_visage(nom: str) -> np.ndarray:
    chemin = FIXTURES / nom
    if not chemin.exists():
        pytest.skip(f"Image de test absente : {chemin.name}")
    return charger_image(chemin.read_bytes())


@pytest.fixture(scope="module")
def visage():
    pytest.importorskip("insightface")
    from app.biometrie import visage as module

    return module


def test_visage_meme_personne_plus_proche_que_autre(visage):
    a1, a2, b1 = (_fixture_visage(n) for n in ("visage_a1.jpg", "visage_a2.jpg", "visage_b1.jpg"))
    gabarit = visage.creer_gabarit([a1])
    assert visage.comparer(gabarit, visage.extraire(a2)) > visage.comparer(gabarit, visage.extraire(b1))


def test_visage_image_vide_refusee(visage):
    with pytest.raises(QualiteInsuffisante):
        visage.extraire(np.full((480, 640, 3), 128, np.uint8))


def test_visage_floue_refusee(visage):
    image = _fixture_visage("visage_a1.jpg")
    with pytest.raises(QualiteInsuffisante):
        visage.extraire(cv2.GaussianBlur(image, (0, 0), 8))


def test_visage_serialisation_aller_retour(visage):
    vecteur = np.random.default_rng(0).normal(size=512).astype(np.float32)
    assert np.array_equal(visage.depuis_octets(visage.vers_octets(vecteur)), vecteur)
