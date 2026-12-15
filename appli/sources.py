"""Liste des fichiers du projet pour la fenêtre « Sources » (sans Qt, donc testable seule)."""

from pathlib import Path

# Dossier du projet : celui qui contient « appli »
RACINE_PROJET = Path(__file__).resolve().parent.parent

# Dossiers jamais montrés (caches, archives personnelles)
DOSSIERS_IGNORES = {"__pycache__", "versions", ".git"}


def lister(racine: Path) -> list[tuple[int, bool, str, Path]]:
    """Renvoie la liste (niveau, est_dossier, nom, chemin) du projet, dossier par dossier.

    Un dossier vient avant son contenu ; ses fichiers viennent avant ses sous-dossiers.
    Les fichiers cachés, les caches Python et les liens symboliques sont ignorés.
    """
    racine = racine.resolve()
    resultat: list[tuple[int, bool, str, Path]] = []

    def parcourir(dossier: Path, niveau: int) -> None:
        try:
            elements = sorted(dossier.iterdir(), key=lambda e: e.name.lower())
        except OSError:
            return
        fichiers = [e for e in elements if e.is_file() and not e.is_symlink() and not e.name.startswith(".") and e.suffix != ".pyc"]
        sous_dossiers = [e for e in elements if e.is_dir() and not e.is_symlink() and e.name not in DOSSIERS_IGNORES and not e.name.startswith(".")]
        for fichier in fichiers:
            resultat.append((niveau, False, fichier.name, fichier))
        for sous_dossier in sous_dossiers:
            resultat.append((niveau, True, sous_dossier.name, sous_dossier))
            parcourir(sous_dossier, niveau + 1)

    # Le dossier du projet lui-même ouvre la liste
    resultat.append((0, True, racine.name, racine))
    parcourir(racine, 1)
    return resultat


def chemin_sur(racine: Path, chemin: Path) -> bool:
    """Vrai si ce chemin est bien dans le dossier du projet (jamais un lien qui mène ailleurs)."""
    try:
        return chemin.resolve().is_relative_to(racine.resolve())
    except (OSError, ValueError):
        return False
