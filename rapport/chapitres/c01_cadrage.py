"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""

I_1 = [{'type': 'p',
  'text': 'Ce chapitre transforme le sujet général de confiance numérique en un cas d’usage délimité. Il '
          'précise les ressources à protéger, les acteurs, les scénarios, les exigences et les critères qui '
          'serviront aux chapitres de conception et de validation. Le cadrage s’appuie sur le cahier des '
          'charges v2.0.0 et sur les fonctions effectivement présentes dans le dépôt [1, 2].'}]

I_2 = [{'type': 'p',
  'text': 'Le scénario retenu est un espace applicatif de démonstration dans lequel des agents déposent, '
          'consultent et, sous certaines conditions, transfèrent ou exportent des fichiers de preuve. Le '
          'déposant est l’agent qui crée la ressource; l’enquêteur peut consulter les preuves auxquelles '
          'l’application lui donne accès; l’administrateur gère les agents et leurs habilitations; '
          'l’auditeur consulte l’historique et l’état de vérification du journal. Les rôles sont codés côté '
          'serveur et ne sont pas de simples filtres d’interface.'},
 {'type': 'p',
  'text': 'Les ressources protégées comprennent le contenu chiffré des fichiers, leurs métadonnées et '
          'empreintes SHA-256, les gabarits biométriques, les clés cryptographiques, les demandes de '
          'transfert/export et les événements d’audit. Le système travaille sur des fichiers JPG, PNG ou PDF '
          'pour le dépôt de preuve; la taille d’un fichier est limitée à 5 Mio par le service de dépôt '
          'actuel. Les images biométriques transmises à l’enrôlement ou à la vérification sont traitées en '
          'mémoire selon les parcours décrits dans le code; le rapport n’inclut aucune image de personne.'},
 {'type': 'p',
  'text': 'Un mot de passe seul établit principalement la possession d’un secret de compte. Si un compte est '
          'prêté ou compromis, l’attribution de l’action à une personne physique est faible. Le prototype '
          'ajoute la comparaison du visage et de l’empreinte, ainsi qu’une signature cryptographique de défi '
          'liée à l’agent. Cette combinaison améliore l’association technique entre une session et les '
          'facteurs testés, sans prouver que le poste ou le capteur est digne de confiance, que la personne '
          'n’a pas été contrainte, ni que sa clé privée est restée secrète.'},
 {'type': 'p',
  'text': 'Le parcours nominal commence par un enrôlement administré au statut EN_ENROLEMENT, avec une clé '
          'publique et des gabarits chiffrés. La première authentification admissible confirme la possession '
          'de la clé et active l’agent. Le navigateur signe le nonce et les empreintes des captures; le '
          'serveur vérifie signature, qualité, vivant et seuils. L’action demandée reste ensuite soumise au '
          'rôle, à la portée de session, à l’habilitation et à l’affectation au dossier. Une '
          'authentification réussie ne crée pas un droit universel.'},
 {'type': 'p',
  'text': 'Les scénarios de refus comprennent une signature invalide, un nonce expiré ou réutilisé, un agent '
          'suspendu ou révoqué, une acquisition de qualité insuffisante, un score inférieur au seuil, une '
          'modalité manquante, un rôle non autorisé, une preuve altérée ou une demande de transfert/export '
          'non approuvée. Le mode alternatif F8 est lui-même soumis à la validation d’un second agent, au '
          'mot de passe, à TOTP et à la signature du nonce; le jeton émis est de portée CONSULTATION et ne '
          'donne pas les opérations de dépôt, de transfert ou d’export.'},
 {'type': 'p',
  'text': 'Les dossiers représentent un périmètre logique d’affaire. L’administrateur crée un dossier et '
          'affecte explicitement des opérateurs; toute nouvelle preuve doit lui être rattachée. Les '
          'anciennes preuves dont dossier_id est vide restent invisibles aux opérateurs jusqu’à '
          'classification administrative. Le détenteur d’une preuve n’est donc pas une alternative à '
          'l’affectation : les contrôles doivent se cumuler lors d’un dépôt, d’une consultation ou d’une '
          'opération F5.'},
 {'type': 'p',
  'text': 'Un stockage de fichiers partagé ou un simple espace protégé par mot de passe ne réunit pas '
          'spontanément ces contrôles : les droits y sont souvent attachés au dossier de fichiers, la trace '
          'n’est pas liée aux transactions et l’intégrité n’est pas contrôlée avant chaque restitution. '
          'Cette comparaison est fonctionnelle; aucune étude comparative de produits commerciaux, de coûts '
          'ou de performances n’a été réalisée.'}]

I_3 = [{'type': 'p',
  'text': 'Le recours à la biométrie doit être justifié au regard d’une finalité précise, de solutions moins '
          'intrusives, de la sensibilité de la ressource, des personnes concernées et des conséquences d’une '
          'erreur. Dans ce prototype, la biométrie est une modalité pédagogique pour étudier une '
          'authentification multimodale et la chaîne de confiance; elle ne constitue pas une nécessité '
          'établie pour un service réel. La loi marocaine n° 09-08 et les formalités décrites par la CNDP '
          'doivent être examinées par le responsable de traitement avant un traitement réel [3, 5, 4].'},
 {'type': 'p',
  'text': 'Un mot de passe seul est simple mais peut être transmis; un jeton matériel ou une clé de '
          'possession représente une alternative moins intrusive à étudier avant tout déploiement. La clé '
          'Ed25519 fournit ici un facteur cryptographique complémentaire, sans PKI. Les deux modalités '
          'biométriques répondent à l’objectif pédagogique, mais augmentent la collecte et peuvent accroître '
          'les faux rejets. F8 propose un accès non biométrique supervisé et limité à la consultation; il ne '
          'remplace pas une procédure humaine de recours.'},
 {'type': 'p',
  'text': 'L’interface de démonstration accepte des échantillons de recherche documentés dans le dépôt. Leur '
          'usage reste limité au cadre pédagogique et aux conditions d’utilisation des jeux d’origine [6, 7, '
          '8]. Aucun test de biais par genre, âge ou origine n’est annoncé, et les sujets biométriques ne '
          'sont pas représentatifs d’une population d’utilisateurs.'}]

I_4 = [{'type': 'p',
  'text': 'Le [[tab:cadrage_exigences]] relie E01–E12 aux contrôles étudiés. Ces identifiants constituent '
          'une grille de synthèse et non une transcription juridique. Les dossiers assignés, la séparation '
          'de la démo et le profil HTTPS sont des extensions d’implémentation; aucune exigence spécifique '
          'non vérifiée n’est inventée.'},
 {'type': 'h3', 'text': 'Critères de réussite retenus'},
 {'type': 'bullet',
  'text': 'Un agent enrôlé et actif peut obtenir une session uniquement si les contrôles cryptographiques, '
          'biométriques et de statut sont satisfaits.'},
 {'type': 'bullet',
  'text': 'Une capture de faible qualité, un nonce invalide ou rejoué, une modalité insuffisante, un rôle '
          'interdit ou un agent révoqué aboutit à un refus explicite et, lorsqu’applicable, à un événement '
          'de journal.'},
 {'type': 'bullet',
  'text': 'Le dépôt chiffre le contenu et conserve son hash; une consultation ne retourne un fichier que si '
          'le déchiffrement et la comparaison d’intégrité réussissent.'},
 {'type': 'bullet',
  'text': 'Les demandes F5 ne sont exécutées qu’après validation distincte et nouvelle vérification des '
          'conditions d’accès.'},
 {'type': 'bullet',
  'text': 'Les tests et métriques sont restitués avec effectifs, exclusions, environnement et limites; aucun '
          'chiffre non mesuré n’est extrapolé.'},
 {'type': 'table',
  'template': 1,
  'caption': 'Cadrage et exigences du projet',
  'label': 'cadrage_exigences',
  'headers': ['ID', 'Exigence / critère', 'Périmètre / test'],
  'rows': [['E01',
            'Finalité et proportionnalité',
            'Prototype; étude d’alternatives; usage réel non autorisé'],
           ['E02', 'Deux modalités et vérification 1:1', 'Visage ArcFace, empreinte SourceAFIS; F9'],
           ['E03', 'Enrôlement et cycle de vie', 'F1/F7 : états, suspension, révocation'],
           ['E04', 'Comparaison, fusion et décision', 'Seuil fusionné et minimum par modalité'],
           ['E05', 'Preuve cryptographique et fraîcheur', 'Nonce à usage unique, Ed25519, refus du rejeu'],
           ['E06', 'Autorisation et refus', 'Quatre rôles, portée et dossier assigné'],
           ['E07', 'Confidentialité et minimisation', 'AES-GCM, clés distinctes, multipart/tmpfs'],
           ['E08', 'Intégrité des preuves', 'Hash avant restitution, statut SUSPECTE'],
           ['E09', 'Journal et vérifiabilité', 'Chaînage, signature, ancrage local'],
           ['E10', 'Alternative sans biométrie', 'F8 supervisé, TOTP, CONSULTATION'],
           ['E11', 'Évaluation et reproductibilité', 'F9, tests backend/frontend; réserves explicites'],
           ['E12', 'Droit, éthique et risques', 'Loi 09-08/CNDP; aucune autorisation acquise']]}]

I_5 = [{'type': 'p',
  'text': 'Le dépôt Git retrace l’évolution du 3 au 19 décembre 2026. Les premières étapes ont établi l’API, '
          'le modèle métier et les opérations sur les preuves. Les branches suivantes ont intégré '
          'l’authentification, les rôles, la voie alternative, l’enrôlement, la validation à deux personnes '
          'pour F5, le journal signé F6 et le cycle de vie F7. F9 et la règle ET ont suivi l’évaluation '
          'biométrique; SourceAFIS est devenu le comparateur d’empreinte documenté. Les derniers commits ont '
          'renforcé la configuration, les nonces, la vivacité et l’expérience du frontend. Cette chronologie '
          'est tirée du journal Git, et non d’un procès-verbal de répartition de travail.'},
 {'type': 'p',
  'text': 'Le [[tab:organisation_contributions]] présente les contributions repérées dans les documents et '
          'l’historique. Les comptes Git ne mesurent ni les revues, ni les échanges, ni tout le travail '
          'collectif. L’équipe est composée de Tarik Khoumri, Aya Ouzarf, Ayoub El Hardi et Nisrine Achir; '
          'l’encadrant académique est Pr. Abdellah OUAGUID.'},
 {'type': 'h3', 'text': 'Planification rétrospective'},
 {'type': 'bullet',
  'text': 'Jalon de cadrage et mise en place : dépôt initial et socle backend, 3–4 décembre.'},
 {'type': 'bullet',
  'text': 'Développement des fonctionnalités principales et intégration initiale : 5–8 décembre.'},
 {'type': 'bullet',
  'text': 'Compléments de traçabilité, évaluation biométrique et correction de l’empreinte : 11–13 '
          'décembre.'},
 {'type': 'bullet',
  'text': 'Durcissement, intégration finale et stabilisation de l’interface : 14–19 décembre.'},
 {'type': 'bullet',
  'text': 'Rédaction de la première version du rapport : remise indiquée au 20 décembre 2026.'},
 {'type': 'table',
  'template': 2,
  'caption': 'Organisation et contributions',
  'label': 'organisation_contributions',
  'headers': ['Membre', 'Responsabilité / contribution', 'Preuve / jalon'],
  'rows': [['Tarik Khoumri',
            'Intégration, CI, frontend, RBAC et durcissement',
            'Historique Git, merges, interface'],
           ['Aya Ouzarf',
            'Dépôt/consultation F3/F4, intégrité et interface',
            'docs/rapport_aya.md; commits F3/F4'],
           ['Ayoub El Hardi',
            'Backend, Docker, opérations F5 et journal F6',
            'docs/transfert_export.md; docs/audit_f6.md'],
           ['Nisrine Achir',
            'Biométrie, enrôlement, cycle de vie et F9',
            'docs/biometrie.md; résultats F9']]}]

I_6 = [{'type': 'p',
  'text': 'Le cadrage porte sur un coffre de démonstration combinant vérification faciale et empreinte, '
          'gestion des rôles, chiffrement et audit. La biométrie est retenue pour l’étude du prototype, sans '
          'prétendre qu’elle serait nécessaire ou proportionnée pour une mise en œuvre réelle. Les exigences '
          'de base sont reliées à des fonctions et tests repérables; les lacunes restent explicites. Le '
          'chapitre suivant étudie les principes techniques et normatifs qui éclairent ces choix.'}]
