"""Icône de Sarah dans la zone de notification (menu clic droit, clic gauche pour ouvrir la fenêtre)."""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from .etats import LIAISON_PB
from .icone import icone_fenetre, icone_liaison

# Texte de survol avant la première mesure
TEXTE_PAR_DEFAUT = "vérification en cours …"


def disponible() -> bool:
    """Indique si le bureau offre une zone de notification."""
    return QSystemTrayIcon.isSystemTrayAvailable()


class ZoneNotification(QSystemTrayIcon):
    """Icône à quatre états (passif, problème mineur, problème majeur, appel) avec son menu Appeler..., Paramètres, Quitter."""

    # Demandes envoyées à la fenêtre
    ouvrir_demande = pyqtSignal()
    appeler_demande = pyqtSignal()
    annuaire_demande = pyqtSignal()
    parametres_demande = pyqtSignal()
    quitter_demande = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(icone_fenetre())
        # Menu du clic droit (gardé dans un attribut : Qt ne le garde pas en vie à notre place)
        self._menu = QMenu()
        self._menu.addAction("Appeler…").triggered.connect(self.appeler_demande)
        self._menu.addAction("Annuaire").triggered.connect(self.annuaire_demande)
        self._menu.addAction("Paramètres").triggered.connect(self.parametres_demande)
        self._menu.addSeparator()
        self._menu.addAction("Quitter").triggered.connect(self.quitter_demande)
        self.setContextMenu(self._menu)
        # Clic gauche : ouvre ou ramène la fenêtre
        self.activated.connect(self._activee)
        # État et texte affichés (gardés pour redessiner l'icône quand le thème du bureau change)
        self._etat = LIAISON_PB
        # État de départ : problème majeur, le temps de la première mesure
        self.definir_liaison(LIAISON_PB, TEXTE_PAR_DEFAUT)

    def _activee(self, raison: QSystemTrayIcon.ActivationReason) -> None:
        """Réagit à un clic sur l'icône (le clic droit ouvre le menu tout seul)."""
        if raison == QSystemTrayIcon.ActivationReason.Trigger:
            self.ouvrir_demande.emit()

    def definir_liaison(self, etat: int, texte: str) -> None:
        """Change l'icône et le texte affiché au survol (ce qui manque, s'il manque quelque chose)."""
        self._etat = etat
        self.setIcon(icone_liaison(etat))
        self.setToolTip(f"Sarah : {texte}")

    def redessiner(self) -> None:
        """Remet l'icône de l'état actuel avec le jeu d'icônes du thème courant (après un changement de thème)."""
        self.setIcon(icone_liaison(self._etat))
