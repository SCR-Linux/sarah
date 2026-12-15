"""Messages échangés entre deux lancements de Sarah (sans Qt, donc testable seul)."""

# Message envoyé par un second lancement à l'instance déjà ouverte : « montre ta fenêtre »
MESSAGE_AFFICHER = b"afficher"

# Taille maximale lue sur la connexion (un message valide est bien plus court)
TAILLE_MAX = 64


def nom_serveur(identifiant_utilisateur: int) -> str:
    """Nom de la connexion locale, propre à chaque utilisateur du système."""
    # Un nom par utilisateur évite que deux sessions ouvertes en même temps se gênent
    return f"sarah-instance-{int(identifiant_utilisateur)}"


def demande_affichage(donnees: bytes) -> bool:
    """Indique si les octets reçus sont exactement la demande d'affichage (tout le reste est ignoré)."""
    # Aucune autre commande n'existe : seule la valeur exacte est acceptée
    return donnees.strip() == MESSAGE_AFFICHER
