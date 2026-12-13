# Socle biométrique (Nissrin)

Le module `app/biometrie/` reçoit des images et renvoie des descripteurs ou des scores.
Il ne stocke rien et ne connaît ni la base de données ni le chiffrement.

## Charger une image reçue par l'API

```python
from app.biometrie import charger_image, QualiteInsuffisante

image = charger_image(await fichier.read())   # image en mémoire, jamais écrite sur disque
```

`QualiteInsuffisante` signifie « recommencer la capture » (erreur d'acquisition).
Ce n'est **pas** un échec d'authentification : ne pas incrémenter le compteur d'échecs.

## Visage (InsightFace, ArcFace)

| Fonction | Entrée | Sortie |
| --- | --- | --- |
| `visage.controler_qualite(image)` | image BGR | rien, ou lève `QualiteInsuffisante` |
| `visage.extraire(image)` | image BGR | `np.ndarray` de 512 `float32`, normalisé |
| `visage.creer_gabarit(images)` | liste d'images (enrôlement) | `np.ndarray` de 512 (moyenne renormalisée) |
| `visage.comparer(gabarit, descripteur)` | deux vecteurs | `float` entre -1 et 1 (similarité cosinus) |
| `visage.vers_octets(v)` / `visage.depuis_octets(b)` | vecteur / octets | octets à chiffrer / vecteur |

À l'authentification F2, `visage.evaluer_vivant(image)` passe aussi la capture au
détecteur passif MiniFASNet-V2. Ce contrôle anti-présentation ne remplace pas ArcFace :
ArcFace compare l'identité, MiniFASNet estime si l'image semble réelle ou provient d'une
attaque de présentation. Voir [`detection_vivant.md`](detection_vivant.md) pour le modèle,
le seuil de départ et les limites.

## Empreinte (SourceAFIS : minuties)

Java 17+ et les bibliothèques SourceAFIS sont nécessaires : voir `docs/sourceafis.md`.

| Fonction | Entrée | Sortie |
| --- | --- | --- |
| `empreinte.controler_qualite(image)` | image | rien, ou lève `QualiteInsuffisante` |
| `empreinte.extraire(image)` | image | `DescripteurEmpreinte` (gabarit de minuties SourceAFIS) |
| `empreinte.creer_gabarit(images)` | liste d'images (enrôlement) | liste de `DescripteurEmpreinte` |
| `empreinte.comparer_gabarit(gabarit, descripteur)` | gabarit + capture | `float` entre 0 et 1 (meilleur score) |
| `empreinte.vers_octets(g)` / `empreinte.depuis_octets(b)` | gabarit / octets | octets à chiffrer / gabarit |

## Exemple : vérification 1:1 (pour F2)

```python
from app.biometrie import visage, empreinte, charger_image

# gabarits déchiffrés de l'agent annoncé (et de lui seul)
gabarit_v = visage.depuis_octets(octets_visage_dechiffres)
gabarit_e = empreinte.depuis_octets(octets_empreinte_dechiffres)

score_visage = visage.comparer(gabarit_v, visage.extraire(charger_image(photo)))
score_empreinte = empreinte.comparer_gabarit(gabarit_e, empreinte.extraire(charger_image(scan)))
# → normalisation, fusion et seuil dans decision/ (seuil et poids fournis par F9)
```

## Remarques

- Le modèle InsightFace (~300 Mo) est téléchargé au premier appel dans `~/.insightface`
  (modifiable avec la variable d'environnement `INSIGHTFACE_ROOT`, utile dans Docker).
- Les seuils de qualité (`NETTETE_MIN`, `CONTRASTE_MIN`...) sont des valeurs de départ,
  à ajuster avec de vraies captures.
- Les jeux de données vont dans `datasets/` (ignoré par Git). Seules quelques images
  de test vont dans `backend/tests/fixtures/`.
