"""Liste des contacts + ligne de message, branchées sur le contrôleur de l'annuaire (partagée par les deux pages d'annuaire)."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .controleur_annuaire import ControleurAnnuaire
from .liste_contacts import ListeContacts
from .theme import COULEUR_ERREUR, COULEUR_OK


class ZoneListe(QWidget):
    """Affiche les contacts du profil actif (filtrés par la recherche) et le dernier message du contrôleur."""

    def __init__(self, controleur: ControleurAnnuaire) -> None:
        super().__init__()
        self._controleur = controleur
        self._recherche = ""
        self.liste = ListeContacts()
        self.liste.appeler.connect(controleur.appeler)
        self.liste.modifier.connect(controleur.modifier)
        self.liste.supprimer.connect(controleur.supprimer)
        # Message de résultat (caché tant qu'il est vide, disparaît seul)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setVisible(False)
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.timeout.connect(lambda: self.message.setVisible(False))
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(4)
        page.addWidget(self.liste, 1)
        page.addWidget(self.message)
        controleur.change.connect(self.rafraichir)
        controleur.message.connect(self.montrer_message)
        self.rafraichir()

    def definir_recherche(self, texte: str) -> None:
        """Filtre la liste (nom ou numéro)."""
        self._recherche = texte
        self.rafraichir()

    def rafraichir(self) -> None:
        """Redessine la liste d'après l'annuaire."""
        annuaire = self._controleur.annuaire
        vide = "Aucun résultat." if annuaire.contacts else "Aucun contact. Utilise « Ajouter » ou « Importer »."
        self.liste.afficher(annuaire.sections(self._recherche), vide)

    def montrer_message(self, texte: str, erreur: bool) -> None:
        """Affiche un message en vert (réussite) ou en rouge (erreur) pendant 8 secondes."""
        self.message.setStyleSheet(f"color: {COULEUR_ERREUR if erreur else COULEUR_OK}; padding: 2px 10px;")
        self.message.setText(texte)
        self.message.setVisible(bool(texte))
        self._minuteur.start(8000)
