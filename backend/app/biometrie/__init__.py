"""Module biométrie : qualité, extraction des descripteurs, comparaison 1:1, scores.

Il ne stocke rien et ne connaît ni la base de données ni le chiffrement.
"""

from .erreurs import QualiteInsuffisante
from .images import charger_image

__all__ = ["QualiteInsuffisante", "charger_image"]
