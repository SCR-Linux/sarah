"""Fenêtre « Gérer les profils » : créer, supprimer, dupliquer, copier et renommer les profils d'annuaire."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget

from .annuaire import Annuaire, ErreurAnnuaire, LONGUEUR_NOM_PROFIL
from .dialogues_annuaire import confirmer


class FenetreProfils(QDialog):
    """Liste des profils et boutons Créer, Supprimer, Dupliquer, Copier, Renommer (dans cet ordre)."""

    def __init__(self, parent: QWidget, annuaire: Annuaire, apres_changement) -> None:
        super().__init__(parent)
        self.setWindowTitle("Gérer les profils")
        self.setModal(True)
        self._annuaire = annuaire
        # Fonction appelée après chaque changement (pour que les listes et menus se remettent à jour)
        self._apres_changement = apres_changement

        self._liste = QListWidget()
        self._liste.setMinimumHeight(140)
        self._liste.itemSelectionChanged.connect(self._mettre_a_jour_boutons)
        self.message = QLabel("")
        self.message.setWordWrap(True)

        self.bouton_creer = self._bouton("Créer", self._creer)
        self.bouton_supprimer = self._bouton("Supprimer", self._supprimer)
        self.bouton_dupliquer = self._bouton("Dupliquer", self._dupliquer)
        self.bouton_copier = self._bouton("Copier", self._copier)
        self.bouton_renommer = self._bouton("Renommer", self._renommer)
        fermer = self._bouton("Fermer", self.accept)

        boutons = QHBoxLayout()
        boutons.setSpacing(6)
        for bouton in (self.bouton_creer, self.bouton_supprimer, self.bouton_dupliquer, self.bouton_copier, self.bouton_renommer):
            boutons.addWidget(bouton)
        pied = QHBoxLayout()
        pied.addStretch()
        pied.addWidget(fermer)

        page = QVBoxLayout(self)
        page.setContentsMargins(16, 14, 16, 14)
        page.setSpacing(8)
        page.addWidget(self._liste)
        page.addLayout(boutons)
        page.addWidget(self.message)
        page.addLayout(pied)
        self.setMinimumWidth(460)
        self._remplir(self._annuaire.indice_actif)

    def _bouton(self, texte: str, action) -> QPushButton:
        bouton = QPushButton(texte)
        bouton.setObjectName("petit")
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.clicked.connect(lambda _c=False: action())
        return bouton

    # ---------- Affichage ----------

    def _remplir(self, selection: int) -> None:
        """Recharge la liste (nom, nombre de contacts, ✔ sur le profil chargé) et choisit une ligne."""
        self._liste.clear()
        for position, nom in enumerate(self._annuaire.noms_profils):
            marque = "✔  " if position == self._annuaire.indice_actif else "      "
            nombre = self._annuaire.nombre_contacts_profil(position)
            self._liste.addItem(f"{marque}{nom}   ({nombre} contact{'s' if nombre > 1 else ''})")
        self._liste.setCurrentRow(max(0, min(selection, self._liste.count() - 1)))
        self._mettre_a_jour_boutons()

    def _mettre_a_jour_boutons(self) -> None:
        choisi = self._liste.currentRow() >= 0
        for bouton in (self.bouton_supprimer, self.bouton_dupliquer, self.bouton_renommer):
            bouton.setEnabled(choisi)
        self.bouton_copier.setEnabled(choisi and self._liste.count() > 1)
        self.bouton_supprimer.setEnabled(choisi and self._liste.count() > 1)

    def _montrer(self, texte: str) -> None:
        self.message.setText(texte)

    def _fait(self, selection: int) -> None:
        """Après un changement réussi : rafraîchit cette fenêtre et prévient le reste de l'application."""
        self._remplir(selection)
        self._apres_changement()

    # ---------- Actions ----------

    def _nom_demande(self, titre: str, question: str, defaut: str = "") -> str | None:
        nom, ok = QInputDialog.getText(self, titre, question, text=defaut)
        if not ok:
            return None
        return nom[:LONGUEUR_NOM_PROFIL]

    def _creer(self) -> None:
        nom = self._nom_demande("Créer un profil", "Nom du nouveau profil :")
        if nom is None:
            return
        try:
            self._fait(self._annuaire.creer_profil(nom))
            self._montrer("")
        except (ErreurAnnuaire, OSError) as erreur:
            self._montrer(str(erreur))

    def _supprimer(self) -> None:
        ligne = self._liste.currentRow()
        nom = self._annuaire.noms_profils[ligne]
        nombre = self._annuaire.nombre_contacts_profil(ligne)
        if not confirmer(self, "Supprimer le profil ?", f"Supprimer le profil « {nom} » et ses {nombre} contact(s) ?\nCette action est définitive.", oui="Supprimer", non="Annuler"):
            return
        try:
            self._annuaire.supprimer_profil(ligne)
            self._fait(ligne)
            self._montrer("")
        except (ErreurAnnuaire, OSError) as erreur:
            self._montrer(str(erreur))

    def _dupliquer(self) -> None:
        try:
            self._fait(self._annuaire.dupliquer_profil(self._liste.currentRow()))
            self._montrer("")
        except (ErreurAnnuaire, OSError) as erreur:
            self._montrer(str(erreur))

    def _copier(self) -> None:
        source = self._liste.currentRow()
        noms = self._annuaire.noms_profils
        autres = [n for i, n in enumerate(noms) if i != source]
        choix, ok = QInputDialog.getItem(self, "Copier le profil", f"Copier « {noms[source]} » vers :", autres, 0, False)
        if not ok:
            return
        cible = noms.index(choix)
        # Confirmation seulement si le profil cible contient déjà des contacts
        if not self._annuaire.profil_vide(cible):
            if not confirmer(self, "Remplacer le contenu ?", f"Le profil « {choix} » n'est pas vide : ses contacts seront remplacés par ceux de « {noms[source]} ».", oui="Remplacer", non="Annuler"):
                return
        try:
            self._annuaire.copier_profil(source, cible)
            self._fait(cible)
            self._montrer("")
        except (ErreurAnnuaire, OSError) as erreur:
            self._montrer(str(erreur))

    def _renommer(self) -> None:
        ligne = self._liste.currentRow()
        nom = self._nom_demande("Renommer le profil", "Nouveau nom :", self._annuaire.noms_profils[ligne])
        if nom is None:
            return
        try:
            self._annuaire.renommer_profil(ligne, nom)
            self._fait(ligne)
            self._montrer("")
        except (ErreurAnnuaire, OSError) as erreur:
            self._montrer(str(erreur))
