#!/usr/bin/env python3
"""Diagrammes déterministes en français, fondés sur l'état 138305c.

Pillow ne dessine que des boîtes et flèches : aucune image générative ni donnée
biométrique n'est employée. Les captures UI et courbes F9 ne sont pas modifiées.
"""
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE/"figures"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
NAVY = "#17334C"
BLUE = "#1F5D8A"


def font(size=27, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def wrapped(draw, text, f, width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            test = (line+" "+word).strip()
            if draw.textlength(test, font=f) > width and line:
                lines.append(line)
                line = word
            else:
                line = test
        lines.append(line)
    return lines


def box(draw, rect, title, text, fill="#F1F5F9", size=26):
    x,y,x2,y2 = rect
    while size > 18:
        nt = len(wrapped(draw, title, font(size, True), x2-x-32))
        nb = len(wrapped(draw, text, font(size), x2-x-32))
        if 17 + (nt+nb)*(size+7) + 8 <= y2-y-8:
            break
        size -= 1
    draw.rounded_rectangle(rect, radius=16, fill=fill, outline=BLUE, width=3)
    yy = y+17
    for line in wrapped(draw, title, font(size, True), x2-x-32):
        draw.text((x+16, yy), line, font=font(size, True), fill=NAVY)
        yy += size+7
    yy += 8
    for line in wrapped(draw, text, font(size), x2-x-32):
        draw.text((x+16, yy), line, font=font(size), fill="#223344")
        yy += size+7
    if yy > y2-8:
        raise ValueError("Boîte trop petite : "+title)


def arrow(draw, a, b, label="", size=24):
    draw.line([a,b], fill=BLUE, width=3)
    angle = math.atan2(b[1]-a[1], b[0]-a[0])
    length = 14
    draw.polygon([b,
        (b[0]-length*math.cos(angle-.45), b[1]-length*math.sin(angle-.45)),
        (b[0]-length*math.cos(angle+.45), b[1]-length*math.sin(angle+.45))], fill=BLUE)
    if label:
        draw.text(((a[0]+b[0])/2+8, (a[1]+b[1])/2-30), label, font=font(size), fill=NAVY)


def canvas(title, height):
    im = Image.new("RGB", (1800,height), "white")
    d = ImageDraw.Draw(im)
    d.text((40,25), title, font=font(34,True), fill=NAVY)
    return im,d


def save(im, name):
    OUT.mkdir(exist_ok=True)
    im.save(OUT/(name+".png"), dpi=(240,240))


def sequence(name, title, actors, steps, note):
    height = 210+len(steps)*122+150
    im,d = canvas(title,height)
    xs = [150+i*(1500/(len(actors)-1)) for i in range(len(actors))]
    for x, actor in zip(xs,actors):
        box(d,(x-140,90,x+140,186),actor,"",size=24)
        for yy in range(190,height-165,18):
            d.line((x,yy,x,yy+9),fill="#9AAABD",width=2)
    for i,(src,dst,text) in enumerate(steps):
        y = 266+i*122
        lines = wrapped(d,f"{i+1}. {text}",font(25),1560)
        for k,line in enumerate(lines):
            d.text((105,y-61+k*31),line,font=font(25),fill=NAVY)
        if src == dst:
            x=xs[src]
            d.line([(x,y),(x+70,y),(x+70,y+25),(x,y+25)],fill=BLUE,width=3)
            arrow(d,(x+35,y+25),(x,y+25))
        else:
            arrow(d,(xs[src],y+15),(xs[dst],y+15))
    box(d,(40,height-150,1760,height-20),"Portée et limites",note,fill="#FFF7ED",size=24)
    save(im,name)


def main():
    im,d=canvas("Architecture actuelle et frontières de confiance",1250)
    box(d,(40,100,550,350),"Navigateur React / Vite",
        "Captures en mémoire\nWebCrypto Ed25519\nClé privée non-exportable : IndexedDB\nSession HttpOnly en mode cookie",size=25)
    box(d,(650,100,1160,350),"Nginx et API FastAPI",
        "RBAC + portée + état + dossier\nRoutes /auth, /agents, /dossiers,\n/preuves, /operations-preuves,\n/audit, /health",size=25)
    box(d,(1260,100,1760,350),"PostgreSQL — 11 tables",
        "Agents, gabarits, défis, dossiers,\naffectations, métadonnées,\ndemandes F5/F8, journal",size=25)
    arrow(d,(550,210),(650,210),"HTTP(S)")
    arrow(d,(1160,210),(1260,210),"SQL")
    box(d,(40,430,550,680),"Profil HTTPS optionnel",
        "Caddy + Let’s Encrypt\nDNS public et configuration requis\nCertificat public non attesté ici",size=25)
    box(d,(650,430,1160,680),"Modules applicatifs",
        "biometrie : ArcFace / SourceAFIS\nMiniFASNet-V2 passif\ndecision : fusion + règle ET\nsecurite / stockage",size=25)
    box(d,(1260,430,1760,680),"Volume des preuves",
        "Contenu AES-256-GCM\nClé de fichier enveloppée en base\nSHA-256 avant restitution",size=25)
    arrow(d,(900,350),(900,430))
    arrow(d,(1160,540),(1260,540))
    box(d,(650,760,1160,1005),"Worker d’ancrage",
        "Vérifie la chaîne et signe sa tête\nSeul détenteur de la clé privée\nd’ancrage; clés publiques du journal",size=25)
    box(d,(1260,760,1760,1005),"Volume audit_anchors",
        "Ancrages JSONL signés\nLecture seule côté backend\nMême hôte; pas de WORM distant",size=25)
    arrow(d,(1160,875),(1260,875))
    box(d,(40,1060,1760,1230),"Réserves du déploiement",
        "Nginx ne relaie pas /dossiers : les captures UI utilisent une interception vers l’API locale. "
        "Le backend ne détient pas la clé privée d’ancrage. La séparation des volumes ne sépare pas l’administration de l’hôte.",
        fill="#FFF7ED",size=25)
    save(im,"02_architecture")
    im,d=canvas("Dossiers, acteurs et cas d’utilisation",1090)
    rows=[
        ("Déposant","S’authentifier; consulter dans les dossiers assignés; déposer avec COMPLETE; demander F5 s’il est détenteur."),
        ("Enquêteur","Consulter les dossiers assignés; opérations F5 selon permissions, détention et validation distincte."),
        ("Administrateur","Enrôler; gérer le cycle de vie; créer les dossiers, affecter les opérateurs et classer les preuves historiques."),
        ("Auditeur","Consulter les entrées et vérifier la chaîne et les ancrages, en lecture seule."),
        ("Accès alternatif F8","Demande motivée + second validateur + mot de passe/TOTP + signature; CONSULTATION seulement.")
    ]
    for i,(actor,text) in enumerate(rows):
        y=105+i*185
        box(d,(40,y,440,y+155),actor,"",size=28)
        box(d,(560,y,1760,y+155),"Actions et conditions",text,size=27)
        arrow(d,(440,y+77),(560,y+77))
    save(im,"01_cas_utilisation")
    im,d=canvas("Modèle courant — onze tables SQLAlchemy",1740)
    cells=[
        ("role","id (PK); nom UNIQUE\n4 rôles métier"),
        ("agent","id (PK); role_id (FK)\npseudonyme; clé publique UNIQUE\nstatut; habilitation; échecs/verrou"),
        ("journal_audit","id (PK); agent_id (FK)\naction; ressource; horodatage\nhash précédent/courant; signature\nversion; identifiant de clé"),
        ("dossier","id (PK); reference UNIQUE\nintitule; statut\ncree_par (FK agent); cree_le"),
        ("dossier_agent","PK : dossier_id + agent_id (FK)\naffecte_par (FK agent)\naffecte_le"),
        ("preuve","id (PK); dossier_id (FK nullable)\ndepose_par; detenteur_actuel\nhash; chemin UNIQUE; clé enveloppée\niv; iv_cle; statut; date_depot"),
        ("gabarit_biometrique","id (PK); agent_id (FK)\nmodalite; gabarit_chiffre; iv\nUNIQUE (agent_id, modalite)"),
        ("defi_nonce","id (PK); agent_id (FK)\nnonce; expire_a; utilise"),
        ("demande_validation","id (PK); preuve_id (FK)\ndemandeur/validateur/destinataire\n(FK agent); type; statut; motifs\ndates de demande/décision/exécution"),
        ("acces_alternatif","agent_id (PK/FK)\nmot_de_passe_hash; TOTP chiffré\niv; actif; dernier_pas_totp"),
        ("demande_acces_alterne","id (PK); demandeur/validateur (FK)\nstatut; motif; dates\nutilisations; quota_utilisations"),
    ]
    for i,(title,text) in enumerate(cells):
        col=i%3; row=i//3
        x=40+col*585; y=110+row*320
        box(d,(x,y,x+550,y+280),title,text,size=23)
    box(d,(40,1415,1760,1715),"Associations et limites réellement déclarées",
        "role → agent (1:N); agent → gabarits/défis/journal/demandes; dossier ↔ agent via dossier_agent; "
        "dossier → preuve; preuve → demande_validation.\n"
        "Les identifiants sont des VARCHAR(36). depose_par et detenteur_actuel sont des références logiques sans FK déclarée. "
        "Les preuves historiques sans dossier restent invisibles aux opérateurs avant classification administrative. "
        "Le schéma regroupe les champs pour rester lisible; PK = clé primaire, FK = clé étrangère.",
        fill="#FFF7ED",size=25)
    save(im,"03_modele_donnees")
    sequence("04_sequence_enrolement","Enrôlement administré et activation",
        ["Agent / navigateur","Administrateur","API FastAPI","PostgreSQL"],[
        (0,0,"Générer la paire Ed25519; conserver la clé privée non-exportable dans IndexedDB."),
        (0,1,"Fournir la clé publique, le pseudonyme et les captures autorisées."),
        (1,2,"POST /agents avec session COMPLETE et rôle administrateur."),
        (2,2,"Contrôler unicité, tailles, qualité; extraire les gabarits visage et empreinte."),
        (2,3,"Enregistrer EN_ENROLEMENT, gabarits AES-GCM/AAD et événement d’audit."),
        (2,1,"Retourner l’identité applicative; aucune clé privée n’est renvoyée."),
        (0,2,"Première authentification admissible : prouver clé et biométrie, puis activation.")],
        "Les captures ne sont pas volontairement persistées; le parcours n’établit pas une identité légale. La première connexion reste soumise aux contrôles.")
    sequence("05_sequence_authentification","Authentification nominale et émission de session",
        ["Navigateur","API /auth","Biométrie / décision","PostgreSQL"],[
        (0,1,"POST /auth/defi : agent annoncé; contrôles de statut, habilitation et débit."),
        (1,3,"Créer un nonce aléatoire de 32 octets lié à l’agent et à l’expiration."),
        (1,0,"Retourner le défi; le nonce du code expire par défaut après 60 s."),
        (0,0,"Signer nonce|SHA256(visage)|SHA256(empreinte) avec la clé locale non-exportable."),
        (0,1,"POST /auth/verifier : défi, signature et deux captures."),
        (1,3,"Consommer et committer le nonce avant les contrôles suivants; refus du rejeu."),
        (1,2,"Vérifier signature, qualité, vivant passif et comparaison 1:1."),
        (2,1,"Appliquer fusion ≥ 0,348 ET visage ≥ 0,6683 ET empreinte ≥ 0,2124."),
        (1,3,"Journaliser le succès; réinitialiser les échecs; activer si enrôlement admissible."),
        (1,0,"Après commit, session COMPLETE : cookie HttpOnly en production; bearer en développement.")],
        "La session ne dispense pas de RBAC ni du dossier assigné. Durée biométrique par défaut : 300 s. Aucun JWT n’est affiché dans le parcours normal.")
    sequence("06_sequence_authentification_refus","Refus d’authentification et absence de session",
        ["Client","API /auth","Contrôles","Journal / base"],[
        (0,1,"Soumettre un défi et des facteurs; limiter le débit."),
        (1,3,"Consommer le nonce soumis lorsque le parcours le prévoit."),
        (1,2,"Détecter défi périmé/rejoué, signature invalide, agent non admissible ou vivant refusé."),
        (2,1,"Ou refuser qualité insuffisante / seuil individuel ou fusion non atteint."),
        (1,3,"Tracer le refus pertinent sans capturer de secret ou biométrie dans le journal."),
        (1,0,"Retourner un refus; aucune session valide n’est émise.")],
        "Une signature invalide ne majore pas le compteur de verrouillage. Les échecs comptabilisés peuvent verrouiller l’agent; une mauvaise qualité reste une acquisition à recommencer.")
    sequence("07_sequence_depot_preuve","Dépôt d’une preuve dans un dossier assigné",
        ["Déposant","API /preuves","Volume chiffré","Base / audit"],[
        (0,1,"POST /preuves : fichier et dossier_id; session COMPLETE."),
        (1,1,"Revalider état, rôle, portée, dossier assigné, type autorisé et taille ≤ 5 Mio."),
        (1,1,"Calculer SHA-256; générer clé de fichier AES-GCM et envelopper cette clé."),
        (1,2,"Écrire seulement le contenu chiffré dans proof_storage."),
        (1,3,"Transaction : métadonnées, dossier, détenteur et événement obligatoire."),
        (1,0,"Après commit, retourner identifiant et métadonnées de la preuve.")],
        "Si l’audit/transaction échoue, annuler l’opération et retirer le nouveau fichier dans le parcours prévu. Fichiers et SQL n’ont pas de transaction distribuée.")
    sequence("08_sequence_consultation","Consultation avec contrôle avant restitution",
        ["Opérateur","API /preuves","Stockage","Base / audit"],[
        (0,1,"GET /preuves/{id} avec session admissible."),
        (1,3,"Revalider état, rôle, portée et affectation au dossier."),
        (1,2,"Lire et déchiffrer la preuve avec sa clé enveloppée."),
        (1,1,"Recalculer SHA-256 et comparer au hash du dépôt."),
        (1,3,"Si intégrité valide, journaliser la consultation."),
        (1,0,"Restituer seulement après succès des contrôles obligatoires.")],
        "La lecture ne donne pas le droit d’export F5. L’égalité de hash atteste la correspondance avec le dépôt, pas la provenance initiale du fichier.")
    sequence("09_sequence_alerte_integrite","Incident d’intégrité et blocage de restitution",
        ["Opérateur","API","Fichier / déchiffrement","Base / audit"],[
        (0,1,"Demander une preuve dans le périmètre autorisé."),
        (1,2,"Lire/déchiffrer; détecter absence, erreur d’authentification ou hash différent."),
        (2,1,"Signaler l’intégrité non vérifiée; ne pas transmettre le contenu."),
        (1,3,"Marquer la preuve SUSPECTE et inscrire ALERTE_INTEGRITE."),
        (1,0,"Retourner l’échec; conserver une trace permettant l’investigation.")],
        "L’alerte ne répare pas la preuve. Une procédure humaine d’incident, de préservation et de revue doit être définie avant exploitation.")
    sequence("10_sequence_journal_ancrage","Journal signé, vérification et ancrage périodique",
        ["API métier","Journal PostgreSQL","Worker d’ancrage","Volume ancrages"],[
        (0,1,"Ajouter l’événement avec hash précédent/courant, signature et identifiant de clé."),
        (1,1,"Appliquer append-only; sérialiser les ajouts par verrou consultatif PostgreSQL."),
        (2,1,"Lire et vérifier formats v0/v1, chaînage et signatures."),
        (2,2,"Si chaîne valide, signer la tête avec la clé privée d’ancrage du worker."),
        (2,3,"Écrire l’ancrage JSONL signé et le témoin de tête."),
        (0,3,"Vérifier l’ancrage en lecture seule avec les clés publiques; exposer l’état.")],
        "Le backend n’a pas la clé privée d’ancrage. Un ancrage EN_RETARD n’équivaut pas à une signature invalide. Le stockage reste local au même hôte.")
    im,d=canvas("Chaîne de traçabilité : contrôles complémentaires",1150)
    items=[
        ("Identité et possession","Agent admissible; clé liée; nonce unique; deux modalités"),
        ("Autorisation métier","Rôle + portée COMPLETE/CONSULTATION + dossier assigné"),
        ("Preuve et opération","Chiffrement; hash avant restitution; validation distincte pour F5"),
        ("Journal obligatoire","Événement lié à la transaction; chaînage et signature"),
        ("Vérification et limites","Ancrage local signé; lecture d’audit; gouvernance et copie distante à opérer")
    ]
    for i,(title,text) in enumerate(items):
        y=100+i*200
        box(d,(150,y,1650,y+145),title,text,size=28)
        if i<4: arrow(d,(900,y+145),(900,y+200))
    save(im,"11_chaine_tracabilite")
    print("11 diagrammes régénérés.")


if __name__ == "__main__":
    main()
