"""Petite fenêtre toujours au premier plan qui s'affiche quand le téléphone sonne."""

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import x11
from .numero import filtrer, formater


class NotificationAppel(QWidget):
    """Numéro de l'appelant + Décrocher (vert) et Raccrocher (rouge). Ne vole jamais le focus."""

    decrocher_demande = pyqtSignal()
    raccrocher_demande = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("Appel entrant")
        # Sans bordure (la croix est dessinée dans la fenêtre), toujours au premier plan, sans prendre le focus
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.Tool
        )
        # Cadre fin autour de la fenêtre (elle n'a plus de bordure du système)
        self.setObjectName("notification")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#notification { border: 1px solid #6a6a6a; }")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        # Vrai si l'utilisateur a fermé la fenêtre pendant cette sonnerie : elle ne revient pas
        self._fermee_par_utilisateur = False

        titre = QLabel("Appel entrant")
        # Petite croix : ferme la fenêtre sans raccrocher
        self.bouton_fermer = QPushButton("✕")
        self.bouton_fermer.setObjectName("icone")
        self.bouton_fermer.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_fermer.setToolTip("Fermer (le téléphone continue de sonner)")
        self.bouton_fermer.clicked.connect(self.close)
        ligne_haut = QHBoxLayout()
        ligne_haut.addStretch()
        ligne_haut.addWidget(titre)
        ligne_haut.addStretch()
        ligne_haut.addWidget(self.bouton_fermer)
        self._numero = QLabel("")
        # Texte brut : le numéro vient du réseau téléphonique, jamais interprété comme du HTML
        self._numero.setTextFormat(Qt.TextFormat.PlainText)
        police = self._numero.font()
        police.setPointSize(police.pointSize() + 6)
        police.setBold(True)
        self._numero.setFont(police)
        self._numero.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        # Petite ligne sous le nom : le numéro, quand l'appelant est dans l'annuaire
        self._detail = QLabel("")
        self._detail.setTextFormat(Qt.TextFormat.PlainText)
        self._detail.setStyleSheet("color: #9a9a9a;")
        self._detail.setVisible(False)

        self.bouton_decrocher = QPushButton("Décrocher")
        self.bouton_decrocher.setObjectName("vert")
        self.bouton_raccrocher = QPushButton("Raccrocher")
        self.bouton_raccrocher.setObjectName("rouge")
        for bouton in (self.bouton_decrocher, self.bouton_raccrocher):
            bouton.setMinimumHeight(40)
            bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_decrocher.clicked.connect(self.decrocher_demande)
        self.bouton_raccrocher.clicked.connect(self.raccrocher_demande)

        boutons = QHBoxLayout()
        boutons.addWidget(self.bouton_decrocher)
        boutons.addWidget(self.bouton_raccrocher)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(16, 12, 16, 12)
        disposition.addLayout(ligne_haut)
        disposition.addWidget(self._numero, alignment=Qt.AlignmentFlag.AlignHCenter)
        disposition.addWidget(self._detail, alignment=Qt.AlignmentFlag.AlignHCenter)
        disposition.addLayout(boutons)
        self.setMinimumWidth(320)

    def mettre_a_jour(self, etat: int, numero: str, nom: str = "") -> None:
        """Affiche la fenêtre pendant la sonnerie (état 1), la cache sinon. Le nom (annuaire) passe en grand, le numéro dessous."""
        if etat != 1:
            self._fermee_par_utilisateur = False
            if self.isVisible():
                self.hide()
            return
        affiche = formater(filtrer(numero))
        if nom and affiche:
            self._numero.setText(nom)
            self._detail.setText(affiche)
            self._detail.setVisible(True)
        else:
            # Inconnu : le numéro entier ; sans numéro : « Numéro masqué »
            self._numero.setText(affiche or "Numéro masqué")
            self._detail.setVisible(False)
        if self._fermee_par_utilisateur or self.isVisible():
            return
        self.adjustSize()
        ecran = QGuiApplication.primaryScreen()
        if ecran is not None:
            zone = ecran.availableGeometry()
            # En bas à droite de l'écran, à 20 pixels des bords (hors barre des tâches)
            self.move(zone.right() - self.width() - 20, zone.bottom() - self.height() - 20)
        # Crée la fenêtre système, lui donne le type « affichage à l'écran » (passe devant un jeu en plein écran), puis l'affiche
        self._regler_type_osd()
        self.show()
        self.raise_()
        # Qt peut réécrire le type à l'affichage : on le redemande juste après
        QTimer.singleShot(150, self._regler_type_osd)

    def _regler_type_osd(self) -> None:
        """Demande à KWin de traiter cette fenêtre comme un affichage à l'écran (passe devant le plein écran)."""
        if QGuiApplication.platformName() == "xcb":
            x11.definir_type_affichage(int(self.winId()))

    def closeEvent(self, evenement) -> None:
        """La croix ferme seulement la fenêtre : on ne raccroche pas, le téléphone continue de sonner."""
        self._fermee_par_utilisateur = True
        evenement.accept()
