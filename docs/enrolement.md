# F1 — Enrôlement d'un agent (Nissrin)

L'administrateur, authentifié par biométrie (F2), inscrit un nouvel agent :
captures du visage et de l'empreinte, clé publique Ed25519, rôle.

La paire de clés Ed25519 est générée **par l'agent sur son propre poste**, dans
l'onglet **Portail agent**. La graine privée ne quitte jamais le navigateur de
l'agent ; l'administrateur ne reçoit que la clé publique.

## Parcours

1. Sur son propre poste, l'agent ouvre l'onglet **Portail agent** et clique sur
   **Générer ma paire**. La paire Ed25519 est créée dans son navigateur
   (WebCrypto). Il conserve aussitôt la **graine** affichée dans son gestionnaire
   de mots de passe ou son coffre chiffré personnel, puis transmet uniquement la
   **clé publique** à l'administrateur.
2. L'administrateur ouvre l'onglet **Enrôlement** (réservé au rôle
   `ADMINISTRATEUR`).
3. Il saisit un **pseudonyme** (jamais le nom réel), le **rôle** et, si besoin,
   une date de fin d'habilitation.
4. Il fournit **1 à 3 captures** du visage (caméra ou fichier) et **1 à 3
   images** d'empreinte de l'agent.
5. Il colle la **clé publique** transmise par l'agent, ou l'importe depuis un
   fichier texte. Il ne saisit ni ne voit jamais la graine privée.
6. Il clique sur **Enrôler l'agent** : seules la clé publique et les captures
   partent vers l'API.
7. L'écran affiche l'identifiant de l'agent à lui remettre. L'agent vérifie
   immédiatement sa graine en s'authentifiant une première fois dans l'onglet
   **Biométrie**.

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
- **Gabarits chiffrés** en AES-256-GCM avec un **IV unique** par gabarit et des données associées (AAD) liant le gabarit à l'agent et à sa modalité (`securite/chiffrement.py`). La clé `BIOMETRIC_MASTER_KEY` est dédiée aux gabarits et distincte des clés des preuves et de la méthode alternative.
- **Clé privée jamais transmise** : la paire Ed25519 est générée dans le navigateur de l'agent, sur son propre poste. Seule la clé publique est communiquée à l'administrateur puis envoyée à l'API ; la graine n'est ni affichée à l'administrateur, ni envoyée au serveur, ni stockée en base, ni journalisée.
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
- Un agent qui perd sa graine ou la voit compromise est **révoqué** (F7) puis ré-enrôlé avec une **nouvelle** paire de clés.

## Remise de la graine privée

La graine est la clé privée Ed25519 (32 octets) de l'agent. Elle lui sert à signer le défi à chaque
authentification (F2) ; sans elle, ses captures biométriques ne suffisent pas.

### Procédure

1. La paire de clés est générée **dans le navigateur de l'agent**, sur son propre poste, via
   l'onglet **Portail agent** (WebCrypto). Le serveur et l'administrateur ne reçoivent que la clé
   publique : la graine n'est jamais envoyée, ni affichée à l'administrateur, ni stockée en base, ni
   journalisée.
2. L'agent copie immédiatement la graine dans son propre coffre (gestionnaire de mots de passe ou
   support chiffré qu'il est seul à détenir). Jamais par courriel, messagerie ou papier laissé sur
   place, et jamais vers l'administrateur.
3. L'agent transmet uniquement la clé publique (copier-coller ou fichier texte) à l'administrateur,
   qui l'utilise dans l'onglet **Enrôlement**.
4. L'administrateur communique à l'agent l'**identifiant** de l'agent créé. L'agent vérifie
   immédiatement sa graine en s'authentifiant une première fois (onglet **Biométrie**).
5. En cas de perte ou de fuite : révocation (F7), puis nouvel enrôlement avec une nouvelle paire de
   clés. L'ancienne clé ne peut plus être réutilisée (voir l'unicité ci-dessus).

### Limite : non-répudiation

L'administrateur ne voit jamais la graine : il ne peut donc pas signer un défi au nom de l'agent.
La signature et les facteurs biométriques (visage **et** empreinte, règle « ET ») sont ainsi
attribuables à l'agent, et l'enrôlement est journalisé (`ENROLEMENT`, acteur = administrateur) dans
le journal chaîné et signé (F6).

La garantie reste toutefois conditionnée à la sécurité du poste et du stockage de l'agent :
quiconque lit sa graine et accède à ses facteurs biométriques pourrait signer à sa place.
Pour un déploiement réel, faites générer et conserver la paire **sur un support personnel de
l'agent** (carte à puce, clé de sécurité FIDO2 ou poste dédié) qui ne laisse sortir que la clé
publique et empêche l'export de la graine.

## Premier administrateur

La route exige un administrateur : le tout premier se crée une fois en ligne de commande.

```bash
docker compose exec backend python -m scripts.creer_administrateur
```

Le script génère une paire Ed25519 côté serveur pour cet amorçage, enregistre les gabarits des deux
images de démonstration (`visage.png` et `empreinte.png`, montées dans `/app/demo`) et affiche
`agent_id` et `graine` à utiliser dans l'onglet **Biométrie** avec ces images (`/demo/visage.png` et
`/demo/empreinte.png` dans l'interface). Il journalise `ENROLEMENT_ADMIN_INITIAL`.

## Tests

- `backend/tests/test_agents.py` : 401, 403 (rôles, portée F8, administrateur révoqué), validations, qualité refusée sans création d'agent, parcours complet (enrôlement → gabarits chiffrés → journal → authentification F2 du nouvel agent), pseudonyme en double, clé publique en double (y compris celle d'un agent révoqué), contrainte unique en base, ajout de l'index sur une ancienne base et refus si elle contient des doublons.
- `backend/tests/test_chiffrement_aad.py` : liaison AAD des gabarits à l'agent et à la modalité, compatibilité de lecture des gabarits historiques.
- `frontend/test/enrolement.test.js` : la paire Ed25519 générée produit une clé publique et une graine de 32 octets vérifiables, et l'enrôlement envoie le JWT, la clé publique et les captures, jamais la graine.
