# P3 — Détection passive du vivant du visage

## But et place dans F2

Le contrôle d'identité ArcFace demande si le visage ressemble au gabarit de l'agent.
Il ne demande pas si l'image provient d'un visage présent devant la caméra. P3 ajoute
un contrôle de présentation : le backend cherche à distinguer une capture réelle d'une
photo imprimée ou d'une image rejouée sur un écran.

Le contrôle s'exécute après vérification de la signature Ed25519 qui lie le nonce aux
captures reçues, et avant l'émission du JWT. Il ne remplace ni ArcFace ni SourceAFIS :
la session n'est créée que si la vivacité, l'identité faciale, l'empreinte et les autres
contrôles F2 sont acceptés.

## Modèle fourni

Le projet embarque MiniFASNet-V2 au format ONNX dans `backend/models/`.
Il s'agit d'un poids pré-entraîné de Silent-Face-Anti-Spoofing, distribué sous Apache-2.0;
le projet ne réentraîne pas le réseau. La provenance, la révision et l'empreinte SHA-256
figurent dans [`backend/models/README.md`](../backend/models/README.md), et le texte de
licence accompagne le modèle.

ONNX Runtime exécute l'inférence avec `CPUExecutionProvider`. Le poids reçoit une image
BGR, le rectangle du visage détecté par InsightFace est agrandi selon l'échelle 2.7,
puis le recadrage est redimensionné en 80 × 80, converti en `float32` sans division
par 255, et converti en NCHW. Le modèle produit trois logits; le code applique softmax. La classe 1 signifie
« vivant », tandis que les classes 0 et 2 signifient « attaque ». Le code n'attribue
pas un type précis à chacune des deux classes d'attaque.

## Décision

La valeur `FACE_LIVENESS_MIN_SCORE` définit le score minimum de la classe `vivant`.
La valeur initiale est `0.5`; elle est configurable dans `.env`. Ce seuil est un point
de départ, pas une calibration certifiée. En dessous du seuil, F2 refuse la connexion
et journalise `AUTH_REFUS`. Si le modèle ne peut pas être chargé, le backend échoue de
façon fermée et retourne HTTP 503 au lieu d'émettre un JWT.

`FACE_LIVENESS_ENABLED` est activé par défaut. La configuration de test existante le
désactive pour garder isolés les anciens tests F2 qui utilisent des octets d'image
factice ou des comparateurs simulés; ces tests ne valident donc pas MiniFASNet.
Lorsque le contrôle est désactivé, le démarrage journalise un avertissement et
`GET /health` ajoute un champ `avertissement` à sa réponse; cette configuration
reste réservée à la démonstration et ne doit pas être utilisée en production.

## Fichiers concernés

- `backend/app/biometrie/anti_usurpation.py` : session ONNX CPU, crop, prétraitement,
  scores et seuil.
- `backend/app/biometrie/visage.py` : réutilise la boîte de visage InsightFace.
- `backend/app/api/auth.py` : appelle P3 après validation de la signature et avant F2.
- `backend/models/minifasnet-v2.onnx` : poids du modèle; `backend/models/README.md`
  documente la provenance et la licence.
- `backend/Dockerfile` : inclut le modèle dans l'image backend.
- `.env.example` : active P3 et expose le seuil configurable.

## Limites et validation nécessaire

Cette version classe une seule image fixe. Elle n'analyse pas le mouvement et ne réalise
pas de défi actif. L'interface accepte toujours le téléversement d'image; le détecteur
analyse cette image, mais ne garantit pas que la capture vient d'une caméra de confiance.
Une vidéo synthétique, un écran de bonne qualité, un masque ou une attaque inconnue peut
échapper au modèle. La détection passive ne protège pas non plus contre une capture
injectée après l'étape caméra par un client compromis.

Avant de présenter une performance comme un résultat, il faut mesurer les faux rejets et
les fausses acceptations avec les webcams, éclairages, photos imprimées et écrans utilisés
pour la démo. Inclure des sujets non vus lors du réglage du seuil. Les échantillons de
démonstration du projet ne constituent pas une étude de sécurité représentative.
