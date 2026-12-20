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


def message_action(action: str, numero: str) -> bytes:
    """Message « action:appeler:0612… » envoyé à l'instance déjà ouverte."""
    return f"action:{action}:{numero}".encode("ascii", "ignore")


def analyser_action(donnees: bytes) -> tuple[str, str] | None:
    """Relit un message d'action reçu ; tout ce qui n'est pas exactement une action connue avec un numéro propre est ignoré."""
    from .selection import ACTIONS, numero_propre

    try:
        texte = donnees.decode("ascii").strip()
    except UnicodeDecodeError:
        return None
    morceaux = texte.split(":", 2)
    if len(morceaux) != 3 or morceaux[0] != "action" or morceaux[1] not in ACTIONS:
        return None
    numero = numero_propre(morceaux[2])
    # Le numéro doit déjà être propre : on refuse un message qui contenait autre chose
    return (morceaux[1], numero) if numero and numero == morceaux[2] else None
