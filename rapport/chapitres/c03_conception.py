"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""

III_1 = [{'type': 'p',
  'text': 'La conception présentée correspond au code intégré au 19 décembre 2026. Elle distingue le '
          'navigateur, les services HTTP, les modules métier, PostgreSQL, le stockage des preuves et le '
          'worker d’ancrage. Les onze diagrammes décrivent les flux réellement implémentés; leurs sources de '
          'génération accompagnent le rapport. Les figures sont des modèles explicatifs, pas des traces '
          'd’exécution ou une preuve de certification.'}]

III_2 = [{'type': 'p',
  'text': 'L’application est un monolithe FastAPI modulaire associé à une interface React. Nginx sert les '
          'ressources statiques et relaie les routes configurées. PostgreSQL conserve les identités '
          'pseudonymes, habilitations, dossiers, affectations, gabarits chiffrés, défis, métadonnées des '
          'preuves et événements. Les fichiers chiffrés sont conservés hors des tables dans le volume '
          'proof_storage. Un worker distinct vérifie le journal et produit ses ancrages. La '
          '[[fig:architecture]] expose ces responsabilités.'},
 {'type': 'p',
  'text': 'Les familles REST sont /auth, /auth/alternatif, /agents, /dossiers, /preuves, '
          '/operations-preuves, /audit et /health. Le backend revalide l’état courant de l’agent, son '
          'habilitation, son rôle, la portée de la session et le dossier; l’interface n’est jamais '
          'l’autorité finale. Les données biométriques brutes traversent la frontière HTTP et sont traitées '
          'en mémoire; leurs représentations chiffrées seules sont persistées par le parcours biométrique.'},
 {'type': 'p',
  'text': 'Le backend détient les clés maîtresses applicatives et la clé de signature du journal, mais pas '
          'la clé privée d’ancrage : la variable correspondante est vide dans son service Compose. Le worker '
          'détient cette dernière et les clés publiques de vérification du journal. Le volume audit_anchors '
          'est monté en lecture seule côté API. Cette séparation réduit le pouvoir d’un processus, sans '
          'établir une indépendance d’administration : base et ancrages restent sur le même hôte Docker.'},
 {'type': 'p',
  'text': 'Le Compose local publie ses ports sur la boucle locale et ne fournit pas à lui seul un accès '
          'public sécurisé. L’overlay docker-compose.https.yml ajoute Caddy et l’obtention/renouvellement '
          'des certificats Let’s Encrypt après configuration DNS. Cela protège le transport HTTPS prévu, '
          'sans preuve ici d’une émission réelle de certificat, de haute disponibilité ou de sécurisation de '
          'tous les échanges internes.'},
 {'type': 'fig',
  'file': '02_architecture.png',
  'caption': 'Architecture réelle, flux et frontières de confiance',
  'label': 'architecture',
  'width': 15,
  'max_height': 10.5}]

III_3 = [{'type': 'p',
  'text': 'La [[fig:cas_utilisation]] distingue le déposant, l’enquêteur, l’administrateur et l’auditeur. '
          'Les fonctions de dossier ne se confondent pas avec celles des preuves : créer une affaire et y '
          'affecter un agent relève de l’administration; déposer et consulter relèvent des permissions '
          'métier; lire le journal relève de l’audit. F5 ajoute une décision par une seconde personne sans '
          'supprimer les contrôles de dossier.'},
 {'type': 'fig',
  'file': '01_cas_utilisation.png',
  'caption': 'Acteurs, dossiers et cas d’utilisation',
  'label': 'cas_utilisation',
  'width': 15,
  'max_height': 10.5},
 {'type': 'p',
  'text': 'Le modèle courant comprend onze tables SQLAlchemy : role, agent, gabarit_biometrique, defi_nonce, '
          'dossier, dossier_agent, preuve, journal_audit, acces_alternatif, demande_acces_alterne et '
          'demande_validation. Les deux tables de dossiers étendent les neuf tables historiques. La '
          '[[fig:modele_donnees]] représente leurs principales associations. Les identifiants sont des '
          'chaînes VARCHAR(36), et non un type SQL UUID natif.'},
 {'type': 'p',
  'text': 'dossier_agent porte une clé primaire composée dossier_id/agent_id et la trace d’affectation; '
          'preuve.dossier_id référence dossier.id, tout en restant nullable pour la migration historique. '
          'Les contrôles applicatifs cachent ces anciennes preuves tant qu’elles ne sont pas classées. Les '
          'champs preuve.depose_par et preuve.detenteur_actuel restent des références logiques sans '
          'contrainte FK SQL déclarée; toutes les relations dessinées ne sont donc pas des contraintes de '
          'base.'},
 {'type': 'fig',
  'file': '03_modele_donnees.png',
  'caption': 'Modèle courant à onze tables et périmètre des dossiers',
  'label': 'modele_donnees',
  'width': 15,
  'max_height': 16}]

III_4 = [{'type': 'p',
  'text': 'L’enrôlement F1 est réservé à l’administration autorisée. La paire de signature est produite côté '
          'navigateur; la clé privée non-exportable n’est pas transmise. L’API contrôle les tailles, le '
          'pseudonyme, le rôle, l’unicité de clé et la qualité des captures. Le visage produit une moyenne '
          'renormalisée de descripteurs; les empreintes conservent les représentations nécessaires au '
          'meilleur appariement. Les gabarits sérialisés sont chiffrés avec des données associées liant '
          'agent et modalité. Agent, références et événement sont enregistrés de manière cohérente. La '
          '[[fig:seq_enrolement]] décrit ce parcours.'},
 {'type': 'fig',
  'file': '04_sequence_enrolement.png',
  'caption': 'Enrôlement administré et préparation de l’activation',
  'label': 'seq_enrolement',
  'width': 15,
  'max_height': 10.5},
 {'type': 'p',
  'text': 'À la connexion, le serveur émet un nonce aléatoire de 32 octets lié à l’agent et à une '
          'expiration. Le client signe le message nonce|SHA256(visage)|SHA256(empreinte). Le serveur '
          'consomme et valide le défi avant la suite du traitement : même un échec ultérieur ne permet pas '
          'de le rejouer. Il vérifie ensuite la signature, les gabarits, la qualité et le contrôle passif du '
          'vivant. La [[fig:seq_auth_ok]] sépare ces étapes de l’émission de session.'},
 {'type': 'p',
  'text': 'La décision calcule une somme pondérée des scores avec poids normalisés, par défaut 0,5/0,5. Elle '
          'exige simultanément un score fusionné au moins égal à 0,348, un visage au moins égal à 0,6683 et '
          'une empreinte au moins égale à 0,2124. Les paramètres sont configurables et issus du protocole '
          'F9. Une modalité absente ou un score non admissible n’est pas compensé par l’autre modalité. Une '
          'erreur de qualité appelle une nouvelle acquisition et ne signifie pas une identité imposteur.'},
 {'type': 'fig',
  'file': '05_sequence_authentification.png',
  'caption': 'Authentification nominale, anti-rejeu et session',
  'label': 'seq_auth_ok',
  'width': 15,
  'max_height': 14},
 {'type': 'p',
  'text': 'F3 commence par vérifier le rôle, la portée COMPLETE et l’affectation au dossier sélectionné. '
          'Après validation du fichier, le service calcule SHA-256, génère une clé AES-256-GCM propre au '
          'fichier et enveloppe cette clé avec PROOF_MASTER_KEY. Le volume reçoit uniquement le chiffré. La '
          'transaction associe métadonnées, dossier et événement d’audit; l’échec de l’audit obligatoire '
          'annule l’opération et entraîne le retrait du nouveau fichier dans le parcours prévu. Les fichiers '
          'et PostgreSQL ne constituent toutefois pas une transaction distribuée.'}]

III_5 = [{'type': 'p',
  'text': 'L’identité applicative comporte pseudonyme, rôle, statut, clé publique unique, fin d’habilitation '
          'éventuelle et compteur d’échecs. EN_ENROLEMENT précède ACTIF; SUSPENDU bloque l’usage sans '
          'effacer les gabarits; REVOQUE est définitif et supprime les gabarits. Les requêtes recontrôlent '
          'l’état courant, ce qui bloque une session dont le jeton n’a pas encore expiré. La trace d’agent '
          'et les événements ne sont pas effacés avec les références biométriques.'},
 {'type': 'p',
  'text': 'Les refus couvrent défi périmé ou consommé, signature invalide, agent non habilité, qualité '
          'insuffisante, vivant refusé, règle multimodale non satisfaite, rôle interdit et dossier non '
          'assigné. La [[fig:seq_auth_refus]] illustre l’absence de session après échec. Le verrouillage par '
          'défaut intervient après cinq échecs comptabilisés pendant 900 secondes. Une signature Ed25519 '
          'invalide ne doit pas permettre à un tiers de verrouiller un compte connu : ce cas ne majore plus '
          'le compteur. Les nonces soumis restent consommés.'},
 {'type': 'fig',
  'file': '06_sequence_authentification_refus.png',
  'caption': 'Refus, verrouillage et absence d’autorisation implicite',
  'label': 'seq_auth_refus',
  'width': 15,
  'max_height': 10.5},
 {'type': 'p',
  'text': 'Le [[tab:rbac]] résume les droits et conditions, sans remplacer les dépendances de sécurité des '
          'routes. Le rôle décide de la famille d’action; la portée décide du niveau de session; le dossier '
          'restreint la ressource; le statut et l’habilitation conditionnent l’ensemble. Le détenteur actuel '
          'intervient en plus dans F5. Aucune de ces vérifications ne doit être déduite du seul fait qu’un '
          'bouton est affiché.'},
 {'type': 'p',
  'text': 'Le mode alternatif F8 comporte une demande motivée, une validation par un second agent, un mot de '
          'passe protégé par Argon2id, un code TOTP et la signature du nonce. Le dernier pas TOTP accepté '
          'est mémorisé pour empêcher sa réutilisation, avec tolérance temporelle de plus ou moins un pas. '
          'La demande expire par défaut après 600 secondes avec quota d’une utilisation; la session '
          'CONSULTATION dure 120 secondes. Elle ne permet ni dépôt, ni transfert, ni export, ni '
          'administration.'},
 {'type': 'table',
  'template': 3,
  'caption': 'Matrice RBAC, portées et dossiers',
  'label': 'rbac',
  'headers': ['Rôle', 'Ressource / action', 'Autorisation / condition'],
  'rows': [['DEPOSANT', 'Dépôt d’une preuve', 'COMPLETE; dossier assigné'],
           ['DEPOSANT / ENQUETEUR', 'Liste et consultation', 'Portée admissible; dossier assigné'],
           ['DEPOSANT / ENQUETEUR',
            'Demande/exécution F5',
            'COMPLETE; détenteur; dossier; conditions revérifiées'],
           ['DEPOSANT / ENQUETEUR', 'Approbation/refus F5', 'COMPLETE; autre agent; dossier admissible'],
           ['ADMINISTRATEUR',
            'Agents, dossiers, affectations, classification historique',
            'Actif; COMPLETE; pas de droit universel déduit sur le contenu'],
           ['AUDITEUR', 'Historique et vérification', 'Lecture seule; COMPLETE'],
           ['F8 — CONSULTATION',
            'Consultation seulement',
            'Droits métier et dossier conservés; dépôt/F5 interdits']]}]

III_6 = [{'type': 'p',
  'text': 'Les actifs sont les preuves, les gabarits, les identités pseudonymes, les clés, les sessions, les '
          'métadonnées et les journaux. Les menaces considérées comprennent usurpation, rejeu, accès interne '
          'excessif, divulgation, altération de fichiers, perte de clés, indisponibilité, conservation '
          'excessive et compromission de l’administration. Cette analyse simplifiée décrit des contrôles et '
          'leurs limites; elle n’est ni une analyse d’impact approuvée ni un audit indépendant.'},
 {'type': 'p',
  'text': 'La minimisation repose sur la vérification 1:1, les pseudonymes et l’absence de conservation '
          'applicative volontaire des captures brutes. Le multipart est durci pour éviter un débordement sur '
          'disque temporaire avant 32 Mio; /tmp est un tmpfs de 64 Mio avec noexec,nosuid dans Compose. La '
          'mise en tampon des requêtes d’upload est désactivée dans Nginx. Ces dispositions réduisent la '
          'persistance involontaire; elles ne prouvent pas l’effacement certifié des copies, de la mémoire '
          'ou de la mémoire virtuelle de l’hôte.'},
 {'type': 'p',
  'text': 'La confidentialité au repos associe AES-GCM, clés maîtresses distinctes pour preuves, biométrie '
          'et secrets F8, et enveloppement des clés de fichiers. Le [[tab:donnees_conservation]] distingue '
          'chaque catégorie. Les durées de rétention et une référence de gouvernance sont exigées en '
          'configuration de production, mais une variable renseignée ne réalise pas une purge. Le calendrier '
          'juridique, le gel légal, la destruction vérifiable et la restauration restent à organiser.'},
 {'type': 'p',
  'text': 'La session de production utilise coffre_session, cookie HttpOnly, Secure et SameSite strict; le '
          'bearer de développement est désactivé. Les clés d’agent sont des CryptoKey privées '
          'non-exportables dans IndexedDB. Ces choix limitent l’exposition directe des secrets dans '
          'l’interface, sans rendre inoffensive une injection de script ou la compromission du poste. Les '
          'clés de service restent dans la configuration d’exécution; un coffre de secrets opéré, une '
          'rotation testée et une procédure de perte ne sont pas démontrés.'},
 {'type': 'table',
  'template': 4,
  'caption': 'Cartographie des données et conservation',
  'label': 'donnees_conservation',
  'headers': ['Donnée / finalité', 'Stockage / accès', 'Durée / suppression'],
  'rows': [['Captures brutes; extraction',
            'Mémoire; spool borné; /tmp en tmpfs',
            'Pas de persistance volontaire; effacement certifié non démontré'],
           ['Gabarits; vérification 1:1',
            'PostgreSQL; AES-GCM et AAD; API',
            'Suppression à révocation; purge d’échéance non démontrée'],
           ['Preuves et métadonnées',
            'Volume chiffré; clé enveloppée/hash en base',
            'Durée/gel légal à approuver; purge générale absente'],
           ['Dossiers, affectations, identité',
            'PostgreSQL; gestion administrative',
            'Historique conservé; calendrier à établir'],
           ['Journal et ancrages',
            'Base chaînée/signée; JSONL signé local',
            'Pas de WORM distant; rétention à opérer'],
           ['Clés, TOTP, sessions',
            'Configuration; TOTP chiffré; cookie HttpOnly; IndexedDB',
            'Expirations logicielles; rotation et perte à organiser']]}]

III_7 = [{'type': 'p',
  'text': 'La chaîne de preuve distingue dépôt, consultation et incident. La [[fig:seq_depot]] relie le '
          'dossier au chiffrement et à l’audit. La [[fig:seq_consultation]] impose le déchiffrement et le '
          'recalcul du hash avant restitution. La [[fig:seq_alerte]] montre qu’une erreur d’intégrité bloque '
          'le fichier, place la preuve à l’état SUSPECTE et enregistre ALERTE_INTEGRITE; cette action ne '
          'répare pas le contenu et doit ouvrir une procédure humaine.'},
 {'type': 'fig',
  'file': '07_sequence_depot_preuve.png',
  'caption': 'Dépôt dans un dossier assigné, chiffrement et audit',
  'label': 'seq_depot',
  'width': 15,
  'max_height': 10.5},
 {'type': 'fig',
  'file': '08_sequence_consultation.png',
  'caption': 'Consultation autorisée et vérification avant restitution',
  'label': 'seq_consultation',
  'width': 15,
  'max_height': 10.5},
 {'type': 'fig',
  'file': '09_sequence_alerte_integrite.png',
  'caption': 'Incident d’intégrité, blocage et statut suspect',
  'label': 'seq_alerte',
  'width': 15,
  'max_height': 10.5},
 {'type': 'p',
  'text': 'F6 relie les événements par SHA-256 et signe les entrées par Ed25519; le worker vérifie la chaîne '
          'avant d’ancrer la tête. La [[fig:seq_ancrage]] distingue la vérification, la signature d’ancrage '
          'et le stockage JSONL. La [[fig:chaine_tracabilite]] résume le lien '
          'identité–dossier–preuve–action–journal. Le contenu reçu au dépôt est la référence de comparaison, '
          'pas une preuve autonome d’origine licite. L’ancrage local ne résiste pas à toutes les '
          'compromissions de l’hôte.'},
 {'type': 'fig',
  'file': '10_sequence_journal_ancrage.png',
  'caption': 'Journal signé et ancrage par un worker séparé',
  'label': 'seq_ancrage',
  'width': 15,
  'max_height': 10.5},
 {'type': 'fig',
  'file': '11_chaine_tracabilite.png',
  'caption': 'Chaîne de traçabilité, du dossier à l’audit',
  'label': 'chaine_tracabilite',
  'width': 15,
  'max_height': 10.5}]
