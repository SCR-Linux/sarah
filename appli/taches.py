"""Exécution de tâches longues (adb) dans un fil séparé, avec retour dans le fil de l'interface."""

import threading

from PyQt6.QtCore import QObject, pyqtSignal


class Executeur(QObject):
    """Lance « fonction() » dans un fil ; « rappel(resultat, erreur) » est ensuite appelé dans le fil de l'interface."""

    # Émis par le fil de travail : (rappel, résultat, erreur)
    _fini = pyqtSignal(object, object, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fini.connect(self._terminer)

    def lancer(self, fonction, rappel) -> None:
        """Exécute la fonction sans bloquer la fenêtre ; une exception est transmise au rappel, jamais perdue."""
        def travail() -> None:
            try:
                resultat, erreur = fonction(), None
            except Exception as exception:  # noqa: BLE001 - une erreur imprévue ne doit jamais figer l'interface
                resultat, erreur = None, exception
            self._fini.emit(rappel, resultat, erreur)

        # Le fil s'arrête avec l'application (pas d'attente à la fermeture)
        threading.Thread(target=travail, daemon=True).start()

    def _terminer(self, rappel, resultat, erreur) -> None:
        rappel(resultat, erreur)
