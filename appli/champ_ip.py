"""Champ de saisie d'une adresse IP au format ___.___.___.___ (la logique est dans masque_ip.py)."""

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QApplication, QLineEdit

from .masque_ip import MasqueIP

# Touches transmises au comportement normal (changer de champ, valider, annuler)
TOUCHES_LAISSEES = (Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape)


class ChampIP(QLineEdit):
    """N'accepte que les chiffres de 0 à 9 et le point ; les points sont fixes et placés automatiquement."""

    # Émis quand le contenu change (pas quand seul le curseur bouge)
    modifie = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        # Nom de style pour une police normale
        self.setObjectName("champ_ip")
        # Logique de saisie
        self._masque = MasqueIP()
        # Aucun glisser-déposer ni menu contextuel : le texte ne peut changer que par nos touches
        self.setAcceptDrops(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        # Applique la feuille de style tout de suite pour mesurer avec la vraie police
        self.ensurePolished()
        metrique = self.fontMetrics()
        # Largeur du texte le plus large possible (12 chiffres les plus larges et 3 points), plus marges et bordures
        chiffre = max(metrique.horizontalAdvance(c) for c in "0123456789")
        self.setFixedWidth(12 * chiffre + 3 * metrique.horizontalAdvance(".") + 2 * (6 + 1) + 12)
        # Affiche ___.___.___.___
        self._afficher()

    def valeur(self) -> str | None:
        """Adresse normalisée si le champ est complet et valide, sinon None."""
        # Délègue au masque
        return self._masque.valeur()

    def vider(self) -> None:
        """Vide le champ."""
        # Efface le masque et met l'affichage à jour
        self._masque.effacer()
        self._afficher()
        self.modifie.emit()

    def _afficher(self) -> None:
        """Copie l'état du masque à l'écran et place le curseur."""
        # Écrit le texte avec les tirets bas
        self.setText(self._masque.texte_affiche())
        # Place le curseur en fin de bloc courant
        self.setCursorPosition(self._masque.position_curseur())

    def keyPressEvent(self, evenement) -> None:
        """Traite chaque touche : chiffres, point, retour arrière et collage ; tout le reste est ignoré."""
        # Garde l'affichage d'avant pour savoir si le contenu a changé
        avant = self._masque.texte_affiche()
        touche = evenement.key()
        texte = evenement.text()
        if touche in TOUCHES_LAISSEES:
            # Laisse Qt gérer Tab, Entrée et Échap
            super().keyPressEvent(evenement)
            return
        if evenement.matches(QKeySequence.StandardKey.Paste):
            # Colle le presse-papiers (seulement s'il s'agit d'une adresse complète et valide)
            self._masque.coller(QApplication.clipboard().text())
        elif touche == Qt.Key.Key_Backspace:
            # Efface le chiffre à gauche du curseur
            self._masque.retour_arriere()
        elif touche == Qt.Key.Key_Delete:
            # Efface le chiffre à droite du curseur
            self._masque.supprimer()
        elif touche == Qt.Key.Key_Left:
            self._masque.deplacer_gauche()
        elif touche == Qt.Key.Key_Right:
            self._masque.deplacer_droite()
        elif touche == Qt.Key.Key_Home:
            self._masque.debut()
        elif touche == Qt.Key.Key_End:
            self._masque.fin()
        elif texte == ".":
            # Passe au bloc suivant
            self._masque.taper_point()
        elif len(texte) == 1 and not (evenement.modifiers() & Qt.KeyboardModifier.ControlModifier):
            # Ajoute un chiffre (tout autre caractère est refusé par le masque)
            self._masque.taper_chiffre(texte)
        # Dans tous les cas, la touche est consommée
        evenement.accept()
        # Met l'affichage à jour et prévient si le contenu a changé
        self._afficher()
        if self._masque.texte_affiche() != avant:
            self.modifie.emit()

    def _clic_sur_un_point(self, x: int, y: int) -> bool:
        """Indique si le clic tombe sur un des points séparateurs (ils ne réagissent pas)."""
        texte = self.text()
        moitie = self.fontMetrics().horizontalAdvance(".") / 2 + 1
        for rang, caractere in enumerate(texte):
            if caractere != ".":
                continue
            # La position du curseur bascule sur rang + 1 au milieu du caractère : on la retrouve par dichotomie
            bas, haut = 0, max(self.width(), 1)
            for _ in range(14):
                milieu = (bas + haut) // 2
                if self.cursorPositionAt(QPoint(milieu, y)) > rang:
                    haut = milieu
                else:
                    bas = milieu
            if abs(x - haut) <= moitie:
                return True
        return False

    def mousePressEvent(self, evenement) -> None:
        """Un clic place le curseur là où l'on clique (sans sélection) ; un clic sur un point ne fait rien."""
        point = evenement.position().toPoint()
        # Donne toujours le focus au champ
        self.setFocus()
        if self._clic_sur_un_point(point.x(), self.height() // 2):
            evenement.accept()
            return
        # Place le curseur d'après le caractère cliqué
        self._masque.aller_a_position(self.cursorPositionAt(point))
        self._afficher()
        evenement.accept()

    def mouseMoveEvent(self, evenement) -> None:
        """Pas de sélection à la souris."""
        # Ignore le mouvement
        evenement.accept()

    def mouseDoubleClickEvent(self, evenement) -> None:
        """Pas de sélection par double-clic."""
        # Ignore le double-clic
        evenement.accept()

    def inputMethodEvent(self, evenement) -> None:
        """Ignore les méthodes de saisie alternatives (accents composés, etc.)."""
        # Ne laisse rien entrer par ce chemin
        evenement.ignore()
