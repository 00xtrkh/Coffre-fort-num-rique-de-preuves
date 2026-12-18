"""Crée le premier administrateur (amorçage de F1).

La route POST /agents exige un administrateur déjà authentifié : il faut donc
créer le tout premier administrateur en ligne de commande, une seule fois.

Dans Docker :

    docker compose exec backend python -m scripts.creer_administrateur

En local (depuis le dossier backend) :

    python -m scripts.creer_administrateur [visage] [empreinte] --pseudonyme admin

Le script affiche l'identifiant et la graine Ed25519 à utiliser dans l'écran
d'authentification (F2). La graine n'est affichée qu'une fois : la conserver.
"""

import argparse
import base64
import os
import sys
import uuid
from pathlib import Path

os.environ.setdefault("DB_HOST", "127.0.0.1")
os.environ.setdefault("DB_PORT", "5432")

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select

from app.biometrie import empreinte, visage
from app.biometrie.images import charger_image
from app.securite.chiffrement import chiffrer_gabarit
from app.stockage.database import Agent, GabaritBiometrique, Role, SessionLocal, init_db
from app.stockage.journal_service import journaliser

RACINE = Path(__file__).resolve().parents[1]
DEMO = next(
    (
        chemin
        for chemin in (
            Path(os.getenv("DEMO_DIR", "/app/demo")),
            RACINE.parent / "frontend" / "public" / "demo",
        )
        if chemin.is_dir()
    ),
    RACINE.parent / "frontend" / "public" / "demo",
)


def creer_administrateur(chemin_visage: Path, chemin_empreinte: Path, pseudonyme: str):
    init_db()
    with SessionLocal() as db:
        if db.scalar(select(Agent).where(Agent.pseudonyme == pseudonyme)) is not None:
            raise SystemExit(f"Le pseudonyme « {pseudonyme} » existe déjà.")
        role = db.scalar(select(Role).where(Role.nom == "ADMINISTRATEUR"))

        cle = Ed25519PrivateKey.generate()
        publique = cle.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        gabarits = {
            "VISAGE": visage.vers_octets(
                visage.creer_gabarit([charger_image(chemin_visage.read_bytes())])
            ),
            "EMPREINTE": empreinte.vers_octets(
                empreinte.creer_gabarit([charger_image(chemin_empreinte.read_bytes())])
            ),
        }

        agent = Agent(
            id=str(uuid.uuid4()),
            pseudonyme=pseudonyme,
            role_id=role.id,
            statut="ACTIF",
            cle_publique=publique,
        )
        db.add(agent)
        db.flush()
        for modalite, gabarit in gabarits.items():
            chiffre, iv = chiffrer_gabarit(gabarit, agent.id, modalite)
            db.add(
                GabaritBiometrique(
                    id=str(uuid.uuid4()),
                    agent_id=agent.id,
                    modalite=modalite,
                    gabarit_chiffre=chiffre,
                    iv=iv,
                )
            )
        journaliser(db, None, "ENROLEMENT_ADMIN_INITIAL", agent.id, commit=False)
        db.commit()

        graine = cle.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        return agent.id, base64.urlsafe_b64encode(graine).decode()


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__)
    analyseur.add_argument("visage", nargs="?", default=str(DEMO / "visage.png"))
    analyseur.add_argument("empreinte", nargs="?", default=str(DEMO / "empreinte.png"))
    analyseur.add_argument("--pseudonyme", default="admin")
    arguments = analyseur.parse_args()

    for chemin in (Path(arguments.visage), Path(arguments.empreinte)):
        if not chemin.exists():
            print(f"Image introuvable : {chemin}", file=sys.stderr)
            return 1

    agent_id, graine = creer_administrateur(
        Path(arguments.visage), Path(arguments.empreinte), arguments.pseudonyme
    )
    print("Administrateur créé.")
    print(f"agent_id = {agent_id}")
    print(f"graine   = {graine}")
    print()
    print("Connectez-vous dans l'onglet Biométrie avec ces valeurs et les mêmes images,")
    print("puis ouvrez l'onglet Enrôlement.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
