# Coffre-fort-num-rique-de-preuves
Un coffre-fort numérique qui protège les preuves judiciaires et prouve quelle personne réelle a agi, grâce à son visage et à son empreinte digitale.

Projet académique de l’ENSET Mohammedia. Le projet vise à protéger les preuves judiciaires numériques et à tracer les opérations effectuées sur celles-ci.

## Structure du backend

```text
backend/
├── app/
│   ├── main.py         # Application FastAPI et enregistrement des routeurs
│   ├── api/           # Routes HTTP, dont GET /health
│   ├── biometrie/
│   ├── securite/
│   ├── stockage/
│   └── decision/
├── tests/             # Tests Pytest
├── evaluation/        # Espace réservé aux travaux d’évaluation
└── requirements.txt
```

Les quatre modules métier sont réservés aux responsabilités suivantes.

- `biometrie/` accueille l’acquisition, l’extraction des descripteurs, la comparaison 1:1 et le calcul des scores biométriques.
- `securite/` accueille l’authentification cryptographique, les nonces et la protection anti-rejeu, les JWT, le RBAC et le chiffrement.
- `stockage/` accueille l’accès à la base de données, la gestion des preuves, leur contrôle d’intégrité et le journal d’audit chaîné et signé.
- `decision/` accueille la normalisation et la fusion des scores, la décision d’accès et l’orchestration des opérations.

Le [contrat de journalisation](docs/journalisation.md) explique comment utiliser `ecrire_journal()` depuis les modules métier.

## Prérequis

- Python 3.14.6 avec `venv` et `pip`. La commande `py -3.14 --version` doit afficher `Python 3.14.6`.
- Windows PowerShell et le lanceur Python `py` pour les commandes ci-dessous.

## Installation et lancement sous Windows PowerShell

Depuis la racine du dépôt, créez l’environnement virtuel et installez les dépendances.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
```

Pour démarrer le serveur en local, exécutez les commandes suivantes depuis la racine. L’appel à l’interpréteur de `.venv` permet d’utiliser l’environnement sans l’activer.

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- Documentation Swagger [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Vérification de l’API [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

`GET /health` renvoie le statut HTTP `200` et le JSON `{"status":"ok"}`. Cette route vérifie uniquement que l’application FastAPI répond.

## Tests

Depuis le dossier `backend`, lancez le test avec la commande suivante.

```powershell
..\.venv\Scripts\python.exe -m pytest
```

## Versions de référence

| Composant | Version |
| --- | --- |
| Python | 3.14.6 (image officielle `python:3.14.6-slim`) |
| FastAPI | 0.165.1 |
| Uvicorn | 0.55.0 |
| PostgreSQL | 17.12 (image officielle `postgres:17.12-bookworm`) |
| Pytest | 9.2.0 |
| HTTPX | 0.29.0 |
| Docker (client et moteur) | 29.8.1 |
| Docker Compose | 5.5.1 |

Les versions Docker et Compose du tableau sont celles de l’environnement de validation sous Windows.

## Lancement avec Docker

Démarrez Docker Desktop en mode conteneurs Linux. Depuis PowerShell, vérifiez que le moteur et le plugin Compose répondent. Les ports 8000 et 5432 doivent être libres sur la machine hôte.

```powershell
docker version
docker compose version
```

Depuis la racine du dépôt, créez votre configuration locale si elle n’existe pas encore.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Renseignez `POSTGRES_DB`, `POSTGRES_USER` et un mot de passe local distinct de la valeur d’exemple dans `POSTGRES_PASSWORD`. Compose lit le fichier `.env`, que Git ignore, et transmet ces trois valeurs au service `db`. L’image PostgreSQL s’en sert pour initialiser la base et le compte quand le volume est vide. Modifier `.env` par la suite ne change pas les identifiants d’une base déjà initialisée.

Validez la configuration, construisez l’image du backend et démarrez les services en attendant que les deux contrôles de santé réussissent.

```powershell
docker compose config --quiet
docker compose up --build --wait
```

Vérifiez l’état des services, consultez leurs journaux et lancez les tests dans le conteneur backend.

```powershell
docker compose ps
docker compose logs --tail 100 backend db
docker compose exec backend python -m pytest -p no:cacheprovider
```

- Documentation Swagger [http://localhost:8000/docs](http://localhost:8000/docs)
- Vérification de FastAPI [http://localhost:8000/health](http://localhost:8000/health)

`GET /health` vérifie uniquement que FastAPI répond. Compose attend que PostgreSQL accepte les connexions TCP avant de démarrer le backend. L’accès applicatif aux données sera intégré à une étape ultérieure.

### Connexion à PostgreSQL

| Paramètre | Valeur |
| --- | --- |
| Hôte depuis le conteneur backend | `db` sur le réseau Compose |
| Hôte depuis Windows (pgAdmin, DBeaver) | `localhost` ou `127.0.0.1` |
| Port | `5432` |
| Base de données | Valeur de `POSTGRES_DB` dans `.env` |
| Utilisateur | Valeur de `POSTGRES_USER` dans `.env` |
| Mot de passe | Valeur locale de `POSTGRES_PASSWORD` dans `.env` |

Le volume nommé `postgres_data` est monté sur `/var/lib/postgresql/data` dans le conteneur PostgreSQL.

### Arrêt des services

```powershell
docker compose down
```

`docker compose down` arrête et retire les conteneurs et le réseau du projet, tout en conservant le volume PostgreSQL. **`docker compose down -v` supprime aussi les volumes du projet et peut entraîner la perte des données PostgreSQL.**
