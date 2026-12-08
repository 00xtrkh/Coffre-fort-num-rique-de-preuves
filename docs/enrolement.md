# F1 — Enrôlement d'un agent (Nissrin)

L'administrateur, authentifié par biométrie (F2), inscrit un nouvel agent :
captures du visage et de l'empreinte, clé publique Ed25519, rôle.

## Parcours

1. L'administrateur ouvre l'onglet **Enrôlement** (réservé au rôle `ADMINISTRATEUR`).
2. Il saisit un **pseudonyme** (jamais le nom réel), le **rôle** et, si besoin, une date de fin d'habilitation.
3. Il fournit **1 à 3 captures** du visage (caméra ou fichier) et **1 à 3 images** d'empreinte.
4. Il clique sur **Générer la paire de clés** : la paire Ed25519 est créée **dans le navigateur** (WebCrypto).
5. **Enrôler l'agent** : seules la clé publique et les captures partent vers l'API.
6. L'écran affiche l'identifiant de l'agent et sa **graine** (clé privée), **une seule fois**, à remettre à l'agent.

## API

### `POST /agents` (multipart/form-data)

En-tête : `Authorization: Bearer <JWT>` d'un `ADMINISTRATEUR` actif, portée `COMPLETE`.

| Champ | Type | Contenu |
| --- | --- | --- |
| `pseudonyme` | texte | 3 à 40 caractères `a-z 0-9 . _ -`, unique |
| `role` | texte | `DEPOSANT`, `ENQUETEUR`, `AUDITEUR` ou `ADMINISTRATEUR` |
| `cle_publique` | texte | clé publique Ed25519 brute (32 octets), base64 URL-safe |
| `visages` | fichier(s) | 1 à 3 images, 5 Mo maximum chacune |
| `empreintes` | fichier(s) | 1 à 3 images, 5 Mo maximum chacune |
| `date_fin_habilitation` | date (facultatif) | `AAAA-MM-JJ`, pas dans le passé |

Réponse `201` : `{ "id", "pseudonyme", "role", "statut": "ACTIF", "date_fin_habilitation" }`.

| Code | Cas |
| --- | --- |
| 400 | pseudonyme, rôle, date, clé publique ou nombre de captures invalide |
| 401 | jeton absent ou invalide |
| 403 | rôle différent d'`ADMINISTRATEUR`, portée `CONSULTATION` (F8), administrateur non actif |
| 409 | pseudonyme ou clé publique déjà enregistré |
| 413 | image de plus de 5 Mo |
| 422 | image illisible ou qualité insuffisante (aucun visage, plusieurs visages, flou, contraste) |

### `GET /agents`

Liste des agents (`id`, `pseudonyme`, `role`, `statut`, `date_fin_habilitation`), réservée à l'`ADMINISTRATEUR`.

## Garanties de sécurité

- **Aucune image brute conservée** : les fichiers sont lus en mémoire, convertis en gabarits puis libérés ; rien n'est écrit sur disque ni en base.
- **Gabarits chiffrés** en AES-256-GCM avec un **IV unique** par gabarit (`securite/chiffrement.py`).
- **Clé privée jamais transmise** : générée dans le navigateur, seule la clé publique est envoyée.
- **Transaction unique** : agent, gabarits et entrée `ENROLEMENT` du journal sont enregistrés ensemble ; en cas d'erreur, rien n'est créé.
- **Journal** : `ENROLEMENT` (acteur = administrateur, ressource = identifiant du nouvel agent).

## Premier administrateur

La route exige un administrateur : le tout premier se crée une fois en ligne de commande.

```bash
docker compose exec backend python -m scripts.creer_administrateur
```

Le script affiche `agent_id` et `graine` à utiliser dans l'onglet **Biométrie**, avec les images de démonstration
`/demo/visage.png` et `/demo/empreinte.png`. Il journalise `ENROLEMENT_ADMIN_INITIAL`.

## Tests

- `backend/tests/test_agents.py` : 401, 403 (rôles, portée F8, administrateur révoqué), validations, qualité refusée sans création d'agent, parcours complet (enrôlement → gabarits chiffrés → journal → authentification F2 du nouvel agent), pseudonyme en double.
- `frontend/test/enrolement.test.js` : clés Ed25519 générées et vérifiables, la graine ne part jamais vers l'API.
