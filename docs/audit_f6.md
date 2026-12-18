# F6 — Journal d'audit signé et vérifiable

## Architecture

`JournalAudit` reste le journal métier PostgreSQL. Chaque nouvelle ligne contient l'identifiant d'agent, l'action, la référence de ressource, un horodatage UTC, la version du format, le hash précédent, le hash de l'entrée, la signature Ed25519 et l'identifiant de la clé. Les clés privées restent dans l'environnement du processus; aucune API ne les expose.

Les écritures applicatives sont append-only. Au démarrage, `init_db()` installe des déclencheurs qui refusent les modifications, `DELETE` et `TRUNCATE` ordinaires sous PostgreSQL (et les mises à jour/suppressions sous SQLite). Une seule transition de métadonnées `NULL` vers une version connue ou un identifiant de clé est permise pour classer les lignes historiques. Un propriétaire PostgreSQL pouvant désactiver les triggers reste capable de contourner cette protection; les droits du compte applicatif doivent donc être limités.

## Formats et signatures

- Version 0 : sérialisation historique des champs séparés par `|`, conservée pour valider les anciennes lignes sans changer leur empreinte.
- Version 1 : JSON UTF-8 canonique, clés triées et séparateurs compacts. Le document signé comprend la version, l'agent, l'action, la ressource, l'instant UTC en microsecondes et le hash précédent.
- Le hash est SHA-256 de cette représentation. La signature Ed25519 porte sur son hexadécimal ASCII. Une signature absente, incorrecte, associée à une clé inconnue ou ambiguë rend la chaîne invalide.

`JOURNAL_SIGNING_KEY` est une graine privée de 32 octets en base64 URL-safe. `JOURNAL_SIGNING_KEY_ID` est écrit sur chaque nouvelle entrée. `JOURNAL_VERIFYING_KEYS` associe les identifiants historiques à leurs clés publiques. Pour tourner la clé, ajouter sa clé publique au registre avant de déployer sa nouvelle graine et son nouvel identifiant; garder les anciennes clés tant que l'historique les utilise. Le démarrage valide la clé active et le registre.

## Migration d'une base existante

La migration `python -m app.stockage.migration_journal` est d'abord un aperçu en lecture seule. Elle classe chaque ancien hash comme format 0 ou 1, compare les liens, identifie les signatures avec les clés de confiance et calcule une empreinte des lignes observées. `--apply` ajoute seulement `format_version` et `signature_key_id` si elles manquent, après verrouillage et comparaison avec l'aperçu. Elle ne réécrit pas les événements, les hashes ou les signatures. Les lignes à hash inconnu, hash incohérent ou lien cassé bloquent l'application. Une signature invalide ou absente est signalée; la migration ne la rend jamais valide.

Pour une ancienne base, arrêter les processus qui écrivent et faire une sauvegarde vérifiée avant `--apply`. Après l'application, redémarrer l'API afin qu'elle installe les protections append-only. Conserver l'aperçu et le backup pour la reprise. Une entrée historique invalide demande une décision explicite; ne pas la supprimer ou recalculer son hash comme correction implicite.

## Ordonnancement transactionnel

Sous PostgreSQL, `DepotJournalSQL` exige `READ COMMITTED`, prend le verrou consultatif `684231507` avant la lecture de tête, insère puis garde le verrou jusqu'au commit ou rollback. La table vide utilise le hash genesis de 64 zéros. F5 passe `commit=False`: ses modifications métier et la ligne signée sont validées dans le même commit.

Sous SQLite, le dépôt force le verrou d'écriture avant de lire la tête. SQLite reste un backend de développement et ne remplace pas la vérification de concurrence PostgreSQL.

Le journal bloque les succès métiers sans audit : le dépôt F3, la consultation et l'alerte d'intégrité F4, les opérations F5, les authentifications réussies et l'accès F8 utilisent le commit métier commun. Le nonce F2/F8 est consommé et commité séparément avant le reste pour conserver la protection anti-rejeu; un échec ultérieur annule la session ou l'opération, sans rendre le nonce réutilisable.

## Ancrage persistant

Le worker `audit-anchor-worker` lit le journal et refuse de l'ancrer si sa chaîne ou une signature est invalide. Il écrit la tête (identifiant et hash), l'horodatage UTC, le hash d'ancrage précédent, un identifiant de clé, le hash canonique et sa signature Ed25519 dans `JOURNAL_ANCHOR_FILE`. Un verrou interprocessus empêche les doublons; chaque ligne JSONL est append-only, synchronisée avec `fsync`, et un témoin `.head` est remplacé atomiquement. Au redémarrage, un append durable dont le témoin n'a pas été actualisé est récupéré sans créer un doublon.

Le chemin par défaut est `./audit_anchors/journal.jsonl`; Compose le remplace par `/app/anchors/journal.jsonl` et monte le volume `audit_anchors`, séparé de `postgres_data`. Le worker réessaie périodiquement après une erreur. La commande manuelle est :

```powershell
docker compose exec backend python -m scripts.ancrer_journal
```

Configurez `JOURNAL_ANCHOR_SIGNING_KEY` et `JOURNAL_ANCHOR_SIGNING_KEY_ID` avec une clé différente de la clé du journal. `JOURNAL_ANCHOR_VERIFYING_KEYS` conserve le registre des clés publiques historiques; `JOURNAL_ANCHOR_VERIFYING_KEY` permet une clé active unique. `JOURNAL_ANCHOR_INTERVAL_SECONDS` accepte une durée de 5 à 86400 secondes.

Le backend ne détient pas la clé privée d'ancrage : Compose neutralise `JOURNAL_ANCHOR_SIGNING_KEY` pour le service `backend`, qui vérifie les ancrages avec `JOURNAL_ANCHOR_VERIFYING_KEY` ou `JOURNAL_ANCHOR_VERIFYING_KEYS`. Le worker `audit-anchor-worker` détient la clé privée d'ancrage et reçoit les clés publiques du journal (`JOURNAL_VERIFYING_KEY` / `JOURNAL_VERIFYING_KEYS`, et `JOURNAL_LEGACY_VERIFYING_KEY` si nécessaire) pour contrôler la chaîne avant de l'ancrer, mais ni `JOURNAL_SIGNING_KEY`, ni `JWT_SECRET`, ni les clés AES. Les commandes de dérivation des clés publiques depuis les graines privées figurent dans `.env.example`. Les volumes `audit_anchors` et `postgres_data` restent distincts; `backend` monte `audit_anchors` en lecture seule.

L'API vérifie le hash et la signature de chaque ancrage, le chaînage des ancrages et leur correspondance avec les lignes PostgreSQL. Si la tête PostgreSQL avance après le dernier ancrage, elle indique `EN_RETARD`: la chaîne et les signatures sont valides, mais cette queue n'est pas encore protégée contre une troncature. L'absence d'ancrage ou une tête PostgreSQL antérieure à l'ancrage est invalide.

Le volume local séparé protège contre certaines manipulations SQL ordinaires et révèle une suppression partielle si son témoin subsiste. Il ne protège pas contre la perte ou la modification simultanée de tout le volume, ni contre un administrateur de l'hôte qui contrôle PostgreSQL et Docker. Une copie WORM distante, administrée séparément, est nécessaire pour une garantie indépendante plus forte.

## API et interface

`GET /audit/verification` exige le rôle `AUDITEUR` ou `ADMINISTRATEUR` avec la portée JWT `COMPLETE`. La réponse contient `valide`, `entrees_verifiees`, `position_erreur`, `type_anomalie`, `erreur`, `dernier_hash_valide` et un objet `dernier_ancrage` (état, séquence, entrée, hash, heure et diagnostic). Elle ne retourne aucun secret, clé ni signature.

`GET /audit/verification` est en lecture seule : il lit les entrées persistées et le fichier d'ancrage, vérifie les hashes, signatures et le chaînage des ancrages, puis retourne le rapport sans commit ni écriture dans le journal. L'ouverture de l'écran Audit déclenche toujours la vérification automatique et son bouton reste disponible ; ces deux actions demandent le rapport puis actualisent l'historique affiché.

`GET /audit/entrees` retourne une page des événements persistés, réservée aux mêmes rôles et portée. Elle ne fait que sélectionner les champs nécessaires à l'affichage et ne modifie pas le journal.

Les anciens événements `AUDIT_VERIFICATION` créés par des versions précédentes restent dans le journal et sont vérifiés comme les autres entrées historiques. Ils ne sont ni supprimés ni réécrits. La route actuelle ne crée plus de nouvel événement `AUDIT_VERIFICATION` : les vérifications futures ne consignent donc plus leur auteur ou leur résultat dans la chaîne cryptographique.

L'onglet « Vérification audit » est ajouté au shell React existant uniquement pour les rôles auditeur et administrateur ayant une portée complète. Il réutilise `Card`, `Button`, `Badge`, `Alert`, `Icon` et les styles existants.

## Événements intégrés

- F2 : `AUTH_OK`, `AUTH_REFUS`, `AUTH_REJEU`; la réponse de succès est construite après le commit de l'audit.
- F3/F4 : `DEPOT_PREUVE`, `CONSULTATION`, `ALERTE_INTEGRITE`; le fichier déposé est retiré si la transaction échoue, et le statut `SUSPECTE` est atomique avec l'alerte.
- F5 : `DEMANDE_TRANSFERT`, `DEMANDE_EXPORT`, `APPROBATION_*`, `REFUS_*`, `TRANSFERT_EXECUTE`, `EXPORT_EXECUTE`, `DEMANDE_EXPIREE`, `ECHEC_*`; les transactions F5 existantes gardent `commit=False`.
- F8 : `ACCES_ALTERNATIF_DEMANDE`, `ACCES_ALTERNATIF_VALIDATION`, `ACCES_ALTERNATIF_REFUS`, `ACCES_ALTERNATIF_OK`; le nonce reste consommé en cas d'échec d'audit final.
- Cycle de vie : `POST /agents/{id}/enrolement`, `POST /agents/{id}/suspension`, `POST /agents/{id}/revocation`; ces routes sont réservées à un administrateur actif et commitent avec `ENROLEMENT`, `SUSPENSION` ou `REVOCATION`.

## Tests et exploitation

Les tests utilisent des clés éphémères créées par `backend/tests/conftest.py` et un fichier d'ancrage sous un répertoire temporaire. Lancer `python -m pytest` depuis `backend` et `npm test` puis `npm run build` depuis `frontend`.

Les vrais tests PostgreSQL sont conditionnels à `TEST_POSTGRESQL_URL`, qui doit désigner une base dédiée où l'utilisateur de test peut créer et supprimer des schémas. Ils exercent le verrou consultatif avec et sans lignes ainsi que le rejet de `REPEATABLE READ`. Si cette URL n'est pas configurée ou si le moteur n'est pas disponible, ils sont ignorés et SQLite ne doit pas être présenté comme un test PostgreSQL.
