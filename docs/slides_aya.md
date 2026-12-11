# Slides — contribution d’Aya

Contenu prêt à intégrer dans la présentation collective (3 diapositives, sans couverture).

## 1. Besoin et cas d’usage

**Protéger une preuve sans perdre sa traçabilité**

- Le déposant téléverse le fichier; le système calcule son SHA-256 et le chiffre avant stockage.
- Le reçu associe un identifiant de preuve à son hash.
- Un déposant ou un enquêteur consulte; le serveur vérifie l’intégrité avant tout téléchargement.
- Un écart bloque le fichier, marque la preuve suspecte et crée une alerte d’audit.

**À montrer :** écran « Preuves », reçu d’un dépôt de démonstration, puis téléchargement intact.

## 2. Intégrité et chaîne de garde technique

**Contrôles réalisés à chaque étape**

`Fichier reçu → SHA-256 → AES-256-GCM → stockage chiffré`

`Demande de consultation → déchiffrement → nouveau SHA-256 → comparaison → téléchargement ou blocage`

- Dépôt et événement `DEPOT_PREUVE` partagent une transaction.
- Consultation réussie : `CONSULTATION`; écart : `ALERTE_INTEGRITE` et statut `SUSPECTE`.
- Les événements sont signés et chaînés par le journal commun.

**À montrer :** test qui modifie un octet du fichier chiffré; la consultation retourne 409 et ne transmet aucun contenu.

## 3. Cadre, conservation et limites

- Les fichiers de preuve et les gabarits biométriques sont des données à protéger; minimiser les accès, les métadonnées et les durées.
- Les durées de conservation restent à définir selon le dossier et les règles d’archives; le prototype ne purge pas automatiquement les preuves ni le journal.
- Le hash détecte un changement après le dépôt; il ne prouve ni l’origine ni la licéité de la collecte.
- Le stockage d’ancrage est local; une copie indépendante et immuable est nécessaire pour résister à la compromission de l’hôte.
- Avant un usage réel : valider les formalités CNDP, la notice et les droits, HTTPS, la gestion des clés, la purge, les sauvegardes et la procédure de chaîne de garde.

**Source à afficher en pied de page :** loi marocaine 09-08; CNDP, délibération 478-2013 et procédures de notification.
