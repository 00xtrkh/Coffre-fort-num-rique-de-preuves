# Contribution d’Aya — dépôt, consultation et protection des preuves

> Texte de travail pour intégrer au rapport collectif. Il décrit le prototype du dépôt et de la consultation tel qu’il est implémenté. Les points de conformité indiqués comme restant à décider ne sont pas des garanties fournies par le logiciel.

## Cas d’usage

Un déposant authentifié sélectionne un ou plusieurs fichiers JPG, PNG ou PDF, ou un dossier dans le navigateur. L’interface transmet chaque fichier séparément à `POST /preuves`. L’API refuse les autres types MIME, les fichiers vides et les fichiers qui dépassent 5 Mio. Elle calcule le SHA-256 du contenu, chiffre le fichier avec AES-256-GCM au moyen d’une clé de fichier aléatoire, puis chiffre cette clé avec `PROOF_MASTER_KEY`. La base conserve les métadonnées, le hash et la clé enveloppée; le disque reçoit le contenu chiffré. Le déposant reçoit l’identifiant, le nom et le hash de chaque preuve.

Un déposant ou un enquêteur authentifié ouvre l’écran **Preuves**. La liste affiche les métadonnées et l’état de chaque élément. À la consultation, `GET /preuves/{id}` déchiffre le contenu, recalcule son SHA-256 et ne renvoie le fichier qu’après égalité avec le hash du dépôt. Une égalité valide crée l’événement `CONSULTATION`. Une erreur d’authentification GCM, un fichier absent ou un hash différent bloque la réponse, marque la preuve `SUSPECTE` et inscrit `ALERTE_INTEGRITE`. La liste affiche ensuite cette alerte et désactive son téléchargement.

Les opérations de preuve requièrent un jeton de portée `COMPLETE` ou `CONSULTATION` selon l’action et un rôle `DEPOSANT` ou `ENQUETEUR` pour la consultation. Le dépôt est limité au rôle `DEPOSANT` avec une portée `COMPLETE`. Le mode dégradé F8 peut ainsi consulter les preuves, mais ne peut pas déposer, transférer ou exporter.

## Données et mesures en place

| Donnée | Utilité | Protection dans le prototype |
| --- | --- | --- |
| Contenu de la preuve | Conservation et consultation | Chiffrement AES-256-GCM avec une clé de fichier aléatoire; clé enveloppée par la clé maître hors base |
| Hash SHA-256 | Contrôle d’intégrité du contenu déchiffré | Calculé au dépôt et recalculé avant chaque consultation |
| Métadonnées (nom, identifiant, déposant, détenteur, dates, statut) | Indexation et traçabilité | Base relationnelle; accès aux routes limité par rôle |
| Clé enveloppée et IV | Déchiffrement | Stockés avec les métadonnées; clé maître fournie par variable d’environnement |
| Événements d’usage | Responsabilisation et enquête | Journal SQL chaîné par hash, signé par Ed25519 et soumis à une politique append-only |

Le reçu restitue le hash du fichier original; les tests le comparent au SHA-256 calculé côté test. Le dépôt et son événement `DEPOT_PREUVE` sont validés dans une transaction. Si l’écriture du journal échoue, l’enregistrement est annulé et le nouveau fichier chiffré est supprimé. En consultation, l’événement d’audit est validé avant que le contenu ne soit transmis.

## Cadre juridique et éthique

Au Maroc, la loi n° 09-08 définit largement les données personnelles, prévoit des droits d’information, d’accès, de rectification et d’opposition, encadre les formalités préalables auprès de la CNDP et demande des mesures de sécurité appropriées. Une photographie et une empreinte sont des données personnelles selon les exemples de la CNDP. Le responsable du traitement, la finalité, la base légale, les destinataires, les transferts éventuels et les formalités applicables doivent être déterminés avant tout usage réel. La loi distingue les données sensibles selon sa définition légale; il faut donc éviter de qualifier automatiquement toute donnée biométrique de « donnée sensible » au sens strict de l’article 1, tout en traitant les gabarits comme hautement sensibles en pratique.

La CNDP décrit dans sa délibération n° 478-2013 des conditions spécifiques aux dispositifs biométriques de contrôle d’accès, notamment l’autorisation préalable dans ce cadre, l’authentification plutôt que l’identification, la minimisation des caractéristiques extraites et la conservation limitée. Il faut confirmer auprès de la CNDP si cette délibération s’applique au contexte exact d’un coffre de preuves et vérifier les formalités à jour avant toute mise en production. Le prototype académique ne constitue ni une autorisation ni une démonstration de conformité.

Sur le plan éthique, une erreur biométrique peut empêcher un agent légitime d’accéder à ses tâches ou autoriser une personne non légitime. Les captures d’empreinte et de visage peuvent aussi exposer des personnes si elles sont copiées ou réutilisées. La méthode alternative F8 réduit la dépendance au capteur, mais elle demeure une voie d’accès qui doit être surveillée et limitée. L’évaluation des taux FAR/FRR/EER, les tests de biais, l’accessibilité et un mécanisme de recours humain doivent accompagner toute décision d’usage réel.

## AIPD simplifiée — risques et mesures

Cette analyse est un exercice de conception, pas une AIPD réglementaire approuvée.

| Risque | Effet possible | Mesures du prototype | Risque restant / action requise |
| --- | --- | --- | --- |
| Fuite ou vol d’un fichier de preuve | Atteinte à la vie privée, au secret de l’enquête ou à la procédure | Chiffrement AES-GCM, clé maître hors base, RBAC | Gérer les clés dans un coffre de secrets, les faire tourner, restreindre les sauvegardes et tester leur restauration |
| Modification ou troncature d’un fichier | Utilisation d’une pièce altérée | Hash comparé avant service; statut suspect et événement d’alerte | Le hash prouve l’égalité au dépôt dans ce système, pas l’authenticité de la source ni la régularité de la collecte initiale |
| Accès non autorisé ou abus interne | Consultation ou divulgation de données | JWT courts, rôles, journal signé, consultation auditée | La liste F4 expose les métadonnées à tout déposant/enquêteur authentifié et l’accès par preuve n’est pas limité au détenteur; revoir le périmètre métier et appliquer une autorisation par dossier si nécessaire |
| Réidentification via noms et métadonnées | Identification de personnes ou de dossiers | Pseudonyme d’agent et identifiants techniques | Le nom de fichier et les hashes peuvent être identifiants; minimiser les métadonnées retournées et fixer les règles de masquage |
| Fausse acceptation / faux rejet biométrique | Accès indu ou blocage d’un agent légitime | Vérification 1:1, signature du défi, seuil de fusion, mode F8 | Seuils et poids doivent être validés sur des jeux distincts; documenter les performances et prévoir une revue humaine |
| Compromission de l’hôte ou de l’administrateur | Lecture des preuves et modification de la base ou des volumes | Journal append-only, clés de signature séparées, ancrages | Les volumes restent sur le même hôte; une copie distante immuable et un contrôle d’accès administrateur indépendant sont nécessaires |
| Conservation excessive | Exposition durable des preuves, gabarits ou traces | Révocation supprimant les gabarits; règles de conservation proposées dans la conception | Pas de purge planifiée ni de workflow de destruction des preuves et journaux; définir des échéances par dossier et une procédure de gel légal |
| Interception réseau | Vol d’identifiants ou de fichiers pendant le transport | En local, ports Compose liés à `127.0.0.1` | Nginx et Uvicorn du dépôt ne terminent pas TLS; imposer HTTPS, gestion de certificats et configuration proxy avant exposition réseau |

## Conservation et droits des personnes

Les durées ci-dessous sont des propositions issues de la conception; elles doivent être approuvées par le responsable du traitement et rapprochées des règles de procédure et d’archives applicables.

| Catégorie | Règle proposée | État logiciel |
| --- | --- | --- |
| Captures brutes de visage et d’empreinte | Mémoire volatile, effacement après extraction ou comparaison | Les routes lisent les octets en mémoire; aucune capture brute n’est écrite en base ou dans le stockage de preuves |
| Gabarits biométriques | Durée de l’habilitation; effacement à la révocation ou à sa fin | Gabarits chiffrés; révocation les supprime. L’expiration de l’habilitation bloque les accès, mais une purge automatique par date n’est pas implémentée |
| Preuves | Durée de la procédure et obligations d’archives; destruction documentée ensuite | Aucune date d’expiration ni suppression contrôlée n’est disponible |
| Journal d’audit | Au moins aussi longtemps que les preuves concernées, sous réserve des règles applicables | Pas de purge; append-only applicatif et ancrages locaux |
| Nonces | 60 secondes; nettoyage des défis expirés | Un défi est à usage unique; le nettoyage périodique n’est pas décrit comme une tâche opérationnelle |

Une version déployée doit présenter une notice d’information avant la collecte, le point de contact pour les demandes, les finalités et destinataires, la durée ou les critères de conservation, et les voies d’exercice des droits. Le projet n’a pas encore de parcours applicatif pour traiter les demandes d’accès, de rectification ou d’opposition; celles-ci nécessitent un processus organisationnel documenté sans altérer illicitement l’historique probant.

## Limites probatoires et limites de déploiement

Le hash et le journal apportent des éléments de traçabilité technique; ils ne certifient pas seuls l’origine, la licéité, l’exhaustivité ou la valeur probante d’un fichier. Le prototype ne remplace pas une procédure de saisie forensique, la documentation de la chaîne de garde, le scellement matériel, la conservation d’une copie maîtresse ni l’expertise judiciaire. Le contrôle SHA-256 indique qu’un contenu déchiffré correspond au hash enregistré au dépôt; il ne peut pas révéler une altération antérieure au dépôt ou une fausse attribution initiale.

Le stockage d’ancrage local est distinct du volume PostgreSQL mais reste sous le même contrôle d’hôte. L’application ne fournit pas de garantie WORM indépendante, de haute disponibilité, de sauvegarde testée, de gestion de clés opérée, de TLS, ni de procédure de purge et de réponse aux incidents. Les seuils biométriques sont des valeurs de prototype et les échantillons de démonstration ne constituent pas une étude représentative. Aucun fichier réel ou donnée personnelle réelle ne doit être utilisé dans la démonstration académique sans validation institutionnelle préalable.

## Résultats de vérification du code

Le parcours API F3/F4 est automatisé dans `backend/tests/test_preuves.py` : dépôt et hash du reçu, refus de rôle, refus de portée, annulation si l’audit échoue, téléchargement intact, blocage d’un octet altéré et statut suspect. Les appels de l’interface F3/F4 sont couverts dans `frontend/test/preuvesApi.test.js`.

Lors de la vérification de cette version (P2), la suite backend exécutée dans l’image Docker a donné **269 réussites et 8 tests ignorés**; les tests frontend (`npm test`) ont donné **34 réussites**, et le build Vite s’est terminé sans erreur. Les tests PostgreSQL restent ignorés sans `TEST_POSTGRESQL_URL` dédiée; les tests biométriques dépendant des captures/modèle sont également conditionnels. Ces résultats ne remplacent pas la vérification sous PostgreSQL/Compose ni une revue par un autre membre.

## Références

- Royaume du Maroc, loi n° 09-08, notamment art. 1 à 9, 12, 21 et 23 : [texte publié par l’AMDI](https://www.amdie.gov.ma/wp-content/uploads/2024/02/Loi-n%C2%B0-09-08.pdf).
- CNDP, [Délibération n° 478-2013 sur les dispositifs biométriques de contrôle d’accès](https://www.cndp.ma/wp-content/uploads/2023/01/deliberation-n-478-2013-01-11-2013.pdf).
- CNDP, [procédure de notification des traitements](https://www.cndp.ma/wp-content/uploads/2025/07/CNDP_Procedure-de-Notification-des-traitements_20250724.pdf) et [conditions de notification et de sécurité](https://www.cndp.ma/conditions/).
- CNDP, [FAQ — exemples de données personnelles et formalités](https://www.cndp.ma/faq/).
- Dossier de conception du projet, sections 2, 3.2 et 3.3; fiche des tâches, F3/F4 et contribution d’Aya.
