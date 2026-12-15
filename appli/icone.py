"""Icônes de Sarah : les quatre images du dossier « icons », rognées et mises au carré."""

import sys

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QBitmap, QIcon, QImage, QPainter, QPixmap, QRegion
from PyQt6.QtWidgets import QApplication, QStyle

from . import chemins_icones
from .etats import LIAISON_APPEL, LIAISON_PB

# Icônes déjà construites, par (état, thème) : une seule lecture de fichier chacune
_CACHE: dict[tuple[int, str], QIcon] = {}

# Fichiers manquants déjà signalés dans le terminal (un seul message par état et thème)
_SIGNALES: set[tuple[int, str]] = set()


def _rogner(image: QImage) -> QImage:
    """Retire la marge transparente et rend l'image carrée, pour que toutes les icônes paraissent de même taille."""
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    # Rectangle qui contient tous les points visibles
    cadre = QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect()
    if cadre.isEmpty():
        return image
    rogne = image.copy(cadre)
    # Pose l'image au centre d'un carré transparent
    cote = max(rogne.width(), rogne.height())
    carre = QImage(cote, cote, QImage.Format.Format_ARGB32)
    carre.fill(Qt.GlobalColor.transparent)
    peintre = QPainter(carre)
    peintre.drawImage(QRect((cote - rogne.width()) // 2, (cote - rogne.height()) // 2, rogne.width(), rogne.height()), rogne)
    peintre.end()
    return carre


def _icone_de_secours() -> QIcon:
    """Icône standard du système, utilisée si un fichier d'icône manque : une icône s'affiche toujours."""
    return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning)


# Jeu d'icônes actuel : sombre par défaut, changé par le réglage « Thème » des Paramètres
_THEME = chemins_icones.THEME_SOMBRE


def definir_theme(nom: str) -> None:
    """Choisit le jeu d'icônes d'après le réglage (« sombre » ou « clair »)."""
    global _THEME
    _THEME = chemins_icones.JEUX.get(nom, chemins_icones.THEME_SOMBRE)


def theme_courant() -> str:
    """Jeu d'icônes actuellement choisi (dossier « dark » ou « light »)."""
    return _THEME


def icone_liaison(etat: int) -> QIcon:
    """Icône de la zone de notification pour cet état (passif, problème mineur, problème majeur, appel)."""
    theme = theme_courant()
    if (etat, theme) in _CACHE:
        return _CACHE[(etat, theme)]
    chemin = chemins_icones.trouver(etat, theme)
    icone = QIcon()
    if chemin is not None:
        image = QImage(str(chemin))
        # Une image illisible est traitée comme un fichier manquant
        if not image.isNull():
            icone = QIcon(QPixmap.fromImage(_rogner(image)))
    if icone.isNull():
        if (etat, theme) not in _SIGNALES:
            _SIGNALES.add((etat, theme))
            dossier = chemins_icones.DOSSIER_ICONES
            print(
                f"[Sarah] Icône introuvable ou illisible (état {etat}, jeu {theme}) : icône du système utilisée.\n"
                f"        Dossier cherché : {dossier} (existe : {dossier.is_dir()}) ; fichier : {chemin}",
                file=sys.stderr,
            )
        icone = _icone_de_secours()
    _CACHE[(etat, theme)] = icone
    return icone


# Icônes principales déjà construites, par thème
_CACHE_PRINCIPALE: dict[str, QIcon] = {}


def icone_fenetre() -> QIcon:
    """Icône de la fenêtre et de la barre des tâches : l'icône principale du jeu choisi (sinon celle de l'appel)."""
    theme = theme_courant()
    if theme not in _CACHE_PRINCIPALE:
        chemin = chemins_icones.trouver_principale(theme)
        icone = QIcon(str(chemin)) if chemin is not None else QIcon()
        # Fichier absent ou illisible : l'icône d'appel de la zone de notification la remplace
        _CACHE_PRINCIPALE[theme] = icone if not icone.isNull() else icone_liaison(LIAISON_APPEL)
    return _CACHE_PRINCIPALE[theme]


def icone_de_depart() -> QIcon:
    """Icône de la zone de notification avant la première mesure : problème majeur."""
    return icone_liaison(LIAISON_PB)
