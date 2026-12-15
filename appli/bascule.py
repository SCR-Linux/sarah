"""Interrupteur à deux positions avec un mot de chaque côté (ex. « clair » / « sombre »)."""

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton

# Couleurs (accordées au thème sombre de l'application)
FOND = "#111111"
BORDURE = "#6a6a6a"
ACTIF = "#3d6fb3"
TEXTE_ACTIF = "#ffffff"
TEXTE_INACTIF = "#9a9a9a"

# Marges autour des mots, en pixels
MARGE_X = 14
MARGE_Y = 6


class Bascule(QAbstractButton):
    """Un clic fait basculer d'un côté à l'autre ; le côté choisi est coloré. Coché = côté droit."""

    def __init__(self, gauche: str, droite: str) -> None:
        super().__init__()
        self._gauche = gauche
        self._droite = droite
        self.setCheckable(True)
        # Pas de focus clavier, comme les autres boutons de Sarah
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _largeur_moitie(self) -> int:
        """Largeur de chaque moitié : celle du mot le plus long, plus des marges."""
        metrique = self.fontMetrics()
        return max(metrique.horizontalAdvance(self._gauche), metrique.horizontalAdvance(self._droite)) + 2 * MARGE_X

    def sizeHint(self) -> QSize:
        """Taille voulue : deux moitiés côte à côte."""
        return QSize(2 * self._largeur_moitie() + 2, self.fontMetrics().height() + 2 * MARGE_Y)

    def paintEvent(self, _evenement) -> None:
        """Dessine le fond, la moitié choisie colorée, et les deux mots."""
        peintre = QPainter(self)
        peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
        cadre = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        rayon = cadre.height() / 2
        # Fond de l'interrupteur
        peintre.setPen(QPen(QColor(BORDURE), 1))
        peintre.setBrush(QColor(FOND))
        peintre.drawRoundedRect(cadre, rayon, rayon)
        # Moitié choisie, un peu rentrée pour laisser voir la bordure
        moitie = cadre.width() / 2
        choisie = QRectF(cadre.left() + (moitie if self.isChecked() else 0), cadre.top(), moitie, cadre.height()).adjusted(2, 2, -2, -2)
        peintre.setPen(Qt.PenStyle.NoPen)
        peintre.setBrush(QColor(ACTIF))
        peintre.drawRoundedRect(choisie, choisie.height() / 2, choisie.height() / 2)
        # Les deux mots : blanc sur la moitié choisie, gris sur l'autre
        for numero, mot in enumerate((self._gauche, self._droite)):
            zone = QRectF(cadre.left() + numero * moitie, cadre.top(), moitie, cadre.height())
            actif = self.isChecked() == (numero == 1)
            peintre.setPen(QColor(TEXTE_ACTIF if actif else TEXTE_INACTIF))
            peintre.drawText(zone, Qt.AlignmentFlag.AlignCenter, mot)
        peintre.end()
