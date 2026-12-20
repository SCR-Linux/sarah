"""Icônes dessinées en code (QPainter), sans fichier image ni police : combinés, micro, loupe, plus, menu, etc.

Toutes sont conçues sur une grille de 24 unités et renvoient un QIcon à deux états : blanc (actif) et gris (grisé).
"""

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from . import chemin_svg

# Couleurs des icônes : trait blanc quand le bouton est actif, gris quand il est grisé
BLANC = QColor("#ffffff")
GRIS = QColor("#707070")

# Taille de dessin d'origine (réduite ou agrandie ensuite par Qt)
TAILLE = 96


def _chemin_qt(donnees: str) -> QPainterPath:
    """Convertit un tracé SVG en chemin Qt (même règle de remplissage que SVG : « non nul »)."""
    chemin = QPainterPath()
    chemin.setFillRule(Qt.FillRule.WindingFill)
    for lettre, valeurs in chemin_svg.analyser(donnees):
        if lettre == "M":
            chemin.moveTo(*valeurs)
        elif lettre == "L":
            chemin.lineTo(*valeurs)
        elif lettre == "C":
            chemin.cubicTo(*valeurs)
        else:
            chemin.closeSubpath()
    return chemin


def _pixmap_combine(donnees: str, couleur: QColor, taille: int = TAILLE) -> QPixmap:
    """Dessine un combiné plein."""
    pixmap = QPixmap(taille, taille)
    pixmap.fill(Qt.GlobalColor.transparent)
    peintre = QPainter(pixmap)
    peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
    peintre.scale(taille / 24, taille / 24)
    peintre.setPen(Qt.PenStyle.NoPen)
    peintre.setBrush(couleur)
    peintre.drawPath(_chemin_qt(donnees))
    peintre.end()
    return pixmap


def _pixmap_trait(dessin, couleur: QColor, taille: int = TAILLE, epaisseur: float = 2.2) -> QPixmap:
    """Prépare un pinceau à traits ronds et appelle « dessin(peintre) » sur la grille de 24."""
    pixmap = QPixmap(taille, taille)
    pixmap.fill(Qt.GlobalColor.transparent)
    peintre = QPainter(pixmap)
    peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
    peintre.scale(taille / 24, taille / 24)
    stylo = QPen(couleur)
    stylo.setWidthF(epaisseur)
    stylo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    stylo.setCapStyle(Qt.PenCapStyle.RoundCap)
    peintre.setPen(stylo)
    peintre.setBrush(Qt.BrushStyle.NoBrush)
    dessin(peintre)
    peintre.end()
    return pixmap


def _icone(fabrique) -> QIcon:
    """Icône à deux états : « fabrique(couleur) » est appelée pour le blanc, puis pour le gris."""
    icone = QIcon()
    icone.addPixmap(fabrique(BLANC), QIcon.Mode.Normal)
    icone.addPixmap(fabrique(GRIS), QIcon.Mode.Disabled)
    return icone


def _ligne(peintre: QPainter, x1: float, y1: float, x2: float, y2: float) -> None:
    peintre.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _polyligne(peintre: QPainter, *points: float) -> None:
    """Trace une ligne brisée passant par les points (x1, y1, x2, y2, …)."""
    chemin = QPainterPath()
    chemin.moveTo(points[0], points[1])
    for i in range(2, len(points), 2):
        chemin.lineTo(points[i], points[i + 1])
    peintre.drawPath(chemin)


# ---------- Combinés ----------

def icone_decrocher() -> QIcon:
    """Combiné « appeler / décrocher » (blanc sur le bouton vert)."""
    return _icone(lambda c: _pixmap_combine(chemin_svg.COMBINE_DECROCHER, c))


def icone_raccrocher() -> QIcon:
    """Combiné « raccrocher » (blanc sur le bouton rouge)."""
    return _icone(lambda c: _pixmap_combine(chemin_svg.COMBINE_RACCROCHER, c))


# ---------- Autres icônes (traits blancs simples) ----------

def pixmap_micro(couleur: QColor, barre: bool, taille: int = TAILLE) -> QPixmap:
    """Micro, barré d'une diagonale si « barre »."""
    def dessin(p: QPainter) -> None:
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        arc = QPainterPath()
        arc.moveTo(5.5, 11.5)
        arc.arcTo(QRectF(5.5, 5, 13, 13), 180, 180)
        p.drawPath(arc)
        _ligne(p, 12, 18, 12, 21)
        _ligne(p, 8.5, 21, 15.5, 21)
        if barre:
            _ligne(p, 3.5, 3.5, 20.5, 20.5)
    return _pixmap_trait(dessin, couleur, taille, 2.4)


def icone_micro() -> QIcon:
    """Micro (bouton relâché) et micro barré (bouton enfoncé = micro coupé), blancs ou gris."""
    icone = QIcon()
    for etat, barre in ((QIcon.State.Off, False), (QIcon.State.On, True)):
        icone.addPixmap(pixmap_micro(BLANC, barre), QIcon.Mode.Normal, etat)
        icone.addPixmap(pixmap_micro(GRIS, barre), QIcon.Mode.Disabled, etat)
    return icone


def icone_efface() -> QIcon:
    """Symbole ⌫ (étiquette pointant à gauche avec une croix)."""
    def dessin(p: QPainter) -> None:
        _polyligne(p, 2.5, 12, 7.5, 5.5, 21.5, 5.5, 21.5, 18.5, 7.5, 18.5, 2.5, 12)
        _ligne(p, 11.5, 9, 17, 15)
        _ligne(p, 11.5, 15, 17, 9)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=1.6))


def icone_loupe() -> QIcon:
    """Loupe de la barre de recherche."""
    def dessin(p: QPainter) -> None:
        p.drawEllipse(QPointF(10, 10), 6.2, 6.2)
        _ligne(p, 14.7, 14.7, 20.5, 20.5)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=2.4))


def icone_plus() -> QIcon:
    """Signe « + »."""
    def dessin(p: QPainter) -> None:
        _ligne(p, 12, 4.5, 12, 19.5)
        _ligne(p, 4.5, 12, 19.5, 12)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=2.6))


def icone_menu() -> QIcon:
    """Menu « burger » (trois barres)."""
    def dessin(p: QPainter) -> None:
        for y in (6, 12, 18):
            _ligne(p, 4, y, 20, y)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=2.6))


def icone_engrenage() -> QIcon:
    """Engrenage (8 dents et un trou central) : Paramètres."""
    def dessin(p: QPainter) -> None:
        points = []
        for dent in range(8):
            centre = dent * 45.0
            # Pied de la dent, sommet, sommet, pied (rayon en unités de la grille, angle en degrés)
            for rayon, ecart in ((7.4, -17.0), (10.2, -10.0), (10.2, 10.0), (7.4, 17.0)):
                angle = math.radians(centre + ecart)
                points += [12 + rayon * math.cos(angle), 12 + rayon * math.sin(angle)]
        _polyligne(p, *points, points[0], points[1])
        p.drawEllipse(QPointF(12, 12), 3.3, 3.3)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=2.0))


def icone_disquette() -> QIcon:
    """Disquette : enregistrer."""
    def dessin(p: QPainter) -> None:
        _polyligne(p, 4, 4, 17, 4, 20, 7, 20, 20, 4, 20, 4, 4)
        # Volet métallique du haut
        _polyligne(p, 8, 4, 8, 9, 15, 9, 15, 4)
        # Étiquette du bas
        _polyligne(p, 7, 20, 7, 14, 17, 14, 17, 20)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=1.8))


def icone_retour_page() -> QIcon:
    """Flèche de retour (↵) : revient à la page précédente."""
    def dessin(p: QPainter) -> None:
        _polyligne(p, 19.5, 5, 19.5, 13, 5.5, 13)
        _polyligne(p, 10, 8.5, 5.5, 13, 10, 17.5)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=2.2))


def icone_quitter() -> QIcon:
    """Flèche vers un crochet (→[) : quitter Sarah."""
    def dessin(p: QPainter) -> None:
        _ligne(p, 2.5, 12, 13, 12)
        _polyligne(p, 9, 8, 13, 12, 9, 16)
        _polyligne(p, 19.5, 4.5, 16, 4.5, 16, 19.5, 19.5, 19.5)
    return _icone(lambda c: _pixmap_trait(dessin, c, epaisseur=2.2))
