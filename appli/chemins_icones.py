"""Choix des fichiers d'icônes selon l'état et le thème (sans Qt, donc testable seul)."""

from pathlib import Path

from .etats import LIAISON_APPEL, LIAISON_NOK, LIAISON_PASSIF, LIAISON_PB

# Dossier des icônes : « icons » à côté du dossier du code
DOSSIER_ICONES = Path(__file__).resolve().parent.parent / "icons"

# Les deux jeux d'icônes : dossier et suffixe de leurs fichiers
THEME_SOMBRE = "dark"
THEME_CLAIR = "light"
SUFFIXES = {THEME_SOMBRE: "d", THEME_CLAIR: "l"}

# Nom du réglage « Thème » -> jeu d'icônes
JEUX = {"sombre": THEME_SOMBRE, "clair": THEME_CLAIR}

# Début du nom de fichier de chaque état (puis « -d.png » ou « -l.png »)
NOMS = {
    LIAISON_PASSIF: "sarah_passif",
    LIAISON_NOK: "sarah_avertissement",
    LIAISON_PB: "sarah_pb",
    LIAISON_APPEL: "sarah_appel",
}


# Début du nom de l'icône principale (fenêtre et barre des tâches), puis « -d.png » ou « -l.png »
NOM_PRINCIPALE = "sarah"


def trouver_principale(theme: str, dossier: Path = DOSSIER_ICONES) -> Path | None:
    """Renvoie le fichier de l'icône principale pour ce thème, sinon celui de l'autre thème, sinon None."""
    autre = THEME_CLAIR if theme == THEME_SOMBRE else THEME_SOMBRE
    for jeu in (theme, autre):
        chemin = Path(dossier) / jeu / f"{NOM_PRINCIPALE}-{SUFFIXES[jeu]}.png"
        if chemin.is_file():
            return chemin
    return None


def trouver(etat: int, theme: str, dossier: Path = DOSSIER_ICONES) -> Path | None:
    """Renvoie le fichier d'icône de cet état pour ce thème, sinon celui de l'autre thème, sinon None."""
    nom = NOMS.get(etat)
    if nom is None:
        return None
    # Thème demandé d'abord, l'autre jeu en secours
    autre = THEME_CLAIR if theme == THEME_SOMBRE else THEME_SOMBRE
    for jeu in (theme, autre):
        chemin = Path(dossier) / jeu / f"{nom}-{SUFFIXES[jeu]}.png"
        # Un fichier ordinaire seulement (pas un dossier ni un lien cassé)
        if chemin.is_file():
            return chemin
    return None
