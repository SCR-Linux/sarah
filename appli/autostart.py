"""Démarrage automatique à l'ouverture de la session KDE (fichier ~/.config/autostart/sarah.desktop)."""

import os
import sys
from pathlib import Path

# Fichier de démarrage automatique (respecte XDG_CONFIG_HOME s'il est défini)
FICHIER_AUTOSTART = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "sarah.desktop"

# Nom du dossier du code (celui qu'on lance avec « python3 -m »)
NOM_PAQUET = __package__.split(".")[0] if __package__ else "appli"

# Dossier du projet (celui qui contient le paquet « sarah »)
DOSSIER_PROJET = Path(__file__).resolve().parent.parent

# Caractères qui obligent à mettre un argument entre guillemets dans la ligne Exec
_A_PROTEGER = set(" \t\n\"'\\><~|&;$*?#()`")


def _proteger(argument: str) -> str:
    """Protège un argument pour la ligne Exec d'un fichier .desktop."""
    # Double les % (réservés aux codes du format .desktop)
    argument = argument.replace("%", "%%")
    # Sans caractère spécial, l'argument est utilisable tel quel
    if not any(c in _A_PROTEGER for c in argument):
        return argument
    # Sinon, entoure de guillemets et échappe les caractères qui restent spéciaux entre guillemets
    for special in ("\\", '"', "`", "$"):
        argument = argument.replace(special, "\\" + special)
    return f'"{argument}"'


def contenu(arriere_plan: bool, dossier_projet: Path = DOSSIER_PROJET, python: str | None = None) -> str:
    """Construit le texte du fichier .desktop."""
    # Interpréteur Python utilisé pour lancer Sarah
    python = python or sys.executable or "python3"
    # Ligne de commande : python3 -m appli [--arriere-plan]
    commande = [python, "-m", NOM_PAQUET] + (["--arriere-plan"] if arriere_plan else [])
    # Assemble le fichier ; Path indique le dossier de travail, donc le paquet appli est trouvé
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Sarah\n"
        "Comment=Appels du téléphone depuis l'ordinateur\n"
        f"Exec={' '.join(_proteger(a) for a in commande)}\n"
        f"Path={dossier_projet}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def existe(fichier: Path = FICHIER_AUTOSTART) -> bool:
    """Indique si le démarrage automatique est en place."""
    # Teste la présence du fichier
    return Path(fichier).is_file()


def activer(arriere_plan: bool, fichier: Path = FICHIER_AUTOSTART, **options) -> None:
    """Crée ou met à jour le fichier de démarrage automatique."""
    # Crée le dossier autostart si besoin
    Path(fichier).parent.mkdir(parents=True, exist_ok=True)
    # Écrit le fichier
    Path(fichier).write_text(contenu(arriere_plan, **options), encoding="utf-8")


def desactiver(fichier: Path = FICHIER_AUTOSTART) -> None:
    """Supprime le fichier de démarrage automatique (sans erreur s'il n'existe pas)."""
    # Supprime le fichier s'il est là
    Path(fichier).unlink(missing_ok=True)


def synchroniser(config, fichier: Path = FICHIER_AUTOSTART, **options) -> None:
    """Met le fichier de démarrage automatique en accord avec les réglages (appelé au lancement)."""
    if config.get("demarrage_session"):
        # Réglage actif : crée ou met à jour le fichier
        activer(config.get("demarrage_arriere_plan"), fichier, **options)
    else:
        # Réglage inactif : supprime le fichier
        desactiver(fichier)
