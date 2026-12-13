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
| 409 | pseudonyme ou clé publique déjà enregistré (y compris par un agent suspendu ou révoqué) |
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

## Unicité de la clé publique

Une clé publique Ed25519 appartient à **un seul agent, pour toujours**, même après sa révocation.
Chaque signature (défi F2, captures) doit pouvoir être attribuée sans ambiguïté à une seule personne :
si deux agents partageaient une clé, on ne saurait plus lequel des deux a signé.

- **API** : `POST /agents` vérifie la clé avant l'enrôlement et répond `409`.
- **Base** : contrainte unique sur `agent.cle_publique`. Elle tranche si deux enrôlements
  simultanés envoient la même clé (l'API répond aussi `409`, rien n'est créé).
- **Bases existantes** : au démarrage, `init_db()` ajoute l'index unique `uq_agent_cle_publique`
  s'il manque. Si des doublons existent déjà, le démarrage est refusé avec les pseudonymes
  concernés, pour qu'un administrateur corrige la situation.
- Un agent qui perd sa graine est **révoqué** (F7) puis ré-enrôlé avec une **nouvelle** paire de clés.

## Remise de la graine privée

La graine est la clé privée Ed25519 (32 octets) de l'agent. Elle lui sert à signer le défi à chaque
authentification (F2) ; sans elle, ses captures biométriques ne suffisent pas.

### Procédure

1. La paire de clés est générée **dans le navigateur de l'administrateur** (WebCrypto), en présence de l'agent.
   Le serveur ne reçoit que la clé publique : la graine n'est jamais envoyée, ni stockée en base, ni journalisée.
2. La graine s'affiche **une seule fois** après l'enrôlement. Elle est remise **en main propre**, sur le poste
   d'enrôlement : l'agent la copie dans son propre coffre (gestionnaire de mots de passe ou support chiffré
   qu'il est seul à détenir). Jamais par courriel, messagerie ou papier laissé sur place.
3. L'administrateur ferme ensuite la page et vide le presse-papiers : il ne conserve **aucune copie**.
4. L'agent vérifie immédiatement sa graine en s'authentifiant une première fois (onglet **Biométrie**).
5. En cas de perte ou de fuite : révocation (F7), puis nouvel enrôlement avec une nouvelle paire de clés.
   L'ancienne clé ne peut plus être réutilisée (voir l'unicité ci-dessus).

### Limite : non-répudiation

L'administrateur a vu la graine au moment de l'enrôlement. En théorie, il pourrait donc signer un défi
au nom de l'agent : la signature seule ne prouve pas à 100 % que l'agent a agi.
Ce risque est réduit par la conception :

- une signature ne suffit jamais : F2 exige aussi le visage **et** l'empreinte de l'agent (règle « ET ») ;
- l'enrôlement est journalisé (`ENROLEMENT`, acteur = administrateur) dans le journal chaîné et signé (F6) ;
- la procédure ci-dessus interdit à l'administrateur de garder une copie.

Amélioration pour un déploiement réel : faire générer la paire **sur un support personnel de l'agent**
(carte à puce, clé de sécurité FIDO2, ou son propre poste) qui ne laisse sortir que la clé publique.
L'administrateur ne verrait alors jamais la graine, et la non-répudiation serait complète.

## Premier administrateur

La route exige un administrateur : le tout premier se crée une fois en ligne de commande.

```bash
docker compose exec backend python -m scripts.creer_administrateur
```

Le script affiche `agent_id` et `graine` à utiliser dans l'onglet **Biométrie**, avec les images de démonstration
`/demo/visage.png` et `/demo/empreinte.png`. Il journalise `ENROLEMENT_ADMIN_INITIAL`.

## Tests

- `backend/tests/test_agents.py` : 401, 403 (rôles, portée F8, administrateur révoqué), validations, qualité refusée sans création d'agent, parcours complet (enrôlement → gabarits chiffrés → journal → authentification F2 du nouvel agent), pseudonyme en double, clé publique en double (y compris celle d'un agent révoqué), contrainte unique en base, ajout de l'index sur une ancienne base et refus si elle contient des doublons.
- `frontend/test/enrolement.test.js` : clés Ed25519 générées et vérifiables, la graine ne part jamais vers l'API.
