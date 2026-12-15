"""Surveillance régulière de la liaison, branchée sur l'icône de la zone de notification."""

import threading

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from . import bluetooth, liaison
from .config import Config
from .etats import ETAT_REPOS, LIAISON_APPEL

# Temps entre deux mesures, en millisecondes (les lectures d'adb et de Bluetooth sont locales et très légères)
PERIODE = 5000

# Temps d'attente maximal d'une mesure en cours avant la fermeture, puis du nettoyage de fermeture, en secondes
ATTENTE_MESURE = 6
ATTENTE_NETTOYAGE = 8


class _Signaux(QObject):
    """Porte le résultat d'une mesure du fil de travail vers la fenêtre."""

    # Émis avec l'état mesuré (ou None si la mesure a échoué de façon imprévue)
    mesure = pyqtSignal(object)


class Surveillant(QObject):
    """Mesure la liaison toutes les 5 secondes, la rétablit si possible, et prévient l'icône quand elle change."""

    # Émis quand l'icône doit changer : (état de l'icône, texte du survol)
    etat_change = pyqtSignal(int, str)

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config
        self._moniteur = liaison.Moniteur()
        # Vrai pendant qu'une mesure travaille en arrière-plan (jamais deux à la fois)
        self._en_cours = False
        self._fil: threading.Thread | None = None
        # Vrai pendant un appel (sonnerie comprise)
        self._appel_en_cours = False
        # Téléphone que l'utilisateur a déconnecté lui-même : pas de reconnexion automatique tant qu'il ne le reconnecte pas
        self._coupe_voulue = ""
        # Dernière mesure, et dernier couple (état, texte) envoyé à l'icône
        self._derniere: liaison.Etat | None = None
        self._envoye: tuple[int, str] | None = None
        # Une fois la fermeture lancée, plus aucune mesure
        self._arrete = False
        self._signaux = _Signaux()
        self._signaux.mesure.connect(self._mesure_finie)
        # Le minuteur vit dans l'application : aucun processus permanent en plus
        self._minuteur = QTimer(self)
        self._minuteur.setInterval(PERIODE)
        self._minuteur.timeout.connect(self._mesurer)

    def demarrer(self) -> None:
        """Fait une première mesure tout de suite, puis une toutes les 5 secondes."""
        self._mesurer()
        self._minuteur.start()

    def definir_etat_appel(self, etat: int, _numero=None) -> None:
        """Pendant un appel : icône d'appel, et aucune reconnexion Bluetooth."""
        self._appel_en_cours = etat != ETAT_REPOS
        self._emettre()

    def deconnexion_voulue(self, adresse: str) -> None:
        """L'utilisateur vient de déconnecter ce téléphone : Sarah ne le reconnecte plus toute seule."""
        self._coupe_voulue = adresse
        # Une tentative de reconnexion automatique encore en cours est arrêtée
        bluetooth.annuler_tentative()

    def connexion_voulue(self, adresse: str) -> None:
        """L'utilisateur demande la connexion de ce téléphone : la reconnexion automatique est de nouveau permise."""
        if adresse == self._coupe_voulue:
            self._coupe_voulue = ""

    def _mesurer(self) -> None:
        """Lance une mesure en arrière-plan (ignorée si la précédente n'est pas finie)."""
        if self._en_cours or self._arrete:
            return
        self._en_cours = True
        ip = self._config.get("ip_telephone")
        adresse = self._config.get("bt_telephone")
        appel = self._appel_en_cours
        automatique = adresse != self._coupe_voulue

        def travail() -> None:
            try:
                etat = self._moniteur.cycle(ip, adresse, appel, automatique)
            except Exception:  # noqa: BLE001 - une erreur imprévue ne doit jamais figer ni arrêter la surveillance
                etat = None
            self._signaux.mesure.emit(etat)

        # Le fil s'arrête avec l'application
        self._fil = threading.Thread(target=travail, daemon=True)
        self._fil.start()

    def _mesure_finie(self, etat) -> None:
        """Reçoit la mesure : garde l'état et met l'icône à jour."""
        self._en_cours = False
        if isinstance(etat, liaison.Etat):
            self._derniere = etat
            self._emettre()

    def _emettre(self) -> None:
        """Calcule l'icône et le texte du survol, et les envoie seulement s'ils ont changé."""
        if self._derniere is None:
            return
        if self._appel_en_cours:
            # L'icône d'appel prend le pas ; les problèmes restent écrits dans le texte
            niveau = LIAISON_APPEL
            texte = " · ".join(("appel en cours",) + self._derniere.messages)
        else:
            niveau, texte = self._derniere.niveau, self._derniere.texte
        if (niveau, texte) != self._envoye:
            self._envoye = (niveau, texte)
            self.etat_change.emit(niveau, texte)

    def fermer_proprement(self) -> None:
        """À la fermeture : attend la mesure en cours, puis déconnecte le Bluetooth et coupe adb."""
        self._arrete = True
        self._minuteur.stop()
        # Évite qu'une mesure en cours ne reconnecte ce qu'on s'apprête à couper
        if self._fil is not None and self._fil.is_alive():
            self._fil.join(ATTENTE_MESURE)
        ip = self._config.get("ip_telephone")
        adresse = self._config.get("bt_telephone")
        nettoyage = threading.Thread(target=liaison.fermer_proprement, args=(ip, adresse), daemon=True)
        nettoyage.start()
        nettoyage.join(ATTENTE_NETTOYAGE)
