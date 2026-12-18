# F5 — Transfert et export sécurisé

F5 ajoute un cycle demande → décision par un second agent → exécution. La demande et chaque transition importante sont écrites avec leur événement d'audit dans la même transaction SQL. Si le journal ne peut pas enregistrer l'événement, la transaction métier est annulée.

## Acteurs et autorisations

- Les agents actifs `DEPOSANT` et `ENQUETEUR`, avec une portée JWT `COMPLETE`, peuvent créer une demande de transfert ou d'export uniquement pour une preuve dont ils sont le détenteur actuel. Les mêmes rôles peuvent exécuter leurs demandes approuvées s'ils en sont toujours détenteurs.
- Les agents actifs `DEPOSANT` et `ENQUETEUR`, avec une portée `COMPLETE`, peuvent consulter la file des demandes en attente, les approuver ou les refuser. L'auto-approbation reste interdite.
- `AUDITEUR` et `ADMINISTRATEUR` conservent les droits de consultation globale existants, mais ne peuvent ni créer, ni approuver, ni refuser une demande F5.
- L'approbateur est distinct du demandeur. Le rôle présent dans le JWT est recoupé avec le rôle et le statut actuels de l'agent en base.
- Le destinataire d'un transfert doit être un autre agent actif autorisé. Ces routes refusent les jetons `CONSULTATION` de F8.
- La réponse de détail ne renvoie ni chemin de stockage, ni clé enveloppée, ni IV.
- `init_db()` initialise idempotemment les définitions de rôles RBAC attendues si elles manquent, sans créer ni modifier des agents.

## États et cycle de vie

Les statuts sont `EN_ATTENTE`, `APPROUVEE`, `REFUSEE`, `EXECUTEE`, `EXPIREE` et `ECHEC`.

1. Le déposant détenteur ou l'enquêteur détenteur fournit une preuve, un motif et, pour un transfert, un destinataire. La preuve doit être intégrée et son détenteur actuel doit correspondre à l'identité issue du JWT. Après un transfert approuvé vers un enquêteur, celui-ci devient le détenteur et peut ensuite déposer une demande F5 pour cette preuve.
2. Une demande reste `EN_ATTENTE`; aucun transfert ni export n'est encore possible.
3. Un autre déposant ou enquêteur approuve ou refuse. Le motif du refus est obligatoire.
4. Après approbation, le demandeur déclenche séparément l'exécution. La demande est mise à jour par une condition SQL sur son statut courant, ce qui empêche une seconde décision ou exécution.
5. Une demande expire après `F5_DEMANDE_TTL_SECONDES` (24 heures par défaut, bornes 60 secondes à 7 jours). Une expiration constatée est persistée et journalisée.

Pour un transfert, l'exécution revérifie la preuve, son statut, la qualité active du destinataire et le fait que le détenteur soit toujours le demandeur. Elle déchiffre le fichier chiffré réellement stocké et compare son SHA-256 au hash valide enregistré lors du dépôt. Un hash de référence absent ou invalide, un fichier absent/illisible ou un contenu différent bloque le transfert : la preuve devient `SUSPECTE`, la demande passe à `ECHEC` et le hash initial n'est jamais remplacé. La modification du détenteur est conditionnelle et ne déplace ni ne renvoie le fichier chiffré : F5 transfère la référence de garde en base.

Cette vérification est ponctuelle et ne rend pas le stockage immuable. Elle est faite après les `UPDATE` conditionnels encore non commités et juste avant les écritures F6 et le commit; ces changements restent invisibles aux autres transactions jusque-là. Le fichier est toutefois lu depuis le système de fichiers, sans transaction commune ni verrou coordonné avec tous les processus qui pourraient écrire dans le stockage. Un processus disposant d'un droit d'écriture peut donc encore modifier le fichier entre sa lecture et le commit SQL : la demande pourrait alors être marquée `EXECUTEE` alors que le fichier référencé a changé. La prochaine consultation F4 recalculera le SHA-256, refusera le contenu et signalera la preuve comme suspecte, mais ne peut pas annuler le transfert déjà journalisé. Éliminer cette fenêtre exige de faire évoluer le stockage vers des versions immuables ou une capture instantanée avec bascule atomique de référence et gestion des anciennes versions; le stockage actuel ne fournit pas ces mécanismes.

Pour un export, le backend réutilise `consulter_preuve()` et la vérification SHA-256 existante. Il construit en mémoire un ZIP avec `preuve/<nom>` et `rapport_integrite.json`, puis le retourne en téléchargement (`no-store`). Le ZIP contient l'identifiant de la preuve, les SHA-256 attendu et vérifié et l'heure de vérification. Aucun fichier temporaire ni copie en clair n'est conservé sur le serveur. La limite d'entrée existante est de 25 MiB; l'archive et le contenu déchiffré sont gardés en mémoire pendant la requête.

Si le déchiffrement ou la comparaison du hash échoue, l'export n'est pas renvoyé, la preuve passe à `SUSPECTE`, la demande passe à `ECHEC` et l'incident est audité.

## API

Toutes les routes ci-dessous exigent un Bearer JWT de portée `COMPLETE`.

| Méthode | Route | Accès / fonction |
| --- | --- | --- |
| `GET` | `/operations-preuves/tableau-de-bord` | Résumé des demandes visibles |
| `GET` | `/operations-preuves/preuves` | Preuves intégrées détenues par le demandeur |
| `GET` | `/operations-preuves/destinataires` | Agents actifs éligibles au transfert |
| `POST` | `/operations-preuves/transferts` | Demande de transfert par un `DEPOSANT` ou `ENQUETEUR` détenteur (`preuve_id`, `destinataire_id`, `motif`) |
| `POST` | `/operations-preuves/exports` | Demande d'export par un `DEPOSANT` ou `ENQUETEUR` détenteur (`preuve_id`, `motif`) |
| `GET` | `/operations-preuves/demandes` | Historique pour les agents concernés; vue globale en lecture seule pour auditeurs/administrateurs |
| `GET` | `/operations-preuves/demandes/en-attente` | File consultable par les déposants/enquêteurs décideurs et par les auditeurs/administrateurs en lecture seule |
| `GET` | `/operations-preuves/demandes/{id}` | Détail dans le périmètre de l'agent |
| `POST` | `/operations-preuves/demandes/{id}/approbation` | Approbation par un `DEPOSANT` ou `ENQUETEUR` distinct du demandeur |
| `POST` | `/operations-preuves/demandes/{id}/refus` | Refus par un `DEPOSANT` ou `ENQUETEUR` distinct du demandeur, avec `{ "motif_refus": "..." }` |
| `POST` | `/operations-preuves/demandes/{id}/executer-transfert` | Exécution par le demandeur |
| `POST` | `/operations-preuves/demandes/{id}/executer-export` | Exécution et téléchargement ZIP par le demandeur |

Les corps d'entrée rejettent les champs supplémentaires, dont un éventuel `demandeur_id` ou `validateur_id` fourni par le client.

## Persistance et audit

F5 réutilise la table `demande_validation` déjà employée par le modèle F3/F4 d'Aya. Les colonnes cœur `id`, `preuve_id`, `demandeur_id`, `validateur_id`, `destinataire_id`, `type_demande`, `statut` et `date_demande` sont conservées. F5 ajoute `motif`, `motif_refus`, `motif_echec`, `expire_a`, `date_approbation` et `date_execution`. Le journal partagé reçoit notamment `DEMANDE_TRANSFERT`, `DEMANDE_EXPORT`, `APPROBATION_TRANSFERT`, `APPROBATION_EXPORT`, `REFUS_TRANSFERT`, `REFUS_EXPORT`, `INTEGRITE_TRANSFERT_OK`, `ALERTE_INTEGRITE_TRANSFERT`, `ECHEC_INTEGRITE_TRANSFERT`, `TRANSFERT_EXECUTE`, `EXPORT_EXECUTE`, `ECHEC_TRANSFERT`, `ECHEC_EXPORT`, `ECHEC_INTEGRITE_EXPORT` et `DEMANDE_EXPIREE`. Pour les événements d'intégrité F5, la chaîne associe l'alerte à l'identifiant de preuve et le résultat de l'opération à l'identifiant de demande; le motif non sensible est conservé dans `demande_validation.motif_echec`, relié à cette preuve par `preuve_id`. Ces écritures partagent la même transaction que le statut de preuve et de demande.

Sur PostgreSQL, les ajouts au journal prennent un verrou transactionnel advisory commun avant de lire la tête de chaîne. La mise à jour conditionnelle des lignes de demande et de preuve protège aussi contre les doubles décisions ou exécutions concurrentes. SQLite est utilisé pour les tests et le développement local; ces tests ne remplacent pas une validation sous PostgreSQL.

## Migration de base

`create_all()` crée la table quand elle manque, mais n'ajoute pas de colonnes à une table Aya existante. La migration F5 est donc explicite, additive et ne réécrit aucune ligne historique. Faites une sauvegarde de la base puis, depuis `backend/`, exécutez d'abord l'aperçu :

```powershell
python -m app.stockage.migration_f5
```

Si le schéma annoncé correspond à la table, appliquez les seules colonnes nullable manquantes et les index :

```powershell
python -m app.stockage.migration_f5 --apply
```

Les champs F5 restent `NULL` pour les anciennes lignes tant qu'une transition F5 ne les renseigne pas. La migration ne convertit aucun statut, motif ou horodatage historique. Par sécurité, une ancienne demande `EN_ATTENTE` ou `APPROUVEE` sans `expire_a` est considérée expirée au premier essai de décision/exécution : son statut devient `EXPIREE` dans une transaction auditée. Le démarrage échoue avec la liste des colonnes manquantes si la migration est nécessaire mais n'a pas été appliquée.

Configurer au besoin `F5_DEMANDE_TTL_SECONDES=86400` dans l'environnement du backend. La valeur est validée au moment de créer une demande.

## Frontend et limites

La page F5 réutilise le shell de Tarik, ses composants `Card`, `Field`, `Button`, `Badge`, `Alert`, `Stepper` et `Icon`, ainsi que les couleurs et points de rupture de `styles.css`. Les appels passent par `/operations-preuves`, proxifié par Vite et Nginx. Les contrôles sont aussi appliqués côté backend.

La stratégie de migration prend en charge les schémas SQLite et PostgreSQL. La branche F3/F4 d’Aya a été réconciliée avec `main` (PR #23) : F5 ne maintient pas de modèle parallèle et complète toujours la table `demande_validation` existante. Toute migration future du schéma doit rester additive et préserver les lignes historiques. Les tests exécutés sur SQLite ne démontrent pas le comportement de concurrence PostgreSQL en production.
