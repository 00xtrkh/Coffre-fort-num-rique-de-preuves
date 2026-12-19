"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""

V_1 = [{'type': 'p',
  'text': 'L’évaluation distingue trois niveaux : les mesures biométriques du rapport F9, les tests '
          'automatisés du code et l’analyse qualitative des exigences et risques. Les résultats biométriques '
          'ne sont rapportés qu’avec les effectifs observés. Les tests logiciels couvrent les scénarios '
          'présents dans les suites; ils ne constituent pas une évaluation indépendante de sécurité.'}]

V_2 = [{'type': 'p',
  'text': 'Le rapport F9 a été généré le 12 décembre 2026 avec la graine 42. Le volet visage utilise 100 '
          'personnes et 400 images provenant de LFW; 87 tentatives ont échoué au contrôle d’acquisition et 2 '
          'enrôlements ont échoué (FTA/FTE consignés dans les résultats). Le volet empreinte utilise '
          'FVC2002-B, 20 doigts et 160 images, avec 0 FTA et 0 FTE reportés. Les nombres d’images ne sont '
          'pas assimilés au nombre d’essais de comparaison.'},
 {'type': 'p',
  'text': 'Pour les comparaisons monomodales tous sujets, le rapport annonce 213 comparaisons authentiques '
          'et 20 661 imposteurs au visage, et 100 authentiques et 1 900 imposteurs pour l’empreinte. La '
          'fusion est étudiée sur 20 sujets chimériques, dont 10 pour le réglage et 10 pour le test; les '
          'essais de test de fusion comprennent 115 comparaisons authentiques et 450 imposteurs. Les '
          'identités visage et empreinte associées dans ce protocole proviennent de jeux distincts, ce qui '
          'facilite la construction de paires mais ne constitue pas un jeu multimodal naturel.'},
 {'type': 'p',
  'text': 'Les essais sont des vérifications 1:1. L’évaluation comprend un réglage des seuils sur une partie '
          'des sujets de fusion, puis une partie de test. Pour la comparaison monomodale, les résultats '
          'globaux et le point EER sont également rapportés. La documentation ne suffit pas à établir une '
          'séparation indépendante des personnes pour tous les tableaux monomodaux; les résultats sont donc '
          'reproduits comme valeurs de l’outil F9 et ne sont pas présentés comme une validation externe. La '
          'détection passive de vivacité n’est pas évaluée par les métriques biométriques F9.'},
 {'type': 'p',
  'text': 'Le FAR est le nombre de comparaisons imposteurs acceptées divisé par le nombre d’essais '
          'imposteurs; le FRR est le nombre de comparaisons authentiques rejetées divisé par le nombre '
          'd’essais authentiques. L’EER correspond au point d’équilibre approximatif des deux taux. Les '
          'résultats zéro observés ne signifient pas que le risque réel est nul; F9 fournit des bornes '
          'supérieures à 95 % et les intervalles sont larges pour les petits dénominateurs.'}]

V_3 = [{'type': 'table',
  'template': 5,
  'caption': 'Résultats F9 : modalités globales et fusion de test',
  'label': 'resultats_f9',
  'headers': ['Mode', 'Seuil', 'Essais A/I', 'FAR', 'FRR', 'EER'],
  'rows': [['Visage — tous sujets', '0,6964', '213 / 20 661', '0,00 %', '0,00 %', '0,00 %'],
           ['Empreinte — tous sujets', '0,1507', '100 / 1 900', '4,00 %', '4,00 %', '4,00 %'],
           ['Fusion — test', '0,348', '115 / 450', '0,00 %', '9,57 %', '0,11 %']]},
 {'type': 'p',
  'text': 'Le [[tab:resultats_f9]] rassemble les valeurs monomodales et fusionnées; au seuil de fusion '
          'retenu, F9 donne un FAR de 0,00 % (0/450) et un FRR de 9,57 % (11/115). Les bornes supérieures à '
          '95 % indiquées dans le rapport F9 sont respectivement de 0,67 % pour le FAR et de 16,32 % pour le '
          'FRR. Les EER au test sont 0,00 % pour le visage, 5,78 % pour l’empreinte et 0,11 % pour la '
          'fusion. L’EER n’est pas le taux d’erreur mesuré au seuil opérationnel; les colonnes distinguent '
          'ces deux éléments.'},
 {'type': 'p',
  'text': 'Les paramètres retenus sont AUTH_SEUIL = 0,348; AUTH_POIDS_VISAGE = 0,5; AUTH_POIDS_EMPREINTE = '
          '0,5; AUTH_MIN_VISAGE = 0,6683; AUTH_MIN_EMPREINTE = 0,2124. Le seuil de fusion a été réglé pour '
          'viser un FAR inférieur ou égal à 1 % sur la partie de réglage. La règle ET a été définie à partir '
          'd’une cible de FAR visage de 0,1 % et d’un FRR empreinte de 10 % au réglage. Le seuil d’empreinte '
          'plus permissif améliore le confort, mais la règle ET laisse subsister une possibilité '
          'd’acceptation partielle, observée à 1,55 % pour vrai visage + fausse empreinte sur les essais '
          'concernés.'},
 {'type': 'p',
  'text': 'Sans la règle ET, les essais d’attaque partielle rapportent 100 % d’acceptations lorsque le '
          'visage est vrai et l’empreinte provient d’un autre sujet (1 035 essais), et 92 % lorsque '
          'l’empreinte est vraie et le visage provient d’un autre sujet (450 essais). Avec la règle, les '
          'acceptations sont respectivement 1,55 % et 0,00 %. Ces expériences synthétiques illustrent '
          'l’intérêt de contrôler les seuils séparément, mais ne représentent pas une campagne d’attaques '
          'adversariales ou une évaluation de présentation physique.'},
 {'type': 'p',
  'text': 'Les histogrammes de la [[fig:histogrammes_scores]] montrent la séparation observée entre scores '
          'authentiques et imposteurs dans les jeux et le protocole F9. Une séparation visuelle sur ces '
          'échantillons n’établit pas une distribution équivalente dans une autre population ou sur un autre '
          'matériel.'},
 {'type': 'p',
  'text': 'Les courbes ROC de la [[fig:courbe_roc]] et DET de la [[fig:courbe_det]] rendent visible le '
          'compromis entre fausses acceptations et faux rejets. L’interprétation doit rester liée aux essais '
          'disponibles. Les données visage proviennent de photos LFW; les données empreinte ne couvrent que '
          '20 doigts; les paires multimodales sont chimériques. Les limites de biais selon l’âge, le genre '
          'et l’origine n’ont pas été mesurées. F9 ne teste pas les images imprimées, l’affichage sur écran, '
          'les masques ou l’injection d’images; MiniFASNet est une mesure de prototype à évaluer '
          'séparément.'},
 {'type': 'p',
  'text': 'Au point EER monomodal tous sujets, le visage donne 0 fausse acceptation sur 20 661 et 0 faux '
          'rejet sur 213; les bornes supérieures à 95 % sont respectivement 0,01 % et 1,41 %. L’empreinte '
          'donne 76 fausses acceptations sur 1 900 et 4 faux rejets sur 100; les bornes sont 4,98 % et 9,84 '
          '%. Ces observations et les essais de fusion ne sont pas les mêmes populations de comparaison : '
          'leur juxtaposition n’est pas une démonstration causale de gain sur toute population.'},
 {'type': 'fig',
  'file': 'histogrammes.png',
  'caption': 'Distributions des scores authentiques et imposteurs de F9',
  'label': 'histogrammes_scores',
  'width': 15,
  'max_height': 5},
 {'type': 'fig',
  'file': 'roc.png',
  'caption': 'Courbes ROC des modalités et de la fusion de F9',
  'label': 'courbe_roc',
  'width': 14,
  'max_height': 9},
 {'type': 'fig',
  'file': 'det.png',
  'caption': 'Courbes DET des modalités et de la fusion de F9',
  'label': 'courbe_det',
  'width': 14,
  'max_height': 9}]

V_4 = [{'type': 'p',
  'text': 'La recette distingue les résultats attendus, les observations et les limites. Le [[tab:recette]] '
          'détaille T01; les quatre autres familles sont décrites ici pour conserver neuf tableaux de '
          'synthèse et éviter de présenter une répétition de scénarios comme autant d’expériences '
          'indépendantes. Les tests backend emploient selon les cas des données contrôlées ou des '
          'comparateurs simulés; ils ne remplacent pas F9 pour mesurer les performances biométriques.'},
 {'type': 'p',
  'text': 'T02 — Défi, signature et rejeu (E05/E09). Précondition : agent admissible, clé liée et nonce '
          'valide. Attendu : acceptation seulement du message correct, refus d’un nonce expiré ou consommé '
          'et absence de session après échec. Observé : les suites d’authentification et signatures couvrent '
          'ces comportements; le nonce consommé demeure inutilisable après échec ultérieur. Statut : couvert '
          'par P-01 sur l’environnement testé; aucune validation indépendante du terminal n’est apportée.'},
 {'type': 'p',
  'text': 'T03 — Rôle, portée et dossier (E06/E10). Précondition : agents de rôles différents, dossiers '
          'affectés et non affectés, session COMPLETE ou CONSULTATION. Attendu : refus hors dossier, F8 '
          'limité à la lecture, auto-approbation F5 interdite. Observé : tests backend de droits et de '
          'dossiers, tests de politiques frontend et parcours F8 disponibles. Statut : couvert par les '
          'suites P-01/P-02, avec réserve de bout en bout sur /dossiers derrière Nginx. Les captures ne '
          'lèvent pas cette réserve.'},
 {'type': 'p',
  'text': 'T04 — Cycle de vie et confidentialité (E03/E07/E12). Précondition : agent enrôlé, gabarits '
          'chiffrés et session existante. Attendu : suspension/révocation bloquent l’usage, révocation '
          'supprime les gabarits sans effacer l’histoire d’audit. Observé : scénarios du cycle de vie '
          'couverts; chiffrement et contexte AAD testés. Statut : partiel, car purge générale, effacement '
          'des sauvegardes et destruction opérationnelle ne sont pas démontrés. Le retrait d’une affectation '
          'doit restreindre les accès indépendamment de l’expiration du jeton.'},
 {'type': 'p',
  'text': 'T05 — Intégrité et audit (E08/E09/E11). Précondition : preuves de test, chaîne et clés de '
          'vérification disponibles. Attendu : altération détectée, preuve non restituée, opération sensible '
          'annulée si l’audit obligatoire échoue. Observé : suites de preuves, chaîne, signatures et '
          'ancrages couvrent les scénarios présents; les déclencheurs et verrous PostgreSQL ne sont pas '
          'prouvés par les tests SQLite. Statut : partiellement validé; concurrence PostgreSQL dédiée, perte '
          'd’hôte et reprise d’incident non attestées.'},
 {'type': 'p',
  'text': 'La synthèse logicielle retenue est 269 réussites backend, 8 ignorés et 14 avertissements, 34 '
          'réussites frontend et build réussi. Le nombre de tests n’est ni un pourcentage de couverture '
          'fonctionnelle ni une probabilité d’absence de défaut. Les identifiants P-01 à P-06 en annexe C '
          'renvoient aux pièces et limites effectivement disponibles.'},
 {'type': 'table',
  'template': 6,
  'caption': 'Recette T01 — Enrôlement, comparaison et fusion',
  'label': 'recette',
  'headers': ['Champ', 'Constat vérifié'],
  'rows': [['ID / exigences', 'T01 / E02, E03, E04'],
           ['Objectif', 'Vérifier enrôlement, comparaisons 1:1 et décision ET'],
           ['Préconditions et données', 'Suites backend contrôlées; F9 LFW/FVC2002-B, graine 42'],
           ['Scénario', 'Enrôler; vérifier captures admissibles; tester modalité insuffisante et qualité'],
           ['Résultat attendu',
            'Décision selon les trois seuils; pas de compensation d’une modalité absente'],
           ['Résultat observé', 'Règles couvertes par les tests; F9 test : FAR 0/450, FRR 11/115'],
           ['Statut / preuve', 'Couvert dans P-01/P-04; limites d’échantillon maintenues'],
           ['Limites', 'Pas de validation de population réelle, de biais ou d’attaques physiques']]}]

V_5 = [{'type': 'p',
  'text': 'Le [[tab:matrice_conformite]] rapproche E01–E12, contrôles et preuves. « Implémenté » signifie '
          'qu’un mécanisme est présent, pas qu’il est certifié. « Partiel » signale un écart de portée, de '
          'gouvernance ou de validation. « Non démontré » indique l’absence de preuve dans ce dossier, sans '
          'transformer automatiquement cette absence en panne observée.'},
 {'type': 'p',
  'text': 'La finalité réelle, les personnes concernées, les destinataires, les droits, la base légale et '
          'les formalités doivent être établis par le responsable du traitement au regard de la loi 09-08 et '
          'des procédures CNDP [3–5]. La délibération 478-2013 demeure une référence de contexte pour '
          'l’accès physique, pas une autorisation du coffre. Aucune notification, autorisation CNDP, '
          'certification ou homologation n’est revendiquée.'},
 {'type': 'p',
  'text': 'Une analyse d’impact simplifiée identifie les conséquences possibles pour les personnes : '
          'exclusion par faux rejet, accès indu, divulgation de caractéristiques durables, réidentification '
          'par rapprochement et conservation excessive. Les pseudonymes, le 1:1, le chiffrement, la '
          'limitation des droits et F8 réduisent certains risques sans les supprimer. Le consentement '
          'éventuel ne doit pas être supposé libre ni suffisant dans tout cadre professionnel; l’analyse de '
          'proportionnalité et un recours humain restent nécessaires.'},
 {'type': 'p',
  'text': 'Le [[tab:risques]] présente un registre qualitatif, sans score de risque prétendument mesuré. Les '
          'décisions de déploiement exigeraient un responsable, une cotation approuvée, des critères '
          'd’acceptation et des preuves de contre-mesure. Le défaut de proxy /dossiers, la fenêtre '
          'fichier/SQL de F5, les ancrages locaux et les essais PostgreSQL non exécutés sont des réserves '
          'concrètes à traiter.'},
 {'type': 'table',
  'template': 7,
  'caption': 'Matrice de conformité pédagogique et de traçabilité',
  'label': 'matrice_conformite',
  'headers': ['ID / source', 'Contrôle', 'Test / preuve', 'État / écart'],
  'rows': [['E01',
            'Finalité, alternatives, périmètre',
            'Chapitre I; README',
            'Partiel : nécessité réelle non établie'],
           ['E02', 'Deux modalités, 1:1', 'F9; P-04', 'Implémenté; population limitée'],
           ['E03', 'F1/F7 et révocation', 'Tests agents; P-01', 'Implémenté; purge générale absente'],
           ['E04', 'Fusion et règle ET', 'F9; tests décision', 'Mesuré sur corpus limités'],
           ['E05', 'Nonce et Ed25519', 'Tests auth; P-01', 'Implémenté; poste non garanti'],
           ['E06', 'RBAC, portées, dossiers', 'Tests dossiers; P-01/P-02', 'Proxy /dossiers incomplet'],
           ['E07', 'AES-GCM, HttpOnly, tmpfs', 'Code et tests; P-01', 'Gestion opérée des clés non prouvée'],
           ['E08', 'Hash et blocage d’altération', 'Tests F3/F4; P-01', 'Origine initiale non attestée'],
           ['E09', 'Journal signé et ancrage', 'Tests F6; P-01/P-06', 'Ancrage local; PG dédié non exécuté'],
           ['E10', 'F8 supervisé et limité', 'Tests F8; P-01/P-02', 'Voie de recours à gouverner'],
           ['E11', 'Métriques, tests et build', 'P-01 à P-04', '8 tests ignorés; biais non mesurés'],
           ['E12',
            'Loi 09-08, risques et droits',
            'Chap. II/V; docs juridiques',
            'Aucune autorisation/certification']]},
 {'type': 'table',
  'template': 8,
  'caption': 'Registre qualitatif des risques résiduels',
  'label': 'risques',
  'headers': ['Risque / impact', 'Mesure / test', 'Niveau résiduel / décision'],
  'rows': [['Poste ou compte compromis; accès indu',
            'Signature, biométrie, clé non-exportable, révocation',
            'Non quantifié; poste de confiance et recours requis'],
           ['Erreur biométrique, biais ou présentation',
            'Règle ET, seuils F9, MiniFASNet, F8',
            'Non validé en population; protocole dédié requis'],
           ['Fuite et conservation excessive',
            'AES-GCM, dossiers et suppression des gabarits révoqués',
            'Calendrier, droits, purge et sauvegardes à opérer'],
           ['Modification fichier entre vérification F5 et commit',
            'Hash revérifié; verrou de demande SQL',
            'Fenêtre TOCTOU; immuabilité/versionnage à étudier'],
           ['Altération/perte simultanée base et ancrages',
            'Signatures; worker et volumes séparés',
            'Même hôte; copie distante indépendante absente'],
           ['Déploiement incomplet ou concurrence',
            'Profil HTTPS; tests; configuration fermée',
            '/dossiers Nginx et tests PG dédiés à valider']]}]

V_6 = [{'type': 'p',
  'text': 'Les limites biométriques sont liées aux effectifs, à la composition des données, aux sujets '
          'chimériques, aux captures authentiques et à l’absence de mesure des biais. La performance visage '
          'sur LFW ne décrit pas nécessairement des images acquises par les capteurs d’un futur système; les '
          'résultats empreinte fondés sur 20 doigts ont une forte incertitude. Les taux n’évaluent ni '
          'l’identification 1:N ni la détection des attaques physiques. MiniFASNet fonctionne sur une image '
          'fixe et n’est pas une garantie contre les attaques inconnues.'},
 {'type': 'p',
  'text': 'Les limites de sécurité et d’exploitation comprennent le déploiement HTTPS public non attesté '
          'malgré l’overlay fourni, la dépendance à des variables d’environnement pour des secrets, '
          'l’absence de gestion centralisée de clés et de rotation opérée, l’absence de WORM distant, de '
          'sauvegarde/restauration éprouvée et de purge automatique générale. La révocation supprime les '
          'gabarits et bloque les sessions mais ne détruit pas les preuves détenues; une réaffectation '
          'administrative de ces preuves reste à compléter. Le stockage de contenu et la base n’ont pas une '
          'transaction distribuée, et la fenêtre F5 documentée ne permet pas de revendiquer une immutabilité '
          'du fichier.'},
 {'type': 'h3', 'text': 'Perspectives prioritaires avant toute expérimentation élargie'},
 {'type': 'number',
  'text': 'Établir la finalité, le responsable, les destinataires, les durées, les droits et la formalité '
          'CNDP applicable; vérifier le champ des références juridiques citées.'},
 {'type': 'number',
  'text': 'Externaliser les ancrages vers un stockage indépendant à rétention immuable et tester les '
          'sauvegardes/restaurations.'},
 {'type': 'number',
  'text': 'Définir purge et gel légal pour preuves, gabarits, métadonnées et journaux, avec preuves de '
          'destruction adaptées.'},
 {'type': 'number',
  'text': 'Élargir les protocoles biométriques, séparer les personnes pour le réglage et le test, mesurer '
          'l’incertitude, les biais et les attaques de présentation.'},
 {'type': 'p',
  'text': 'Avant de présenter un parcours Docker comme opérationnel de bout en bout, il faut corriger et '
          'tester le routage /dossiers dans Nginx, puis rejouer les recettes sans interception du '
          'navigateur. Ensuite viennent les essais PostgreSQL dédiés, les migrations, la cohérence '
          'fichier/base et la restauration. Ces tâches d’ingénierie défensive sont distinctes des '
          'validations de population, des démarches juridiques et de l’autorisation d’utiliser des données '
          'réelles.'},
 {'type': 'p',
  'text': 'La décision d’une expérimentation avec des personnes reste subordonnée aux formalités '
          'applicables, à un recours humain, à une revue indépendante et à une gouvernance explicite. Aucune '
          'autorisation d’usage réel ne découle du succès des tests.'}]

V_7 = [{'type': 'p',
  'text': 'Les essais disponibles valident les scénarios automatisés présents et les métriques limitées de '
          'F9, pas une aptitude générale à l’exploitation. La règle ET réduit les acceptations partielles '
          'observées sans supprimer tout risque. Les biais, attaques physiques, tests PostgreSQL dédiés, '
          'proxy livré, restauration et formalités demeurent des réserves. La distinction entre mécanisme '
          'réalisé, résultat mesuré et garantie non établie guide le bilan du projet.'}]
