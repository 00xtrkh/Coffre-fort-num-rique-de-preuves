"""Pré-télécharge le modèle InsightFace ``buffalo_l`` (~300 Mo).

    docker compose exec backend python -m scripts.telecharger_modele_visage

Le modèle est stocké dans ``INSIGHTFACE_ROOT`` (défini dans Docker Compose).
Sans ce pré-téléchargement, le premier appel à l'authentification visage le
télécharge à la volée (réseau requis).
"""

from app.biometrie.visage import _charger_modele


def main() -> int:
    modele = _charger_modele()
    print("Modèle InsightFace prêt.")
    print(f"Modules chargés : {sorted(modele.models.keys())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
