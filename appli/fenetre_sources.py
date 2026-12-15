"""Fenêtre « Sources » : les fichiers du projet sous forme de boutons, groupés par dossiers."""

from pathlib import Path

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import sources
from .theme import COULEUR_ERREUR

# Décalage de chaque niveau d'arborescence, en pixels
DECALAGE_NIVEAU = 22


class FenetreSources(QDialog):
    """Un bouton par dossier (ouvre l'explorateur de fichiers) et par fichier (ouvre l'éditeur de texte du système)."""

    def __init__(self, parent=None, racine: Path = sources.RACINE_PROJET) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sources de Sarah")
        self._racine = racine
        explication = QLabel("Dossier : ouvre l'explorateur de fichiers. Fichier : ouvre l'éditeur de texte du système, en écriture.")
        explication.setWordWrap(True)
        self._message = QLabel("")
        self._message.setWordWrap(True)
        self._message.setStyleSheet(f"color: {COULEUR_ERREUR};")
        self._message.setVisible(False)

        # Liste défilante des boutons
        contenu = QWidget()
        colonne = QVBoxLayout(contenu)
        colonne.setSpacing(4)
        for niveau, est_dossier, nom, chemin in sources.lister(racine):
            bouton = QPushButton(nom + ("/" if est_dossier else ""))
            bouton.setObjectName("petit")
            bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            bouton.setToolTip("Ouvrir le dossier" if est_dossier else "Ouvrir dans l'éditeur de texte")
            bouton.clicked.connect(lambda _coche=False, c=chemin: self._ouvrir(c))
            ligne = QHBoxLayout()
            ligne.setContentsMargins(niveau * DECALAGE_NIVEAU, 0, 0, 0)
            ligne.addWidget(bouton)
            ligne.addStretch()
            colonne.addLayout(ligne)
        colonne.addStretch()
        zone = QScrollArea()
        zone.setWidgetResizable(True)
        zone.setWidget(contenu)

        disposition = QVBoxLayout(self)
        disposition.addWidget(explication)
        disposition.addWidget(zone, 1)
        disposition.addWidget(self._message)
        self.resize(460, 560)

    def _ouvrir(self, chemin: Path) -> None:
        """Ouvre un dossier ou un fichier du projet avec le programme par défaut du système."""
        # Jamais en dehors du dossier du projet (même si un lien symbolique y a été ajouté)
        if not sources.chemin_sur(self._racine, chemin):
            self._afficher_erreur("Chemin refusé : en dehors du dossier de Sarah")
            return
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(chemin))):
            self._message.setVisible(False)
        else:
            self._afficher_erreur("Impossible d'ouvrir ce fichier (aucun programme par défaut ?)")

    def _afficher_erreur(self, texte: str) -> None:
        self._message.setText(texte)
        self._message.setVisible(True)
