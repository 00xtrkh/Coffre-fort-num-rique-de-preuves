#!/usr/bin/env python3
"""Migration éditoriale de l'ancien rapport vers les modules de contenu.

Usage ponctuel : python preparer_contenu.py /chemin/ancien_rapport.docx
Les modules produits sont autonomes : generer_rapport.py ne dépend pas de l'ancien
document. Les tables, figures et résultats sont réconciliés avec l'état 138305c.
"""
from pathlib import Path
import pprint
import re
import sys
from docx import Document

HERE = Path(__file__).resolve().parent


def prose(text):
    return [{"type": "p", "text": p.strip()} for p in text.strip().split("\n\n") if p.strip()]


def fig(file, caption, label, width=15, max_height=10.5):
    return dict(type="fig", file=file+".png", caption=caption, label=label,
                width=width, max_height=max_height)


def table(number, caption, label, headers, rows):
    return dict(type="table", template=number, caption=caption, label=label,
                headers=headers, rows=rows)


def main(source):
    old = Document(source)
    sections = {}
    current = None
    for p in old.paragraphs[71:]:
        text = p.text.strip()
        style = p.style.name
        if style in ("Heading 1", "Heading 2"):
            if style == "Heading 2" or text in ("Introduction générale", "Conclusion générale"):
                current = text.split(" ", 1)[0] if re.match(r"^[IV]+\.\d", text) else text
                sections[current] = []
            else:
                current = None
            continue
        if current is None or not text or style in ("Caption", "table of figures", "Compact"):
            continue
        if "D-108" in text or "[À COMPLÉTER" in text:
            continue
        typ = {"Heading 3": "h3", "List Bullet": "bullet", "List Number": "number",
               "Code": "code"}.get(style, "p")
        sections[current].append(dict(type=typ, text=text.replace("270", "269")))

    # Paragraphes hérités conservés uniquement après correction des faits anciens.
    s = sections["Introduction générale"]
    s[4]["text"] = s[4]["text"].replace(
        "et 8 ignorés dans l’image Docker", ", 8 ignorés et 14 avertissements dans l’image Docker")
    s[4]["text"] = s[4]["text"].replace("réussis ,", "réussis,")
    s[5]["text"] = (
        "Le périmètre est celui d’un prototype pédagogique : aucune pièce d’enquête réelle ni donnée "
        "biométrique collectée pour une exploitation réelle n’est visée. Les jeux de recherche ne sont "
        "pas pour autant des données anonymes ou synthétiques. Le système n’est pas une plateforme "
        "judiciaire homologuée et ne remplace pas la collecte forensique. Un overlay Caddy/Let’s Encrypt "
        "est fourni pour HTTPS, mais son déploiement public et son certificat ne sont pas attestés ici. "
        "La purge générale, la sauvegarde/restauration, l’ancrage distant et les tests de biais restent "
        "non démontrés. Le cadre marocain et les démarches CNDP guident une analyse ultérieure, sans "
        "revendication d’autorisation ou de conformité acquise [3, 4].")
    s.insert(4, prose("""
Le durcissement intégré au commit 138305c du 19 décembre 2026 introduit un périmètre explicite de dossier, les sessions HttpOnly, les clés privées de navigateur non-exportables et des contrôles de configuration de production. Ces évolutions sont intégrées dans les chapitres concernés, et non ajoutées comme des fonctions détachées. Le rapport distingue quatre objets : le dossier délimite l’accès, la preuve porte le contenu, F5 gouverne une opération sensible et le journal enregistre l’événement.
""")[0])
    sections["I.2"][3]["text"] = (
        "Le parcours nominal commence par un enrôlement administré au statut EN_ENROLEMENT, "
        "avec une clé publique et des gabarits chiffrés. La première authentification admissible "
        "confirme la possession de la clé et active l’agent. Le navigateur signe le nonce et les "
        "empreintes des captures; le serveur vérifie signature, qualité, vivant et seuils. "
        "L’action demandée reste ensuite soumise au rôle, à la portée de session, à l’habilitation "
        "et à l’affectation au dossier. Une authentification réussie ne crée pas un droit universel.")
    sections["I.2"] += prose("""
Les dossiers représentent un périmètre logique d’affaire. L’administrateur crée un dossier et affecte explicitement des opérateurs; toute nouvelle preuve doit lui être rattachée. Les anciennes preuves dont dossier_id est vide restent invisibles aux opérateurs jusqu’à classification administrative. Le détenteur d’une preuve n’est donc pas une alternative à l’affectation : les contrôles doivent se cumuler lors d’un dépôt, d’une consultation ou d’une opération F5.

Un stockage de fichiers partagé ou un simple espace protégé par mot de passe ne réunit pas spontanément ces contrôles : les droits y sont souvent attachés au dossier de fichiers, la trace n’est pas liée aux transactions et l’intégrité n’est pas contrôlée avant chaque restitution. Cette comparaison est fonctionnelle; aucune étude comparative de produits commerciaux, de coûts ou de performances n’a été réalisée.
""")
    sections["I.3"][1]["text"] = (
        "Un mot de passe seul est simple mais peut être transmis; un jeton matériel ou une clé "
        "de possession représente une alternative moins intrusive à étudier avant tout déploiement. "
        "La clé Ed25519 fournit ici un facteur cryptographique complémentaire, sans PKI. "
        "Les deux modalités biométriques répondent à l’objectif pédagogique, mais augmentent "
        "la collecte et peuvent accroître les faux rejets. F8 propose un accès non biométrique "
        "supervisé et limité à la consultation; il ne remplace pas une procédure humaine de recours.")
    sections["I.4"][0]["text"] = (
        "Le [[tab:cadrage_exigences]] relie E01–E12 aux contrôles étudiés. Ces identifiants "
        "constituent une grille de synthèse et non une transcription juridique. Les dossiers "
        "assignés, la séparation de la démo et le profil HTTPS sont des extensions "
        "d’implémentation; aucune exigence spécifique non vérifiée n’est inventée.")
    sections["I.5"][0]["text"] = sections["I.5"][0]["text"].replace(
        "du 3 au 18 décembre", "du 3 au 19 décembre")
    sections["I.5"][1]["text"] = (
        "Le [[tab:organisation_contributions]] présente les contributions repérées dans les "
        "documents et l’historique. Les comptes Git ne mesurent ni les revues, ni les échanges, "
        "ni tout le travail collectif. L’équipe est composée de Tarik Khoumri, Aya Ouzarf, "
        "Ayoub El Hardi et Nisrine Achir; l’encadrant académique est Pr. Abdellah OUAGUID.")
    for b in sections["I.5"]:
        b["text"] = b["text"].replace("14–18 décembre", "14–19 décembre")
    sections["II.3"][1]["text"] = (
        "Ed25519 est décrit par la RFC 8032 [12]. La clé publique associée à l’agent est unique. "
        "Dans le parcours actuel, WebCrypto génère une clé privée non-exportable, conservée "
        "dans IndexedDB; le serveur ne reçoit que la clé publique et des signatures. "
        "Cette non-exportabilité limite l’exposition accidentelle mais ne protège pas contre "
        "un script malveillant autorisé à utiliser la clé sur un poste compromis. Le dispositif "
        "n’est pas une PKI institutionnelle, un certificat qualifié ou une preuve d’identité légale.")
    sections["II.3"][2]["text"] += (
        " Depuis le durcissement, l’affectation au dossier s’ajoute au RBAC. En production, "
        "la session est transportée dans un cookie HttpOnly et non dans un JWT affiché au client.")
    sections["II.5"][0]["text"] = (
        "FastAPI et React sont retenus pour séparer API et interface tout en gardant un "
        "monolithe métier lisible. PostgreSQL apporte transactions et contraintes relationnelles; "
        "SQLite reste utile aux tests mais ne valide pas ses verrous spécifiques. Une architecture "
        "microservices aurait ajouté des transactions distribuées sans bénéfice démontré "
        "pour ce périmètre académique.")
    sections["II.5"] += prose("""
Les primitives sont utilisées via les bibliothèques existantes, sans proposition de nouveau schéma cryptographique. Le choix d’AES-GCM, Ed25519 et SHA-256 vise l’interopérabilité et la vérification fonctionnelle. L’efficacité de l’ensemble dépend de la configuration, des droits et de l’exploitation des clés, pas du seul nom des algorithmes.
""")

    sections["III.1"] = prose("""
La conception présentée correspond au code intégré au 19 décembre 2026. Elle distingue le navigateur, les services HTTP, les modules métier, PostgreSQL, le stockage des preuves et le worker d’ancrage. Les onze diagrammes décrivent les flux réellement implémentés; leurs sources de génération accompagnent le rapport. Les figures sont des modèles explicatifs, pas des traces d’exécution ou une preuve de certification.
""")
    sections["III.2"] = prose("""
L’application est un monolithe FastAPI modulaire associé à une interface React. Nginx sert les ressources statiques et relaie les routes configurées. PostgreSQL conserve les identités pseudonymes, habilitations, dossiers, affectations, gabarits chiffrés, défis, métadonnées des preuves et événements. Les fichiers chiffrés sont conservés hors des tables dans le volume proof_storage. Un worker distinct vérifie le journal et produit ses ancrages. La [[fig:architecture]] expose ces responsabilités.

Les familles REST sont /auth, /auth/alternatif, /agents, /dossiers, /preuves, /operations-preuves, /audit et /health. Le backend revalide l’état courant de l’agent, son habilitation, son rôle, la portée de la session et le dossier; l’interface n’est jamais l’autorité finale. Les données biométriques brutes traversent la frontière HTTP et sont traitées en mémoire; leurs représentations chiffrées seules sont persistées par le parcours biométrique.

Le backend détient les clés maîtresses applicatives et la clé de signature du journal, mais pas la clé privée d’ancrage : la variable correspondante est vide dans son service Compose. Le worker détient cette dernière et les clés publiques de vérification du journal. Le volume audit_anchors est monté en lecture seule côté API. Cette séparation réduit le pouvoir d’un processus, sans établir une indépendance d’administration : base et ancrages restent sur le même hôte Docker.

Le Compose local publie ses ports sur la boucle locale et ne fournit pas à lui seul un accès public sécurisé. L’overlay docker-compose.https.yml ajoute Caddy et l’obtention/renouvellement des certificats Let’s Encrypt après configuration DNS. Cela protège le transport HTTPS prévu, sans preuve ici d’une émission réelle de certificat, de haute disponibilité ou de sécurisation de tous les échanges internes.
""") + [fig("02_architecture", "Architecture réelle, flux et frontières de confiance", "architecture")]
    sections["III.3"] = prose("""
La [[fig:cas_utilisation]] distingue le déposant, l’enquêteur, l’administrateur et l’auditeur. Les fonctions de dossier ne se confondent pas avec celles des preuves : créer une affaire et y affecter un agent relève de l’administration; déposer et consulter relèvent des permissions métier; lire le journal relève de l’audit. F5 ajoute une décision par une seconde personne sans supprimer les contrôles de dossier.
""") + [fig("01_cas_utilisation", "Acteurs, dossiers et cas d’utilisation", "cas_utilisation")] + prose("""
Le modèle courant comprend onze tables SQLAlchemy : role, agent, gabarit_biometrique, defi_nonce, dossier, dossier_agent, preuve, journal_audit, acces_alternatif, demande_acces_alterne et demande_validation. Les deux tables de dossiers étendent les neuf tables historiques. La [[fig:modele_donnees]] représente leurs principales associations. Les identifiants sont des chaînes VARCHAR(36), et non un type SQL UUID natif.

dossier_agent porte une clé primaire composée dossier_id/agent_id et la trace d’affectation; preuve.dossier_id référence dossier.id, tout en restant nullable pour la migration historique. Les contrôles applicatifs cachent ces anciennes preuves tant qu’elles ne sont pas classées. Les champs preuve.depose_par et preuve.detenteur_actuel restent des références logiques sans contrainte FK SQL déclarée; toutes les relations dessinées ne sont donc pas des contraintes de base.
""") + [fig("03_modele_donnees", "Modèle courant à onze tables et périmètre des dossiers", "modele_donnees", 15, 16)]
    sections["III.4"] = prose("""
L’enrôlement F1 est réservé à l’administration autorisée. La paire de signature est produite côté navigateur; la clé privée non-exportable n’est pas transmise. L’API contrôle les tailles, le pseudonyme, le rôle, l’unicité de clé et la qualité des captures. Le visage produit une moyenne renormalisée de descripteurs; les empreintes conservent les représentations nécessaires au meilleur appariement. Les gabarits sérialisés sont chiffrés avec des données associées liant agent et modalité. Agent, références et événement sont enregistrés de manière cohérente. La [[fig:seq_enrolement]] décrit ce parcours.
""") + [fig("04_sequence_enrolement", "Enrôlement administré et préparation de l’activation", "seq_enrolement")] + prose("""
À la connexion, le serveur émet un nonce aléatoire de 32 octets lié à l’agent et à une expiration. Le client signe le message nonce|SHA256(visage)|SHA256(empreinte). Le serveur consomme et valide le défi avant la suite du traitement : même un échec ultérieur ne permet pas de le rejouer. Il vérifie ensuite la signature, les gabarits, la qualité et le contrôle passif du vivant. La [[fig:seq_auth_ok]] sépare ces étapes de l’émission de session.

La décision calcule une somme pondérée des scores avec poids normalisés, par défaut 0,5/0,5. Elle exige simultanément un score fusionné au moins égal à 0,348, un visage au moins égal à 0,6683 et une empreinte au moins égale à 0,2124. Les paramètres sont configurables et issus du protocole F9. Une modalité absente ou un score non admissible n’est pas compensé par l’autre modalité. Une erreur de qualité appelle une nouvelle acquisition et ne signifie pas une identité imposteur.
""") + [fig("05_sequence_authentification", "Authentification nominale, anti-rejeu et session", "seq_auth_ok", 15, 14)] + prose("""
F3 commence par vérifier le rôle, la portée COMPLETE et l’affectation au dossier sélectionné. Après validation du fichier, le service calcule SHA-256, génère une clé AES-256-GCM propre au fichier et enveloppe cette clé avec PROOF_MASTER_KEY. Le volume reçoit uniquement le chiffré. La transaction associe métadonnées, dossier et événement d’audit; l’échec de l’audit obligatoire annule l’opération et entraîne le retrait du nouveau fichier dans le parcours prévu. Les fichiers et PostgreSQL ne constituent toutefois pas une transaction distribuée.
""")
    sections["III.5"] = prose("""
L’identité applicative comporte pseudonyme, rôle, statut, clé publique unique, fin d’habilitation éventuelle et compteur d’échecs. EN_ENROLEMENT précède ACTIF; SUSPENDU bloque l’usage sans effacer les gabarits; REVOQUE est définitif et supprime les gabarits. Les requêtes recontrôlent l’état courant, ce qui bloque une session dont le jeton n’a pas encore expiré. La trace d’agent et les événements ne sont pas effacés avec les références biométriques.

Les refus couvrent défi périmé ou consommé, signature invalide, agent non habilité, qualité insuffisante, vivant refusé, règle multimodale non satisfaite, rôle interdit et dossier non assigné. La [[fig:seq_auth_refus]] illustre l’absence de session après échec. Le verrouillage par défaut intervient après cinq échecs comptabilisés pendant 900 secondes. Une signature Ed25519 invalide ne doit pas permettre à un tiers de verrouiller un compte connu : ce cas ne majore plus le compteur. Les nonces soumis restent consommés.
""") + [fig("06_sequence_authentification_refus", "Refus, verrouillage et absence d’autorisation implicite", "seq_auth_refus")] + prose("""
Le [[tab:rbac]] résume les droits et conditions, sans remplacer les dépendances de sécurité des routes. Le rôle décide de la famille d’action; la portée décide du niveau de session; le dossier restreint la ressource; le statut et l’habilitation conditionnent l’ensemble. Le détenteur actuel intervient en plus dans F5. Aucune de ces vérifications ne doit être déduite du seul fait qu’un bouton est affiché.

Le mode alternatif F8 comporte une demande motivée, une validation par un second agent, un mot de passe protégé par Argon2id, un code TOTP et la signature du nonce. Le dernier pas TOTP accepté est mémorisé pour empêcher sa réutilisation, avec tolérance temporelle de plus ou moins un pas. La demande expire par défaut après 600 secondes avec quota d’une utilisation; la session CONSULTATION dure 120 secondes. Elle ne permet ni dépôt, ni transfert, ni export, ni administration.
""")
    sections["III.6"] = prose("""
Les actifs sont les preuves, les gabarits, les identités pseudonymes, les clés, les sessions, les métadonnées et les journaux. Les menaces considérées comprennent usurpation, rejeu, accès interne excessif, divulgation, altération de fichiers, perte de clés, indisponibilité, conservation excessive et compromission de l’administration. Cette analyse simplifiée décrit des contrôles et leurs limites; elle n’est ni une analyse d’impact approuvée ni un audit indépendant.

La minimisation repose sur la vérification 1:1, les pseudonymes et l’absence de conservation applicative volontaire des captures brutes. Le multipart est durci pour éviter un débordement sur disque temporaire avant 32 Mio; /tmp est un tmpfs de 64 Mio avec noexec,nosuid dans Compose. La mise en tampon des requêtes d’upload est désactivée dans Nginx. Ces dispositions réduisent la persistance involontaire; elles ne prouvent pas l’effacement certifié des copies, de la mémoire ou de la mémoire virtuelle de l’hôte.

La confidentialité au repos associe AES-GCM, clés maîtresses distinctes pour preuves, biométrie et secrets F8, et enveloppement des clés de fichiers. Le [[tab:donnees_conservation]] distingue chaque catégorie. Les durées de rétention et une référence de gouvernance sont exigées en configuration de production, mais une variable renseignée ne réalise pas une purge. Le calendrier juridique, le gel légal, la destruction vérifiable et la restauration restent à organiser.

La session de production utilise coffre_session, cookie HttpOnly, Secure et SameSite strict; le bearer de développement est désactivé. Les clés d’agent sont des CryptoKey privées non-exportables dans IndexedDB. Ces choix limitent l’exposition directe des secrets dans l’interface, sans rendre inoffensive une injection de script ou la compromission du poste. Les clés de service restent dans la configuration d’exécution; un coffre de secrets opéré, une rotation testée et une procédure de perte ne sont pas démontrés.
""")
    sections["III.7"] = prose("""
La chaîne de preuve distingue dépôt, consultation et incident. La [[fig:seq_depot]] relie le dossier au chiffrement et à l’audit. La [[fig:seq_consultation]] impose le déchiffrement et le recalcul du hash avant restitution. La [[fig:seq_alerte]] montre qu’une erreur d’intégrité bloque le fichier, place la preuve à l’état SUSPECTE et enregistre ALERTE_INTEGRITE; cette action ne répare pas le contenu et doit ouvrir une procédure humaine.
""") + [
        fig("07_sequence_depot_preuve", "Dépôt dans un dossier assigné, chiffrement et audit", "seq_depot"),
        fig("08_sequence_consultation", "Consultation autorisée et vérification avant restitution", "seq_consultation"),
        fig("09_sequence_alerte_integrite", "Incident d’intégrité, blocage et statut suspect", "seq_alerte"),
    ] + prose("""
F6 relie les événements par SHA-256 et signe les entrées par Ed25519; le worker vérifie la chaîne avant d’ancrer la tête. La [[fig:seq_ancrage]] distingue la vérification, la signature d’ancrage et le stockage JSONL. La [[fig:chaine_tracabilite]] résume le lien identité–dossier–preuve–action–journal. Le contenu reçu au dépôt est la référence de comparaison, pas une preuve autonome d’origine licite. L’ancrage local ne résiste pas à toutes les compromissions de l’hôte.
""") + [
        fig("10_sequence_journal_ancrage", "Journal signé et ancrage par un worker séparé", "seq_ancrage"),
        fig("11_chaine_tracabilite", "Chaîne de traçabilité, du dossier à l’audit", "chaine_tracabilite"),
    ]
    sections["IV.1"] = prose("""
Ce chapitre décrit la version intégrée au commit 138305c, fusion du durcissement 4642b45 le 19 décembre 2026. Les fonctions de dossiers, sessions et protection des uploads appartiennent à cet état courant. Les captures montrent une démonstration isolée avec des comptes et fichiers de test; elles ne montrent ni une affaire réelle ni un déploiement public certifié.
""")
    sections["IV.2"] = prose("""
Le backend documenté utilise Python 3.14.6, FastAPI 0.165.1, Uvicorn 0.55.0, SQLAlchemy 2.x et PostgreSQL 17.12. Les tests emploient Pytest 9.2.0 et HTTPX 0.29.0. La biométrie mobilise NumPy, OpenCV, InsightFace/ArcFace, ONNX Runtime et SourceAFIS Java 3.18.1 via JPype; Java 17 ou plus récent est requis hors image préparée. Le frontend associe React 19.3.1, Vite 8.4.1 et Node 24. Docker Compose 5.5.1 figure dans l’environnement vérifié. La version du rapport 1.0.0 ne doit pas être confondue avec celle du package frontend, 0.1.0.

Les services Compose sont db, backend, frontend et audit-anchor-worker, avec des volumes distincts pour PostgreSQL, fichiers chiffrés et ancrages. La séparation logique n’est pas une séparation physique. Les images et modèles pré-entraînés ont leurs dépendances, poids et conditions d’usage : l’installation du code ne garantit pas que les modèles seront présents, téléchargés ou chargés dans un nouvel environnement.

frontend/DATASETS.md documente les exemples LFW et SOCOFing destinés à la démo [6, 8]. F9 utilise LFW et FVC2002-B [7]. Les données de recherche ne sont pas des personnes recrutées pour ce projet, mais elles ne sont pas pour autant artificielles ou libres de toute restriction. Le rapport ne reproduit aucune capture biométrique brute. La fusion chimérique associe deux corpus et non deux modalités acquises sur la même population naturelle.

Les actifs de démo sont exclus du build par défaut avec VITE_DEMO_ENABLED=false. docker-compose.demo.yml constitue un profil explicite et isolé; les scripts refusent APP_ENV=production et imposent un mot de passe de démonstration explicite d’au moins seize caractères. Cette séparation évite de présenter des raccourcis pédagogiques comme des fonctions normales de production.
""")
    sections["IV.3"] = prose("""
app/api contient les routes et dépendances; app/biometrie charge et analyse les captures sans connaître la persistance; app/decision applique les seuils; app/securite regroupe signatures, sessions, nonces, chiffrement, contrôles de configuration, multipart et RBAC; app/stockage porte les modèles et services persistants. Cette organisation limite les couplages, sans transformer le système en services distribués.

init_db() initialise ou complète le schéma et ses protections. Les migrations de dossiers permettent de classer les preuves historiques au lieu de leur attribuer implicitement un dossier public. Les anciennes lignes sans dossier restent masquées aux opérateurs. Les chemins list/detail/consult/export/transfert réappliquent les affectations; une référence de preuve connue ne dispense pas d’autorisation.

POST /agents applique unicité, types, qualité et chiffrement avec AAD. POST /auth/defi crée le défi, puis POST /auth/verifier consomme le nonce avant les autres contrôles. Le nonce du code expire par défaut après 60 secondes, avec possibilité de configuration; cette valeur se distingue de la durée de session biométrique par défaut de 300 secondes. Les erreurs de qualité ne sont pas comptées comme un faux appariement; les défaillances des contrôles obligatoires ne donnent pas de repli permissif.

POST /preuves reçoit un fichier JPG, PNG ou PDF de 5 Mio au plus, dans les bornes de requête. L’interface peut itérer sur plusieurs fichiers, mais cela ne signifie pas que chaque appel accepte une arborescence non bornée. Le SHA-256 décrit le contenu reçu; la base reçoit les métadonnées et la clé enveloppée; le volume reçoit le chiffré. GET /preuves/{id} ne restitue qu’après contrôle d’intégrité. Une autorisation de lecture n’équivaut pas à une autorisation d’export F5.

F5 suit demande, décision par second agent distinct, puis exécution. Le demandeur doit satisfaire rôle, portée COMPLETE, dossier et détention; le destinataire de transfert doit être actif et admissible. L’auto-approbation est refusée. Les états EN_ATTENTE, APPROUVEE, REFUSEE, EXECUTEE, ECHEC et EXPIREE rendent les étapes visibles. La durée par défaut est de 86 400 secondes, configurable entre 60 secondes et sept jours. L’exécution revalide les conditions et verrouille la demande en PostgreSQL.

Le transfert change le détenteur sans déplacer le fichier. L’export construit en mémoire un ZIP contenant preuve/<nom> et rapport_integrite.json, avec indication no-store. Les conditions d’intégrité sont revérifiées; cependant un stockage modifiable peut changer entre lecture/vérification et commit SQL. Cette fenêtre TOCTOU est documentée : le verrou de demande ne rend pas le fichier immuable. Un stockage versionné ou une stratégie adaptée reste à concevoir et à valider.
""")
    sections["IV.4"] = prose("""
La signature client utilise WebCrypto et la base IndexedDB coffre-agent-keys-v1. Le parcours normal n’affiche plus de graine privée ni de JWT copiable. En mode cookie, le navigateur adresse les requêtes de même origine avec une session HttpOnly. Le bearer reste réservé au développement; AUTH_ALLOW_BEARER=false et AUTH_COOKIE_MODE activé font partie du profil de production.

F6 conserve le format historique v0 et le format canonique v1, avec hash précédent, hash courant, signature et identifiant de clé. Les déclencheurs append-only empêchent les mises à jour/suppressions ordinaires. Le verrou consultatif PostgreSQL 684231507 sérialise les ajouts; il ne doit pas être déclaré validé par SQLite. Les actions sensibles partagent une transaction avec l’audit obligatoire et doivent échouer si celui-ci échoue.

Le worker écrit des ancrages JSONL signés et un témoin de tête après vérification. GET /audit/verification et GET /audit/entrees exposent des résultats et une pagination en lecture seule. Un état EN_RETARD indique une fraîcheur insuffisante et ne se confond pas avec une signature invalide. Une validation courante de chaîne ne prouve pas qu’aucun événement n’a jamais été omis en dehors de l’application, ni que la copie locale résiste à une perte de l’hôte.

Les sept captures suivantes sont assainies : pas de jeton, secret TOTP, graine, clé privée ou biométrie brute. Les pseudonymes, références de dossier et noms de fichiers sont des éléments de démonstration. Elles illustrent l’interface et ses messages, sans constituer un procès-verbal exhaustif de recette.

Limite d’intégration importante : frontend/nginx.conf ne relaie pas /dossiers dans le mode Docker/Nginx actuel. Pour ces captures, Playwright interceptait ces requêtes vers l’API locale 127.0.0.1:8000. L’écran dossiers ne prouve donc pas que le chemin Nginx livré fonctionne sans adaptation. Ce contournement de capture est documenté, et aucune correction du proxy n’est présentée comme déjà intégrée.
""")
    ui = [
        ("01_authentification", "Authentification multimodale sans affichage de secret", "authentification",
         "L’écran d’authentification présente les facteurs requis et un retour de statut. Le succès reste décidé côté serveur; l’interface n’expose ni le JWT ni une graine privée."),
        ("02_enrolement", "Enrôlement administré et clé publique de navigateur", "enrolement",
         "L’enrôlement distingue la préparation de clé de l’enregistrement administré. Le rôle, les captures et le pseudonyme ne remplacent pas une vérification organisationnelle de l’identité."),
        ("03_agents", "Gestion des agents et de leur cycle de vie", "agents",
         "La vue agents rend visibles les états et opérations de gestion. Une suspension et une révocation ont des effets différents; les conséquences de conservation restent celles du backend."),
        ("04_dossiers", "Dossiers et affectations explicites des opérateurs", "dossiers",
         "La vue dossiers illustre la séparation des affaires et l’affectation d’agents. Elle a été capturée avec l’interception /dossiers annoncée ci-dessus, et non comme validation du proxy Nginx."),
        ("05_preuves", "Preuves rattachées au dossier et contrôle d’intégrité", "preuves",
         "La vue preuves associe ressource, dossier et état d’intégrité. La consultation effective réapplique les contrôles serveur; une ligne visible ne constitue pas une autorisation d’export."),
        ("06_f5", "Demandes F5 et validation par une autre personne", "f5",
         "L’écran F5 sépare la demande, la décision et l’exécution. Les demandes en attente visibles sont des objets de démonstration, pas des transferts institutionnels accomplis."),
        ("07_audit", "Journal paginé et vérification de la chaîne d’audit", "audit",
         "La vue audit affiche une vérification ponctuelle de chaîne et d’ancrages. L’état à jour observé dans la démo ne prouve ni un WORM distant ni une disponibilité continue.")
    ]
    for file, caption, label, text in ui:
        sections["IV.4"] += prose(text+" Voir la [[fig:ui_"+label+"]].") + [
            fig("ui_"+file, caption, "ui_"+label, 15, 10.8)]
    sections["IV.5"] = prose("""
L’historique retrace des incréments du 3 au 19 décembre 2026 : socle, fonctions F1–F8, F9, adoption de SourceAFIS, contrôle du vivant puis durcissement. Le commit de référence du logiciel est 138305c; les modifications de rapport restent locales. Les contributions sont collectives et les dates de commit ne valent pas validation pédagogique. Le [[tab:journal_suivi]] en annexe résume les jalons vérifiables.

Le README et .env.example documentent dépendances, préparation des secrets et démarrage. APP_ENV=production échoue de manière fermée si manquent origine publique HTTPS, cookie HttpOnly, refus bearer, détection du vivant, exclusion des actifs de démo ou champs de rétention/gouvernance. Ces vérifications évitent un oubli de configuration; elles ne certifient ni la légalité des durées saisies ni la présence d’une purge réelle.

La validation retenue rapporte 269 tests backend réussis, 8 ignorés et 14 avertissements dans l’image Docker; 34 tests frontend passent et le build Vite réussit. Les huit ignorés dépendent de l’environnement, de SQLite ou d’une URL PostgreSQL dédiée. Ils ne sont pas comptés comme réussis. Les commandes reproductibles sont fournies en annexe B; aucune durée d’exécution ancienne n’est présentée comme celle de cette version.

La limitation de débit renvoie 429 avec Retry-After. Ses compteurs en mémoire par IP et agent supposent un seul processus backend et un proxy de confiance fournissant X-Real-IP. Une extension multiprocessus demanderait un état partagé et une nouvelle validation. /health vérifie que FastAPI répond, avec avertissement si le vivant est désactivé; il ne prouve pas une disponibilité métier de bout en bout.

Le build et les tests ne démontrent pas un démarrage depuis une machine neuve, une migration complète de données réelles ou une restauration après sinistre. L’essai Playwright avec adaptation de routage est une preuve d’interface limitée. Les essais de certificat public, caméra/capteur réel, concurrence PostgreSQL dédiée, sauvegarde/restauration et charge restent à produire.
""")
    sections["IV.6"] = prose("""
L’intégration réalise les parcours métier, le périmètre des dossiers, la session protégée, les clés locales non-exportables, les protections multipart et le journal vérifiable. L’overlay HTTPS existe, mais un déploiement public n’est pas attesté. Le routage Nginx de /dossiers est un écart concret; les tests ignorés, l’exploitation des clés, la purge générale, la sauvegarde et l’immuabilité distante restent des réserves. Le chapitre suivant sépare résultats mesurés et garanties non établies.
""")
    # F9 : valeurs conservées, renvois recalculés et dénominateurs explicités.
    for b in sections["V.3"]:
        b["text"] = b["text"].replace("Le tableau 8", "Le [[tab:resultats_f9]]")
        for n, label in [(12, "histogrammes_scores"), (13, "courbe_roc"), (14, "courbe_det")]:
            b["text"] = b["text"].replace(f"la figure {n}", f"la [[fig:{label}]]")
    sections["V.3"].append(prose("""
Au point EER monomodal tous sujets, le visage donne 0 fausse acceptation sur 20 661 et 0 faux rejet sur 213; les bornes supérieures à 95 % sont respectivement 0,01 % et 1,41 %. L’empreinte donne 76 fausses acceptations sur 1 900 et 4 faux rejets sur 100; les bornes sont 4,98 % et 9,84 %. Ces observations et les essais de fusion ne sont pas les mêmes populations de comparaison : leur juxtaposition n’est pas une démonstration causale de gain sur toute population.
""")[0])
    sections["V.4"] = prose("""
La recette distingue les résultats attendus, les observations et les limites. Le [[tab:recette]] détaille T01; les quatre autres familles sont décrites ici pour conserver neuf tableaux de synthèse et éviter de présenter une répétition de scénarios comme autant d’expériences indépendantes. Les tests backend emploient selon les cas des données contrôlées ou des comparateurs simulés; ils ne remplacent pas F9 pour mesurer les performances biométriques.

T02 — Défi, signature et rejeu (E05/E09). Précondition : agent admissible, clé liée et nonce valide. Attendu : acceptation seulement du message correct, refus d’un nonce expiré ou consommé et absence de session après échec. Observé : les suites d’authentification et signatures couvrent ces comportements; le nonce consommé demeure inutilisable après échec ultérieur. Statut : couvert par P-01 sur l’environnement testé; aucune validation indépendante du terminal n’est apportée.

T03 — Rôle, portée et dossier (E06/E10). Précondition : agents de rôles différents, dossiers affectés et non affectés, session COMPLETE ou CONSULTATION. Attendu : refus hors dossier, F8 limité à la lecture, auto-approbation F5 interdite. Observé : tests backend de droits et de dossiers, tests de politiques frontend et parcours F8 disponibles. Statut : couvert par les suites P-01/P-02, avec réserve de bout en bout sur /dossiers derrière Nginx. Les captures ne lèvent pas cette réserve.

T04 — Cycle de vie et confidentialité (E03/E07/E12). Précondition : agent enrôlé, gabarits chiffrés et session existante. Attendu : suspension/révocation bloquent l’usage, révocation supprime les gabarits sans effacer l’histoire d’audit. Observé : scénarios du cycle de vie couverts; chiffrement et contexte AAD testés. Statut : partiel, car purge générale, effacement des sauvegardes et destruction opérationnelle ne sont pas démontrés. Le retrait d’une affectation doit restreindre les accès indépendamment de l’expiration du jeton.

T05 — Intégrité et audit (E08/E09/E11). Précondition : preuves de test, chaîne et clés de vérification disponibles. Attendu : altération détectée, preuve non restituée, opération sensible annulée si l’audit obligatoire échoue. Observé : suites de preuves, chaîne, signatures et ancrages couvrent les scénarios présents; les déclencheurs et verrous PostgreSQL ne sont pas prouvés par les tests SQLite. Statut : partiellement validé; concurrence PostgreSQL dédiée, perte d’hôte et reprise d’incident non attestées.

La synthèse logicielle retenue est 269 réussites backend, 8 ignorés et 14 avertissements, 34 réussites frontend et build réussi. Le nombre de tests n’est ni un pourcentage de couverture fonctionnelle ni une probabilité d’absence de défaut. Les identifiants P-01 à P-06 en annexe C renvoient aux pièces et limites effectivement disponibles.
""")
    sections["V.5"] = prose("""
Le [[tab:matrice_conformite]] rapproche E01–E12, contrôles et preuves. « Implémenté » signifie qu’un mécanisme est présent, pas qu’il est certifié. « Partiel » signale un écart de portée, de gouvernance ou de validation. « Non démontré » indique l’absence de preuve dans ce dossier, sans transformer automatiquement cette absence en panne observée.

La finalité réelle, les personnes concernées, les destinataires, les droits, la base légale et les formalités doivent être établis par le responsable du traitement au regard de la loi 09-08 et des procédures CNDP [3–5]. La délibération 478-2013 demeure une référence de contexte pour l’accès physique, pas une autorisation du coffre. Aucune notification, autorisation CNDP, certification ou homologation n’est revendiquée.

Une analyse d’impact simplifiée identifie les conséquences possibles pour les personnes : exclusion par faux rejet, accès indu, divulgation de caractéristiques durables, réidentification par rapprochement et conservation excessive. Les pseudonymes, le 1:1, le chiffrement, la limitation des droits et F8 réduisent certains risques sans les supprimer. Le consentement éventuel ne doit pas être supposé libre ni suffisant dans tout cadre professionnel; l’analyse de proportionnalité et un recours humain restent nécessaires.

Le [[tab:risques]] présente un registre qualitatif, sans score de risque prétendument mesuré. Les décisions de déploiement exigeraient un responsable, une cotation approuvée, des critères d’acceptation et des preuves de contre-mesure. Le défaut de proxy /dossiers, la fenêtre fichier/SQL de F5, les ancrages locaux et les essais PostgreSQL non exécutés sont des réserves concrètes à traiter.
""")
    for b in sections["V.6"]:
        b["text"] = b["text"].replace(
            "l’absence de TLS dans le scénario local", "le déploiement HTTPS public non attesté malgré l’overlay fourni")
        b["text"] = b["text"].replace("Mettre en place TLS,", "Valider le déploiement HTTPS,")
    sections["V.6"] += prose("""
Avant de présenter un parcours Docker comme opérationnel de bout en bout, il faut corriger et tester le routage /dossiers dans Nginx, puis rejouer les recettes sans interception du navigateur. Ensuite viennent les essais PostgreSQL dédiés, les migrations, la cohérence fichier/base et la restauration. Ces tâches d’ingénierie défensive sont distinctes des validations de population, des démarches juridiques et de l’autorisation d’utiliser des données réelles.
""")
    sections["V.6"] = [
        b for b in sections["V.6"]
        if not b["text"].startswith("La portée juridique et organisationnelle")
    ]
    sections["V.6"] = [
        b for b in sections["V.6"]
        if not (b["type"] == "number" and b["text"].startswith((
            "Mettre en", "Valider le", "Tester sur", "Faire réaliser")))
    ]
    sections["V.6"] += prose("""
La décision d’une expérimentation avec des personnes reste subordonnée aux formalités applicables, à un recours humain, à une revue indépendante et à une gouvernance explicite. Aucune autorisation d’usage réel ne découle du succès des tests.
""")
    sections["V.7"] = prose("""
Les essais disponibles valident les scénarios automatisés présents et les métriques limitées de F9, pas une aptitude générale à l’exploitation. La règle ET réduit les acceptations partielles observées sans supprimer tout risque. Les biais, attaques physiques, tests PostgreSQL dédiés, proxy livré, restauration et formalités demeurent des réserves. La distinction entre mécanisme réalisé, résultat mesuré et garantie non établie guide le bilan du projet.
""")
    sections["Conclusion générale"] += prose("""
Le durcissement courant apporte des améliorations vérifiables : preuves limitées aux dossiers assignés, invisibilité des anciennes preuves non classées, cookies HttpOnly, clés privées de navigateur non-exportables, isolation de la démo et contrôles de configuration. Ces améliorations ne masquent pas le défaut de routage /dossiers dans Nginx. Les captures ont nécessité une interception locale documentée; le livrable n’assimile donc pas la qualité visuelle de l’interface à la validation du déploiement.
""")
    # Les références complètes ont déjà été vérifiées lors de la rédaction initiale.
    refs = [p.text for p in old.paragraphs if re.match(r"^\[\d+\] ", p.text)]
    refs = [r for r in refs if int(re.match(r"^\[(\d+)\]", r)[1]) <= 20]
    assert len(refs) == 20
    refs[7] = (
        "[8] Shehu, Y. I., Ruiz-Garcia, A., Palade, V. et James, A. "
        "Sokoto Coventry Fingerprint Dataset. "
        "arXiv:1807.10609, 2018. https://arxiv.org/abs/1807.10609. "
        "Source des exemples de démonstration, distincte du corpus FVC2002-B de F9.")
    # Conserver la référence NIST utilisée, en indiquant son édition historique.
    refs[19] += " Édition historique utilisée comme repère, sans revendication de conformité à l’édition actuelle."
    refs = [re.sub(r",?\s*consulté le 19\s*décembre 2026\.?", ".", r) for r in refs]

    tables = {
        "I.4": table(1, "Cadrage et exigences du projet", "cadrage_exigences",
            ["ID", "Exigence / critère", "Périmètre / test"], [
            ["E01", "Finalité et proportionnalité", "Prototype; étude d’alternatives; usage réel non autorisé"],
            ["E02", "Deux modalités et vérification 1:1", "Visage ArcFace, empreinte SourceAFIS; F9"],
            ["E03", "Enrôlement et cycle de vie", "F1/F7 : états, suspension, révocation"],
            ["E04", "Comparaison, fusion et décision", "Seuil fusionné et minimum par modalité"],
            ["E05", "Preuve cryptographique et fraîcheur", "Nonce à usage unique, Ed25519, refus du rejeu"],
            ["E06", "Autorisation et refus", "Quatre rôles, portée et dossier assigné"],
            ["E07", "Confidentialité et minimisation", "AES-GCM, clés distinctes, multipart/tmpfs"],
            ["E08", "Intégrité des preuves", "Hash avant restitution, statut SUSPECTE"],
            ["E09", "Journal et vérifiabilité", "Chaînage, signature, ancrage local"],
            ["E10", "Alternative sans biométrie", "F8 supervisé, TOTP, CONSULTATION"],
            ["E11", "Évaluation et reproductibilité", "F9, tests backend/frontend; réserves explicites"],
            ["E12", "Droit, éthique et risques", "Loi 09-08/CNDP; aucune autorisation acquise"]]),
        "I.5": table(2, "Organisation et contributions", "organisation_contributions",
            ["Membre", "Responsabilité / contribution", "Preuve / jalon"], [
            ["Tarik Khoumri", "Intégration, CI, frontend, RBAC et durcissement", "Historique Git, merges, interface"],
            ["Aya Ouzarf", "Dépôt/consultation F3/F4, intégrité et interface", "docs/rapport_aya.md; commits F3/F4"],
            ["Ayoub El Hardi", "Backend, Docker, opérations F5 et journal F6", "docs/transfert_export.md; docs/audit_f6.md"],
            ["Nisrine Achir", "Biométrie, enrôlement, cycle de vie et F9", "docs/biometrie.md; résultats F9"]]),
        "III.5": table(3, "Matrice RBAC, portées et dossiers", "rbac",
            ["Rôle", "Ressource / action", "Autorisation / condition"], [
            ["DEPOSANT", "Dépôt d’une preuve", "COMPLETE; dossier assigné"],
            ["DEPOSANT / ENQUETEUR", "Liste et consultation", "Portée admissible; dossier assigné"],
            ["DEPOSANT / ENQUETEUR", "Demande/exécution F5", "COMPLETE; détenteur; dossier; conditions revérifiées"],
            ["DEPOSANT / ENQUETEUR", "Approbation/refus F5", "COMPLETE; autre agent; dossier admissible"],
            ["ADMINISTRATEUR", "Agents, dossiers, affectations, classification historique", "Actif; COMPLETE; pas de droit universel déduit sur le contenu"],
            ["AUDITEUR", "Historique et vérification", "Lecture seule; COMPLETE"],
            ["F8 — CONSULTATION", "Consultation seulement", "Droits métier et dossier conservés; dépôt/F5 interdits"]]),
        "III.6": table(4, "Cartographie des données et conservation", "donnees_conservation",
            ["Donnée / finalité", "Stockage / accès", "Durée / suppression"], [
            ["Captures brutes; extraction", "Mémoire; spool borné; /tmp en tmpfs", "Pas de persistance volontaire; effacement certifié non démontré"],
            ["Gabarits; vérification 1:1", "PostgreSQL; AES-GCM et AAD; API", "Suppression à révocation; purge d’échéance non démontrée"],
            ["Preuves et métadonnées", "Volume chiffré; clé enveloppée/hash en base", "Durée/gel légal à approuver; purge générale absente"],
            ["Dossiers, affectations, identité", "PostgreSQL; gestion administrative", "Historique conservé; calendrier à établir"],
            ["Journal et ancrages", "Base chaînée/signée; JSONL signé local", "Pas de WORM distant; rétention à opérer"],
            ["Clés, TOTP, sessions", "Configuration; TOTP chiffré; cookie HttpOnly; IndexedDB", "Expirations logicielles; rotation et perte à organiser"]]),
        "V.3": table(5, "Résultats F9 : modalités globales et fusion de test", "resultats_f9",
            ["Mode", "Seuil", "Essais A/I", "FAR", "FRR", "EER"], [
            ["Visage — tous sujets", "0,6964", "213 / 20 661", "0,00 %", "0,00 %", "0,00 %"],
            ["Empreinte — tous sujets", "0,1507", "100 / 1 900", "4,00 %", "4,00 %", "4,00 %"],
            ["Fusion — test", "0,348", "115 / 450", "0,00 %", "9,57 %", "0,11 %"]]),
        "V.4": table(6, "Recette T01 — Enrôlement, comparaison et fusion", "recette",
            ["Champ", "Constat vérifié"], [
            ["ID / exigences", "T01 / E02, E03, E04"],
            ["Objectif", "Vérifier enrôlement, comparaisons 1:1 et décision ET"],
            ["Préconditions et données", "Suites backend contrôlées; F9 LFW/FVC2002-B, graine 42"],
            ["Scénario", "Enrôler; vérifier captures admissibles; tester modalité insuffisante et qualité"],
            ["Résultat attendu", "Décision selon les trois seuils; pas de compensation d’une modalité absente"],
            ["Résultat observé", "Règles couvertes par les tests; F9 test : FAR 0/450, FRR 11/115"],
            ["Statut / preuve", "Couvert dans P-01/P-04; limites d’échantillon maintenues"],
            ["Limites", "Pas de validation de population réelle, de biais ou d’attaques physiques"]]),
        "V.5": table(7, "Matrice de conformité pédagogique et de traçabilité", "matrice_conformite",
            ["ID / source", "Contrôle", "Test / preuve", "État / écart"], [
            ["E01", "Finalité, alternatives, périmètre", "Chapitre I; README", "Partiel : nécessité réelle non établie"],
            ["E02", "Deux modalités, 1:1", "F9; P-04", "Implémenté; population limitée"],
            ["E03", "F1/F7 et révocation", "Tests agents; P-01", "Implémenté; purge générale absente"],
            ["E04", "Fusion et règle ET", "F9; tests décision", "Mesuré sur corpus limités"],
            ["E05", "Nonce et Ed25519", "Tests auth; P-01", "Implémenté; poste non garanti"],
            ["E06", "RBAC, portées, dossiers", "Tests dossiers; P-01/P-02", "Proxy /dossiers incomplet"],
            ["E07", "AES-GCM, HttpOnly, tmpfs", "Code et tests; P-01", "Gestion opérée des clés non prouvée"],
            ["E08", "Hash et blocage d’altération", "Tests F3/F4; P-01", "Origine initiale non attestée"],
            ["E09", "Journal signé et ancrage", "Tests F6; P-01/P-06", "Ancrage local; PG dédié non exécuté"],
            ["E10", "F8 supervisé et limité", "Tests F8; P-01/P-02", "Voie de recours à gouverner"],
            ["E11", "Métriques, tests et build", "P-01 à P-04", "8 tests ignorés; biais non mesurés"],
            ["E12", "Loi 09-08, risques et droits", "Chap. II/V; docs juridiques", "Aucune autorisation/certification"]]),
    }
    risk = table(8, "Registre qualitatif des risques résiduels", "risques",
        ["Risque / impact", "Mesure / test", "Niveau résiduel / décision"], [
        ["Poste ou compte compromis; accès indu", "Signature, biométrie, clé non-exportable, révocation", "Non quantifié; poste de confiance et recours requis"],
        ["Erreur biométrique, biais ou présentation", "Règle ET, seuils F9, MiniFASNet, F8", "Non validé en population; protocole dédié requis"],
        ["Fuite et conservation excessive", "AES-GCM, dossiers et suppression des gabarits révoqués", "Calendrier, droits, purge et sauvegardes à opérer"],
        ["Modification fichier entre vérification F5 et commit", "Hash revérifié; verrou de demande SQL", "Fenêtre TOCTOU; immuabilité/versionnage à étudier"],
        ["Altération/perte simultanée base et ancrages", "Signatures; worker et volumes séparés", "Même hôte; copie distante indépendante absente"],
        ["Déploiement incomplet ou concurrence", "Profil HTTPS; tests; configuration fermée", "/dossiers Nginx et tests PG dédiés à valider"]])
    for key, t in tables.items():
        if key == "V.3":
            sections[key].insert(0, t)
        else:
            sections[key].append(t)
    sections["V.5"].append(risk)
    sections["V.3"] += [
        fig("histogrammes", "Distributions des scores authentiques et imposteurs de F9", "histogrammes_scores", 15, 5),
        fig("roc", "Courbes ROC des modalités et de la fusion de F9", "courbe_roc", 14, 9),
        fig("det", "Courbes DET des modalités et de la fusion de F9", "courbe_det", 14, 9)]

    annex_a = prose("""
Le [[tab:journal_suivi]] synthétise des jalons retrouvés dans Git et la remise prévue. Une date de commit ne constitue pas un procès-verbal d’approbation. Les décisions de périmètre sont : vérification 1:1, deux modalités, règle ET, clés privées côté navigateur, dossiers explicites et distinction entre ancrage local et immuabilité indépendante.
""") + [table(9, "Journal de suivi et décisions", "journal_suivi",
        ["Date / jalon", "Décision / écart / action", "Responsable / trace"], [
        ["03/12/2026", "Initialisation du projet", "Historique Git : 9fa3352; équipe"],
        ["04/12/2026", "Socle API, Docker et journal partagé", "1ed132e; 7d46942"],
        ["05–08/12/2026", "Intégration F1–F8 et validation F5", "Équipe; commits et merges"],
        ["11–12/12/2026", "F9, règle ET et SourceAFIS", "Nisrine Achir; résultats du 12/12"],
        ["13–18/12/2026", "Vivant passif, durcissements et interface", "Équipe; 8571e42, d36b0cf, 46f8648"],
        ["19/12/2026", "Dossiers, HttpOnly, clés non-exportables, TLS et démo isolée", "4642b45; merge 138305c"],
        ["20/12/2026 — prévu", "Remise du rapport 1.0.0", "Date demandée; aucune remise anticipée affirmée"]])]
    annex_b = prose("""
Les commandes suivantes s’exécutent depuis main/. Elles documentent le parcours sans fournir de secret. Les dépendances, modèles et données autorisées doivent être préparés selon README.md. Python 3.14.6, Java 17+, Node 24, Docker/Compose et les ports locaux nécessaires constituent l’environnement de référence; le déploiement sur une machine propre n’est pas attesté par le seul build.
""") + [dict(type="code", text=
        "cp .env.example .env\n"
        "# Renseigner des secrets distincts et proteger ce fichier.\n"
        "docker compose config --quiet\n"
        "docker compose up --build --wait\n"
        "docker compose ps\n"
        "docker compose exec backend python -m pytest -p no:cacheprovider -q -rs\n"
        "cd frontend\nnpm ci\nnpm test\nnpm run build\ncd ..\n"
        "docker compose down")] + prose("""
.env ne doit jamais figurer dans le rapport. Les clés maîtresses preuves, biométrie et F8, le secret de session, la signature du journal et l’ancrage doivent être distincts. Les registres de clés publiques permettent la vérification des identifiants de signature historiques; cela ne démontre pas une rotation opérée. Un renouvellement de clé ou un incident nécessite une procédure testée.

L’API locale est documentée à http://127.0.0.1:8000/docs et l’interface à http://localhost:5173. Le Compose local ne remplace pas l’overlay HTTPS. Pour ce dernier, il faut un domaine DNS réel, APP_DOMAIN, ACME_EMAIL, les ports 80/443 et les champs de configuration de production approuvés. La commande utilise les deux fichiers Compose après préparation; aucun nom de domaine ou certificat obtenu n’est inventé ici.
""") + [dict(type="code", text=
        "docker compose -f docker-compose.yml \\\n"
        "  -f docker-compose.https.yml up -d --build")] + prose("""
Les actifs de démo nécessitent le profil docker-compose.demo.yml explicite, sans APP_ENV=production. Les images de recherche ne doivent pas être confondues avec de nouvelles captures autorisées de personnes. La création d’une base de test PostgreSQL exige TEST_POSTGRESQL_URL pointant vers une base dédiée, jamais vers une base contenant des preuves à conserver.

L’arrêt docker compose down conserve les volumes. La suppression des volumes n’est pas une étape normale de redémarrage : elle détruirait des données et doit être décidée explicitement dans un environnement de démonstration jetable. Aucune commande de destruction n’est exécutée pour produire ce rapport. Une sauvegarde doit être restaurée et vérifiée avant de pouvoir être revendiquée comme opérationnelle.

Réserve de reproductibilité : le proxy Nginx manque de routage /dossiers. Les captures Playwright ont intercepté cette famille vers l’API locale; rejouer le parcours sans cette adaptation est nécessaire après correction. Une installation complète depuis une machine neuve, un certificat public et une restauration après incident ne sont pas attestés par les pièces disponibles.
""")
    annex_c = prose("""
P-01 — Validation backend : 269 tests réussis, 8 ignorés et 14 avertissements dans l’image Docker, résultat retenu de HARDENING.md. Les ignorés dépendent de l’environnement, de SQLite ou d’un serveur PostgreSQL dédié; ils ne prouvent pas les verrous et transactions PostgreSQL. Le présent rapport ne reconstitue pas une sortie complète ni un temps d’exécution non conservé.

P-02 — Validation frontend : 34 tests réussis. Les politiques de session, pages protégées et règles d’interface couvertes par ces tests ne valident pas tous les capteurs, navigateurs et parcours réseau. Le backend conserve l’autorité d’accès.

P-03 — Build frontend : npm run build a réussi. Une compilation réussie ne teste ni la connexion à PostgreSQL, ni le certificat HTTPS, ni la présence d’un proxy pour chaque route. La version de package frontend est distincte de la version du rapport.

P-04 — Évaluation biométrique : backend/evaluation/resultats/rapport.md et histogrammes.png, roc.png, det.png. Génération du 12/12/2026, graine 42; LFW et FVC2002-B, effectifs, FTA/FTE, seuils et bornes exposés au chapitre V. Les fichiers de courbes sont des résultats de ce protocole, non des données de production.

P-05 — Vérification visuelle : onze diagrammes et sept captures d’interface sans biométrie brute ni secret. Les schémas sont générés par generer_figures.py; les captures utilisent des données de démonstration. L’interception /dossiers vers 127.0.0.1:8000 limite la preuve de déploiement; aucun compte personnel réel n’est présenté.

P-06 — Références de réalisation : commit 138305c, HARDENING.md, README.md, docs/audit_f6.md, docs/transfert_export.md, docs/rapport_aya.md et configuration Compose. Ces sources permettent de relier les affirmations au code, mais ne constituent pas une revue indépendante ni une autorisation d’exploitation.

Les limites non levées sont la concurrence PostgreSQL dédiée, le routage /dossiers livré, les captures par capteur réel, la résistance aux attaques de présentation, les biais, l’ancrage distant, la restauration et la purge générale. Aucun log contenant JWT, graine, clé privée, secret TOTP ou capture biométrique n’est inclus dans les annexes.
""")
    # Modules autonomes, éditables : le générateur final les charge directement.
    modules = [
        ("c00_liminaires", dict(
            COVER_TITLE="Coffre-fort numérique de preuves avec chaîne de traçabilité biométrique",
            COVER_GROUP="Groupe : ICCN-09",
            COVER_MEMBERS="Présenté par : Tarik Khoumri • Aya Ouzarf • Ayoub El Hardi • Nisrine Achir",
            COVER_SUPERVISOR="Encadrant académique : Pr. Abdellah OUAGUID",
            COVER_DATE_VERSION="Date de remise : 20/12/2026 • Version du rapport : 1.0.0",
            REMERCIEMENTS=prose("Nous remercions Pr. Abdellah OUAGUID pour l’encadrement académique de ce projet et l’ENSET Mohammedia pour le cadre pédagogique. Nous remercions également les membres de l’équipe, Tarik Khoumri, Aya Ouzarf, Ayoub El Hardi et Nisrine Achir, pour leurs contributions complémentaires à la conception, au développement, à l’intégration, aux essais et à la rédaction collective."),
            RESUME_FR=prose("Ce projet réalise un prototype académique de coffre-fort numérique de preuves. Il associe vérification 1:1 du visage et de l’empreinte, signature Ed25519 d’un défi à usage unique, rôles, portées et dossiers assignés. Les preuves et gabarits sont chiffrés par AES-GCM; le journal est chaîné par SHA-256, signé et périodiquement ancré. Le transfert et l’export nécessitent une validation distincte. Le durcissement ajoute sessions HttpOnly, clés de navigateur non-exportables et séparation de la démo. F9 mesure, sur des jeux limités, un FAR de 0,00 % et un FRR de 9,57 % au seuil de fusion retenu. La validation logicielle rapporte 269 tests backend réussis, 8 ignorés, 14 avertissements et 34 tests frontend réussis, avec build réussi. Le routage Nginx de /dossiers reste incomplet. Les résultats ne constituent ni certification, ni autorisation CNDP, ni validation en conditions réelles."),
            MOTS_CLES="Mots-clés : biométrie multimodale; preuves numériques; dossiers; intégrité; chiffrement; journal signé; protection des données.",
            INTRO_GENERALE=sections["Introduction générale"],
            ABREVIATIONS=sorted([
                ["AAD", "Données associées authentifiées"], ["AES-GCM", "Chiffrement AES en mode Galois/Counter"],
                ["AIPD", "Analyse d’impact relative à la protection des données"], ["API", "Interface de programmation applicative"],
                ["CNDP", "Commission nationale de contrôle de la protection des données à caractère personnel"],
                ["EER", "Taux d’erreur égale"], ["F1–F9", "Fonctions du prototype, de l’enrôlement à l’évaluation"],
                ["FAR", "Taux de fausses acceptations"], ["FRR", "Taux de faux rejets"],
                ["FTA / FTE", "Échec d’acquisition / échec d’enrôlement"],
                ["FVC2002-B", "Sous-ensemble B de la compétition de vérification d’empreintes 2002"],
                ["JWT", "Jeton de session JSON signé"], ["LFW", "Labeled Faces in the Wild, corpus de visages"],
                ["PFM", "Projet de fin de module"], ["RBAC", "Contrôle d’accès fondé sur les rôles"],
                ["REST", "Style d’architecture des interfaces HTTP"], ["RGPD", "Règlement général sur la protection des données"],
                ["SHA-256", "Fonction de hachage à sortie de 256 bits"], ["TLS", "Sécurité de la couche transport"],
                ["TOCTOU", "Écart entre moment du contrôle et moment d’utilisation"],
                ["TOTP", "Code à usage unique fondé sur le temps"],
                ["WORM", "Stockage à écriture unique et lectures multiples"]], key=lambda r:r[0]))),
        ("c01_cadrage", {k.replace(".", "_"): sections[k] for k in sections if re.match(r"^I\.\d", k)}),
        ("c02_etude", {k.replace(".", "_"): sections[k] for k in sections if re.match(r"^II\.\d", k)}),
        ("c03_conception", {k.replace(".", "_"): sections[k] for k in sections if re.match(r"^III\.\d", k)}),
        ("c04_realisation", {k.replace(".", "_"): sections[k] for k in sections if re.match(r"^IV\.\d", k)}),
        ("c05_evaluation", {k.replace(".", "_"): sections[k] for k in sections if re.match(r"^V\.\d", k)}),
        ("c06_fin", dict(CONCLUSION_GENERALE=sections["Conclusion générale"],
                         BIBLIOGRAPHIE=refs, ANNEXE_A=annex_a, ANNEXE_B=annex_b, ANNEXE_C=annex_c))]
    # Le rapport est entièrement français, y compris le résumé international.
    modules[0][1]["ABSTRACT_FR"] = prose(
        "Le travail présente un coffre de preuves académique combinant deux modalités "
        "biométriques et une signature de défi, avec contrôle des dossiers, chiffrement et journal signé. "
        "La fusion de test atteint 0,00 % de fausses acceptations observées et 9,57 % de faux rejets "
        "dans F9; ces valeurs restent limitées aux corpus étudiés. Les tests logiciels réussis ne "
        "valident pas un déploiement public, une population réelle ou une conformité juridique. "
        "Les captures ont nécessité une adaptation locale du routage /dossiers. Le profil HTTPS "
        "et les contrôles de production fournis ne constituent ni certificat effectivement obtenu "
        "dans ce dossier ni autorisation CNDP. La gestion des clés, la rétention, la restauration, "
        "les biais et les attaques de présentation demandent des validations complémentaires.")
    for name, values in modules:
        text = '"""Contenu français vérifié du rapport ICCN-09, version 1.0.0."""\n\n'
        for key, value in values.items():
            text += key + " = " + pprint.pformat(value, width=110, sort_dicts=False) + "\n\n"
        (HERE/"chapitres"/(name+".py")).write_text(text.rstrip()+"\n", encoding="utf-8")
    print("Modules générés :", len(modules))


if __name__ == "__main__":
    main(sys.argv[1])
