"""F9 : chargement des jeux de données d'évaluation (Nissrin).

- Visages : LFW (Labeled Faces in the Wild), téléchargé automatiquement par scikit-learn.
- Empreintes : FVC2002 jeux « B » (10 doigts x 8 impressions par base), fichiers TIFF
  nommés <doigt>_<impression>.tif, à placer dans backend/datasets/fvc2002/.

Les images restent en mémoire et ne sont jamais copiées dans le dépôt Git.
"""

import re
from collections import defaultdict
from pathlib import Path

import cv2

FORMAT_FVC = re.compile(r"(\d+)_(\d+)\.(tif|tiff|bmp|png)$", re.IGNORECASE)


def _dossier_lfw(dossier_cache: Path | None) -> Path:
    """Dossier des photos LFW, téléchargées par scikit-learn si besoin (~250 Mo, une fois)."""
    racine = Path(dossier_cache) if dossier_cache else Path.home() / "scikit_learn_data"
    trouves = [d for d in racine.rglob("lfw_funneled") if d.is_dir()]
    if not trouves:
        from sklearn.datasets import fetch_lfw_people

        # Ne sert qu'à déclencher le téléchargement : très peu d'images chargées en mémoire.
        fetch_lfw_people(min_faces_per_person=200, resize=0.1, data_home=str(racine))
        trouves = [d for d in racine.rglob("lfw_funneled") if d.is_dir()]
    if not trouves:
        raise FileNotFoundError(f"Dossier lfw_funneled introuvable dans {racine}")
    return trouves[0]


def charger_lfw(nb_personnes: int, images_par_personne: int, dossier_cache: Path | None = None):
    """Renvoie {personne: [images BGR uint8]} pour nb_personnes ayant assez de photos.

    Lit uniquement les photos nécessaires depuis le disque (250 x 250, non recadrées,
    pour que le détecteur de visage travaille comme dans l'application).
    """
    dossier = _dossier_lfw(dossier_cache)
    personnes = {}
    for sous_dossier in sorted(d for d in dossier.iterdir() if d.is_dir()):
        photos = sorted(sous_dossier.glob("*.jpg"))
        if len(photos) < images_par_personne:
            continue
        images = [cv2.imread(str(photo), cv2.IMREAD_COLOR) for photo in photos[:images_par_personne]]
        if all(image is not None for image in images):
            personnes[sous_dossier.name] = images
        if len(personnes) == nb_personnes:
            break
    return personnes


def charger_fvc(dossier: Path):
    """Renvoie {doigt: [images en niveaux de gris]} trié par numéro d'impression.

    Parcourt les sous-dossiers (DB1_B, DB3_B...) : un même numéro de doigt dans deux
    bases différentes correspond à deux doigts différents.
    """
    doigts = defaultdict(dict)
    for chemin in sorted(Path(dossier).rglob("*")):
        correspondance = FORMAT_FVC.search(chemin.name)
        if not correspondance or not chemin.is_file():
            continue
        doigt = f"{chemin.parent.name}/{correspondance.group(1)}"
        impression = int(correspondance.group(2))
        image = cv2.imread(str(chemin), cv2.IMREAD_GRAYSCALE)
        if image is not None:
            doigts[doigt][impression] = image
    return {
        doigt: [impressions[i] for i in sorted(impressions)]
        for doigt, impressions in sorted(doigts.items())
        if len(impressions) >= 2
    }
