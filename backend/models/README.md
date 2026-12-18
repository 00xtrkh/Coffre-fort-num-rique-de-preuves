# Modèle MiniFASNet-V2

`minifasnet-v2.onnx` est l'export ONNX du modèle MiniFASNet-V2 de Silent-Face-Anti-Spoofing.
Il est utilisé pour le contrôle passif des présentations faciales dans F2.

- Source du poids : <https://huggingface.co/garciafido/minifasnet-v2-anti-spoofing-onnx>
- Révision récupérée : `d29c875` (dépôt Hugging Face)
- SHA-256 du fichier : `d7b3cd9ba8a7ceb13baa8c4720902e27ca3112eff52f926c08804af6b6eecc7b`
- Licence du modèle : Apache-2.0; voir `LICENSE-MiniFASNet.txt`.
- Attribution amont : Minivision AI, <https://github.com/minivision-ai/Silent-Face-Anti-Spoofing>

Le modèle attend un visage BGR recadré, redimensionné à 80 × 80, converti en
`float32` sans division par 255 et au format NCHW. La classe de sortie 1 désigne un visage réel;
les classes 0 et 2 sont des attaques. L'implémentation amont n'attribue pas de façon
fiable un type d'attaque particulier à chacune de ces deux classes. Le modèle est
pré-entraîné : le projet ne l'entraîne pas.
