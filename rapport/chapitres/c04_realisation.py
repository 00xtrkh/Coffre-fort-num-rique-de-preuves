"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""

IV_1 = [{'type': 'p',
  'text': 'Ce chapitre décrit la version intégrée au commit 138305c, fusion du durcissement 4642b45 le 19 '
          'décembre 2026. Les fonctions de dossiers, sessions et protection des uploads appartiennent à cet '
          'état courant. Les captures montrent une démonstration isolée avec des comptes et fichiers de '
          'test; elles ne montrent ni une affaire réelle ni un déploiement public certifié.'}]

IV_2 = [{'type': 'p',
  'text': 'Le backend documenté utilise Python 3.14.6, FastAPI 0.165.1, Uvicorn 0.55.0, SQLAlchemy 2.x et '
          'PostgreSQL 17.12. Les tests emploient Pytest 9.2.0 et HTTPX 0.29.0. La biométrie mobilise NumPy, '
          'OpenCV, InsightFace/ArcFace, ONNX Runtime et SourceAFIS Java 3.18.1 via JPype; Java 17 ou plus '
          'récent est requis hors image préparée. Le frontend associe React 19.3.1, Vite 8.4.1 et Node 24. '
          'Docker Compose 5.5.1 figure dans l’environnement vérifié. La version du rapport 1.0.0 ne doit pas '
          'être confondue avec celle du package frontend, 0.1.0.'},
 {'type': 'p',
  'text': 'Les services Compose sont db, backend, frontend et audit-anchor-worker, avec des volumes '
          'distincts pour PostgreSQL, fichiers chiffrés et ancrages. La séparation logique n’est pas une '
          'séparation physique. Les images et modèles pré-entraînés ont leurs dépendances, poids et '
          'conditions d’usage : l’installation du code ne garantit pas que les modèles seront présents, '
          'téléchargés ou chargés dans un nouvel environnement.'},
 {'type': 'p',
  'text': 'frontend/DATASETS.md documente les exemples LFW et SOCOFing destinés à la démo [6, 8]. F9 utilise '
          'LFW et FVC2002-B [7]. Les données de recherche ne sont pas des personnes recrutées pour ce '
          'projet, mais elles ne sont pas pour autant artificielles ou libres de toute restriction. Le '
          'rapport ne reproduit aucune capture biométrique brute. La fusion chimérique associe deux corpus '
          'et non deux modalités acquises sur la même population naturelle.'},
 {'type': 'p',
  'text': 'Les actifs de démo sont exclus du build par défaut avec VITE_DEMO_ENABLED=false. '
          'docker-compose.demo.yml constitue un profil explicite et isolé; les scripts refusent '
          'APP_ENV=production et imposent un mot de passe de démonstration explicite d’au moins seize '
          'caractères. Cette séparation évite de présenter des raccourcis pédagogiques comme des fonctions '
          'normales de production.'}]

IV_3 = [{'type': 'p',
  'text': 'app/api contient les routes et dépendances; app/biometrie charge et analyse les captures sans '
          'connaître la persistance; app/decision applique les seuils; app/securite regroupe signatures, '
          'sessions, nonces, chiffrement, contrôles de configuration, multipart et RBAC; app/stockage porte '
          'les modèles et services persistants. Cette organisation limite les couplages, sans transformer le '
          'système en services distribués.'},
 {'type': 'p',
  'text': 'init_db() initialise ou complète le schéma et ses protections. Les migrations de dossiers '
          'permettent de classer les preuves historiques au lieu de leur attribuer implicitement un dossier '
          'public. Les anciennes lignes sans dossier restent masquées aux opérateurs. Les chemins '
          'list/detail/consult/export/transfert réappliquent les affectations; une référence de preuve '
          'connue ne dispense pas d’autorisation.'},
 {'type': 'p',
  'text': 'POST /agents applique unicité, types, qualité et chiffrement avec AAD. POST /auth/defi crée le '
          'défi, puis POST /auth/verifier consomme le nonce avant les autres contrôles. Le nonce du code '
          'expire par défaut après 60 secondes, avec possibilité de configuration; cette valeur se distingue '
          'de la durée de session biométrique par défaut de 300 secondes. Les erreurs de qualité ne sont pas '
          'comptées comme un faux appariement; les défaillances des contrôles obligatoires ne donnent pas de '
          'repli permissif.'},
 {'type': 'p',
  'text': 'POST /preuves reçoit un fichier JPG, PNG ou PDF de 5 Mio au plus, dans les bornes de requête. '
          'L’interface peut itérer sur plusieurs fichiers, mais cela ne signifie pas que chaque appel '
          'accepte une arborescence non bornée. Le SHA-256 décrit le contenu reçu; la base reçoit les '
          'métadonnées et la clé enveloppée; le volume reçoit le chiffré. GET /preuves/{id} ne restitue '
          'qu’après contrôle d’intégrité. Une autorisation de lecture n’équivaut pas à une autorisation '
          'd’export F5.'},
 {'type': 'p',
  'text': 'F5 suit demande, décision par second agent distinct, puis exécution. Le demandeur doit satisfaire '
          'rôle, portée COMPLETE, dossier et détention; le destinataire de transfert doit être actif et '
          'admissible. L’auto-approbation est refusée. Les états EN_ATTENTE, APPROUVEE, REFUSEE, EXECUTEE, '
          'ECHEC et EXPIREE rendent les étapes visibles. La durée par défaut est de 86 400 secondes, '
          'configurable entre 60 secondes et sept jours. L’exécution revalide les conditions et verrouille '
          'la demande en PostgreSQL.'},
 {'type': 'p',
  'text': 'Le transfert change le détenteur sans déplacer le fichier. L’export construit en mémoire un ZIP '
          'contenant preuve/<nom> et rapport_integrite.json, avec indication no-store. Les conditions '
          'd’intégrité sont revérifiées; cependant un stockage modifiable peut changer entre '
          'lecture/vérification et commit SQL. Cette fenêtre TOCTOU est documentée : le verrou de demande ne '
          'rend pas le fichier immuable. Un stockage versionné ou une stratégie adaptée reste à concevoir et '
          'à valider.'}]

IV_4 = [{'type': 'p',
  'text': 'La signature client utilise WebCrypto et la base IndexedDB coffre-agent-keys-v1. Le parcours '
          'normal n’affiche plus de graine privée ni de JWT copiable. En mode cookie, le navigateur adresse '
          'les requêtes de même origine avec une session HttpOnly. Le bearer reste réservé au développement; '
          'AUTH_ALLOW_BEARER=false et AUTH_COOKIE_MODE activé font partie du profil de production.'},
 {'type': 'p',
  'text': 'F6 conserve le format historique v0 et le format canonique v1, avec hash précédent, hash courant, '
          'signature et identifiant de clé. Les déclencheurs append-only empêchent les mises à '
          'jour/suppressions ordinaires. Le verrou consultatif PostgreSQL 684231507 sérialise les ajouts; il '
          'ne doit pas être déclaré validé par SQLite. Les actions sensibles partagent une transaction avec '
          'l’audit obligatoire et doivent échouer si celui-ci échoue.'},
 {'type': 'p',
  'text': 'Le worker écrit des ancrages JSONL signés et un témoin de tête après vérification. GET '
          '/audit/verification et GET /audit/entrees exposent des résultats et une pagination en lecture '
          'seule. Un état EN_RETARD indique une fraîcheur insuffisante et ne se confond pas avec une '
          'signature invalide. Une validation courante de chaîne ne prouve pas qu’aucun événement n’a jamais '
          'été omis en dehors de l’application, ni que la copie locale résiste à une perte de l’hôte.'},
 {'type': 'p',
  'text': 'Les sept captures suivantes sont assainies : pas de jeton, secret TOTP, graine, clé privée ou '
          'biométrie brute. Les pseudonymes, références de dossier et noms de fichiers sont des éléments de '
          'démonstration. Elles illustrent l’interface et ses messages, sans constituer un procès-verbal '
          'exhaustif de recette.'},
 {'type': 'p',
  'text': 'Limite d’intégration importante : frontend/nginx.conf ne relaie pas /dossiers dans le mode '
          'Docker/Nginx actuel. Pour ces captures, Playwright interceptait ces requêtes vers l’API locale '
          '127.0.0.1:8000. L’écran dossiers ne prouve donc pas que le chemin Nginx livré fonctionne sans '
          'adaptation. Ce contournement de capture est documenté, et aucune correction du proxy n’est '
          'présentée comme déjà intégrée.'},
 {'type': 'p',
  'text': 'L’écran d’authentification présente les facteurs requis et un retour de statut. Le succès reste '
          'décidé côté serveur; l’interface n’expose ni le JWT ni une graine privée. Voir la '
          '[[fig:ui_authentification]].'},
 {'type': 'fig',
  'file': 'ui_01_authentification.png',
  'caption': 'Authentification multimodale sans affichage de secret',
  'label': 'ui_authentification',
  'width': 15,
  'max_height': 10.8},
 {'type': 'p',
  'text': 'L’enrôlement distingue la préparation de clé de l’enregistrement administré. Le rôle, les '
          'captures et le pseudonyme ne remplacent pas une vérification organisationnelle de l’identité. '
          'Voir la [[fig:ui_enrolement]].'},
 {'type': 'fig',
  'file': 'ui_02_enrolement.png',
  'caption': 'Enrôlement administré et clé publique de navigateur',
  'label': 'ui_enrolement',
  'width': 15,
  'max_height': 10.8},
 {'type': 'p',
  'text': 'La vue agents rend visibles les états et opérations de gestion. Une suspension et une révocation '
          'ont des effets différents; les conséquences de conservation restent celles du backend. Voir la '
          '[[fig:ui_agents]].'},
 {'type': 'fig',
  'file': 'ui_03_agents.png',
  'caption': 'Gestion des agents et de leur cycle de vie',
  'label': 'ui_agents',
  'width': 15,
  'max_height': 10.8},
 {'type': 'p',
  'text': 'La vue dossiers illustre la séparation des affaires et l’affectation d’agents. Elle a été '
          'capturée avec l’interception /dossiers annoncée ci-dessus, et non comme validation du proxy '
          'Nginx. Voir la [[fig:ui_dossiers]].'},
 {'type': 'fig',
  'file': 'ui_04_dossiers.png',
  'caption': 'Dossiers et affectations explicites des opérateurs',
  'label': 'ui_dossiers',
  'width': 15,
  'max_height': 10.8},
 {'type': 'p',
  'text': 'La vue preuves associe ressource, dossier et état d’intégrité. La consultation effective '
          'réapplique les contrôles serveur; une ligne visible ne constitue pas une autorisation d’export. '
          'Voir la [[fig:ui_preuves]].'},
 {'type': 'fig',
  'file': 'ui_05_preuves.png',
  'caption': 'Preuves rattachées au dossier et contrôle d’intégrité',
  'label': 'ui_preuves',
  'width': 15,
  'max_height': 10.8},
 {'type': 'p',
  'text': 'L’écran F5 sépare la demande, la décision et l’exécution. Les demandes en attente visibles sont '
          'des objets de démonstration, pas des transferts institutionnels accomplis. Voir la '
          '[[fig:ui_f5]].'},
 {'type': 'fig',
  'file': 'ui_06_f5.png',
  'caption': 'Demandes F5 et validation par une autre personne',
  'label': 'ui_f5',
  'width': 15,
  'max_height': 10.8},
 {'type': 'p',
  'text': 'La vue audit affiche une vérification ponctuelle de chaîne et d’ancrages. L’état à jour observé '
          'dans la démo ne prouve ni un WORM distant ni une disponibilité continue. Voir la '
          '[[fig:ui_audit]].'},
 {'type': 'fig',
  'file': 'ui_07_audit.png',
  'caption': 'Journal paginé et vérification de la chaîne d’audit',
  'label': 'ui_audit',
  'width': 15,
  'max_height': 10.8}]

IV_5 = [{'type': 'p',
  'text': 'L’historique retrace des incréments du 3 au 19 décembre 2026 : socle, fonctions F1–F8, F9, '
          'adoption de SourceAFIS, contrôle du vivant puis durcissement. Le commit de référence du logiciel '
          'est 138305c; les modifications de rapport restent locales. Les contributions sont collectives et '
          'les dates de commit ne valent pas validation pédagogique. Le [[tab:journal_suivi]] en annexe '
          'résume les jalons vérifiables.'},
 {'type': 'p',
  'text': 'Le README et .env.example documentent dépendances, préparation des secrets et démarrage. '
          'APP_ENV=production échoue de manière fermée si manquent origine publique HTTPS, cookie HttpOnly, '
          'refus bearer, détection du vivant, exclusion des actifs de démo ou champs de '
          'rétention/gouvernance. Ces vérifications évitent un oubli de configuration; elles ne certifient '
          'ni la légalité des durées saisies ni la présence d’une purge réelle.'},
 {'type': 'p',
  'text': 'La validation retenue rapporte 269 tests backend réussis, 8 ignorés et 14 avertissements dans '
          'l’image Docker; 34 tests frontend passent et le build Vite réussit. Les huit ignorés dépendent de '
          'l’environnement, de SQLite ou d’une URL PostgreSQL dédiée. Ils ne sont pas comptés comme réussis. '
          'Les commandes reproductibles sont fournies en annexe B; aucune durée d’exécution ancienne n’est '
          'présentée comme celle de cette version.'},
 {'type': 'p',
  'text': 'La limitation de débit renvoie 429 avec Retry-After. Ses compteurs en mémoire par IP et agent '
          'supposent un seul processus backend et un proxy de confiance fournissant X-Real-IP. Une extension '
          'multiprocessus demanderait un état partagé et une nouvelle validation. /health vérifie que '
          'FastAPI répond, avec avertissement si le vivant est désactivé; il ne prouve pas une disponibilité '
          'métier de bout en bout.'},
 {'type': 'p',
  'text': 'Le build et les tests ne démontrent pas un démarrage depuis une machine neuve, une migration '
          'complète de données réelles ou une restauration après sinistre. L’essai Playwright avec '
          'adaptation de routage est une preuve d’interface limitée. Les essais de certificat public, '
          'caméra/capteur réel, concurrence PostgreSQL dédiée, sauvegarde/restauration et charge restent à '
          'produire.'}]

IV_6 = [{'type': 'p',
  'text': 'L’intégration réalise les parcours métier, le périmètre des dossiers, la session protégée, les '
          'clés locales non-exportables, les protections multipart et le journal vérifiable. L’overlay HTTPS '
          'existe, mais un déploiement public n’est pas attesté. Le routage Nginx de /dossiers est un écart '
          'concret; les tests ignorés, l’exploitation des clés, la purge générale, la sauvegarde et '
          'l’immuabilité distante restent des réserves. Le chapitre suivant sépare résultats mesurés et '
          'garanties non établies.'}]
