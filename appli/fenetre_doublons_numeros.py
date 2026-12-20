"""Fenêtre « Gestionnaire de doublons par numéros » : deux contacts qui ont un numéro en commun, côte à côte."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import doublons
from .annuaire import Annuaire, ErreurAnnuaire
from .contact import Contact
from .fenetre_contact import FormulaireContact, fixer_taille_minimale, grandir_si_besoin
from .theme import COULEUR_ERREUR, COULEUR_OK

# Durée d'affichage du message « Enregistré » sous un contact, en millisecondes
DUREE_MESSAGE_MS = 4000


class _Colonne(QWidget):
    """Un contact (formulaire) avec ses boutons Enregistrer, Garder et Supprimer."""

    def __init__(self, fenetre: "FenetreDoublonsNumeros") -> None:
        super().__init__()
        self._fenetre = fenetre
        self.formulaire: FormulaireContact | None = None
        self.contact_courant: Contact | None = None
        self._corps = QVBoxLayout()
        self._corps.setContentsMargins(0, 0, 0, 0)
        # Message sous le formulaire : sa place est réservée
        self.message = QLabel(" ")
        self.message.setWordWrap(True)
        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.timeout.connect(lambda: self.message.setText(" "))
        self.bouton_enregistrer = self._bouton("Enregistrer")
        self.bouton_garder = self._bouton("Garder")
        self.bouton_supprimer = self._bouton("Supprimer")
        boutons = QHBoxLayout()
        boutons.addWidget(self.bouton_enregistrer)
        boutons.addStretch()
        boutons.addWidget(self.bouton_garder)
        boutons.addStretch()
        boutons.addWidget(self.bouton_supprimer)
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.addLayout(self._corps, 1)
        page.addWidget(self.message)
        page.addLayout(boutons)

    def _bouton(self, texte: str) -> QPushButton:
        bouton = QPushButton(texte)
        bouton.setObjectName("petit")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return bouton

    def charger(self, contenu: Contact, reference: Contact) -> None:
        """Affiche « contenu » dans un formulaire neuf ; « reference » est le contact tel qu'il est enregistré."""
        if self.formulaire is not None:
            self._corps.removeWidget(self.formulaire)
            self.formulaire.hide()
            self.formulaire.deleteLater()
        self.contact_courant = reference
        self.formulaire = FormulaireContact(contenu)
        self.formulaire.lignes_changees.connect(lambda: grandir_si_besoin(self._fenetre))
        self._corps.addWidget(self.formulaire)
        self.message.setText(" ")

    def a_des_modifications(self) -> bool:
        """Vrai si le formulaire diffère du contact enregistré."""
        if self.formulaire is None:
            return False
        return self.formulaire.contact().vers_dict() != self.contact_courant.copie().nettoyer().vers_dict()

    def montrer(self, texte: str, erreur: bool = False) -> None:
        self.message.setStyleSheet(f"color: {COULEUR_ERREUR if erreur else COULEUR_OK};")
        self.message.setText(texte)
        self._minuteur.start(DUREE_MESSAGE_MS)


class FenetreDoublonsNumeros(QDialog):
    """Présente les doublons par numéros deux par deux ; la fenêtre se ferme quand il n'y en a plus."""

    def __init__(self, parent, annuaire: Annuaire, apres_changement) -> None:
        super().__init__(parent)
        self.setWindowTitle("Gestionnaire de doublons par numéros")
        self.setModal(True)
        self._annuaire = annuaire
        # Fonction appelée à chaque changement de l'annuaire (rafraîchit la liste derrière)
        self._apres_changement = apres_changement
        # Contacts déjà traités (gardés) : ils ne sont plus comparés
        self._traites: set[str] = set()
        self._colonnes = (_Colonne(self), _Colonne(self))
        separateur = QFrame()
        separateur.setFrameShape(QFrame.Shape.VLine)
        separateur.setFrameShadow(QFrame.Shadow.Sunken)
        for position, colonne in enumerate(self._colonnes):
            colonne.bouton_enregistrer.clicked.connect(lambda _c=False, p=position: self._enregistrer(p))
            colonne.bouton_garder.clicked.connect(lambda _c=False, p=position: self._garder(p))
            colonne.bouton_supprimer.clicked.connect(lambda _c=False, p=position: self._supprimer(p))
        page = QHBoxLayout(self)
        page.setContentsMargins(16, 14, 16, 14)
        page.setSpacing(14)
        page.addWidget(self._colonnes[0], 1)
        page.addWidget(separateur)
        page.addWidget(self._colonnes[1], 1)
        self._taille_fixee = False
        self.trouve = self._suivante()

    def showEvent(self, evenement) -> None:
        super().showEvent(evenement)
        if not self._taille_fixee:
            self._taille_fixee = True
            fixer_taille_minimale(self, 900)

    # ---------- Déroulement ----------

    def _suivante(self) -> bool:
        """Charge la prochaine paire ; renvoie False (et ferme la fenêtre) s'il n'y en a plus."""
        paire = doublons.prochaine_paire(self._annuaire.contacts, self._traites)
        if paire is None:
            return False
        # Chaque contact est rechargé tel qu'il est enregistré : « Garder » et « Supprimer » ne reportent aucune modification
        for colonne, contact in zip(self._colonnes, paire):
            colonne.charger(contact.copie(), contact.copie())
        return True

    def _passer(self) -> None:
        self._apres_changement()
        if not self._suivante():
            self.accept()

    def _contact(self, position: int) -> Contact:
        return self._colonnes[position].contact_courant

    def _enregistrer(self, position: int) -> None:
        colonne = self._colonnes[position]
        erreur = colonne.formulaire.erreur()
        if erreur:
            colonne.montrer(erreur, erreur=True)
            return
        try:
            self._annuaire.modifier(colonne.formulaire.contact())
        except (ErreurAnnuaire, OSError) as exception:
            colonne.montrer(str(exception), erreur=True)
            return
        # Le contact enregistré devient la référence de comparaison
        colonne.contact_courant = self._annuaire.trouver(colonne.contact_courant.id).copie()
        self._apres_changement()
        colonne.montrer("Enregistré.")

    def _garder(self, position: int) -> None:
        """Le contact est gardé tel quel ; l'autre est comparé au doublon suivant."""
        self._traites.add(self._contact(position).id)
        self._passer()

    def _supprimer(self, position: int) -> None:
        """Le contact est supprimé sans confirmation ; l'autre est comparé au doublon suivant."""
        try:
            self._annuaire.supprimer(self._contact(position).id)
        except (ErreurAnnuaire, OSError) as exception:
            self._colonnes[position].montrer(str(exception), erreur=True)
            return
        self._passer()
