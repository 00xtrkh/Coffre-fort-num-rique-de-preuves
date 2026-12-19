"""Configure la méthode alternative (F8) d'un agent existant.

    docker compose exec backend python -m scripts.configurer_acces_alternatif \\
        --agent-id <uuid> --mot-de-passe "mon-mot-de-passe"

Un secret TOTP est généré (ou fourni) et affiché sous forme d'URI otpauth.
À réserver à la démonstration : ne pas journaliser ni committer ces secrets.
"""

import argparse
import os
import sys

os.environ.setdefault("DB_HOST", "127.0.0.1")
os.environ.setdefault("DB_PORT", "5432")

from app.securite.chiffrement import chiffrer_secret
from app.securite.mot_de_passe import hacher
from app.securite.totp import code_actuel, generer_secret, uri_provisionnement
from app.stockage.database import AccesAlternatif, Agent, SessionLocal, init_db


def configurer(
    agent_id: str, mot_de_passe: str, secret: str | None = None
) -> tuple[Agent, str, str]:
    init_db()
    with SessionLocal() as db:
        agent = db.get(Agent, agent_id)
        if agent is None:
            raise ValueError(f"Agent introuvable : {agent_id}")

        secret = secret or generer_secret()
        chiffre, iv = chiffrer_secret(secret.encode(), agent.id)
        acces = db.get(AccesAlternatif, agent.id)
        if acces is None:
            acces = AccesAlternatif(
                agent_id=agent.id,
                mot_de_passe_hash=hacher(mot_de_passe),
                totp_secret_chiffre=chiffre,
                iv=iv,
                actif=True,
            )
            db.add(acces)
        else:
            acces.mot_de_passe_hash = hacher(mot_de_passe)
            acces.totp_secret_chiffre = chiffre
            acces.iv = iv
            acces.actif = True
            acces.dernier_pas_totp = None
        db.commit()
        db.refresh(agent)
        return agent, mot_de_passe, secret


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__)
    analyseur.add_argument("--agent-id", required=True)
    analyseur.add_argument(
        "--mot-de-passe",
        default=os.getenv("DEMO_PASSWORD") or None,
        help="Secret fourni par l'opérateur (aucune valeur de démonstration par défaut).",
    )
    analyseur.add_argument("--secret", default=None)
    arguments = analyseur.parse_args()
    if not arguments.mot_de_passe or len(arguments.mot_de_passe) < 16:
        print("Fournir --mot-de-passe d'au moins 16 caractères.", file=sys.stderr)
        return 2

    try:
        agent, mot_de_passe, secret = configurer(
            arguments.agent_id, arguments.mot_de_passe, arguments.secret
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print("Méthode alternative configurée (démonstration).")
    print(f"agent_id     = {agent.id}")
    print(f"mot_de_passe = {mot_de_passe}")
    print(f"totp_secret  = {secret}")
    print(f"otpauth      = {uri_provisionnement(secret, agent.pseudonyme)}")
    print(f"code_actuel  = {code_actuel(secret)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
