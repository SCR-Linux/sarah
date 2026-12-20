"""Ligne « État : … » qui affiche un résultat, ou une petite animation pendant qu'un test travaille."""

from html import escape

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QLabel

from .reseau import AVERTISSEMENT, ERREUR, OK, Resultat
from .theme import COULEUR_AVERTISSEMENT, COULEUR_ERREUR, COULEUR_NEUTRE, COULEUR_OK

# Couleur du texte selon le niveau du résultat
COULEURS = {OK: COULEUR_OK, ERREUR: COULEUR_ERREUR, AVERTISSEMENT: COULEUR_AVERTISSEMENT}

# Durée entre deux images de l'animation, en millisecondes
INTERVALLE_ANIMATION = 350


class LigneEtat(QLabel):
    """Texte « État : » suivi d'un résultat coloré ; le minuteur de l'animation ne tourne que pendant un test."""

    def __init__(self, masquee_au_depart: bool = False) -> None:
        super().__init__()
        # Si vrai : la ligne est invisible (mais garde sa place) tant qu'aucun test n'a été lancé
        self._masquee_au_depart = masquee_au_depart
        if masquee_au_depart:
            politique = self.sizePolicy()
            politique.setRetainSizeWhenHidden(True)
            self.setSizePolicy(politique)
        # Le texte contient des balises de couleur
        self.setTextFormat(Qt.TextFormat.RichText)
        # Un message trop long passe à la ligne au lieu de dépasser de la fenêtre
        self.setWordWrap(True)
        # Image actuelle de l'animation (le point en gras)
        self._image = 0
        # Minuteur de l'animation, arrêté tant qu'aucun test n'est en cours
        self._minuteur = QTimer(self)
        self._minuteur.setInterval(INTERVALLE_ANIMATION)
        self._minuteur.timeout.connect(self._animer)
        # Affiche une ligne vide au départ
        self.vider()

    def vider(self) -> None:
        """Efface le résultat (la ligne ne garde que « État : »)."""
        # Arrête l'animation et réécrit la ligne sans résultat
        self._minuteur.stop()
        self.setText("État :")
        if self._masquee_au_depart:
            self.setVisible(False)

    def afficher(self, resultat: Resultat) -> None:
        """Affiche un résultat avec la couleur de son niveau."""
        # Un seul message : cas particulier de la liste
        self.afficher_plusieurs([resultat])

    def afficher_plusieurs(self, resultats: list[Resultat]) -> None:
        """Affiche plusieurs résultats côte à côte, séparés par « · », chacun dans sa couleur."""
        # Arrête l'animation
        self._minuteur.stop()
        self.setVisible(True)
        morceaux = []
        for resultat in resultats:
            # Choisit la couleur selon le niveau, et échappe le message pour éviter toute balise venue d'ailleurs
            couleur = COULEURS.get(resultat.niveau, COULEUR_NEUTRE)
            morceaux.append(f'<span style="color:{couleur}">{escape(resultat.message)}</span>')
        separateur = f'<span style="color:{COULEUR_NEUTRE}"> · </span>'
        self.setText("État : " + separateur.join(morceaux))

    def afficher_test_en_cours(self) -> None:
        """Lance l'animation « Test en cours ... » (un point gras se déplace sur trois)."""
        # Repart de la première image et la dessine tout de suite
        self._image = 0
        self.setVisible(True)
        self._dessiner()
        # Démarre le minuteur
        self._minuteur.start()

    def _animer(self) -> None:
        """Passe à l'image suivante de l'animation."""
        # Avance d'un point, en boucle sur trois
        self._image = (self._image + 1) % 3
        self._dessiner()

    def _dessiner(self) -> None:
        """Écrit le texte de l'animation : le point actif est gras et blanc, les autres sont fins et gris."""
        # Construit les trois points
        points = "".join(
            '<b style="color:#ffffff">.</b>' if i == self._image else f'<span style="color:{COULEUR_NEUTRE}">.</span>'
            for i in range(3)
        )
        # Affiche le texte complet
        self.setText(f'État : <span style="color:{COULEUR_NEUTRE}">Test en cours </span>{points}')
