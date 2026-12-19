# Rapport ICCN-09 — version 1.0.0

Le document final est `Rapport_Coffre-fort_numerique_de_preuves.docx`.
Il remplit directement le modèle PFM v2.0.0, conserve son logo et ses titres,
et contient 21 figures, 9 tableaux légendés et le tableau des abréviations.

Les contenus français éditables sont dans `chapitres/`. La version logicielle
décrite est le commit `138305c` du 19 décembre 2026. Le rapport ne revendique
ni certification ni autorisation CNDP. L'écart de routage Nginx de `/dossiers`
et l'interception locale utilisée pour les captures sont documentés.

## Dépendances

- Python avec `python-docx`, `lxml` et `Pillow`.
- LibreOffice et le module système `python3-uno` pour actualiser les champs.
- `pdfinfo` et `pdftotext` pour vérifier le PDF.
- Police DejaVu Sans pour régénérer les diagrammes.

## Régénération

Depuis `main/`, avec un interpréteur disposant des dépendances :

```sh
python rapport/generer_figures.py
python rapport/generer_rapport.py \
  --template /chemin/Modele_Rapport_PFM_Biometrie_ICCN_v2.0.0.docx \
  --output /tmp/opencode/rapport_brut.docx
```

Le générateur conserve le modèle original. Le Word brut comporte les champs
`TOC`, `SEQ`, `REF` et `PAGE`; leur actualisation est indispensable.

Avec LibreOffice UNO déjà à l'écoute sur `127.0.0.1:2002` :

```sh
/usr/bin/python3 rapport/actualiser_champs.py \
  /tmp/opencode/rapport_brut.docx \
  /tmp/opencode/rapport_actualise.docx
python rapport/verifier_rapport.py /tmp/opencode/rapport_actualise.docx \
  --pdf /tmp/opencode/Rapport_Coffre-fort_numerique_de_preuves_v1.0.0_controle.pdf
```

Après contrôle visuel, le Word actualisé peut remplacer le document final.
Le PDF de contrôle reste **hors dépôt**, sans versionnement ni publication
automatique. Aucun script ne réalise de commit ou de push.

`preparer_contenu.py` est un outil de migration éditoriale ponctuelle depuis
l'ancien rapport. Il n'est pas nécessaire à la régénération : les modules
de contenu produits sont autonomes. Ne pas le relancer après une modification
manuelle des chapitres sans vouloir régénérer ces derniers.

## Provenance des illustrations

- `generer_figures.py` : onze diagrammes déterministes fondés sur le code.
- `figures/ui_*.png` : sept captures de la démonstration isolée, assainies.
- `figures/histogrammes.png`, `roc.png`, `det.png` : résultats F9.

Les images biométriques brutes, secrets, JWT, fichiers `.env` et clés privées
ne doivent jamais être ajoutés au rapport.
