"""Suivi de l'état des appels du téléphone et envoi des actions, hors du fil principal de l'interface."""

import threading

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from . import appel
from .config import Config

# Intervalle entre deux lectures de l'état du téléphone, en millisecondes
PERIODE = 2000


class SuiviAppel(QObject):
    """Lit régulièrement l'état d'appel (une lecture à la fois) et exécute les actions demandées."""

    # (état, numéro de l'appelant) : émis seulement quand l'un des deux change
    etat_change = pyqtSignal(int, str)
    # (action, réussite, message) : résultat d'une action demandée
    action_finie = pyqtSignal(str, bool, str)
    # Signaux internes, pour revenir dans le fil principal
    _lecture = pyqtSignal(object)
    _fin_action = pyqtSignal(str, bool, str)

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config
        self._dernier = (0, "")
        # Le téléphone était-il joignable à la dernière lecture ?
        self._joignable = False
        # Vrai quand il faut vérifier que le micro du téléphone n'est pas resté coupé
        self._verif_micro_due = False
        self._lecture_en_cours = False
        self._action_en_cours = False
        self._lecture.connect(self._lecture_finie)
        self._fin_action.connect(self._action_terminee)
        self._minuteur = QTimer(self)
        self._minuteur.setInterval(PERIODE)
        self._minuteur.timeout.connect(self._lire)

    def demarrer(self) -> None:
        """Démarre la surveillance (première lecture tout de suite)."""
        self._minuteur.start()
        self._lire()

    def arreter(self) -> None:
        """Arrête la surveillance."""
        self._minuteur.stop()

    # ---------- Lecture de l'état ----------

    def _lire(self) -> None:
        if self._lecture_en_cours:
            return
        self._lecture_en_cours = True
        ip = self._config.get("ip_telephone")

        def travail() -> None:
            try:
                resultat = appel.lire_telephone(ip)
            except Exception:  # une lecture ratée ne doit jamais tuer le suivi
                resultat = None
            self._lecture.emit(resultat)

        threading.Thread(target=travail, daemon=True).start()

    def _lecture_finie(self, resultat) -> None:
        self._lecture_en_cours = False
        # Lecture échouée : on garde l'état connu
        if resultat is None:
            return
        etat, numero, joignable = resultat
        # Micro à vérifier : dès que le téléphone devient joignable (lancement, reconnexion), et au début et à la fin de chaque appel
        if joignable and not self._joignable:
            self._verif_micro_due = True
        self._joignable = joignable
        if (self._dernier[0] == 0) != (etat == 0):
            self._verif_micro_due = True
        if (etat, numero) != self._dernier:
            self._dernier = (etat, numero)
            self.etat_change.emit(etat, numero)
        # Lancée seulement si aucune autre action n'est en cours (sinon, elle sera retentée à la prochaine lecture)
        if self._verif_micro_due and joignable and not self._action_en_cours:
            self._verif_micro_due = False
            self.demander(appel.CORRIGER_MICRO)

    # ---------- Actions ----------

    def demander(self, action: str, numero: str = "") -> None:
        """Envoie une action au téléphone (une seule à la fois)."""
        # Raccrocher passe toujours, même si une autre action est en cours (jamais bloqué) ;
        # toutes les autres actions se font une à la fois, pour ne pas mélanger les commandes envoyées au téléphone
        if action != appel.RACCROCHER:
            if self._action_en_cours:
                self.action_finie.emit(action, False, "Une action est déjà en cours")
                return
            self._action_en_cours = True
        ip = self._config.get("ip_telephone")

        def travail() -> None:
            try:
                resultat = appel.executer(action, ip, numero)
                self._fin_action.emit(action, resultat.niveau == "ok", resultat.message)
            except Exception:
                self._fin_action.emit(action, False, "Erreur inattendue")

        threading.Thread(target=travail, daemon=True).start()

    def _action_terminee(self, action: str, reussi: bool, message: str) -> None:
        # Raccrocher n'a pas pris la « place » : il ne la libère pas non plus
        if action != appel.RACCROCHER:
            self._action_en_cours = False
        self.action_finie.emit(action, reussi, message)
        # Relit tout de suite l'état pour que l'interface suive sans attendre
        if reussi:
            QTimer.singleShot(700, self._lire)
