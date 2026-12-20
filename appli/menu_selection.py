"""Menu près de la souris quand on sélectionne un numéro de téléphone dans une autre application (X11)."""

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QClipboard, QCursor, QGuiApplication
from PyQt6.QtWidgets import QMenu

from .config import Config
from .selection import numero_depuis_selection

# Attente après un changement de sélection, pour ne pas réagir pendant qu'on glisse la souris (millisecondes)
DELAI_MS = 350


class MenuSelection(QObject):
    """Surveille la sélection de texte (le « presse-papier de la souris » de X11) et propose « Appeler » et/ou « Ajouter au répertoire »."""

    appeler = pyqtSignal(str)
    ajouter = pyqtSignal(str)

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config
        self._menu: QMenu | None = None
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.timeout.connect(self._proposer)
        presse = QGuiApplication.clipboard()
        # Sans sélection de souris (autre système que X11), rien à surveiller
        if presse.supportsSelection():
            presse.selectionChanged.connect(lambda: self._minuteur.start(DELAI_MS))

    def _proposer(self) -> None:
        """Si le texte sélectionné est un numéro et qu'une option est active, affiche le menu à l'endroit de la souris."""
        veut_appeler, veut_ajouter = self._config.get("menu_appeler"), self._config.get("menu_ajouter")
        if not (veut_appeler or veut_ajouter):
            return
        # La sélection vient de Sarah elle-même : pas de menu (elle a ses propres boutons)
        if QGuiApplication.focusWindow() is not None:
            return
        numero = numero_depuis_selection(QGuiApplication.clipboard().text(QClipboard.Mode.Selection))
        if numero is None:
            return
        if self._menu is not None:
            self._menu.close()
        menu = QMenu()
        # Texte brut : le numéro vient d'une autre application
        if veut_appeler:
            menu.addAction("Appeler").triggered.connect(lambda _c=False: self.appeler.emit(numero))
        if veut_ajouter:
            menu.addAction("Ajouter au répertoire").triggered.connect(lambda _c=False: self.ajouter.emit(numero))
        menu.aboutToHide.connect(menu.deleteLater)
        self._menu = menu
        menu.popup(QCursor.pos())
