"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""

CONCLUSION_GENERALE = [{'type': 'p',
  'text': 'Le projet avait pour objectif de construire un prototype de coffre-fort de preuves numériques où '
          'la protection du contenu, la vérification d’identité et la traçabilité des opérations sont '
          'pensées comme une chaîne cohérente. La réalisation documentée couvre un parcours 1:1 fondé sur le '
          'visage et l’empreinte, une preuve cryptographique Ed25519, des autorisations RBAC et des '
          'opérations métier qui alimentent un journal chaîné, signé et vérifiable. Elle répond ainsi à une '
          'partie importante du socle fonctionnel du cahier des charges v2.0.0 [1].'},
 {'type': 'p',
  'text': 'Le prototype chiffre les gabarits et les preuves au repos, sépare plusieurs clés maîtres, refuse '
          'le rejeu de défis à usage unique et ne conserve pas les captures brutes lors des parcours '
          'd’enrôlement et de comparaison décrits. Le dépôt d’une preuve calcule un SHA-256; une '
          'consultation vérifie le contenu déchiffré avant de le transmettre. Le transfert et l’export '
          'suivent un cycle de demande et de décision distincte. F6 ajoute une signature Ed25519 par entrée '
          'et un ancrage périodique géré par un worker séparé. Ces mécanismes donnent des contrôles '
          'techniques vérifiables, mais ne prouvent pas à eux seuls l’origine licite d’un fichier, la '
          'qualité de sa collecte initiale ni sa valeur en justice.'},
 {'type': 'p',
  'text': 'L’évaluation F9 a mesuré sur les jeux utilisés un EER visage observé de 0,00 % sur 213 '
          'comparaisons authentiques et 20 661 imposteurs, et un EER empreinte de 4,00 % sur 100 '
          'comparaisons authentiques et 1 900 imposteurs. Sur le sous-ensemble chimérique de test, l’EER de '
          'fusion est 0,11 %; au seuil finalement retenu, le FAR observé est 0,00 % et le FRR 9,57 %. La '
          'règle exigeant simultanément le seuil fusionné et un minimum par modalité a réduit les '
          'acceptations dans les attaques partielles simulées. Ces résultats restent associés à des '
          'effectifs faibles pour l’empreinte, à des sujets chimériques, à une base faciale connue et à '
          'l’absence d’évaluation F9 des attaques de présentation; ils ne constituent pas une garantie de '
          'performance en conditions réelles.'},
 {'type': 'p',
  'text': 'La validation logicielle effectuée pour cette version a donné 269 tests backend réussis et 8 '
          'ignorés dans l’image Docker; les tests d’intégration PostgreSQL n’ont pas été exécutés faute '
          'd’URL de base dédiée. Le frontend a réussi 34 tests et son build Vite. Ces résultats attestent '
          'les scénarios couverts par les suites présentes, non une absence de vulnérabilité ni une '
          'validation complète du déploiement.'},
 {'type': 'p',
  'text': 'Le travail doit donc être considéré comme un prototype académique non certifié. Aucun traitement '
          'réel de données biométriques ou de preuves judiciaires n’est autorisé par le seul fait de cette '
          'réalisation. Avant toute expérimentation avec des personnes ou tout déploiement, il faudrait '
          'déterminer le responsable de traitement, la finalité et la base légale, consulter les exigences '
          'et formalités CNDP applicables, évaluer la proportionnalité, informer les personnes, protéger les '
          'communications par TLS, organiser la gestion et la rotation des clés, définir des durées et '
          'purges vérifiables, fournir une sauvegarde/restauration éprouvée et renforcer l’isolement des '
          'ancrages. Il faudrait aussi mesurer les biais et les attaques de présentation, tester le système '
          'sous PostgreSQL et soumettre le code à des revues indépendantes.'},
 {'type': 'p',
  'text': 'En synthèse, la contribution principale est l’intégration démontrable de contrôles biométriques, '
          'cryptographiques, d’autorisation, d’intégrité et d’audit dans une application cohérente. La '
          'valeur de cette chaîne dépend cependant de la gouvernance, des procédures humaines et des preuves '
          'expérimentales qui l’accompagnent. Les perspectives retenues sont la validation indépendante des '
          'seuils, l’amélioration de l’accessibilité et des recours, l’immuabilité distante du journal, la '
          'maîtrise opérationnelle des clés et une analyse juridique contextualisée avant toute utilisation '
          'réelle.'},
 {'type': 'p',
  'text': 'Le durcissement courant apporte des améliorations vérifiables : preuves limitées aux dossiers '
          'assignés, invisibilité des anciennes preuves non classées, cookies HttpOnly, clés privées de '
          'navigateur non-exportables, isolation de la démo et contrôles de configuration. Ces améliorations '
          'ne masquent pas le défaut de routage /dossiers dans Nginx. Les captures ont nécessité une '
          'interception locale documentée; le livrable n’assimile donc pas la qualité visuelle de '
          'l’interface à la validation du déploiement.'}]

BIBLIOGRAPHIE = ['[1] ENSET Mohammedia. Système biométrique multimodal de confiance numérique avancée — Cahier des charges '
 'du PFM. Référentiel pédagogique v2.0.0, 2026.',
 '[2] ENSET Mohammedia. Guide de rédaction et de validation du PFM — Système biométrique multimodal de '
 'confiance numérique avancée. Référentiel pédagogique commun v2.0.0, 2026.',
 '[3] Royaume du Maroc. Loi n° 09-08 relative à la protection des personnes physiques à l’égard du '
 'traitement des données à caractère personnel, promulguée par le dahir n° 1-09-15 du 18 février 2009, '
 'Bulletin officiel n° 5714 du 5 mars 2009.',
 '[4] CNDP. Procédure de notification des traitements de données à caractère personnel auprès de la CNDP. '
 'Version publiée le 24 juillet 2025. '
 'https://www.cndp.ma/wp-content/uploads/2025/07/CNDP_Procedure-de-Notification-des-traitements_20250724.pdf.',
 '[5] CNDP. Foire aux questions — protection des données à caractère personnel. https://www.cndp.ma/faq/.',
 '[6] Huang, G. B., Ramesh, M., Berg, T. et Learned-Miller, E. Labeled Faces in the Wild: A Database for '
 'Studying Face Recognition in Unconstrained Environments. University of Massachusetts, Amherst, Technical '
 'Report 07-49, 2007.',
 '[7] Maio, D., Maltoni, D., Cappelli, R., Wayman, J. L. et Jain, A. K. FVC2002: Fingerprint Verification '
 'Competition. Proceedings of International Conference on Pattern Recognition (ICPR), 2002.',
 '[8] Shehu, Y. I., Ruiz-Garcia, A., Palade, V. et James, A. Sokoto Coventry Fingerprint Dataset. '
 'arXiv:1807.10609, 2018. https://arxiv.org/abs/1807.10609. Source des exemples de démonstration, distincte '
 'du corpus FVC2002-B de F9.',
 '[9] Deng, J., Guo, J., Xue, N. et Zafeiriou, S. ArcFace: Additive Angular Margin Loss for Deep Face '
 'Recognition. IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR), 2019. DOI : '
 '10.1109/CVPR.2019.00482.',
 '[10] SourceAFIS. Fingerprint recognition SDK — documentation. Version utilisée dans le projet : '
 'bibliothèque Java 3.18.1, licence Apache-2.0. https://sourceafis.machinezoo.com/.',
 '[11] Minivision AI. Silent-Face-Anti-Spoofing. Dépôt logiciel et modèle MiniFASNet-V2; modèle ONNX du '
 'projet issu de la révision d29c875, licence Apache-2.0. '
 'https://github.com/minivision-ai/Silent-Face-Anti-Spoofing.',
 '[12] Josefsson, S. et Liusvaara, I. Edwards-Curve Digital Signature Algorithm (EdDSA). RFC 8032, Internet '
 'Engineering Task Force, janvier 2017. https://www.rfc-editor.org/rfc/rfc8032.',
 '[13] National Institute of Standards and Technology (NIST). Recommendation for Block Cipher Modes of '
 'Operation: Galois/Counter Mode (GCM) and GMAC. SP 800-38D, novembre 2007. '
 'https://doi.org/10.6028/NIST.SP.800-38D.',
 '[14] National Institute of Standards and Technology (NIST). Secure Hash Standard (SHS). FIPS PUB 180-4, '
 'août 2015. https://doi.org/10.6028/NIST.FIPS.180-4.',
 '[15] Commission nationale de contrôle de la protection des données à caractère personnel (CNDP). '
 'Délibération n° 478-2013 du 1er novembre 2013 portant sur les conditions nécessaires à l’utilisation des '
 'dispositifs biométriques pour le contrôle d’accès. PDF officiel : '
 'https://www.cndp.ma/wp-content/uploads/2023/01/deliberation-n-478-2013-01-11-2013.pdf. Son champ porte sur '
 'le contrôle d’accès aux locaux; son applicabilité au coffre de preuves doit être confirmée.',
 '[16] Union européenne. Règlement (UE) 2016/679 du Parlement européen et du Conseil du 27 avril 2016 '
 '(règlement général sur la protection des données), Journal officiel de l’Union européenne L 119, 4 mai '
 '2016. Référence comparative seulement; l’applicabilité territoriale au cas d’usage doit être établie.',
 '[17] FastAPI. FastAPI Documentation. Version du projet 0.165.1. https://fastapi.tiangolo.com/.',
 '[18] Meta Open Source. React Documentation. Version majeure 19, utilisée avec React 19.3.1 dans le projet. '
 'https://react.dev/.',
 '[19] Biryukov, A., Dinu, D. et Khovratovich, D. Argon2 Memory-Hard Function for Password Hashing and '
 'Proof-of-Work Applications. RFC 9106, Internet Engineering Task Force, septembre 2021. '
 'https://www.rfc-editor.org/rfc/rfc9106.',
 '[20] National Institute of Standards and Technology (NIST). Digital Identity Guidelines: Authentication '
 'and Authenticator Management. Special Publication 800-63B, révision 3, 2017, mise à jour 2020. '
 'https://doi.org/10.6028/NIST.SP.800-63b. Édition historique utilisée comme repère, sans revendication de '
 'conformité à l’édition actuelle.']

ANNEXE_A = [{'type': 'p',
  'text': 'Le [[tab:journal_suivi]] synthétise des jalons retrouvés dans Git et la remise prévue. Une date '
          'de commit ne constitue pas un procès-verbal d’approbation. Les décisions de périmètre sont : '
          'vérification 1:1, deux modalités, règle ET, clés privées côté navigateur, dossiers explicites et '
          'distinction entre ancrage local et immuabilité indépendante.'},
 {'type': 'table',
  'template': 9,
  'caption': 'Journal de suivi et décisions',
  'label': 'journal_suivi',
  'headers': ['Date / jalon', 'Décision / écart / action', 'Responsable / trace'],
  'rows': [['03/12/2026', 'Initialisation du projet', 'Historique Git : 9fa3352; équipe'],
           ['04/12/2026', 'Socle API, Docker et journal partagé', '1ed132e; 7d46942'],
           ['05–08/12/2026', 'Intégration F1–F8 et validation F5', 'Équipe; commits et merges'],
           ['11–12/12/2026', 'F9, règle ET et SourceAFIS', 'Nisrine Achir; résultats du 12/12'],
           ['13–18/12/2026',
            'Vivant passif, durcissements et interface',
            'Équipe; 8571e42, d36b0cf, 46f8648'],
           ['19/12/2026',
            'Dossiers, HttpOnly, clés non-exportables, TLS et démo isolée',
            '4642b45; merge 138305c'],
           ['20/12/2026 — prévu',
            'Remise du rapport 1.0.0',
            'Date demandée; aucune remise anticipée affirmée']]}]

ANNEXE_B = [{'type': 'p',
  'text': 'Les commandes suivantes s’exécutent depuis main/. Elles documentent le parcours sans fournir de '
          'secret. Les dépendances, modèles et données autorisées doivent être préparés selon README.md. '
          'Python 3.14.6, Java 17+, Node 24, Docker/Compose et les ports locaux nécessaires constituent '
          'l’environnement de référence; le déploiement sur une machine propre n’est pas attesté par le seul '
          'build.'},
 {'type': 'code',
  'text': 'cp .env.example .env\n'
          '# Renseigner des secrets distincts et proteger ce fichier.\n'
          'docker compose config --quiet\n'
          'docker compose up --build --wait\n'
          'docker compose ps\n'
          'docker compose exec backend python -m pytest -p no:cacheprovider -q -rs\n'
          'cd frontend\n'
          'npm ci\n'
          'npm test\n'
          'npm run build\n'
          'cd ..\n'
          'docker compose down'},
 {'type': 'p',
  'text': '.env ne doit jamais figurer dans le rapport. Les clés maîtresses preuves, biométrie et F8, le '
          'secret de session, la signature du journal et l’ancrage doivent être distincts. Les registres de '
          'clés publiques permettent la vérification des identifiants de signature historiques; cela ne '
          'démontre pas une rotation opérée. Un renouvellement de clé ou un incident nécessite une procédure '
          'testée.'},
 {'type': 'p',
  'text': 'L’API locale est documentée à http://127.0.0.1:8000/docs et l’interface à http://localhost:5173. '
          'Le Compose local ne remplace pas l’overlay HTTPS. Pour ce dernier, il faut un domaine DNS réel, '
          'APP_DOMAIN, ACME_EMAIL, les ports 80/443 et les champs de configuration de production approuvés. '
          'La commande utilise les deux fichiers Compose après préparation; aucun nom de domaine ou '
          'certificat obtenu n’est inventé ici.'},
 {'type': 'code',
  'text': 'docker compose -f docker-compose.yml \\\n  -f docker-compose.https.yml up -d --build'},
 {'type': 'p',
  'text': 'Les actifs de démo nécessitent le profil docker-compose.demo.yml explicite, sans '
          'APP_ENV=production. Les images de recherche ne doivent pas être confondues avec de nouvelles '
          'captures autorisées de personnes. La création d’une base de test PostgreSQL exige '
          'TEST_POSTGRESQL_URL pointant vers une base dédiée, jamais vers une base contenant des preuves à '
          'conserver.'},
 {'type': 'p',
  'text': 'L’arrêt docker compose down conserve les volumes. La suppression des volumes n’est pas une étape '
          'normale de redémarrage : elle détruirait des données et doit être décidée explicitement dans un '
          'environnement de démonstration jetable. Aucune commande de destruction n’est exécutée pour '
          'produire ce rapport. Une sauvegarde doit être restaurée et vérifiée avant de pouvoir être '
          'revendiquée comme opérationnelle.'},
 {'type': 'p',
  'text': 'Réserve de reproductibilité : le proxy Nginx manque de routage /dossiers. Les captures Playwright '
          'ont intercepté cette famille vers l’API locale; rejouer le parcours sans cette adaptation est '
          'nécessaire après correction. Une installation complète depuis une machine neuve, un certificat '
          'public et une restauration après incident ne sont pas attestés par les pièces disponibles.'}]

ANNEXE_C = [{'type': 'p',
  'text': 'P-01 — Validation backend : 269 tests réussis, 8 ignorés et 14 avertissements dans l’image '
          'Docker, résultat retenu de HARDENING.md. Les ignorés dépendent de l’environnement, de SQLite ou '
          'd’un serveur PostgreSQL dédié; ils ne prouvent pas les verrous et transactions PostgreSQL. Le '
          'présent rapport ne reconstitue pas une sortie complète ni un temps d’exécution non conservé.'},
 {'type': 'p',
  'text': 'P-02 — Validation frontend : 34 tests réussis. Les politiques de session, pages protégées et '
          'règles d’interface couvertes par ces tests ne valident pas tous les capteurs, navigateurs et '
          'parcours réseau. Le backend conserve l’autorité d’accès.'},
 {'type': 'p',
  'text': 'P-03 — Build frontend : npm run build a réussi. Une compilation réussie ne teste ni la connexion '
          'à PostgreSQL, ni le certificat HTTPS, ni la présence d’un proxy pour chaque route. La version de '
          'package frontend est distincte de la version du rapport.'},
 {'type': 'p',
  'text': 'P-04 — Évaluation biométrique : backend/evaluation/resultats/rapport.md et histogrammes.png, '
          'roc.png, det.png. Génération du 12/12/2026, graine 42; LFW et FVC2002-B, effectifs, FTA/FTE, '
          'seuils et bornes exposés au chapitre V. Les fichiers de courbes sont des résultats de ce '
          'protocole, non des données de production.'},
 {'type': 'p',
  'text': 'P-05 — Vérification visuelle : onze diagrammes et sept captures d’interface sans biométrie brute '
          'ni secret. Les schémas sont générés par generer_figures.py; les captures utilisent des données de '
          'démonstration. L’interception /dossiers vers 127.0.0.1:8000 limite la preuve de déploiement; '
          'aucun compte personnel réel n’est présenté.'},
 {'type': 'p',
  'text': 'P-06 — Références de réalisation : commit 138305c, HARDENING.md, README.md, docs/audit_f6.md, '
          'docs/transfert_export.md, docs/rapport_aya.md et configuration Compose. Ces sources permettent de '
          'relier les affirmations au code, mais ne constituent pas une revue indépendante ni une '
          'autorisation d’exploitation.'},
 {'type': 'p',
  'text': 'Les limites non levées sont la concurrence PostgreSQL dédiée, le routage /dossiers livré, les '
          'captures par capteur réel, la résistance aux attaques de présentation, les biais, l’ancrage '
          'distant, la restauration et la purge générale. Aucun log contenant JWT, graine, clé privée, '
          'secret TOTP ou capture biométrique n’est inclus dans les annexes.'}]
