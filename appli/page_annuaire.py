"""Page « Annuaire » : recherche, boutons d'échange, menu, liste des contacts."""

from PyQt6.QtCore import QPoint, QSize, Qt
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from . import icones_dessin
from .champ_recherche import ChampRecherche
from .controleur_annuaire import ControleurAnnuaire
from .zone_liste import ZoneListe


class PageAnnuaire(QWidget):
    """Barre de recherche, boutons Ajouter / Importer / Exporter / Actualiser / menu, puis la liste des contacts."""

    def __init__(self, controleur: ControleurAnnuaire) -> None:
        super().__init__()
        self._controleur = controleur
        self.recherche = ChampRecherche()
        self.zone = ZoneListe(controleur)
        self.recherche.textChanged.connect(self.zone.definir_recherche)

        self.bouton_ajouter = self._bouton("Ajouter", lambda: controleur.ajouter())
        self.bouton_importer = self._bouton("Importer", controleur.importer)
        self.bouton_exporter = self._bouton("Exporter", controleur.exporter)
        self.bouton_actualiser = self._bouton("Actualiser", controleur.actualiser)
        # Bouton « burger » : profils et tris
        self.bouton_menu = QPushButton()
        self.bouton_menu.setObjectName("retour")
        self.bouton_menu.setFlat(True)
        self.bouton_menu.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.bouton_menu.setIcon(icones_dessin.icone_menu())
        self.bouton_menu.setIconSize(QSize(32, 32))
        self.bouton_menu.setToolTip("Menu")
        self.bouton_menu.clicked.connect(self._ouvrir_menu)
        # Les échanges avec le téléphone sont grisés pendant qu'un échange est en cours
        controleur.occupe.connect(self._definir_occupe)

        boutons = QHBoxLayout()
        boutons.setSpacing(6)
        for bouton in (self.bouton_ajouter, self.bouton_importer, self.bouton_exporter, self.bouton_actualiser):
            boutons.addWidget(bouton)
        boutons.addWidget(self.bouton_menu)

        page = QVBoxLayout(self)
        page.setContentsMargins(10, 10, 10, 10)
        page.setSpacing(8)
        page.addWidget(self.recherche)
        page.addLayout(boutons)
        page.addWidget(self.zone, 1)

    def _bouton(self, texte: str, action) -> QPushButton:
        bouton = QPushButton(texte)
        bouton.setObjectName("action")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.clicked.connect(lambda _c=False: action())
        return bouton

    def _definir_occupe(self, occupe: bool) -> None:
        for bouton in (self.bouton_importer, self.bouton_exporter, self.bouton_actualiser):
            bouton.setEnabled(not occupe)

    def _ouvrir_menu(self) -> None:
        """Ouvre le menu sous le bouton, aligné sur son bord droit."""
        menu = self._controleur.construire_menu(False, self)
        origine = self.bouton_menu.mapToGlobal(QPoint(self.bouton_menu.width() - menu.sizeHint().width(), self.bouton_menu.height()))
        menu.exec(origine)

    def focus_recherche(self) -> None:
        """Place le curseur dans le cadre de recherche."""
        self.recherche.setFocus()
