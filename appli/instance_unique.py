"""Une seule Sarah à la fois : un second lancement réveille la première puis s'arrête."""

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from . import protocole

# Délai maximal pour joindre ou écrire à l'autre instance, en millisecondes
DELAI = 500


class InstanceUnique(QObject):
    """Écoute les demandes des lancements suivants (connexion locale réservée à l'utilisateur)."""

    # Émis quand un second lancement demande d'afficher la fenêtre
    affichage_demande = pyqtSignal()
    # Émis quand un second lancement demande une action : (« appeler » | « ajouter » | « lien », numéro)
    action_demandee = pyqtSignal(str, str)

    def __init__(self, nom: str) -> None:
        super().__init__()
        self._nom = nom
        self._serveur: QLocalServer | None = None

    def joindre_instance_existante(self, message: bytes | None) -> bool:
        """Essaie de joindre une Sarah déjà ouverte ; lui envoie le message (s'il y en a un). Renvoie True si elle existe."""
        prise = QLocalSocket()
        prise.connectToServer(self._nom)
        # Personne n'écoute : aucune autre Sarah
        if not prise.waitForConnected(DELAI):
            return False
        if message:
            # Transmet le message puis referme
            prise.write(message)
            prise.waitForBytesWritten(DELAI)
        prise.disconnectFromServer()
        return True

    def demarrer(self) -> bool:
        """Se met à l'écoute des lancements suivants. Renvoie False si ce n'est pas possible."""
        # Supprime un reste de connexion laissé par un arrêt brutal (nous venons de constater que personne n'écoute)
        QLocalServer.removeServer(self._nom)
        serveur = QLocalServer(self)
        # Accès réservé à l'utilisateur courant
        serveur.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not serveur.listen(self._nom):
            return False
        serveur.newConnection.connect(self._nouvelle_connexion)
        self._serveur = serveur
        return True

    def arreter(self) -> None:
        """Cesse d'écouter et libère le nom (avant un redémarrage, pour que la nouvelle Sarah ne croie pas celle-ci encore là)."""
        if self._serveur is not None:
            self._serveur.close()
        QLocalServer.removeServer(self._nom)

    def _nouvelle_connexion(self) -> None:
        """Un second lancement s'est connecté : on lira son message."""
        prise = self._serveur.nextPendingConnection()
        if prise is None:
            return
        prise.readyRead.connect(lambda: self._lire(prise))
        prise.disconnected.connect(prise.deleteLater)

    def _lire(self, prise: QLocalSocket) -> None:
        """Lit le message (taille limitée) ; il est traité comme une donnée non fiable."""
        donnees = bytes(prise.read(protocole.TAILLE_MAX))
        if protocole.demande_affichage(donnees):
            self.affichage_demande.emit()
            return
        action = protocole.analyser_action(donnees)
        if action:
            self.action_demandee.emit(*action)
