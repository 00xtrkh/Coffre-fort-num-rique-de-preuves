# Journalisation commune

`ecrire_journal()` permet aux modules métier de transmettre un événement d’audit à un dépôt fourni par l’appelant. Elle valide les paramètres, génère l’horodatage UTC côté backend et renvoie l’événement enregistré tel que le dépôt le lui retourne.

## Import et signature

```python
from app.stockage.journal import ecrire_journal
```

```python
def ecrire_journal(
    agent_id: UUID | None,
    action: str,
    ressource_id: str | None = None,
    *,
    repository: DepotJournal,
) -> EvenementJournal:
    ...
```

`EvenementJournal` est une dataclass immuable. Ses champs sont les suivants.

| Champ | Format |
| --- | --- |
| `agent_id` | Objet `UUID` de l’agent qui a effectué l’action. Utiliser `None` lorsque l’agent est inconnu, par exemple lors d’un refus d’authentification. |
| `action` | Chaîne obligatoire de 1 à 50 caractères, conforme à la convention ci-dessous. |
| `ressource_id` | Identifiant interne de la ressource, sous forme de chaîne de 64 caractères maximum. Utiliser `None` ou omettre l’argument si aucune ressource n’est associée. |
| `horodatage` | Objet `datetime` avec fuseau UTC, généré par le backend au moment de l’appel. |

## Actions

Une action commence par une lettre majuscule ASCII. Elle utilise des majuscules, éventuellement des chiffres, et des underscores simples entre groupes. Cette convention permet d’ajouter de nouveaux noms d’action sans modifier le module.

| Domaine | Actions prévues |
| --- | --- |
| Cycle de vie des agents | `ENROLEMENT`, `REVOCATION`, `SUSPENSION` |
| Authentification | `AUTH_OK`, `AUTH_REFUS`, `AUTH_REJEU`, `ACCES_ALTERNATIF_OK` |
| Preuves et intégrité | `DEPOT_PREUVE`, `CONSULTATION`, `ALERTE_INTEGRITE` |
| Demandes et circulation des preuves | `DEMANDE`, `TRANSFERT`, `EXPORT` |
| Audit | `AUDIT_VERIFICATION` |

## Exemples pour l’équipe

Dans ces exemples, le code métier dispose déjà de l’objet `repository` et des identifiants nécessaires. `agent_id` représente l’agent qui a effectué l’action. `preuve_id` est une référence interne sous forme de chaîne.

```python
from app.stockage.journal import ecrire_journal

# Nissrin, après un enrôlement réalisé par un agent.
ecrire_journal(agent_id, "ENROLEMENT", repository=repository)

# Aya, après le dépôt d’une preuve.
ecrire_journal(agent_id, "DEPOT_PREUVE", preuve_id, repository=repository)

# Tarik, après un refus d’authentification sans agent identifié.
ecrire_journal(None, "AUTH_REFUS", repository=repository)

# Ayoub, après un transfert autorisé.
ecrire_journal(agent_id, "TRANSFERT", preuve_id, repository=repository)
```

## Dépôt et erreurs

`repository` est un argument nommé obligatoire. Tout objet qui respecte le protocole structurel `DepotJournal` peut servir de dépôt. Sa méthode `ajouter(evenement)` enregistre l’événement et retourne une instance d’`EvenementJournal` représentant le résultat.

La fonction lève `TypeError` pour un paramètre de type incorrect et `ValueError` pour une longueur ou un format d’action invalide. Dans ces cas, le dépôt n’est pas appelé. Si le dépôt lève une exception, celle-ci est propagée à l’appelant. Une opération qui exige un événement d’audit doit traiter cet échec selon la politique métier avant de signaler sa réussite.

Le dépôt en mémoire est réservé aux tests. **La journalisation persistante et sécurisée n’est pas encore opérationnelle.**

## Données sensibles

Utiliser des noms d’action et des références internes opaques dans les champs du journal. L’appelant doit exclure les mots de passe, les clés privées, les tokens JWT, les images et gabarits biométriques, le contenu des preuves et tout autre secret. La validation vérifie les types, les longueurs et le format du nom d’action. L’appelant reste responsable de la nature des valeurs transmises.

## Intégration PostgreSQL et suite de F6

L’intégration dépend du modèle SQLAlchemy et de la table `journal_audit`, à définir avec Aya. Le schéma prévoit une clé primaire `id` de type `BIGINT`, `agent_id` de type `UUID` nullable avec clé étrangère, `action` en `VARCHAR(50)`, `ressource_id` en `VARCHAR(64)`, `horodatage` en `TIMESTAMPTZ`, `hash_precedent` et `hash_entree` en `CHAR(64)`, ainsi que `signature` en `BYTEA`.

Les étapes restantes de F6 sont les suivantes.

1. Implémenter le dépôt PostgreSQL derrière `DepotJournal` et définir avec Aya les limites de transaction entre l’écriture d’audit et les opérations métier.
2. Définir une représentation canonique des entrées, calculer le chaînage SHA-256 et garantir l’ordre des ajouts lorsque plusieurs écritures ont lieu en parallèle.
3. Signer les entrées avec Ed25519 et définir la gestion des clés de signature et de vérification.
4. Ajouter un ancrage externe pour pouvoir vérifier la chaîne à partir d’une référence indépendante.
5. Implémenter la vérification d’intégrité et la route `GET /audit/verification`, puis tester la détection des altérations et des ruptures de chaîne ainsi que les échecs transactionnels.
