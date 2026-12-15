"""Validation d'une adresse IPv4 (sans Qt, donc testable seule)."""


def normaliser(texte: str) -> str | None:
    """Renvoie l'adresse IPv4 normalisée (sans zéros initiaux), ou None si le format est invalide."""
    # Découpe l'adresse en blocs séparés par des points
    parties = texte.strip().split(".")
    # Une adresse IPv4 a exactement 4 blocs
    if len(parties) != 4:
        return None
    # Liste des blocs normalisés
    blocs = []
    for partie in parties:
        # Refuse les blocs vides, non numériques, non ASCII ou de plus de 3 chiffres
        if not (partie.isascii() and partie.isdigit()) or len(partie) > 3:
            return None
        # Refuse les valeurs supérieures à 255
        valeur = int(partie)
        if valeur > 255:
            return None
        # Retire les zéros initiaux (« 031 » devient « 31 »)
        blocs.append(str(valeur))
    # Reconstruit l'adresse avec des points
    return ".".join(blocs)
