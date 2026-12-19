"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""

II_1 = [{'type': 'p',
  'text': 'Ce chapitre présente les notions nécessaires pour comprendre la vérification biométrique, les '
          'preuves cryptographiques et le contexte de protection des données. Il ne cherche pas à proposer '
          'une revue exhaustive de la biométrie ou de la réglementation. Chaque choix est rapporté au '
          'prototype et accompagné de ses limites.'}]

II_2 = [{'type': 'p',
  'text': 'Un système biométrique de vérification 1:1 compare une capture à la référence associée à une '
          'identité annoncée. Il répond à la question « cette capture correspond-elle au compte indiqué? », '
          'et non « qui est cette personne parmi tous les enrôlés? ». L’identification 1:N comparerait une '
          'capture à une galerie et augmenterait les enjeux de fausse identification, de proportionnalité et '
          'de sécurité. Le code étudié n’implémente pas ce second mode; il est donc exclu du périmètre et '
          'des métriques.'},
 {'type': 'p',
  'text': 'La chaîne biométrique comporte l’acquisition, les contrôles de qualité, l’extraction d’une '
          'représentation, la comparaison à un gabarit, le calcul d’un score et une décision à seuil. Les '
          'résultats dépendent de la qualité des capteurs et des images, du prétraitement, des '
          'caractéristiques démographiques des données, des conditions d’éclairage et de la proximité entre '
          'les acquisitions d’enrôlement et de vérification. Il faut distinguer l’échec d’acquisition (FTA), '
          'l’échec d’enrôlement (FTE), la fausse acceptation et le faux rejet; un défaut de qualité n’est '
          'pas assimilé à un échec d’identité.'},
 {'type': 'h3', 'text': 'Visage : représentation ArcFace'},
 {'type': 'p',
  'text': 'Le prototype utilise InsightFace/ArcFace pour détecter le visage et extraire un vecteur de 512 '
          'composantes flottantes, normalisé. Lors de l’enrôlement, les captures retenues servent à '
          'construire un gabarit moyen renormalisé; à la vérification, la comparaison repose sur une '
          'similarité cosinus dans le code du projet. ArcFace a été présenté comme une méthode '
          'd’apprentissage de représentations faciales avec marge angulaire additive [9]. L’existence d’un '
          'modèle pré-entraîné ne démontre ni sa validité dans la population cible ni l’absence de biais. '
          'L’évaluation F9 utilise LFW et rapporte ses résultats propres, sans prétendre reproduire une '
          'homologation [6].'},
 {'type': 'h3', 'text': 'Empreinte : minuties SourceAFIS'},
 {'type': 'p',
  'text': 'Le comparateur actuel est SourceAFIS, appelé depuis Python par JPype et exécuté sur une machine '
          'virtuelle Java. Il extrait un gabarit de minuties pour chaque capture d’enrôlement et compare la '
          'capture candidate au meilleur des gabarits. Le score exposé par le code du projet est dérivé du '
          'score SourceAFIS divisé par 80, plafonné à 1; cette normalisation interne ne transforme pas le '
          'score en probabilité. La bibliothèque est documentée et publiée sous licence Apache-2.0 [10]. Le '
          'corpus FVC2002-B contient ici 20 doigts et 160 images; cet effectif limité doit guider '
          'l’interprétation des erreurs [7].'},
 {'type': 'h3', 'text': 'Contrôle passif du vivant'},
 {'type': 'p',
  'text': 'Le modèle MiniFASNet-V2 fournit une estimation de vivacité à partir d’une image fixe recadrée sur '
          'le visage, avant la comparaison faciale. Le code applique un seuil initial configurable de 0,5 et '
          'refuse en cas de score insuffisant; si le modèle ne peut pas se charger, le parcours échoue de '
          'façon fermée. Il ne s’agit pas d’un défi actif ou d’une capture vidéo. Le modèle ne garantit pas '
          'la résistance aux écrans, masques, images synthétiques, injection après capture ou attaques '
          'inconnues; aucune mesure F9 d’attaque de présentation n’est rapportée. La documentation du poids '
          'et sa licence sont indiquées dans le dépôt [11].'},
 {'type': 'h3', 'text': 'Fusion des modalités et règle de décision'},
 {'type': 'p',
  'text': 'Une fusion de scores combine des mesures produites par plusieurs comparateurs. Les échelles '
          'biométriques ne sont pas naturellement calibrées de façon identique; une pondération peut donc '
          'masquer l’incertitude si les scores ne sont pas étudiés sur des données séparées. Dans ce projet, '
          'les poids sont de 0,5 pour le visage et 0,5 pour l’empreinte, puis la somme pondérée est comparée '
          'à AUTH_SEUIL. Après la calibration des attaques partielles, une règle supplémentaire impose que '
          'chaque modalité atteigne son seuil minimal. La décision est ainsi l’intersection du seuil de '
          'fusion et des deux seuils individuels, pas une simple somme permissive.'},
 {'type': 'p',
  'text': 'Le score EER décrit un point où FAR et FRR sont approximativement égaux sur un ensemble d’essais; '
          'il n’est pas nécessairement le seuil adapté à l’usage. Un seuil orienté réduction du FAR peut '
          'augmenter le FRR. Les taux doivent être accompagnés de leurs dénominateurs et d’intervalles ou '
          'bornes d’incertitude. Les taux de vérification 1:1 ne doivent pas être présentés comme des '
          'métriques d’identification 1:N.'}]

II_3 = [{'type': 'p',
  'text': 'La chaîne de confiance associe plusieurs garanties distinctes. Le nonce aléatoire prouve la '
          'fraîcheur d’une demande si le serveur le consomme une seule fois; la signature Ed25519 prouve que '
          'le détenteur de la clé privée a signé le message attendu; les captures biométriques contribuent à '
          'la vérification de l’identité annoncée; le rôle et la portée décident ensuite de l’action '
          'permise. Ces preuves ne sont pas interchangeables et aucune ne suffit seule à établir la '
          'confiance dans tout le système.'},
 {'type': 'p',
  'text': 'Ed25519 est décrit par la RFC 8032 [12]. La clé publique associée à l’agent est unique. Dans le '
          'parcours actuel, WebCrypto génère une clé privée non-exportable, conservée dans IndexedDB; le '
          'serveur ne reçoit que la clé publique et des signatures. Cette non-exportabilité limite '
          'l’exposition accidentelle mais ne protège pas contre un script malveillant autorisé à utiliser la '
          'clé sur un poste compromis. Le dispositif n’est pas une PKI institutionnelle, un certificat '
          'qualifié ou une preuve d’identité légale.'},
 {'type': 'p',
  'text': 'Le contrôle d’accès par rôles (RBAC) associe des permissions aux catégories d’agents. Le '
          'prototype distingue DEPOSANT, ENQUETEUR, ADMINISTRATEUR et AUDITEUR; l’état et le rôle courants '
          'de l’agent sont revérifiés côté serveur. Les jetons JWT portent une portée COMPLETE ou '
          'CONSULTATION et une expiration. La portée CONSULTATION du mode F8 réduit le périmètre d’action '
          'sans créer une autorisation métier indépendante. Depuis le durcissement, l’affectation au dossier '
          's’ajoute au RBAC. En production, la session est transportée dans un cookie HttpOnly et non dans '
          'un JWT affiché au client.'},
 {'type': 'p',
  'text': 'Les contenus des preuves sont chiffrés avec AES-256-GCM; chaque contenu reçoit une clé de fichier '
          'aléatoire, ensuite enveloppée par la clé maîtresse des preuves. Les gabarits et secrets TOTP '
          'reposent sur des clés maîtresses séparées. GCM fournit confidentialité et authentification du '
          'chiffré si les clés et nonces cryptographiques sont utilisés correctement; la recommandation NIST '
          'décrit le mode et les contraintes de son emploi [13]. Le hash SHA-256 est utilisé pour comparer '
          'le contenu déchiffré au hash enregistré au dépôt; SHA-256 est spécifié dans le Secure Hash '
          'Standard [14]. Cette égalité ne prouve pas l’origine initiale du contenu.'},
 {'type': 'p',
  'text': 'Le journal lie chaque événement à l’entrée précédente par hash et signe le hash courant. Les '
          'protections append-only en base réduisent les modifications ordinaires par l’application; le '
          'worker écrit périodiquement des ancrages signés sur un volume distinct dans la configuration '
          'Compose. Le compte propriétaire de PostgreSQL, l’administrateur de l’hôte ou une perte simultanée '
          'de la base et du volume d’ancrage restent hors de la garantie. Une réplication WORM indépendante '
          'et administrée séparément n’est pas implémentée.'}]

II_4 = [{'type': 'p',
  'text': 'Le cadre marocain de référence est la loi n° 09-08 relative à la protection des personnes '
          'physiques à l’égard du traitement des données à caractère personnel, promulguée par le dahir n° '
          '1-09-15 du 18 février 2009. Elle encadre notamment l’information, les droits des personnes, les '
          'formalités applicables et les mesures de sécurité. La CNDP met à disposition une procédure '
          'décrivant les dossiers de notification et d’autorisation selon la catégorie de traitement [3, 4]. '
          'L’analyse du présent rapport est pédagogique; elle ne détermine pas à elle seule le responsable, '
          'la base légale ou la formalité qui serait applicable à un projet réel.'},
 {'type': 'p',
  'text': 'La délibération CNDP n° 478-2013 porte spécifiquement sur les dispositifs biométriques de '
          'contrôle d’accès aux locaux et installations. Elle rappelle l’évaluation de la proportionnalité, '
          'l’authentification plutôt que l’identification, la minimisation, la conservation et l’information '
          'des personnes. Le cas du rapport porte sur l’accès à des fichiers dans un coffre numérique, et '
          'non sur le contrôle d’accès physique à un site. Cette délibération est donc citée comme référence '
          'de contexte, pas comme autorisation ou fondement directement transposable; son applicabilité doit '
          'être confirmée auprès de la CNDP [15].'},
 {'type': 'p',
  'text': 'Le règlement général sur la protection des données (RGPD) de l’Union européenne n’est pas '
          'présenté comme automatiquement applicable à un projet marocain. Une application territoriale '
          'pourrait dépendre des personnes concernées, de l’établissement ou des activités visées; cette '
          'analyse factuelle n’est pas disponible. Le RGPD est cité uniquement comme référentiel comparatif '
          'lorsque cela est utile [16].'},
 {'type': 'p',
  'text': 'La CNDP distingue dans ses publications la notion générale de donnée personnelle et les '
          'catégories définies par la loi. Le rapport évite d’affirmer que toute donnée biométrique relève '
          'automatiquement de la qualification stricte de donnée sensible au sens de l’article 1. Les '
          'gabarits, captures et liens entre identité et action sont néanmoins traités comme des '
          'informations à risque élevé dans la conception, compte tenu de leur caractère durable et des '
          'conséquences d’une divulgation. Toute conclusion sur les formalités, consentement, finalité, '
          'conservation et droits doit être établie par le responsable de traitement selon le contexte réel '
          '[5].'}]

II_5 = [{'type': 'p',
  'text': 'FastAPI et React sont retenus pour séparer API et interface tout en gardant un monolithe métier '
          'lisible. PostgreSQL apporte transactions et contraintes relationnelles; SQLite reste utile aux '
          'tests mais ne valide pas ses verrous spécifiques. Une architecture microservices aurait ajouté '
          'des transactions distribuées sans bénéfice démontré pour ce périmètre académique.'},
 {'type': 'p',
  'text': 'Les choix sont guidés par la démonstration vérifiable de la chaîne de confiance plutôt que par '
          'une architecture distribuée complexe, conformément à l’orientation du cahier des charges. FastAPI '
          'et React sont documentés par leurs références officielles [17, 18]. Les versions détaillées et '
          'les contraintes d’exécution sont précisées au chapitre IV.'},
 {'type': 'p',
  'text': 'Pour la voie alternative, Argon2id protège le mot de passe stocké et TOTP fournit des codes '
          'temporaires; le standard Argon2 décrit des profils de dérivation résistants aux attaques mémoire '
          '[19]. Les lignes directrices NIST sur l’authentification numérique constituent un point de '
          'comparaison général, sans remplacer les exigences marocaines ou les décisions du responsable '
          '[20].'},
 {'type': 'p',
  'text': 'Les primitives sont utilisées via les bibliothèques existantes, sans proposition de nouveau '
          'schéma cryptographique. Le choix d’AES-GCM, Ed25519 et SHA-256 vise l’interopérabilité et la '
          'vérification fonctionnelle. L’efficacité de l’ensemble dépend de la configuration, des droits et '
          'de l’exploitation des clés, pas du seul nom des algorithmes.'}]

II_6 = [{'type': 'p',
  'text': 'Le cadre technique distingue l’identité, l’autorisation, la protection des ressources et la '
          'preuve d’audit. Le système combine visage, empreinte et signature, mais les facteurs demeurent '
          'dépendants de la qualité des captures, des clés et du poste. L’étude réglementaire souligne la '
          'nécessité d’une analyse contextualisée, notamment pour l’usage biométrique au Maroc. Ces éléments '
          'guident la conception détaillée des composants et des flux au chapitre III.'}]
