"""Intégration au bureau KDE : Sarah comme application des liens d'appel (tel:, callto:)."""

import os
import subprocess
import sys
from pathlib import Path

from .autostart import DOSSIER_PROJET, NOM_PAQUET, _proteger


# Fichier qui déclare Sarah comme gestionnaire des liens d'appel (respecte XDG_DATA_HOME)
FICHIER_GESTIONNAIRE = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications" / "sarah-appel.desktop"
NOM_FICHIER = "sarah-appel.desktop"
SCHEMAS = ("x-scheme-handler/tel", "x-scheme-handler/callto")


def contenu(dossier_projet: Path = DOSSIER_PROJET, python: str | None = None) -> str:
    """Texte du fichier .desktop : %u reçoit le lien cliqué (tel:…) comme argument."""
    python = python or sys.executable or "python3"
    commande = " ".join(_proteger(a) for a in (python, "-m", NOM_PAQUET)) + " %u"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Sarah (appels)\n"
        "Comment=Appeler un numéro avec le téléphone\n"
        f"Exec={commande}\n"
        f"Path={dossier_projet}\n"
        "Terminal=false\n"
        "NoDisplay=true\n"
        "MimeType=" + ";".join(SCHEMAS) + ";\n"
    )


def ecrire_gestionnaire(fichier: Path = FICHIER_GESTIONNAIRE, **options) -> None:
    """Crée ou met à jour le fichier qui déclare Sarah comme gestionnaire des liens d'appel."""
    Path(fichier).parent.mkdir(parents=True, exist_ok=True)
    Path(fichier).write_text(contenu(**options), encoding="utf-8")


def _xdg_mime(*arguments: str) -> str | None:
    """Lance xdg-mime (sans shell) ; renvoie sa sortie, ou None s'il est absent ou échoue."""
    try:
        resultat = subprocess.run(["xdg-mime", *arguments], capture_output=True, text=True, timeout=8, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return resultat.stdout.strip() if resultat.returncode == 0 else None


def est_par_defaut() -> bool:
    """Vrai si Sarah est déjà l'application par défaut des liens « tel: » et « callto: »."""
    return all(_xdg_mime("query", "default", schema) == NOM_FICHIER for schema in SCHEMAS)


def definir_par_defaut(fichier: Path = FICHIER_GESTIONNAIRE) -> bool:
    """Écrit le fichier gestionnaire puis déclare Sarah application par défaut. Renvoie True si c'est fait."""
    ecrire_gestionnaire(fichier)
    return _xdg_mime("default", NOM_FICHIER, *SCHEMAS) is not None and est_par_defaut()


def synchroniser(fichier: Path = FICHIER_GESTIONNAIRE) -> None:
    """Au lancement : si le fichier existe déjà, le met à jour (le projet a pu changer de dossier)."""
    if Path(fichier).is_file():
        ecrire_gestionnaire(fichier)
