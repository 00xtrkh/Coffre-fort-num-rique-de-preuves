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
| Audit | `AUDIT_VERIFICATION` (événement historique conservé; la route actuelle ne l'émet plus) |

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

Le dépôt en mémoire est réservé aux tests. La persistance SQL et la chaîne signée sont décrites plus bas. Elles nécessitent une configuration effective de clé avant toute écriture.

## Données sensibles

Utiliser des noms d’action et des références internes opaques dans les champs du journal. L’appelant doit exclure les mots de passe, les clés privées, les tokens JWT, les images et gabarits biométriques, le contenu des preuves et tout autre secret. La validation vérifie les types, les longueurs et le format du nom d’action. L’appelant reste responsable de la nature des valeurs transmises.

## Persistance SQL actuelle

La table `JournalAudit` contient `format_version` et `signature_key_id`. `init_db()` ne modifie pas une table déjà existante : il arrête le démarrage si ces colonnes manquent. La migration doit être lancée et contrôlée explicitement avant de redémarrer une application avec un ancien schéma.

### Migration non destructive des anciennes entrées

La commande doit viser la même base que l'application. Avec Docker Compose et `.env` configuré, depuis la racine du dépôt, reconstruire l'image backend puis lancer d'abord l'aperçu : `docker compose build backend`, puis `docker compose run --rm backend python -m app.stockage.migration_journal`. Après arrêt de toutes les instances backend qui écrivent dans le journal et sauvegarde vérifiée de la base, lancer `docker compose run --rm backend python -m app.stockage.migration_journal --apply`. La transaction verrouille la table et compare à l'aperçu les champs d'événement, les versions, les clés, les hashes et les signatures ; elle refuse une source modifiée depuis l'aperçu, les hashes incohérents, les liens cassés et les formats inconnus. Elle ajoute les colonnes manquantes et classe chaque hash reconnaissable en version 0 (ancien format `|`) ou version 1 (JSON canonique). La commande ne modifie ni les hashes ni les signatures. Si tu utilises SQLite hors Docker, définir `DATABASE_URL` vers le fichier exact avant de lancer la commande.

La migration infère `signature_key_id` uniquement si une seule clé publique du registre valide la signature historique. Une signature legacy vide reste non vérifiable et rend la chaîne invalide à partir de cette entrée ; elle n'est jamais considérée valide parce que le hash seul correspond. Avant `--apply`, examiner le rapport, les liens cassés et les signatures non identifiées. Ne pas poursuivre l'activation si une entrée inconnue n'a pas été expliquée. Une reprise doit conserver le backup et les valeurs brutes antérieures.
## Chaîne de hachage SHA-256

Le module `app.stockage.chaine_journal` fournit un chaînage indépendant de PostgreSQL, sans modifier `ecrire_journal()`. Chaque `EntreeChainee` immuable contient un `EvenementJournal`, le hash précédent et le hash de l’entrée courante.

La version 0 reproduit l'ancien calcul SHA-256 des champs séparés par `|`. La version 1 utilise un JSON UTF-8 canonique, avec clés triées, séparateurs compacts et numéro de version intégré. L'UUID est une chaîne et les valeurs absentes sont `null`. L'horodatage v1 est normalisé en UTC avec microsecondes et suffixe `+00:00`. Dans les deux versions, chaque entrée référence exactement le hash stocké de son prédécesseur ; une chaîne peut donc contenir les deux formats sans modifier les anciens hashes.

Les fonctions sont `serialiser_entree(evenement, hash_precedent)`, `calculer_hash_entree(evenement, hash_precedent)`, `creer_entree_chainee(evenement, hash_precedent=GENESIS_HASH)` et `verifier_chaine(entrees)`. La vérification conserve l’ordre fourni et vérifie le format des hashes, le lien au prédécesseur et le hash recalculé. Son résultat indique la validité, le nombre d’entrées vérifiées, la position de la première erreur (à partir de 1), son explication et le dernier hash valide. Une séquence vide est structurellement valide et renvoie `GENESIS_HASH` comme dernier hash.

Exemple de construction de trois entrées, avec leurs événements fournis par l’appelant :

```python
from app.stockage.chaine_journal import (
    GENESIS_HASH,
    creer_entree_chainee,
    verifier_chaine,
)

entrees = []
hash_precedent = GENESIS_HASH
for evenement in (evenement_1, evenement_2, evenement_3):
    entree = creer_entree_chainee(evenement, hash_precedent)
    entrees.append(entree)
    hash_precedent = entree.hash_entree

resultat = verifier_chaine(entrees)
assert resultat.valide
```

### Limites et intégration PostgreSQL

Le chaînage détecte la modification d’une entrée conservée et la suppression d’une entrée au milieu, car l’entrée suivante référence son hash. La suppression du dernier événement est indétectable à partir de la seule chaîne. Les entrées v0 sont recalculées avec le sérialiseur historique ; une signature absente ou invalide reste invalide. Une signature Ed25519 et un ancrage persistant séparé de PostgreSQL sont nécessaires pour authentifier la tête de chaîne et rendre sa troncature détectable.

Sous PostgreSQL, l'application force `READ COMMITTED` et refuse les sessions configurées en `REPEATABLE READ`. Le verrou consultatif transactionnel est acquis avant la lecture de tête, y compris quand la table est vide. Le verrouillage reste coopératif : les écritures directes qui contournent `DepotJournalSQL` ne sont pas sérialisées par ce protocole.

### Dépôt SQL et signatures Ed25519

`DepotJournalSQL` réutilise le calcul correspondant à `format_version`, signe le hash hexadécimal avec Ed25519 et stocke la version et l'identifiant de clé. Par défaut, le dépôt committe pour conserver la compatibilité; avec `commit=False`, il fait seulement `flush()` et laisse la validation à l'appelant. `journaliser(db, agent, action, ressource_id, commit=False)` permet donc d'inclure l'événement dans la transaction métier.

La clé privée reste dans la configuration de l'environnement et n'est pas inscrite en base. En développement et en production, définissez `JOURNAL_SIGNING_KEY` comme graine Ed25519 de 32 octets encodée en base64 URL-safe. Générez une valeur avec PowerShell :

```powershell
py -3.14 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Pour la production, gardez cette clé dans un gestionnaire de secrets et limitez son accès au service signataire. `JOURNAL_SIGNING_KEY_ID` identifie la clé active et est écrit avec chaque nouvelle signature. `JOURNAL_VERIFYING_KEYS` est un objet JSON qui associe les identifiants à leurs clés publiques base64 URL-safe ; il doit contenir toutes les clés historiques nécessaires. `JOURNAL_VERIFYING_KEY` reste accepté pour une installation à clé unique. `JOURNAL_LEGACY_VERIFYING_KEY` peut vérifier des signatures v0 sans identifiant, mais il est préférable d'inférer et d'inscrire un identifiant lors de la migration.

Pour tourner une clé, ajouter la nouvelle clé publique au registre tout en conservant les anciennes, puis déployer la nouvelle graine et son `JOURNAL_SIGNING_KEY_ID`. Les signatures avec identifiant sont vérifiées avec leur propre clé. Les clés privées ne sont jamais enregistrées en base.

Les vérifications refusent une signature vide. Une erreur de configuration ou une clé de signature absente empêche l'écriture de l'événement et remonte à l'appelant.

### Concurrence et vérification SQL

Sous PostgreSQL, chaque ajout vérifie `READ COMMITTED`, prend un verrou consultatif transactionnel avant de lire la tête, puis conserve le verrou jusqu'à la fin de la transaction. Sous SQLite, le dépôt utilise `BEGIN IMMEDIATE` quand aucune écriture n'a commencé ; dans une transaction déjà active, une mise à jour sans ligne correspondante force ou confirme le verrou d'écriture avant la lecture de tête. Le calcul du hash, la signature et le `flush()` restent dans la transaction appelante.

`verifier_journal_sql()` lit les lignes par identifiant croissant, valide les liaisons, recalcule chaque hash selon sa version et vérifie la signature avec l'identifiant de clé. Pour une ancienne ligne sans identifiant, il n'accepte qu'une correspondance unique parmi les clés configurées. Les dates naïves relues depuis SQLite sont interprétées en UTC, car les écritures du service utilisent des instants UTC.

### Endpoint de vérification

`GET /audit/verification` est réservé aux rôles `AUDITEUR` et `ADMINISTRATEUR` avec une portée `COMPLETE`. Il vérifie les hashes, signatures et ancrages, puis retourne le rapport sans ajouter, modifier ni supprimer d'entrée. L'ouverture de l'écran peut lancer cette vérification automatiquement ; elle reste sans écriture dans le journal. Les anciennes entrées `AUDIT_VERIFICATION` sont conservées et vérifiées normalement, mais la route actuelle n'en crée plus de nouvelles. Le JSON donne l'état général, le nombre de lignes, la première anomalie, son type, le dernier hash vérifié et le dernier état d'ancrage. Aucune signature, clé ou secret n'est retourné.

### Événements de preuve

La route de dépôt écrit `DEPOT_PREUVE` dans la même transaction que la ligne de preuve. Si la journalisation ou la validation échoue, la transaction est annulée et le fichier chiffré nouvellement créé est supprimé. Une consultation réussie committe `CONSULTATION` avant de retourner le fichier déchiffré. Si le contrôle d'intégrité échoue, le changement vers `SUSPECTE` et `ALERTE_INTEGRITE` sont validés ensemble ; un échec d'audit annule les deux et retourne une indisponibilité de service.

Les opérations de création/validation de demande d'accès alternatif et de consommation de quota incluent leur événement dans la même transaction. Les transitions de décision et de quota utilisent des `UPDATE` conditionnels en base : une décision concurrente ne peut pas remplacer une décision déjà prise, et deux sessions ne peuvent pas dépasser le quota en partant de la même valeur lue. Le nonce est toutefois consommé et commité auparavant par `consommer_defi()` pour préserver l'anti-rejeu ; si l'audit final échoue, le nonce reste consommé, mais le quota et l'émission de session ne sont pas validés. Les compteurs d'échec et les événements de refus sont commités ensemble.

### Ancrage périodique et cycle de vie

`AncrageFichier` conserve les enregistrements signés dans un journal JSONL et un témoin de tête atomiquement remplacé, sous le chemin `JOURNAL_ANCHOR_FILE`. Le worker Compose `audit-anchor-worker` vérifie la chaîne puis ancre la dernière entrée à chaque intervalle configuré. Le déclenchement manuel est `docker compose exec backend python -m scripts.ancrer_journal`. Les verrous de fichier sérialisent worker et commande manuelle; les ajouts sont synchronisés sur disque et une interruption entre l'ajout et la mise à jour du témoin est récupérée au passage suivant.

Les clés d'ancrage `JOURNAL_ANCHOR_SIGNING_KEY` et `JOURNAL_ANCHOR_SIGNING_KEY_ID` sont distinctes des clés du journal. La rotation garde les clés publiques historiques dans `JOURNAL_ANCHOR_VERIFYING_KEYS`. Le backend ne reçoit que les clés publiques d'ancrage (`JOURNAL_ANCHOR_VERIFYING_KEY` / `JOURNAL_ANCHOR_VERIFYING_KEYS`) pour vérifier les ancrages, tandis que le worker détient la clé privée d'ancrage et les clés publiques du journal; Compose sépare ainsi les secrets des deux services. L'API compare chaque point d'ancrage aux lignes PostgreSQL. L'état `EN_RETARD` indique que des entrées valides attendent le prochain point périodique; ces nouvelles entrées ne sont pas encore protégées contre une suppression de queue.

Le volume Compose `audit_anchors` est séparé de `postgres_data`, mais il reste sur le même hôte et sous le même contrôle opérationnel. La paire JSONL/témoin détecte la modification ou la suppression partielle d'ancrages lorsque l'autre référence subsiste. La perte simultanée de tout le volume ou l'accès administrateur à l'hôte ne sont pas détectables sans copie externe; un stockage distant WORM reste nécessaire pour une garantie administrée indépendamment.

Les routes d'administration `POST /agents/{id}/enrolement`, `/suspension` et `/revocation` valident les états autorisés et commitent la transition avec `ENROLEMENT`, `SUSPENSION` ou `REVOCATION`. Le script de démonstration applique aussi `ENROLEMENT` avec l'activation et les gabarits dans la même transaction.

Pour les anciennes bases, examiner puis appliquer la migration documentée avant le lancement. Le test d'intégration PostgreSQL utilise `TEST_POSTGRESQL_URL` vers une base dédiée et doit être exécuté séparément; les tests SQLite ne démontrent pas les verrous PostgreSQL.
