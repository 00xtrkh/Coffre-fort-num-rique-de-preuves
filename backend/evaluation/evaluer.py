"""F9 : évaluation biométrique — FAR, FRR, EER, ROC/DET et choix du seuil (Nissrin).

Utilise EXACTEMENT les fonctions de l'application (biometrie/visage.py,
biometrie/empreinte.py) et la même règle de fusion que decision/authentification.py.

Lancement (depuis le dossier backend) :

    python -m evaluation.evaluer --fvc datasets/fvc2002

Résultats écrits dans evaluation/resultats/ :
    metriques.json, rapport.md, config_recommandee.env, scores_*.csv, figures *.png
"""

import argparse
import os
import csv
import json
import random
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from app.biometrie import empreinte, visage
from app.biometrie.erreurs import QualiteInsuffisante

from . import metriques as m
from .donnees import charger_fvc, charger_lfw

GRAINE = 42
DOSSIER_RESULTATS = Path(__file__).parent / "resultats"


# --------------------------------------------------------------------- extraction
def extraire_tout(images_par_sujet: dict, module, nom: str) -> tuple[dict, dict]:
    """Extrait un descripteur par image. Les échecs de qualité comptent comme FTA."""
    descripteurs, stats = {}, {"images": 0, "fta": 0}
    total = sum(len(v) for v in images_par_sujet.values())
    debut = time.time()
    for sujet, images in images_par_sujet.items():
        liste = []
        for image in images:
            stats["images"] += 1
            try:
                liste.append(module.extraire(image))
            except QualiteInsuffisante:
                stats["fta"] += 1
                liste.append(None)
            if stats["images"] % 25 == 0 or stats["images"] == total:
                print(f"  {nom} : {stats['images']}/{total} images ({time.time() - debut:.0f} s)")
        descripteurs[sujet] = liste
    return descripteurs, stats


def scores_visage(gabarit, descripteur) -> float:
    # Même transformation que l'application : cosinus ramené dans [0, 1].
    return (visage.comparer(gabarit, descripteur) + 1.0) / 2.0


def scores_empreinte(gabarit, descripteur) -> float:
    return empreinte.comparer_gabarit(gabarit, descripteur)


def gabarit_visage(descripteurs: list):
    """Comme visage.creer_gabarit : moyenne des descripteurs, renormalisée."""
    moyenne = np.mean(descripteurs, axis=0)
    return (moyenne / np.linalg.norm(moyenne)).astype(np.float32)


def gabarit_empreinte(descripteurs: list):
    """Comme empreinte.creer_gabarit : une liste (meilleur score parmi les captures)."""
    return list(descripteurs)


def comparer_modalite(descripteurs: dict, creer_gabarit, comparer, nb_enrolement: int) -> dict:
    """Protocole : les `nb_enrolement` premières captures valides forment le gabarit
    (comme F1, qui accepte 1 à 3 captures), les suivantes sont les tentatives.

    - authentiques[s] : scores du sujet s contre ses propres captures ;
    - imposteurs[(s, t)] : scores du gabarit de s contre les captures de t (t != s).
    Un sujet sans assez de captures valides compte comme FTE.
    """
    gabarits, sondes, fte = {}, {}, 0
    for sujet, liste in descripteurs.items():
        valides = [d for d in liste if d is not None]
        if len(valides) <= nb_enrolement:
            fte += 1
            continue
        gabarits[sujet] = creer_gabarit(valides[:nb_enrolement])
        sondes[sujet] = valides[nb_enrolement:]
    sujets = list(gabarits)
    authentiques = {s: [comparer(gabarits[s], d) for d in sondes[s]] for s in sujets}
    imposteurs = {
        (s, t): [comparer(gabarits[s], d) for d in sondes[t]]
        for s in sujets
        for t in sujets
        if s != t
    }
    return {"sujets": sujets, "authentiques": authentiques, "imposteurs": imposteurs, "fte": fte}


def bilan_modalite(authentiques, imposteurs) -> dict:
    """EER, nombre d'erreurs au seuil de l'EER et bornes à 95 % (taille de l'échantillon)."""
    valeur, seuil = m.eer(authentiques, imposteurs)
    far, frr = m.taux(authentiques, imposteurs, seuil)
    fa = int(round(far * len(imposteurs)))
    fr = int(round(frr * len(authentiques)))
    return {
        "eer": valeur,
        "seuil_eer": seuil,
        "authentiques": int(len(authentiques)),
        "imposteurs": int(len(imposteurs)),
        "fausses_acceptations": fa,
        "faux_rejets": fr,
        "far_max_95": m.borne_superieure_95(fa, len(imposteurs)),
        "frr_max_95": m.borne_superieure_95(fr, len(authentiques)),
    }


def aplatir(resultat: dict, sujets=None) -> tuple[np.ndarray, np.ndarray]:
    sujets = set(sujets if sujets is not None else resultat["sujets"])
    auth = [x for s, v in resultat["authentiques"].items() if s in sujets for x in v]
    imp = [x for (s, t), v in resultat["imposteurs"].items() if s in sujets and t in sujets for x in v]
    return np.array(auth), np.array(imp)


# --------------------------------------------------------------------- fusion
def paires_fusion(res_v: dict, res_e: dict, chimeres: list, indices: list[int]):
    """Sujets chimériques : visage de la personne k + empreinte du doigt k.

    Les deux modalités étant indépendantes, chaque score visage authentique est
    combiné avec chaque score empreinte authentique du même sujet chimérique.
    """
    auth_v, auth_e, imp_v, imp_e = [], [], [], []
    for i in indices:
        pv, de = chimeres[i]
        for a in res_v["authentiques"][pv]:
            for b in res_e["authentiques"][de]:
                auth_v.append(a)
                auth_e.append(b)
        for j in indices:
            if j == i:
                continue
            qv, fe = chimeres[j]
            for a in res_v["imposteurs"][(pv, qv)][:1]:
                for b in res_e["imposteurs"][(de, fe)]:
                    imp_v.append(a)
                    imp_e.append(b)
    return (np.array(auth_v), np.array(auth_e), np.array(imp_v), np.array(imp_e))


def paires_partielles(res_v: dict, res_e: dict, chimeres: list, indices: list[int]):
    """Attaques partielles sur les sujets donnés :
    - « vrai visage + empreinte d'un autre » : visage authentique de k, empreinte d'un autre doigt ;
    - « faux visage + vraie empreinte » : visage d'une autre personne, empreinte authentique de k.
    """
    vrai_visage = ([], [])
    vraie_empreinte = ([], [])
    for i in indices:
        pv, de = chimeres[i]
        for j in indices:
            if j == i:
                continue
            qv, fe = chimeres[j]
            for a in res_v["authentiques"][pv]:
                for b in res_e["imposteurs"][(de, fe)]:
                    vrai_visage[0].append(a)
                    vrai_visage[1].append(b)
            for a in res_v["imposteurs"][(pv, qv)][:1]:
                for b in res_e["authentiques"][de]:
                    vraie_empreinte[0].append(a)
                    vraie_empreinte[1].append(b)
    return vrai_visage, vraie_empreinte


# --------------------------------------------------------------------- sorties
def ecrire_csv(chemin: Path, authentiques, imposteurs) -> None:
    with chemin.open("w", newline="", encoding="utf-8") as fichier:
        ecrivain = csv.writer(fichier)
        ecrivain.writerow(["type", "score"])
        ecrivain.writerows(("authentique", f"{x:.6f}") for x in authentiques)
        ecrivain.writerows(("imposteur", f"{x:.6f}") for x in imposteurs)


def tracer(series: dict, seuil_fusion: float, dossier: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Histogrammes des scores authentiques / imposteurs
    figure, axes = plt.subplots(1, len(series), figsize=(5 * len(series), 3.6))
    for axe, (nom, (auth, imp)) in zip(axes, series.items()):
        bornes = np.linspace(min(auth.min(), imp.min()), max(auth.max(), imp.max()), 40)
        axe.hist(imp, bins=bornes, alpha=0.6, density=True, label="Imposteurs", color="#C55A11")
        axe.hist(auth, bins=bornes, alpha=0.6, density=True, label="Authentiques", color="#1F4E79")
        if nom.startswith("Fusion"):
            axe.axvline(seuil_fusion, color="black", linestyle="--", label=f"Seuil {seuil_fusion:.3f}")
        axe.set_title(nom)
        axe.set_xlabel("Score")
        axe.legend(fontsize=8)
    figure.tight_layout()
    figure.savefig(dossier / "histogrammes.png", dpi=150)
    plt.close(figure)

    # ROC : taux d'acceptation des authentiques (1 - FRR) en fonction du FAR
    figure, axe = plt.subplots(figsize=(5.5, 4.2))
    for nom, (auth, imp) in series.items():
        c = m.courbe(auth, imp)
        axe.plot(np.maximum(c.far, 1e-4), 1 - c.frr, label=nom)
    axe.set_xscale("log")
    axe.set_xlabel("FAR (échelle log)")
    axe.set_ylabel("1 - FRR")
    axe.set_title("Courbes ROC")
    axe.grid(alpha=0.3)
    axe.legend()
    figure.tight_layout()
    figure.savefig(dossier / "roc.png", dpi=150)
    plt.close(figure)

    # DET : FRR en fonction du FAR, deux axes logarithmiques
    figure, axe = plt.subplots(figsize=(5.5, 4.2))
    for nom, (auth, imp) in series.items():
        c = m.courbe(auth, imp)
        axe.plot(np.maximum(c.far, 1e-4), np.maximum(c.frr, 1e-4), label=nom)
    axe.plot([1e-4, 1], [1e-4, 1], color="grey", linestyle=":", label="FAR = FRR")
    axe.set_xscale("log")
    axe.set_yscale("log")
    axe.set_xlabel("FAR")
    axe.set_ylabel("FRR")
    axe.set_title("Courbes DET")
    axe.grid(alpha=0.3, which="both")
    axe.legend()
    figure.tight_layout()
    figure.savefig(dossier / "det.png", dpi=150)
    plt.close(figure)


def pct(valeur: float) -> str:
    return f"{100 * valeur:.2f} %"


# --------------------------------------------------------------------- programme
def main(arguments=None) -> int:
    analyseur = argparse.ArgumentParser(description="Évaluation biométrique F9")
    analyseur.add_argument("--fvc", type=Path, default=Path("datasets/fvc2002"),
                           help="dossier contenant les bases FVC2002 *_B décompressées")
    analyseur.add_argument("--personnes", type=int, default=100, help="nombre de personnes LFW")
    analyseur.add_argument("--images-par-personne", type=int, default=4)
    analyseur.add_argument("--enrolement-visage", type=int, default=1,
                           help="captures du visage utilisées pour le gabarit (F1 : 1 à 3)")
    analyseur.add_argument("--enrolement-empreinte", type=int, default=3,
                           help="captures d'empreinte utilisées pour le gabarit (F1 : 1 à 3)")
    analyseur.add_argument("--far-cible", type=float, default=0.01,
                           help="FAR maximal accepté pour choisir le seuil (0.01 = 1 %%)")
    analyseur.add_argument("--far-visage", type=float, default=0.001,
                           help="FAR maximal du visage seul pour AUTH_MIN_VISAGE (0.001 = 0,1 %%)")
    analyseur.add_argument("--frr-empreinte", type=float, default=0.10,
                           help="FRR maximal de l'empreinte seule pour AUTH_MIN_EMPREINTE (0.10 = 10 %%)")
    analyseur.add_argument("--cache-lfw", type=Path, default=Path("datasets/lfw"))
    analyseur.add_argument("--moteur-empreinte", choices=sorted(empreinte.MOTEURS),
                           default=os.getenv("EMPREINTE_MOTEUR", "sourceafis"),
                           help="moteur d'empreinte : sourceafis (P2) ou orb (version initiale)")
    analyseur.add_argument("--sortie", type=Path, default=None,
                           help="dossier des résultats (par défaut : resultats/<moteur>)")
    args = analyseur.parse_args(arguments)
    os.environ["EMPREINTE_MOTEUR"] = args.moteur_empreinte
    if args.sortie is None:
        args.sortie = DOSSIER_RESULTATS / args.moteur_empreinte
    print(f"Moteur d'empreinte : {args.moteur_empreinte}")

    random.seed(GRAINE)
    np.random.seed(GRAINE)
    args.sortie.mkdir(parents=True, exist_ok=True)

    print("1/5 Chargement des empreintes FVC2002…")
    doigts = charger_fvc(args.fvc)
    if not doigts:
        print(f"Aucune empreinte trouvée dans {args.fvc}. Voir evaluation/LISEZMOI.md.", file=sys.stderr)
        return 1
    print(f"  {len(doigts)} doigts, {sum(len(v) for v in doigts.values())} images")

    print("2/5 Chargement des visages LFW (premier lancement : téléchargement ~250 Mo)…")
    args.cache_lfw.mkdir(parents=True, exist_ok=True)
    personnes = charger_lfw(args.personnes, args.images_par_personne, args.cache_lfw)
    print(f"  {len(personnes)} personnes, {sum(len(v) for v in personnes.values())} images")

    print("3/5 Extraction des descripteurs (fonctions de l'application)…")
    desc_v, stats_v = extraire_tout(personnes, visage, "visages")
    desc_e, stats_e = extraire_tout(doigts, empreinte, "empreintes")

    print("4/5 Comparaisons…")
    res_v = comparer_modalite(desc_v, gabarit_visage, scores_visage, args.enrolement_visage)
    res_e = comparer_modalite(desc_e, gabarit_empreinte, scores_empreinte, args.enrolement_empreinte)

    # Sujets chimériques, puis séparation réglage / test (un sujet sur deux).
    n = min(len(res_v["sujets"]), len(res_e["sujets"]))
    chimeres = list(zip(res_v["sujets"][:n], res_e["sujets"][:n]))
    reglage = list(range(0, n, 2))
    test = list(range(1, n, 2))

    # Réglage : poids de fusion puis seuil pour le FAR cible.
    av, ae, iv, ie = paires_fusion(res_v, res_e, chimeres, reglage)
    poids_visage, eer_reglage = m.meilleur_poids(av, ae, iv, ie)
    seuil = m.seuil_pour_far(m.fusion(av, ae, poids_visage), m.fusion(iv, ie, poids_visage), args.far_cible)

    # Règle « ET » (P1) : seuil minimal de chaque modalité, réglé sur les mêmes sujets.
    # Visage : modalité fiable → seuil strict (FAR visage seul ≤ --far-visage).
    # Empreinte : modalité faible → on limite les faux rejets (FRR empreinte ≤ --frr-empreinte).
    rv_auth, rv_imp = aplatir(res_v, [chimeres[i][0] for i in reglage])
    re_auth, re_imp = aplatir(res_e, [chimeres[i][1] for i in reglage])
    # Un minimum ne doit jamais être plus strict que le point d'équilibre (EER) de sa
    # modalité : sinon il rejetterait des vrais agents pour un gain de sécurité nul.
    min_visage = min(m.seuil_pour_far(rv_auth, rv_imp, args.far_visage), m.eer(rv_auth, rv_imp)[1])
    min_empreinte = min(m.seuil_pour_frr(re_auth, re_imp, args.frr_empreinte), m.eer(re_auth, re_imp)[1])

    # Test : mesures sur des sujets jamais vus pendant le réglage.
    tv, te, jv, je = paires_fusion(res_v, res_e, chimeres, test)
    fusion_auth, fusion_imp = m.fusion(tv, te, poids_visage), m.fusion(jv, je, poids_visage)
    # Décision complète de l'application (fusion ET minima par modalité).
    def acceptes(v, e, avec_et=True):
        return m.taux_acceptation_et(
            v, e, poids_visage, seuil,
            min_visage if avec_et else 0.0, min_empreinte if avec_et else 0.0,
        )

    far_test = acceptes(jv, je)
    frr_test = 1.0 - acceptes(tv, te)
    (pv_v, pv_e), (pe_v, pe_e) = paires_partielles(res_v, res_e, chimeres, test)
    attaques = {
        "vrai_visage_fausse_empreinte": {
            "essais": len(pv_v),
            "acceptes_sans_regle_et": acceptes(pv_v, pv_e, avec_et=False),
            "acceptes_avec_regle_et": acceptes(pv_v, pv_e),
        },
        "faux_visage_vraie_empreinte": {
            "essais": len(pe_v),
            "acceptes_sans_regle_et": acceptes(pe_v, pe_e, avec_et=False),
            "acceptes_avec_regle_et": acceptes(pe_v, pe_e),
        },
    }
    v_auth_test, v_imp_test = aplatir(res_v, [chimeres[i][0] for i in test])
    e_auth_test, e_imp_test = aplatir(res_e, [chimeres[i][1] for i in test])
    eer_v, seuil_eer_v = m.eer(v_auth_test, v_imp_test)
    eer_e, seuil_eer_e = m.eer(e_auth_test, e_imp_test)
    eer_f, _ = m.eer(fusion_auth, fusion_imp)

    # Mesures par modalité sur TOUS les sujets (aucun réglage n'utilise ces scores) :
    # bien plus de comparaisons, donc des taux plus fiables.
    v_auth, v_imp = aplatir(res_v)
    e_auth, e_imp = aplatir(res_e)
    bilan_v, bilan_e = bilan_modalite(v_auth, v_imp), bilan_modalite(e_auth, e_imp)
    fa_test = int(round(far_test * fusion_imp.size))
    fr_test = int(round(frr_test * fusion_auth.size))

    print("5/5 Écriture des résultats…")
    ecrire_csv(args.sortie / "scores_visage.csv", v_auth, v_imp)
    ecrire_csv(args.sortie / "scores_empreinte.csv", e_auth, e_imp)
    ecrire_csv(args.sortie / "scores_fusion_test.csv", fusion_auth, fusion_imp)
    tracer(
        {
            "Visage (test)": (v_auth_test, v_imp_test),
            "Empreinte (test)": (e_auth_test, e_imp_test),
            "Fusion (test)": (fusion_auth, fusion_imp),
        },
        seuil,
        args.sortie,
    )

    resultats = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "graine": GRAINE,
        "donnees": {
            "visage": {"source": "LFW (scikit-learn)", "personnes": len(personnes), **stats_v,
                       "fte": res_v["fte"]},
            "empreinte": {"source": "FVC2002 jeux B", "doigts": len(doigts), **stats_e,
                          "fte": res_e["fte"], "moteur": args.moteur_empreinte},
            "sujets_chimeriques": n,
            "sujets_reglage": len(reglage),
            "sujets_test": len(test),
        },
        "comparaisons": {
            "visage": {"authentiques": int(v_auth.size), "imposteurs": int(v_imp.size)},
            "empreinte": {"authentiques": int(e_auth.size), "imposteurs": int(e_imp.size)},
            "fusion_test": {"authentiques": int(fusion_auth.size), "imposteurs": int(fusion_imp.size)},
        },
        "modalites_tous_sujets": {"visage": bilan_v, "empreinte": bilan_e},
        "enrolement": {"visage": args.enrolement_visage, "empreinte": args.enrolement_empreinte},
        "eer_test": {"visage": eer_v, "empreinte": eer_e, "fusion": eer_f},
        "seuils_eer_test": {"visage": seuil_eer_v, "empreinte": seuil_eer_e},
        "reglage": {"poids_visage": poids_visage, "eer_fusion": eer_reglage, "far_cible": args.far_cible},
        "configuration": {
            "EMPREINTE_MOTEUR": args.moteur_empreinte,
            "AUTH_SEUIL": round(seuil, 4),
            "AUTH_POIDS_VISAGE": round(poids_visage, 2),
            "AUTH_POIDS_EMPREINTE": round(1 - poids_visage, 2),
            "AUTH_MIN_VISAGE": round(min_visage, 4),
            "AUTH_MIN_EMPREINTE": round(min_empreinte, 4),
        },
        "regle_et": {
            "far_visage_cible": args.far_visage,
            "frr_empreinte_cible": args.frr_empreinte,
            "attaques_partielles_test": attaques,
        },
        "test_au_seuil": {
            "far": far_test,
            "frr": frr_test,
            "far_max_95": m.borne_superieure_95(fa_test, fusion_imp.size),
            "frr_max_95": m.borne_superieure_95(fr_test, fusion_auth.size),
        },
    }
    (args.sortie / "metriques.json").write_text(
        json.dumps(resultats, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    config = resultats["configuration"]
    (args.sortie / "config_recommandee.env").write_text(
        "# Généré par evaluation/evaluer.py (F9) — à reporter dans .env.example et .env\n"
        + "".join(f"{cle}={valeur}\n" for cle, valeur in config.items()),
        encoding="utf-8",
    )
    rapport = f"""# Résultats F9 — évaluation biométrique

Généré le {resultats['date']} (graine {GRAINE}).

## Données

| Modalité | Source | Sujets | Images | FTA (échec qualité) | FTE (enrôlement impossible) |
| --- | --- | --- | --- | --- | --- |
| Visage | LFW | {len(personnes)} personnes | {stats_v['images']} | {stats_v['fta']} | {res_v['fte']} |
| Empreinte | FVC2002 (B) | {len(doigts)} doigts | {stats_e['images']} | {stats_e['fta']} | {res_e['fte']} |

Moteur d'empreinte : **{args.moteur_empreinte}** (`EMPREINTE_MOTEUR`).

Enrôlement : {args.enrolement_visage} capture(s) de visage, {args.enrolement_empreinte} capture(s) d'empreinte
(F1 accepte 1 à 3 captures par modalité). Les captures suivantes servent de tentatives.

Fusion : {n} sujets chimériques (visage k + doigt k), {len(reglage)} pour le réglage, {len(test)} pour le test.

## Chaque modalité seule (tous les sujets)

| Modalité | Comparaisons (auth. / imp.) | EER | Erreurs au seuil EER (FA / FR) | FAR max (95 %) | FRR max (95 %) |
| --- | --- | --- | --- | --- | --- |
| Visage | {bilan_v['authentiques']} / {bilan_v['imposteurs']} | {pct(bilan_v['eer'])} | {bilan_v['fausses_acceptations']} / {bilan_v['faux_rejets']} | {pct(bilan_v['far_max_95'])} | {pct(bilan_v['frr_max_95'])} |
| Empreinte | {bilan_e['authentiques']} / {bilan_e['imposteurs']} | {pct(bilan_e['eer'])} | {bilan_e['fausses_acceptations']} / {bilan_e['faux_rejets']} | {pct(bilan_e['far_max_95'])} | {pct(bilan_e['frr_max_95'])} |

Un EER de 0 % signifie « aucune erreur observée sur cet échantillon », pas « aucune erreur
possible » : la colonne « max (95 %) » donne le taux réel le plus élevé compatible avec
le nombre de comparaisons (règle de trois quand aucune erreur n'est observée).

Ce n'est pas du surapprentissage : aucun modèle n'est entraîné ici. ArcFace (InsightFace)
a été entraîné sur d'autres bases ; LFW est un jeu de test réputé facile pour ce modèle.

## Comparaison monomodal / multimodal (sujets de test)

| Système | EER |
| --- | --- |
| Visage seul | {pct(eer_v)} |
| Empreinte seule | {pct(eer_e)} |
| **Fusion** (poids visage {poids_visage:.2f}) | **{pct(eer_f)}** |

## Seuil retenu

- Réglé sur les sujets de réglage pour un FAR ≤ {pct(args.far_cible)} (sécurité avant confort).
- `AUTH_SEUIL={config['AUTH_SEUIL']}`, `AUTH_POIDS_VISAGE={config['AUTH_POIDS_VISAGE']}`,
  `AUTH_POIDS_EMPREINTE={config['AUTH_POIDS_EMPREINTE']}`.
- Règle « ET » : `AUTH_MIN_VISAGE={config['AUTH_MIN_VISAGE']}` (FAR visage seul ≤ {pct(args.far_visage)}),
  `AUTH_MIN_EMPREINTE={config['AUTH_MIN_EMPREINTE']}` (FRR empreinte seule ≤ {pct(args.frr_empreinte)}).
- Mesuré sur les sujets de test : **FAR = {pct(far_test)}**, **FRR = {pct(frr_test)}**
  (bornes à 95 % : FAR ≤ {pct(resultats['test_au_seuil']['far_max_95'])}, FRR ≤ {pct(resultats['test_au_seuil']['frr_max_95'])}).

## Attaques partielles (sujets de test)

Une seule des deux modalités est celle de l'agent : la fusion seule peut se laisser tromper
par la modalité la plus forte ; la règle « ET » exige que les deux soient correctes.

| Attaque | Essais | Acceptés sans règle « ET » | Acceptés avec règle « ET » |
| --- | --- | --- | --- |
| Vrai visage + empreinte d'un autre | {attaques['vrai_visage_fausse_empreinte']['essais']} | {pct(attaques['vrai_visage_fausse_empreinte']['acceptes_sans_regle_et'])} | **{pct(attaques['vrai_visage_fausse_empreinte']['acceptes_avec_regle_et'])}** |
| Visage d'un autre + vraie empreinte | {attaques['faux_visage_vraie_empreinte']['essais']} | {pct(attaques['faux_visage_vraie_empreinte']['acceptes_sans_regle_et'])} | **{pct(attaques['faux_visage_vraie_empreinte']['acceptes_avec_regle_et'])}** |

## Figures

- `histogrammes.png` : distributions des scores authentiques / imposteurs.
- `roc.png` et `det.png` : courbes ROC et DET (visage, empreinte, fusion).

## Limites à discuter dans le rapport

- Peu de sujets pour l'empreinte (jeux FVC2002 B) : les taux ont une grande incertitude.
- Sujets chimériques : visage et empreinte viennent de personnes différentes (pratique
  courante, mais ce n'est pas une vraie base multimodale).
- LFW : photos de presse (biais d'âge, de genre et d'origine, éclairage non contrôlé).
- Aucune détection du vivant : une photo présentée à la caméra n'est pas détectée.
"""
    (args.sortie / "rapport.md").write_text(rapport, encoding="utf-8")

    print()
    print(f"Tous sujets : EER visage {pct(bilan_v['eer'])} (FAR max 95 % {pct(bilan_v['far_max_95'])})"
          f" | EER empreinte {pct(bilan_e['eer'])}")
    print(f"Sujets de test : EER visage {pct(eer_v)} | empreinte {pct(eer_e)} | fusion {pct(eer_f)}")
    print(f"Seuil retenu {config['AUTH_SEUIL']} (poids visage {config['AUTH_POIDS_VISAGE']}),"
          f" minima visage {config['AUTH_MIN_VISAGE']} / empreinte {config['AUTH_MIN_EMPREINTE']}"
          f" → test : FAR {pct(far_test)}, FRR {pct(frr_test)}")
    a = attaques["vrai_visage_fausse_empreinte"]
    print(f"Vrai visage + empreinte d'un autre : {pct(a['acceptes_sans_regle_et'])} acceptés sans règle ET"
          f" → {pct(a['acceptes_avec_regle_et'])} avec règle ET")
    print(f"Résultats dans {args.sortie}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
