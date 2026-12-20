"""Page condensée « Appel + Annuaire » : recherche, numéro, liste des contacts et cinq boutons carrés en bas."""

from PyQt6.QtCore import QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout

from . import icones_dessin
from .base_appel import BaseAppel
from .champ_recherche import ChampRecherche
from .controleur_annuaire import ControleurAnnuaire
from .zone_liste import ZoneListe

# Taille des boutons carrés du bas
COTE_BOUTON = 56


class PageCondensee(BaseAppel):
    """Même logique d'appel que la page Appel, plus l'annuaire : tout tient sur une seule page."""

    # L'utilisateur veut quitter Sarah (bouton du bas à droite)
    quitter_demande = pyqtSignal()

    def __init__(self, controleur: ControleurAnnuaire) -> None:
        super().__init__()
        self._controleur = controleur
        self.recherche = ChampRecherche()
        self.zone = ZoneListe(controleur)
        self.recherche.textChanged.connect(self.zone.definir_recherche)

        # Cadre du numéro (police moyenne) avec le ⌫ à l'intérieur, toujours visible comme la loupe
        champ = self.creer_champ("champ_moyen")
        action_retour = champ.addAction(icones_dessin.icone_efface(), QLineEdit.ActionPosition.TrailingPosition)
        action_retour.triggered.connect(self._retour_arriere)
        # Une action de cadre se grise comme un bouton : mêmes méthodes setEnabled
        self.bouton_retour = action_retour

        # Boutons « + » (nouveau contact) et menu
        self.bouton_plus = self._bouton_plat(icones_dessin.icone_plus(), "Nouveau contact", lambda: controleur.ajouter())
        self.bouton_menu = self._bouton_plat(icones_dessin.icone_menu(), "Menu", self._ouvrir_menu)
        # Engrenage (Paramètres), juste à côté du menu
        self.bouton_parametres = self._bouton_plat(icones_dessin.icone_engrenage(), "Paramètres", controleur.parametres_demande.emit)

        # Cinq boutons carrés : appeler, micro, raccrocher, enregistrer, quitter
        self.creer_boutons_appel(taille_icone=34)
        enregistrer = QPushButton()
        enregistrer.setIcon(icones_dessin.icone_disquette())
        enregistrer.setToolTip("Enregistrer ce numéro dans l'annuaire")
        self.relier_enregistrer(enregistrer)
        quitter = QPushButton()
        quitter.setIcon(icones_dessin.icone_quitter())
        quitter.setToolTip("Quitter Sarah")
        quitter.clicked.connect(self.quitter_demande)
        self.bouton_quitter = quitter
        bas = QHBoxLayout()
        bas.setSpacing(8)
        for bouton in (self.bouton_vert, self.bouton_mute, self.bouton_rouge, enregistrer, quitter):
            bouton.setIconSize(QSize(34, 34))
            bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            bouton.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            bouton.setFixedHeight(COTE_BOUTON)
            bas.addWidget(bouton)

        haut = QHBoxLayout()
        haut.setSpacing(8)
        haut.addWidget(self.recherche, 1)
        haut.addWidget(champ, 1)
        # « + » tout à gauche (au-dessus des lettres-repères) ; engrenage et menu à droite
        self._outils = QHBoxLayout()
        outils = self._outils
        outils.addWidget(self.bouton_plus)
        outils.addStretch()
        outils.addWidget(self.bouton_parametres)
        outils.addWidget(self.bouton_menu)

        page = QVBoxLayout(self)
        page.setContentsMargins(10, 10, 10, 10)
        page.setSpacing(8)
        page.addLayout(haut)
        page.addLayout(outils)
        page.addWidget(self.zone, 1)
        page.addLayout(bas)
        self._mettre_a_jour_boutons()

    def showEvent(self, evenement) -> None:
        super().showEvent(evenement)
        QTimer.singleShot(0, self._aligner_plus)

    def _aligner_plus(self) -> None:
        """Centre le « + » au-dessus de la colonne des lettres-repères (quand elle est à gauche de la liste)."""
        decalage = 0
        barre = self.zone.barre
        if self.zone._disposition == "gauche" and barre.isVisible():
            centre = barre.mapTo(self, QPoint(barre.width() // 2, 0)).x()
            decalage = max(0, centre - self.bouton_plus.sizeHint().width() // 2 - self.layout().contentsMargins().left())
        self._outils.setContentsMargins(decalage, 0, 0, 0)

    def _bouton_plat(self, icone, aide: str, action) -> QPushButton:
        bouton = QPushButton()
        bouton.setObjectName("retour")
        bouton.setFlat(True)
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setIcon(icone)
        bouton.setIconSize(QSize(30, 30))
        bouton.setToolTip(aide)
        bouton.clicked.connect(lambda _c=False: action())
        return bouton

    def _ouvrir_menu(self) -> None:
        """Ouvre le menu (échanges, profils, tris, Paramètres) sous le bouton, aligné sur son bord droit."""
        menu = self._controleur.construire_menu(True, self)
        origine = self.bouton_menu.mapToGlobal(QPoint(self.bouton_menu.width() - menu.sizeHint().width(), self.bouton_menu.height()))
        menu.exec(origine)

    def focus_recherche(self) -> None:
        """Place le curseur dans le cadre de recherche."""
        self.recherche.setFocus()
