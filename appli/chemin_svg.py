"""Lecture de tracés SVG (attribut « d ») en segments absolus M / L / C / Z : sans Qt, donc testable seule.

Sert à dessiner les icônes du combiné sans dépendre du module QtSvg. Gère M, L, H, V, C, S, Z et leurs
versions relatives (minuscules). Les arcs (A) et les courbes quadratiques ne sont pas gérés : ils lèvent ValueError.
"""

import re

# Un nombre SVG : « 12 », « -.5 », « 1.02 », « 3e-2 »
_NOMBRE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_COMMANDE = re.compile(r"[MmLlHhVvCcSsZzAaQqTt]")

# Nombre de valeurs consommées par chaque commande
_ARGUMENTS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Z": 0}


def _jetons(donnees: str) -> list[str]:
    """Découpe le tracé en commandes et en nombres (un nombre peut suivre un autre sans espace : « .5.5 », « 1-2 »)."""
    resultat, position = [], 0
    while position < len(donnees):
        caractere = donnees[position]
        if caractere in " ,\t\r\n":
            position += 1
            continue
        if _COMMANDE.fullmatch(caractere):
            resultat.append(caractere)
            position += 1
            continue
        nombre = _NOMBRE.match(donnees, position)
        if nombre is None:
            raise ValueError(f"Tracé SVG invalide près de « {donnees[position:position + 10]} »")
        resultat.append(nombre.group(0))
        position = nombre.end()
    return resultat


def analyser(donnees: str) -> list[tuple[str, tuple[float, ...]]]:
    """Renvoie la liste de segments absolus : ("M", (x, y)), ("L", (x, y)), ("C", (x1, y1, x2, y2, x, y)), ("Z", ())."""
    jetons = _jetons(donnees)
    segments: list[tuple[str, tuple[float, ...]]] = []
    x = y = debut_x = debut_y = 0.0
    # Dernier point de contrôle d'une courbe (pour la commande S), None si la commande précédente n'est pas une courbe
    controle: tuple[float, float] | None = None
    i = 0
    commande = ""
    while i < len(jetons):
        if _COMMANDE.fullmatch(jetons[i]):
            commande = jetons[i]
            i += 1
            if commande.upper() not in _ARGUMENTS:
                raise ValueError(f"Commande SVG non gérée : {commande}")
            if commande.upper() == "Z":
                segments.append(("Z", ()))
                x, y, controle = debut_x, debut_y, None
                continue
        elif not commande or commande.upper() == "Z":
            raise ValueError("Nombre inattendu dans le tracé SVG")
        majuscule, relatif = commande.upper(), commande.islower()
        besoin = _ARGUMENTS[majuscule]
        valeurs = jetons[i:i + besoin]
        if len(valeurs) < besoin or any(_COMMANDE.fullmatch(v) for v in valeurs):
            raise ValueError("Tracé SVG incomplet")
        n = [float(v) for v in valeurs]
        i += besoin
        dx, dy = (x, y) if relatif else (0.0, 0.0)
        if majuscule == "M":
            x, y = n[0] + dx, n[1] + dy
            debut_x, debut_y = x, y
            segments.append(("M", (x, y)))
            # Les paires suivantes d'un M sont des L
            commande = "l" if relatif else "L"
            controle = None
        elif majuscule == "L":
            x, y = n[0] + dx, n[1] + dy
            segments.append(("L", (x, y)))
            controle = None
        elif majuscule == "H":
            x = n[0] + (x if relatif else 0.0)
            segments.append(("L", (x, y)))
            controle = None
        elif majuscule == "V":
            y = n[0] + (y if relatif else 0.0)
            segments.append(("L", (x, y)))
            controle = None
        elif majuscule == "C":
            x1, y1, x2, y2, nx, ny = n[0] + dx, n[1] + dy, n[2] + dx, n[3] + dy, n[4] + dx, n[5] + dy
            segments.append(("C", (x1, y1, x2, y2, nx, ny)))
            controle, x, y = (x2, y2), nx, ny
        elif majuscule == "S":
            # Premier point de contrôle : symétrique du précédent par rapport au point courant
            x1, y1 = (2 * x - controle[0], 2 * y - controle[1]) if controle else (x, y)
            x2, y2, nx, ny = n[0] + dx, n[1] + dy, n[2] + dx, n[3] + dy
            segments.append(("C", (x1, y1, x2, y2, nx, ny)))
            controle, x, y = (x2, y2), nx, ny
    return segments


def en_absolu(segments: list[tuple[str, tuple[float, ...]]]) -> str:
    """Réécrit les segments en tracé SVG absolu (pour vérifier l'analyse en comparant avec l'original)."""
    morceaux = []
    for lettre, valeurs in segments:
        morceaux.append(lettre + " ".join(f"{v:.5f}" for v in valeurs))
    return " ".join(morceaux)


# Tracés des deux combinés (grille de 24, comme les icônes « call » et « call_end » de Material Design, licence Apache 2.0)
COMBINE_DECROCHER = (
    "M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20"
    "c0 .55-.45 1-1 1-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z"
)
COMBINE_RACCROCHER = (
    "M12 9c-1.6 0-3.15.25-4.6.72v3.1c0 .39-.23.74-.56.9-.98.49-1.87 1.12-2.66 1.85-.18.18-.43.28-.7.28-.28 0-.53-.11-.71-.29"
    "L.29 13.08c-.18-.17-.29-.42-.29-.7 0-.28.11-.53.29-.71C3.34 8.78 7.46 7 12 7s8.66 1.78 11.71 4.67c.18.18.29.43.29.71 0 .28-.11.53-.29.71"
    "l-2.48 2.48c-.18.18-.43.29-.71.29-.27 0-.52-.11-.7-.28-.79-.73-1.68-1.36-2.66-1.85-.33-.16-.56-.51-.56-.9v-3.1C15.15 9.25 13.6 9 12 9z"
)
