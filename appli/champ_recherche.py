"""Cadre de recherche : loupe toujours visible à droite, indication « Rechercher… » qui s'efface quand on clique dedans."""

from PyQt6.QtGui import QFocusEvent
from PyQt6.QtWidgets import QLineEdit

from . import icones_dessin
from .contact import LONGUEUR_TEXTE

# Texte d'indication affiché quand le cadre est vide et qu'on n'écrit pas dedans
INDICATION = "Rechercher…"


class ChampRecherche(QLineEdit):
    """Recherche par nom ou par numéro. Pas d'historique ; la loupe reste à sa place, le texte ne passe jamais dessous."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("recherche")
        # Même limite que la longueur d'un nom de contact
        self.setMaxLength(LONGUEUR_TEXTE)
        self.setPlaceholderText(INDICATION)
        # L'icône est une « action » du cadre : toujours visible, hors de la zone de texte
        self.addAction(icones_dessin.icone_loupe(), QLineEdit.ActionPosition.TrailingPosition)

    def focusInEvent(self, evenement: QFocusEvent) -> None:
        """Clic dans le cadre : l'indication disparaît."""
        self.setPlaceholderText("")
        super().focusInEvent(evenement)

    def focusOutEvent(self, evenement: QFocusEvent) -> None:
        """Cadre quitté : l'indication revient s'il est vide."""
        super().focusOutEvent(evenement)
        if not self.text():
            self.setPlaceholderText(INDICATION)
