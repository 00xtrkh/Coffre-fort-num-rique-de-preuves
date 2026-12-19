"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""

COVER_TITLE = 'Coffre-fort numérique de preuves avec chaîne de traçabilité biométrique'

COVER_GROUP = 'Groupe : ICCN-09'

COVER_MEMBERS = 'Présenté par : Tarik Khoumri • Aya Ouzarf • Ayoub El Hardi • Nisrine Achir'

COVER_SUPERVISOR = 'Encadrant académique : Pr. Abdellah OUAGUID'

COVER_DATE_VERSION = 'Date de remise : 20/12/2026 • Version du rapport : 1.0.0'

REMERCIEMENTS = [{'type': 'p',
  'text': 'Nous remercions Pr. Abdellah OUAGUID pour l’encadrement académique de ce projet et l’ENSET '
          'Mohammedia pour le cadre pédagogique. Nous remercions également les membres de l’équipe, Tarik '
          'Khoumri, Aya Ouzarf, Ayoub El Hardi et Nisrine Achir, pour leurs contributions complémentaires à '
          'la conception, au développement, à l’intégration, aux essais et à la rédaction collective.'}]

RESUME_FR = [{'type': 'p',
  'text': 'Ce projet réalise un prototype académique de coffre-fort numérique de preuves. Il associe '
          'vérification 1:1 du visage et de l’empreinte, signature Ed25519 d’un défi à usage unique, rôles, '
          'portées et dossiers assignés. Les preuves et gabarits sont chiffrés par AES-GCM; le journal est '
          'chaîné par SHA-256, signé et périodiquement ancré. Le transfert et l’export nécessitent une '
          'validation distincte. Le durcissement ajoute sessions HttpOnly, clés de navigateur '
          'non-exportables et séparation de la démo. F9 mesure, sur des jeux limités, un FAR de 0,00 % et un '
          'FRR de 9,57 % au seuil de fusion retenu. La validation logicielle rapporte 269 tests backend '
          'réussis, 8 ignorés, 14 avertissements et 34 tests frontend réussis, avec build réussi. Le routage '
          'Nginx de /dossiers reste incomplet. Les résultats ne constituent ni certification, ni '
          'autorisation CNDP, ni validation en conditions réelles.'}]

MOTS_CLES = ('Mots-clés : biométrie multimodale; preuves numériques; dossiers; intégrité; chiffrement; journal signé; '
 'protection des données.')

INTRO_GENERALE = [{'type': 'p',
  'text': 'La numérisation des procédures accroît le volume de fichiers susceptibles d’être mobilisés dans '
          'une enquête : documents, photographies, extractions et autres pièces numériques. Leur '
          'conservation ne peut être réduite à la disponibilité d’un fichier. Il faut aussi pouvoir '
          'expliquer qui l’a déposé, qui l’a consulté, quelles opérations ont été réalisées et si le contenu '
          'remis correspond encore à celui qui a été enregistré. La confiance numérique dépend ainsi de '
          'contrôles complémentaires portant sur l’identité, l’autorisation, la confidentialité, l’intégrité '
          'et la traçabilité.'},
 {'type': 'p',
  'text': 'Le cas étudié est un coffre-fort numérique de preuves auquel des agents habilités accèdent au '
          'moyen d’une vérification biométrique multimodale. Le projet s’inscrit dans le cahier des charges '
          'du module « Système biométrique multimodal de confiance numérique avancée », référentiel v2.0.0 '
          '[1, 2]. Il vise à mettre en œuvre deux modalités biométriques, une authentification '
          'cryptographique complémentaire, un contrôle d’accès par rôles, une protection des données et une '
          'chaîne d’audit vérifiable. Le choix du visage et de l’empreinte est traité comme un sujet d’étude '
          'et non comme une justification automatique de la nécessité d’un traitement biométrique.'},
 {'type': 'p',
  'text': 'La problématique peut se formuler ainsi : comment concevoir et évaluer, dans un environnement '
          'académique maîtrisé, un prototype qui associe l’authentification d’un agent à l’accès à une '
          'preuve, tout en limitant les possibilités de modification silencieuse et en rendant les '
          'opérations contrôlables? Cette question comporte plusieurs dimensions. Une authentification '
          'réussie ne doit pas à elle seule accorder toutes les permissions; une preuve chiffrée doit être '
          'vérifiée avant sa restitution; un journal signé doit permettre la détection de certaines '
          'altérations, sans être présenté comme inviolable face à l’administrateur de l’hôte; enfin, les '
          'résultats biométriques doivent être interprétés en fonction des données et des effectifs '
          'réellement testés.'},
 {'type': 'p',
  'text': 'Le prototype réalisé est un monolithe structuré exposant une API REST FastAPI, une interface '
          'React et une base relationnelle PostgreSQL dans le scénario Docker. Il combine '
          'ArcFace/InsightFace pour le visage, SourceAFIS pour les minuties d’empreinte, MiniFASNet-V2 pour '
          'un contrôle passif du vivant, la signature Ed25519 d’un défi à usage unique et un mécanisme de '
          'fusion assorti d’une règle ET. Les fichiers de preuve sont chiffrés par AES-256-GCM; les clés de '
          'fichier sont enveloppées par une clé maîtresse; les événements sont liés par SHA-256 et signés '
          'par Ed25519. Ces mécanismes sont documentés et évalués dans les limites du code courant.'},
 {'type': 'p',
  'text': 'Le durcissement intégré au commit 138305c du 19 décembre 2026 introduit un périmètre explicite de '
          'dossier, les sessions HttpOnly, les clés privées de navigateur non-exportables et des contrôles '
          'de configuration de production. Ces évolutions sont intégrées dans les chapitres concernés, et '
          'non ajoutées comme des fonctions détachées. Le rapport distingue quatre objets : le dossier '
          'délimite l’accès, la preuve porte le contenu, F5 gouverne une opération sensible et le journal '
          'enregistre l’événement.'},
 {'type': 'p',
  'text': 'La démarche consiste à confronter le rapport au dépôt logiciel, aux tests, aux documents '
          'techniques et aux résultats F9, puis à distinguer systématiquement la fonction implémentée de '
          'l’exigence encore partielle ou non évaluée. La validation logicielle retenue pour cette première '
          'version donne 269 tests backend réussis, 8 ignorés et 14 avertissements dans l’image Docker, 34 '
          'tests frontend réussis et un build Vite réussi. Les tests PostgreSQL restent conditionnels à une '
          'base de test dédiée. Les métriques biométriques sont rapportées avec leurs dénominateurs et leurs '
          'limites; elles ne sont ni extrapolées à une population réelle ni interprétées comme une '
          'certification.'},
 {'type': 'p',
  'text': 'Le périmètre est celui d’un prototype pédagogique : aucune pièce d’enquête réelle ni donnée '
          'biométrique collectée pour une exploitation réelle n’est visée. Les jeux de recherche ne sont pas '
          'pour autant des données anonymes ou synthétiques. Le système n’est pas une plateforme judiciaire '
          'homologuée et ne remplace pas la collecte forensique. Un overlay Caddy/Let’s Encrypt est fourni '
          'pour HTTPS, mais son déploiement public et son certificat ne sont pas attestés ici. La purge '
          'générale, la sauvegarde/restauration, l’ancrage distant et les tests de biais restent non '
          'démontrés. Le cadre marocain et les démarches CNDP guident une analyse ultérieure, sans '
          'revendication d’autorisation ou de conformité acquise [3, 4].'},
 {'type': 'p',
  'text': 'Le rapport suit le plan pédagogique : le chapitre I cadre le besoin, le cas d’usage et les '
          'exigences; le chapitre II étudie les modalités, les mécanismes de confiance et le contexte '
          'réglementaire; le chapitre III décrit la conception et les flux; le chapitre IV présente la '
          'réalisation et la reproductibilité; le chapitre V expose l’évaluation, les tests, les écarts et '
          'les risques. Une conclusion générale, les références et trois annexes complètent le document.'}]

ABREVIATIONS = [['AAD', 'Données associées authentifiées'],
 ['AES-GCM', 'Chiffrement AES en mode Galois/Counter'],
 ['AIPD', 'Analyse d’impact relative à la protection des données'],
 ['API', 'Interface de programmation applicative'],
 ['CNDP', 'Commission nationale de contrôle de la protection des données à caractère personnel'],
 ['EER', 'Taux d’erreur égale'],
 ['F1–F9', 'Fonctions du prototype, de l’enrôlement à l’évaluation'],
 ['FAR', 'Taux de fausses acceptations'],
 ['FRR', 'Taux de faux rejets'],
 ['FTA / FTE', 'Échec d’acquisition / échec d’enrôlement'],
 ['FVC2002-B', 'Sous-ensemble B de la compétition de vérification d’empreintes 2002'],
 ['JWT', 'Jeton de session JSON signé'],
 ['LFW', 'Labeled Faces in the Wild, corpus de visages'],
 ['PFM', 'Projet de fin de module'],
 ['RBAC', 'Contrôle d’accès fondé sur les rôles'],
 ['REST', 'Style d’architecture des interfaces HTTP'],
 ['RGPD', 'Règlement général sur la protection des données'],
 ['SHA-256', 'Fonction de hachage à sortie de 256 bits'],
 ['TLS', 'Sécurité de la couche transport'],
 ['TOCTOU', 'Écart entre moment du contrôle et moment d’utilisation'],
 ['TOTP', 'Code à usage unique fondé sur le temps'],
 ['WORM', 'Stockage à écriture unique et lectures multiples']]

ABSTRACT_FR = [{'type': 'p',
  'text': 'Le travail présente un coffre de preuves académique combinant deux modalités biométriques et une '
          'signature de défi, avec contrôle des dossiers, chiffrement et journal signé. La fusion de test '
          'atteint 0,00 % de fausses acceptations observées et 9,57 % de faux rejets dans F9; ces valeurs '
          'restent limitées aux corpus étudiés. Les tests logiciels réussis ne valident pas un déploiement '
          'public, une population réelle ou une conformité juridique. Les captures ont nécessité une '
          'adaptation locale du routage /dossiers. Le profil HTTPS et les contrôles de production fournis ne '
          'constituent ni certificat effectivement obtenu dans ce dossier ni autorisation CNDP. La gestion '
          'des clés, la rétention, la restauration, les biais et les attaques de présentation demandent des '
          'validations complémentaires.'}]
