"""Erreurs du module biométrie (socle de Nissrin)."""


class QualiteInsuffisante(ValueError):
    """La capture ne peut pas être exploitée (image floue, pas de visage, contraste trop faible...).

    Ce n'est pas un échec d'authentification : l'application doit simplement
    demander une nouvelle capture (erreur d'acquisition, FTA).
    """
