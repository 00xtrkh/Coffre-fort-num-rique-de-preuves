# F7 — Suspension, réactivation et révocation d'un agent (Nissrin)

L'administrateur peut retirer un agent du système, temporairement (suspension)
ou définitivement (révocation), depuis l'onglet **Enrôlement**, tableau « Agents ».

## Cycle de vie

```
EN_ENROLEMENT → ACTIF ⇄ SUSPENDU
                  ↓        ↓
                REVOQUE (définitif)
```

| Action | Avant | Après | Gabarits | Clé publique | Accès F8 | Journal |
| --- | --- | --- | --- | --- | --- | --- |
| Suspension | ACTIF | SUSPENDU | conservés | conservée, refusée tant que suspendu | refusé (statut) | `SUSPENSION` |
| Réactivation | SUSPENDU | ACTIF | conservés | de nouveau acceptée | de nouveau possible | `REACTIVATION` |
| Révocation | ACTIF ou SUSPENDU | REVOQUE | **supprimés** | **révoquée** : plus jamais acceptée, conservée pour l'archive | désactivé | `REVOCATION` |

## API

Toutes les routes exigent un `ADMINISTRATEUR` actif (JWT, portée `COMPLETE`).

| Route | Réponse |
| --- | --- |
| `POST /agents/{id}/suspension` | `200` agent `SUSPENDU` |
| `POST /agents/{id}/reactivation` | `200` agent `ACTIF` |
| `POST /agents/{id}/revocation` | `200` agent `REVOQUE` + `preuves_a_reaffecter` (identifiants des preuves qu'il détient) |

| Code | Cas |
| --- | --- |
| 400 | l'administrateur vise son propre compte |
| 401 | jeton absent ou invalide |
| 403 | rôle différent d'`ADMINISTRATEUR`, ou administrateur lui-même inactif |
| 404 | agent introuvable |
| 409 | transition impossible (déjà suspendu, déjà révoqué, réactivation d'un agent non suspendu…) |

## Invalidation immédiate des sessions

Un JWT reste valide jusqu'à son expiration. Pour qu'une suspension ou une révocation
prenne effet **immédiatement**, le contrôle commun `exiger_role` (`securite/rbac.py`)
vérifie désormais, à chaque requête, que l'agent du jeton existe, est `ACTIF`, a
toujours le même rôle et une habilitation non expirée. Sinon : `403 Agent inactif ou
session révoquée`. Cela protège toutes les routes (F3/F4, F5, F1/F7), pas seulement
celles qui contrôlaient déjà la base.

Les défis F2 en cours de l'agent sont aussi supprimés, et `POST /auth/defi` le refuse.

## Ce qui est conservé

- La ligne `agent` (pseudonyme, rôle, clé publique) : l'historique reste lisible et vérifiable.
- Toutes ses entrées du journal d'audit : rien n'est effacé ni modifié.

## Preuves détenues

La révocation renvoie la liste des preuves dont l'agent est le détenteur actuel.
Elles doivent être réaffectées par un transfert à double validation (F5).
Limite actuelle : F5 n'autorise que le détenteur à demander un transfert ; un
transfert initié par un administrateur pour un agent révoqué reste à ajouter.

## Tests

- `backend/tests/test_revocation.py` : routes réservées à l'administrateur, 404, auto-révocation refusée,
  suspension → ancien jeton refusé → réactivation, révocation complète (jeton refusé, authentification
  impossible, gabarits supprimés, F8 désactivé, pseudonyme conservé, journal), révocation définitive,
  parcours complet (enrôlement → connexion F2 → révocation → requête suivante rejetée).
- `frontend/test/enrolement.test.js` : appels F7 et remontée des erreurs.
