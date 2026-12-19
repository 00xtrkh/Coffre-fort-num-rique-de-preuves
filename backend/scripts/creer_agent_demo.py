"""Crée un agent de démonstration pour l'interface F2 (``/ui``).

À exécuter dans le conteneur backend pour écrire dans le même PostgreSQL que l'API :

    docker compose exec backend python -m scripts.creer_agent_demo

Les deux images par défaut sont servies par l'interface et peuvent être
réutilisées telles quelles pour un résultat biométrique déterministe.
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
from sqlalchemy import delete, select

from app.biometrie.descripteurs import (
    creer_gabarit_empreinte,
    creer_gabarit_visage,
)
from app.securite.chiffrement import chiffrer_gabarit, chiffrer_secret
from app.securite.mot_de_passe import hacher
from app.securite.totp import code_actuel, generer_secret, uri_provisionnement
from app.stockage.database import (
    AccesAlternatif,
    Agent,
    GabaritBiometrique,
    Role,
    SessionLocal,
    init_db,
)
from app.stockage.journal_service import journaliser

RACINE = Path(__file__).resolve().parents[1]


def _dossier_demo() -> Path:
    """Localise les images démo (conteneur, monorepo ou ancien emplacement)."""

    configure = os.getenv("DEMO_DIR")
    if configure:
        return Path(configure)
    candidats = (
        Path("/app/demo"),
        RACINE.parent / "frontend" / "public" / "demo",
        RACINE / "app" / "static" / "demo",
    )
    for candidat in candidats:
        if candidat.is_dir():
            return candidat
    return candidats[-1]


DEMO = _dossier_demo()

MODALITES = (
    ("VISAGE", creer_gabarit_visage),
    ("EMPREINTE", creer_gabarit_empreinte),
)


def _role_deposant(db) -> Role:
    role = db.execute(select(Role).where(Role.nom == "DEPOSANT")).scalar_one_or_none()
    if role is None:
        role = Role(id=1, nom="DEPOSANT")
        db.add(role)
        db.commit()
    return role


def creer_agent(
    visage: Path, empreinte: Path, mot_de_passe: str
) -> tuple[Agent, bytes, str, str]:
    init_db()
    with SessionLocal() as db:
        role = _role_deposant(db)
        cle = Ed25519PrivateKey.generate()
        publique = cle.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

        agent = db.execute(
            select(Agent).where(Agent.pseudonyme == "demo-f2")
        ).scalar_one_or_none()
        if agent is None:
            agent = Agent(
                id=str(uuid.uuid4()),
                pseudonyme="demo-f2",
                role_id=role.id,
                statut="EN_ENROLEMENT",
                cle_publique=publique,
            )
            db.add(agent)
            db.flush()
        else:
            agent.role_id = role.id
            agent.statut = "EN_ENROLEMENT"
            agent.cle_publique = publique
            agent.echecs_consecutifs = 0
            agent.verrouille_jusqua = None
            db.execute(
                delete(GabaritBiometrique).where(
                    GabaritBiometrique.agent_id == agent.id
                )
            )

        contenus = {"VISAGE": visage.read_bytes(), "EMPREINTE": empreinte.read_bytes()}
        for modalite, creer_gabarit in MODALITES:
            chiffre, iv = chiffrer_gabarit(
                creer_gabarit(contenus[modalite]), agent.id, modalite
            )
            db.add(
                GabaritBiometrique(
                    id=str(uuid.uuid4()),
                    agent_id=agent.id,
                    modalite=modalite,
                    gabarit_chiffre=chiffre,
                    iv=iv,
                )
            )
        # Méthode alternative F8 : mot de passe Argon2id + secret TOTP chiffré.
        secret_totp = generer_secret()
        secret_chiffre, iv_secret = chiffrer_secret(
            secret_totp.encode(), agent.id
        )
        acces = db.get(AccesAlternatif, agent.id)
        if acces is None:
            acces = AccesAlternatif(
                agent_id=agent.id,
                mot_de_passe_hash=hacher(mot_de_passe),
                totp_secret_chiffre=secret_chiffre,
                iv=iv_secret,
                actif=True,
            )
            db.add(acces)
        else:
            acces.mot_de_passe_hash = hacher(mot_de_passe)
            acces.totp_secret_chiffre = secret_chiffre
            acces.iv = iv_secret
            acces.actif = True
            acces.dernier_pas_totp = None
        agent.statut = "ACTIF"
        journaliser(db, agent, "ENROLEMENT", agent.id, commit=False)
        db.commit()
        db.refresh(agent)

        graine = cle.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        return agent, graine, mot_de_passe, secret_totp


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__)
    analyseur.add_argument("visage", nargs="?", default=str(DEMO / "visage.png"))
    analyseur.add_argument("empreinte", nargs="?", default=str(DEMO / "empreinte.png"))
    analyseur.add_argument("--mot-de-passe", default=os.getenv("DEMO_PASSWORD") or None)
    arguments = analyseur.parse_args()
    if os.getenv("APP_ENV", "development").lower() == "production":
        print("Le script de démonstration est interdit en profil production.", file=sys.stderr)
        return 2
    if not arguments.mot_de_passe or len(arguments.mot_de_passe) < 16:
        print("Fournir --mot-de-passe (au moins 16 caractères); aucune valeur par défaut n'est autorisée.", file=sys.stderr)
        return 2

    visage = Path(arguments.visage)
    empreinte = Path(arguments.empreinte)
    for chemin in (visage, empreinte):
        if not chemin.exists():
            print(f"Image introuvable : {chemin}", file=sys.stderr)
            return 1

    agent, graine, mot_de_passe, secret_totp = creer_agent(
        visage, empreinte, arguments.mot_de_passe
    )
    print("Agent de démonstration prêt.")
    print(f"agent_id     = {agent.id}")
    print(f"graine       = {base64.urlsafe_b64encode(graine).decode()}")
    print(f"visage       = {visage}")
    print(f"empreinte    = {empreinte}")
    print()
    print("Méthode alternative (démo uniquement) :")
    print(f"mot_de_passe = {mot_de_passe}")
    print(f"totp_secret  = {secret_totp}")
    print(f"otpauth      = {uri_provisionnement(secret_totp, agent.pseudonyme)}")
    print(f"code_actuel  = {code_actuel(secret_totp)}")
    print()
    print("Ouvrez http://localhost:5173 puis utilisez ces valeurs et ces images.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
