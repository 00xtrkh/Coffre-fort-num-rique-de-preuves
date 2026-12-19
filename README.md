# Coffre-fort-num-rique-de-preuves

## Hardening branch

The separate branch `hardening/app-readiness` adds case-scoped evidence access, HttpOnly sessions, non-exportable browser key storage, demo isolation, bounded multipart handling and a Let's Encrypt/Caddy HTTPS overlay. See `HARDENING.md` before deployment. This branch still requires approved retention and governance/legal inputs and is not CNDP-certified.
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
La conception et l'exploitation de F6 sont détaillées dans [`docs/audit_f6.md`](docs/audit_f6.md).

## Prérequis

- Python 3.14.6 avec `venv` et `pip`. La commande `py -3.14 --version` doit afficher `Python 3.14.6`.
- Windows PowerShell et le lanceur Python `py` pour les commandes ci-dessous.

## Installation et lancement sous Windows PowerShell

Depuis la racine du dépôt, créez l’environnement virtuel et installez les dépendances.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
```

L'empreinte est comparée par SourceAFIS (bibliothèque Java). Installez Java 17 ou plus récent
(par exemple Eclipse Temurin 21, en cochant « Set JAVA_HOME »), puis téléchargez les bibliothèques :

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe scripts\installer_sourceafis.py
Set-Location ..
```

Les 14 fichiers `.jar` sont placés dans `backend\lib\sourceafis\` (ignoré par Git). Détails : [`docs/sourceafis.md`](docs/sourceafis.md).
Avec Docker, rien à faire : l'image installe Java et SourceAFIS.

Pour démarrer le serveur en local, exécutez les commandes suivantes depuis la racine. L’appel à l’interpréteur de `.venv` permet d’utiliser l’environnement sans l’activer.

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- Documentation Swagger [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Vérification de l’API [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

`GET /health` renvoie le statut HTTP `200` et le JSON `{"status":"ok"}`. Si `FACE_LIVENESS_ENABLED=false`, la réponse ajoute un champ `avertissement` pour signaler que le contrôle du vivant est désactivé (configuration de démonstration). Cette route vérifie uniquement que l’application FastAPI répond.

## Tests

Depuis le dossier `backend`, lancez le test avec la commande suivante.

```powershell
..\.venv\Scripts\python.exe -m pytest
```

Les tests et le build du frontend s’exécutent depuis `frontend` (Node 24) ; la CI les lance aussi.

```bash
cd frontend
npm ci
npm test
npm run build
```

## Interface F2 (React + Vite)

L’écran d’authentification F2 se trouve dans `frontend/`. Il permet d’obtenir un défi, de capturer un visage (caméra ou fichier) et une empreinte, de signer le nonce avec la clé Ed25519 de l’agent via WebCrypto, puis d’afficher le JWT. La signature WebCrypto Ed25519 exige `localhost` ou HTTPS.

P3 ajoute une vérification passive du vivant du visage par MiniFASNet-V2 (ONNX, CPU) avant ArcFace. Le modèle analyse la capture signée et distingue une présentation réelle des attaques. Il est complémentaire à la reconnaissance faciale et ne constitue pas une garantie contre toutes les attaques. Son seuil initial et ses limites sont décrits dans [`docs/detection_vivant.md`](docs/detection_vivant.md).

La session JWT est conservée dans `sessionStorage` pour survivre à un rechargement du même onglet ; elle est effacée à la déconnexion, à l’expiration ou si sa structure est invalide ou incohérente. La navigation n’affiche que les écrans autorisés par le rôle et la portée : **Enrôlement** pour un `ADMINISTRATEUR` en portée `COMPLETE`, **Preuves** pour `DEPOSANT`/`ENQUETEUR` (portée `COMPLETE` ou `CONSULTATION`), **Transfert et export** pour une portée `COMPLETE`, **Vérification audit** pour `AUDITEUR`/`ADMINISTRATEUR` en portée `COMPLETE`. Le bouton **Se déconnecter** efface la session ; sur un poste partagé, déconnectez-vous ou fermez l’onglet.

En développement, démarrez le backend sur le port 8000 puis le frontend.

```bash
cd frontend
npm install
npm run dev
```

Ouvrez [http://localhost:5173](http://localhost:5173) : Vite redirige `/auth`, `/health` et `/preuves` vers `http://127.0.0.1:8000`.

## Dépôt et consultation des preuves (F3/F4)

Après connexion biométrique, ouvrez l’onglet **Preuves**. Un agent `DEPOSANT` en portée `COMPLETE` peut déposer un ou plusieurs fichiers JPG, PNG ou PDF, ou sélectionner un dossier; chaque fichier est transmis séparément (5 Mio maximum par fichier). Le reçu affiche le SHA-256 calculé au dépôt.

Les rôles `DEPOSANT` et `ENQUETEUR` peuvent afficher la liste et consulter une preuve. Le serveur la déchiffre et compare son SHA-256 avant de la télécharger. Une différence bloque le téléchargement, inscrit `ALERTE_INTEGRITE` au journal et marque la preuve `SUSPECTE`. Une session F8 de portée `CONSULTATION` peut consulter, mais pas déposer.

Les tests de ces parcours sont dans `backend/tests/test_preuves.py` et `frontend/test/preuvesApi.test.js`. Les limites de conservation et de valeur probante sont décrites dans [`docs/rapport_aya.md`](docs/rapport_aya.md).

Avec Docker Compose, le service `frontend` est construit avec Vite puis servi par Nginx sur le port 5173, et proxifie les routes API vers le backend.

```bash
docker compose up --build --wait
```

Créez un agent de démonstration puis utilisez l’`agent_id` et la graine affichés avec les images `visage.png` / `empreinte.png` proposées par l’interface. Ces deux images sont de vrais échantillons issus des jeux de données LFW et SOCOFing (voir [`frontend/DATASETS.md`](frontend/DATASETS.md)).

```bash
docker compose exec backend python -m scripts.creer_agent_demo
```

Le premier appel au visage télécharge le modèle InsightFace `buffalo_l` (~300 Mo) dans `INSIGHTFACE_ROOT` (volume `insightface_models`). Pour le pré-télécharger :

```bash
docker compose exec backend python -m scripts.telecharger_modele_visage
```

Hors Docker, installez la biométrie après les dépendances (`pip install -r backend/requirements.txt`) puis `pip install --no-deps "insightface==2.1"` (OpenCV headless évite la dépendance libGL).

Ouvrez [http://localhost:5173](http://localhost:5173).

## Méthode alternative non biométrique (F8)

Si le capteur biométrique est indisponible, un **second agent authentifié par biométrie** valide la demande, puis l’agent demandeur fournit **mot de passe (Argon2id) + code TOTP + signature Ed25519 du nonce**. Il reçoit un JWT court de portée `CONSULTATION` : la consultation est autorisée, le dépôt, l’export et le transfert sont refusés (`403`).

Routes exposées :

- `POST /auth/alternatif/demande`
- `POST /auth/alternatif/{demande_id}/valider` (JWT biométrique du second agent)
- `POST /auth/alternatif/verifier`

L’onglet **Mode dégradé (F8)** du frontend suit ces trois étapes. Lorsque la vérification échoue après l’envoi de la requête, l’écran efface le défi courant et invite à en obtenir un nouveau : le serveur a pu consommer le nonce, et le pas TOTP associé. Le script de démonstration configure aussi un mot de passe et un secret TOTP et affiche l’URI otpauth :

```bash
docker compose exec backend python -m scripts.creer_agent_demo
```

Pour configurer un agent existant :

```bash
docker compose exec backend python -m scripts.configurer_acces_alternatif --agent-id <uuid> --mot-de-passe "mon-mot-de-passe"
```

Paramètres : `AUTH_ALTERNE_TTL_DEMANDE` (600 s), `AUTH_ALTERNE_DUREE_JETON` (120 s) et `AUTH_ALTERNE_QUOTA` (1 session par demande).

Les secrets TOTP sont chiffrés avec `ALTERNATIVE_MASTER_KEY` (distincte des clés des preuves et des gabarits) et liés à l’agent par données associées (AAD). Chaque code TOTP est à usage unique par agent : le backend mémorise le dernier pas de 30 s accepté (`acces_alternatif.dernier_pas_totp`, colonne ajoutée automatiquement par `init_db()` sur une base existante) et refuse le rejeu d’un même code même avec un nouveau défi. La fenêtre de tolérance reste de ±1 pas (30 s) pour absorber une dérive d’horloge.

Les routes sensibles (F1 à F5 et F8) appliquent une limitation de débit en mémoire, par adresse cliente (`X-Real-IP` derrière Nginx) et par identifiant d’agent selon la route. Les seuils se règlent avec `RATE_LIMIT_<PORTEE>_MAX` et `RATE_LIMIT_<PORTEE>_FENETRE` (secondes ; une valeur `MAX` nulle ou négative désactive la limite) ; un dépassement renvoie `429` avec l’en-tête `Retry-After`. Le limiteur suppose un seul processus backend, comme dans Compose.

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

Démarrez Docker Desktop en mode conteneurs Linux. Depuis PowerShell, vérifiez que le moteur et le plugin Compose répondent. Les ports 5173, 8000 et 5432 doivent être libres sur la machine hôte.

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

Le backend et le worker valident les clés au démarrage et refusent une configuration incomplète ou réutilisée :

- **Chiffrement** : `PROOF_MASTER_KEY` (preuves), `BIOMETRIC_MASTER_KEY` (gabarits) et `ALTERNATIVE_MASTER_KEY` (secrets TOTP F8) sont trois clés AES-256 distinctes de 32 octets en base64 URL-safe. `JWT_SECRET` doit compter au moins 32 caractères.
- **Journal et ancrage** : `JOURNAL_SIGNING_KEY` et `JOURNAL_ANCHOR_SIGNING_KEY` sont deux graines Ed25519 différentes. Générez chacune séparément (`py -3.14 -c "import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`) et placez-les dans `.env` avec leurs identifiants `JOURNAL_SIGNING_KEY_ID` et `JOURNAL_ANCHOR_SIGNING_KEY_ID`.
- **Clés publiques de vérification** : `JOURNAL_VERIFYING_KEY` et `JOURNAL_ANCHOR_VERIFYING_KEY` sont les clés publiques Ed25519 (32 octets base64 URL-safe) correspondant aux deux graines. Dérivez-les depuis `.env` avec la commande indiquée dans `.env.example`, ou par exemple pour le journal :

```powershell
.\.venv\Scripts\python.exe -c "import base64, os; from dotenv import load_dotenv; from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as K; from cryptography.hazmat.primitives import serialization as S; load_dotenv(); k=K.from_private_bytes(base64.urlsafe_b64decode(os.environ['JOURNAL_SIGNING_KEY'])); print(base64.urlsafe_b64encode(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode())"
```

  Remplacez `JOURNAL_SIGNING_KEY` par `JOURNAL_ANCHOR_SIGNING_KEY` pour la clé publique d’ancrage. Pour une rotation, utilisez les registres JSON `JOURNAL_VERIFYING_KEYS` et `JOURNAL_ANCHOR_VERIFYING_KEYS` et conservez les anciennes clés publiques.

Le service `backend` monte le volume `audit_anchors` en lecture seule et Compose neutralise sa variable `JOURNAL_ANCHOR_SIGNING_KEY` : il vérifie les ancrages avec les clés publiques sans détenir la clé privée d’ancrage. Le worker `audit-anchor-worker` ne reçoit que les identifiants PostgreSQL, la clé privée d’ancrage, les clés publiques de vérification du journal et les réglages d’ancrage ; il ne reçoit ni `JWT_SECRET`, ni clés AES, ni clé privée du journal. Pour une base créée avant F6, suivez d'abord l'aperçu et la migration non destructive de [docs/journalisation.md](docs/journalisation.md).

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

Le worker `audit-anchor-worker` écrit périodiquement sur le volume distinct `audit_anchors`. Consultez son état avec `docker compose ps audit-anchor-worker`; déclenchez un point manuel avec `docker compose exec backend python -m scripts.ancrer_journal`.

`GET /health` vérifie uniquement que FastAPI répond (avec un éventuel champ `avertissement` si `FACE_LIVENESS_ENABLED=false`). Compose attend que PostgreSQL accepte les connexions TCP avant de démarrer le backend; les opérations F2 à F6 utilisent ce PostgreSQL.

### Connexion à PostgreSQL

| Paramètre | Valeur |
| --- | --- |
| Hôte depuis le conteneur backend | `db` sur le réseau Compose |
| Hôte depuis Windows (pgAdmin, DBeaver) | `localhost` ou `127.0.0.1` |
| Port | `5432` |
| Base de données | Valeur de `POSTGRES_DB` dans `.env` |
| Utilisateur | Valeur de `POSTGRES_USER` dans `.env` |
| Mot de passe | Valeur locale de `POSTGRES_PASSWORD` dans `.env` |

Le volume nommé `postgres_data` est monté sur `/var/lib/postgresql/data` dans le conteneur PostgreSQL. Les ancrages F6 sont conservés séparément dans `audit_anchors`; les deux volumes restent toutefois sur le même hôte Docker et ne constituent pas un stockage WORM distant.

### Arrêt des services

```powershell
docker compose down
```

`docker compose down` arrête et retire les conteneurs et le réseau du projet, tout en conservant le volume PostgreSQL. **`docker compose down -v` supprime aussi les volumes du projet et peut entraîner la perte des données PostgreSQL.**
