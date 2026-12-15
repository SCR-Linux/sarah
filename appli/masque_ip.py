"""Logique du champ « adresse IP » (sans Qt, donc testable seule).

Quatre blocs de chiffres séparés par des points fixes. Seul le bloc où l'on tape affiche des « _ »
pour les chiffres encore possibles ; les autres blocs sont affichés « serrés » (ou « ___ » s'ils sont vides).
Le curseur peut se placer n'importe où dans un bloc.
"""

from .ip import normaliser

# Nombre de blocs d'une adresse IPv4
NB_BLOCS = 4

# Nombre maximal de chiffres par bloc
CHIFFRES_MAX = 3

# Chiffres acceptés (ASCII uniquement)
CHIFFRES = "0123456789"


def longueur_max(debut: str) -> int:
    """Nombre total de chiffres que peut atteindre un bloc commençant par « debut » (valeur toujours ≤ 255)."""
    # Cherche la plus grande longueur qui laisse au moins une suite possible ≤ 255
    for longueur in range(CHIFFRES_MAX, 0, -1):
        if len(debut) <= longueur and int((debut or "0").ljust(longueur, "0")) <= 255:
            return longueur
    # Un bloc déjà valide garde au moins sa longueur actuelle
    return max(1, len(debut))


class MasqueIP:
    """Contenu de l'adresse en cours de saisie, avec la position du curseur (bloc et rang dans le bloc)."""

    def __init__(self) -> None:
        # Contenu des quatre blocs
        self._blocs = [""] * NB_BLOCS
        # Bloc dans lequel on tape
        self._courant = 0
        # Rang du curseur dans ce bloc (0 = avant le premier chiffre)
        self._decalage = 0
        # Vrai si le curseur vient de passer au bloc suivant automatiquement (un « . » tapé juste après est ignoré)
        self._point_auto = False

    # ---------- Saisie ----------

    def taper_chiffre(self, caractere: str) -> bool:
        """Insère un chiffre au curseur (ou remplace celui de droite si le bloc est plein)."""
        # Toute nouvelle touche annule la protection du point automatique
        self._point_auto = False
        # Refuse tout ce qui n'est pas un seul chiffre de 0 à 9
        if len(caractere) != 1 or caractere not in CHIFFRES:
            return False
        bloc, rang = self._blocs[self._courant], self._decalage
        # D'abord on tente d'insérer le chiffre
        nouveau = bloc[:rang] + caractere + bloc[rang:]
        if len(nouveau) > CHIFFRES_MAX or int(nouveau) > 255:
            # Sinon on remplace le chiffre situé à droite du curseur, s'il y en a un
            if rang >= len(bloc):
                return False
            nouveau = bloc[:rang] + caractere + bloc[rang + 1:]
            if int(nouveau) > 255:
                return False
        self._blocs[self._courant] = nouveau
        self._decalage = rang + 1
        # Bloc complet et curseur à sa fin : passe au bloc suivant, le point est « automatique »
        if (
            self._decalage == len(nouveau)
            and len(nouveau) == longueur_max(nouveau)
            and self._courant < NB_BLOCS - 1
        ):
            self._courant += 1
            self._decalage = 0
            self._point_auto = True
        return True

    def taper_point(self) -> bool:
        """Passe au début du bloc suivant, sauf juste après un passage automatique ou dans un bloc vide."""
        # Ignore un point tapé juste après le point automatique
        if self._point_auto:
            self._point_auto = False
            return False
        # Ignore le point dans le dernier bloc ou si le bloc courant est vide
        if self._courant >= NB_BLOCS - 1 or not self._blocs[self._courant]:
            return False
        self._courant += 1
        self._decalage = 0
        return True

    def retour_arriere(self) -> bool:
        """Efface le chiffre à gauche du curseur ; en début de bloc, recule dans le bloc précédent (jamais de point effacé)."""
        self._point_auto = False
        # Chiffre à gauche dans le même bloc
        if self._decalage > 0:
            bloc = self._blocs[self._courant]
            self._blocs[self._courant] = bloc[: self._decalage - 1] + bloc[self._decalage:]
            self._decalage -= 1
            return True
        # Début de bloc : passe à la fin du bloc précédent et efface son dernier chiffre
        if self._courant > 0:
            self._courant -= 1
            bloc = self._blocs[self._courant]
            self._blocs[self._courant] = bloc[:-1]
            self._decalage = max(0, len(bloc) - 1)
            return True
        return False

    def supprimer(self) -> bool:
        """Efface le chiffre à droite du curseur (touche Suppr)."""
        self._point_auto = False
        bloc = self._blocs[self._courant]
        # Rien à droite dans ce bloc
        if self._decalage >= len(bloc):
            return False
        self._blocs[self._courant] = bloc[: self._decalage] + bloc[self._decalage + 1:]
        return True

    def deplacer_gauche(self) -> None:
        """Recule le curseur d'un chiffre (en sautant les points)."""
        self._point_auto = False
        if self._decalage > 0:
            self._decalage -= 1
        elif self._courant > 0:
            self._courant -= 1
            self._decalage = len(self._blocs[self._courant])

    def deplacer_droite(self) -> None:
        """Avance le curseur d'un chiffre (en sautant les points)."""
        self._point_auto = False
        if self._decalage < len(self._blocs[self._courant]):
            self._decalage += 1
        elif self._courant < NB_BLOCS - 1:
            self._courant += 1
            self._decalage = 0

    def debut(self) -> None:
        """Place le curseur au tout début (touche Début)."""
        self._point_auto = False
        self._courant, self._decalage = 0, 0

    def fin(self) -> None:
        """Place le curseur à la fin du dernier bloc (touche Fin)."""
        self._point_auto = False
        self._courant = NB_BLOCS - 1
        self._decalage = len(self._blocs[self._courant])

    def coller(self, texte: str) -> bool:
        """Remplace le contenu par une adresse complète et valide ; ignore tout autre texte."""
        # Refuse tout texte qui n'est pas une adresse IPv4 complète et valide
        if normaliser(texte) is None:
            return False
        self._blocs = texte.strip().split(".")
        self.fin()
        return True

    def aller_a_position(self, position: int) -> None:
        """Place le curseur d'après une position dans le texte affiché (clic de souris)."""
        self._point_auto = False
        debut = 0
        for numero, segment in enumerate(self._segments()):
            # La position tombe dans (ou juste à la fin de) ce segment
            if position <= debut + len(segment) or numero == NB_BLOCS - 1:
                self._courant = numero
                # Un clic dans les « _ » se place après le dernier chiffre
                self._decalage = max(0, min(position - debut, len(self._blocs[numero])))
                return
            # +1 pour le point séparateur
            debut += len(segment) + 1

    def effacer(self) -> None:
        """Vide les quatre blocs."""
        self._blocs = [""] * NB_BLOCS
        self._courant = 0
        self._decalage = 0
        self._point_auto = False

    # ---------- Lecture ----------

    def _segments(self) -> list[str]:
        """Texte affiché pour chaque bloc."""
        segments = []
        for numero, bloc in enumerate(self._blocs):
            if numero == self._courant:
                # Le bloc courant montre combien de chiffres sont encore possibles
                segments.append(bloc + "_" * (longueur_max(bloc) - len(bloc)))
            else:
                # Les autres sont serrés, ou « ___ » s'ils sont vides
                segments.append(bloc or "_" * CHIFFRES_MAX)
        return segments

    def texte_affiche(self) -> str:
        """Texte affiché, par exemple « 18.192.10.___ »."""
        return ".".join(self._segments())

    def position_curseur(self) -> int:
        """Position du curseur dans le texte affiché."""
        segments = self._segments()
        # Longueur des blocs précédents, chacun suivi d'un point
        avant = sum(len(segment) + 1 for segment in segments[: self._courant])
        return avant + self._decalage

    def numero_bloc(self) -> int:
        """Numéro du bloc courant (0 à 3)."""
        return self._courant

    def valeur(self) -> str | None:
        """Adresse normalisée si les quatre blocs sont remplis, sinon None."""
        # Refuse une adresse incomplète
        if not all(self._blocs):
            return None
        # Normalise (retire les zéros initiaux)
        return normaliser(".".join(self._blocs))
