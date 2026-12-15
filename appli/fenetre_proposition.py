"""Petite fenêtre « Enregistrer le numéro ? » montrée à la fin d'un appel reçu d'un numéro inconnu.

Elle est du même type que la fenêtre de sonnerie (affichage à l'écran) : elle passe aussi devant un jeu en plein écran.
"""

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import x11
from .numero import formater


class FenetreProposition(QWidget):
    """Propose d'enregistrer un numéro : « Oui » ouvre la création du contact, « Non » ferme."""

    # Émis avec le numéro quand l'utilisateur répond « Oui »
    acceptee = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("Enregistrer le numéro ?")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.Tool
        )
        self.setObjectName("proposition")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#proposition { border: 1px solid #6a6a6a; }")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._numero_brut = ""

        titre = QLabel("Enregistrer le numéro ?")
        police = titre.font()
        police.setBold(True)
        titre.setFont(police)
        # Texte brut : le numéro vient du réseau téléphonique, jamais interprété comme du HTML
        self._numero = QLabel("")
        self._numero.setTextFormat(Qt.TextFormat.PlainText)
        self.bouton_oui = QPushButton("Oui")
        self.bouton_non = QPushButton("Non")
        for bouton in (self.bouton_oui, self.bouton_non):
            bouton.setObjectName("petit")
            bouton.setMinimumHeight(30)
            bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_oui.clicked.connect(self._oui)
        self.bouton_non.clicked.connect(self.hide)
        boutons = QHBoxLayout()
        boutons.addWidget(self.bouton_oui)
        boutons.addWidget(self.bouton_non)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(16, 12, 16, 12)
        disposition.addWidget(titre, alignment=Qt.AlignmentFlag.AlignHCenter)
        disposition.addWidget(self._numero, alignment=Qt.AlignmentFlag.AlignHCenter)
        disposition.addLayout(boutons)
        self.setMinimumWidth(260)

    def proposer(self, numero: str) -> None:
        """Affiche la proposition pour ce numéro, en bas à droite de l'écran."""
        self._numero_brut = numero
        self._numero.setText(formater(numero))
        self.adjustSize()
        ecran = QGuiApplication.primaryScreen()
        if ecran is not None:
            zone = ecran.availableGeometry()
            self.move(zone.right() - self.width() - 20, zone.bottom() - self.height() - 20)
        self._regler_type_osd()
        self.show()
        self.raise_()
        QTimer.singleShot(150, self._regler_type_osd)

    def _regler_type_osd(self) -> None:
        """Type « affichage à l'écran » (passe devant le plein écran), comme la fenêtre de sonnerie."""
        if QGuiApplication.platformName() == "xcb":
            x11.definir_type_affichage(int(self.winId()))

    def _oui(self) -> None:
        self.hide()
        self.acceptee.emit(self._numero_brut)
