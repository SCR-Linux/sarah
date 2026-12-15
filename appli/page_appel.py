"""Page « Appel » : cadre du numéro, pavé numérique, boutons vert, rouge et micro."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QGridLayout, QPushButton, QSizePolicy

from .base_appel import BaseAppel


class PageAppel(BaseAppel):
    """Affiche le numéro et permet de le composer, de l'enregistrer, de l'appeler et de raccrocher."""

    def __init__(self) -> None:
        super().__init__()
        # Cadre du numéro et bouton ⌫ à sa droite
        champ = self.creer_champ()
        retour = self.creer_bouton_retour()
        # Ligne de boutons : Enregistrer, Copier, Coller, Effacer
        enregistrer = self.creer_action("Enregistrer")
        self.relier_enregistrer(enregistrer)
        self.bouton_copier = self.creer_action("Copier")
        self.bouton_copier.clicked.connect(self._copier)
        self.bouton_coller = self.creer_action("Coller")
        self.bouton_coller.clicked.connect(self._coller)
        self.bouton_effacer = self.creer_action("Effacer")
        self.bouton_effacer.clicked.connect(self._effacer)
        # Boutons vert, rouge et micro
        self.creer_boutons_appel()

        # Grille de 4 colonnes, comme sur le plan
        grille = QGridLayout(self)
        grille.setContentsMargins(10, 10, 10, 10)
        grille.setSpacing(8)
        # Ligne 0 : cadre du numéro sur 3 colonnes, puis le bouton ⌫
        grille.addWidget(champ, 0, 0, 1, 3)
        grille.addWidget(retour, 0, 3)
        # Ligne 1 : Enregistrer, Copier, Coller, Effacer
        grille.addWidget(enregistrer, 1, 0)
        grille.addWidget(self.bouton_copier, 1, 1)
        grille.addWidget(self.bouton_coller, 1, 2)
        grille.addWidget(self.bouton_effacer, 1, 3)
        # Lignes 2 à 4 : touches 7 8 9 + / 4 5 6 * / 1 2 3 #
        disposition = [["7", "8", "9", "+"], ["4", "5", "6", "*"], ["1", "2", "3", "#"]]
        for numero_ligne, ligne in enumerate(disposition):
            for numero_colonne, caractere in enumerate(ligne):
                grille.addWidget(self._creer_touche(caractere), 2 + numero_ligne, numero_colonne)
        # Ligne 5 : vert, 0, rouge, micro
        grille.addWidget(self.bouton_vert, 5, 0)
        grille.addWidget(self._creer_touche("0"), 5, 1)
        grille.addWidget(self.bouton_rouge, 5, 2)
        grille.addWidget(self.bouton_mute, 5, 3)
        for colonne in range(4):
            grille.setColumnStretch(colonne, 1)
        for ligne in range(2, 6):
            grille.setRowStretch(ligne, 4)

        # Applique l'état initial (aucun appel)
        self._mettre_a_jour_boutons()

    def _creer_touche(self, caractere: str) -> QPushButton:
        """Crée une touche du pavé qui ajoute son caractère au numéro."""
        bouton = QPushButton(caractere)
        bouton.setObjectName("touche")
        # Garde le focus dans le cadre du numéro, pour que la saisie clavier continue de marcher
        bouton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bouton.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        # Au clic, ajoute le caractère à l'endroit du curseur
        bouton.clicked.connect(lambda _coche=False, c=caractere: self.champ.insert(c))
        # Mémorise la touche pour pouvoir la verrouiller pendant un appel
        self._touches.append(bouton)
        return bouton
